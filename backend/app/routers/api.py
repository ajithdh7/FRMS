import re
import tempfile
import time
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..auth import current_user
from ..config import settings
from ..db import get_db
from ..deps import Books, get_books, invalidate
from ..models import CostTag, JVLine, LevelMaster, TBBalance, Upload
from ..services import drill, ingest, jobs, lmreco, reports

router = APIRouter(prefix="/api", dependencies=[Depends(current_user)])
Year = Query(default=settings.last_year, ge=settings.first_year, le=settings.last_year)
Month = Query(default=12, ge=1, le=12)


def _month(L, y: int, m: int) -> int:
    """Part-year periods need a reconciled JV for this year and the prior year; otherwise fall back to full year."""
    return m if m == 12 or (L.has_months(y) and L.has_months(y - 1)) else 12


@router.get("/meta")
def meta(b: Books = Depends(get_books)):
    return {"years": settings.years, "level_master_accounts": len(b.h.acc),
            "entities": [{"code": e.code, "name": e.name, "currency": e.currency, "sample": e.is_sample,
                          "status": {y: b.ledger(e.code).status(y) for y in settings.years},
                          "months_available": [y for y in settings.years if b.ledger(e.code).has_months(y)]}
                         for e in b.ordered()]}


# ---------- reports for one entity ----------
REPORTS = {
    "income-statement": lambda L, y, m: reports.income_statement(L, y, m),
    "balance-sheet": lambda L, y, m: reports.balance_sheet(L, y, m),
    "cash-flow": lambda L, y, m: reports.cash_flow(L, y, m),
    "trial-balance": lambda L, y, m: reports.trial_balance(L, y, m),
    "ratios": lambda L, y, m: reports.ratios(L, y, m),
    "break-even": lambda L, y, m: reports.break_even(L, y, m),
    "cfo": lambda L, y, m: reports.cfo(L, y, m),
    "trend": lambda L, y, m: reports.trend(L, y),
    "monthly": lambda L, y, m: reports.monthly(L, y),
    "dashboard": lambda L, y, m: reports.dashboard(L, y, m),
    "reconciliation": lambda L, y, m: reports.recon_report(L, y),
}


@router.get("/entities/{entity}/reports/{kind}")
def entity_report(entity: str, kind: str, year: int = Year, month: int = Month, b: Books = Depends(get_books)):
    if kind not in REPORTS:
        raise HTTPException(404, f"Unknown report {kind}")
    L = b.ledger(entity)
    m = _month(L, year, month)
    e = L.entity
    return {"entity": {"code": e.code, "name": e.name, "currency": e.currency, "sample": e.is_sample},
            "year": year, "month": m, "status": L.status(year), "unmapped_tb": L.unmapped_tb(year),
            "report": REPORTS[kind](L, year, m)}


@router.get("/compare/{kind}")
def compare(kind: str, year: int = Year, month: int = Month, b: Books = Depends(get_books)):
    """The same report for every entity, side by side. Entities are never added together:
    Phase 1 is standalone reporting and intercompany balances are not eliminated."""
    if kind not in REPORTS:
        raise HTTPException(404, f"Unknown report {kind}")
    Ls = b.all()
    m = month if all(_month(L, year, month) == month for L in Ls) else 12
    return {"year": year, "month": m, "consolidated": False,
            "entities": [{"entity": {"code": L.entity.code, "name": L.entity.name, "sample": L.entity.is_sample},
                          "status": L.status(year), "unmapped_tb": L.unmapped_tb(year),
                          "report": REPORTS[kind](L, year, m)} for L in Ls]}


@router.get("/entities/{entity}/accounts/{code}")
def account(entity: str, code: str, year: int = Year, b: Books = Depends(get_books)):
    return drill.account_detail(b.ledger(entity), code, year)


@router.get("/entities/{entity}/accounts/{code}/jv-lines")
def account_jv(entity: str, code: str, year: int = Year, month: int = Query(0, ge=0, le=12), q: str = "",
               page: int = Query(0, ge=0), b: Books = Depends(get_books)):
    b.ledger(entity)
    return drill.jv_lines(b.db, entity, code, year, month, q, page)


@router.get("/accounts/{code}/by-entity")
def account_by_entity(code: str, year: int = Year, b: Books = Depends(get_books)):
    out = []
    for L in b.all():
        out.append({"entity": L.entity.code, "name": L.entity.name, "opening": round(L.tb_b(code, year - 1), 2),
                    "activity": round(L.tb_a(code, year), 2), "closing": round(L.tb_b(code, year), 2),
                    "has_data": code in L.tb})
    a = b.h.acc.get(code)
    return {"code": code, "name": a.n5 if a else "Not in Level Master", "path": b.h.path_names(code), "entities": out}


# ---------- Level Master ----------
@router.get("/level-master")
def level_master(q: str = "", b: Books = Depends(get_books)):
    q = q.lower()
    rows = [vars(a) | {"tag": b.h.tags.get(a.c3)} for a in sorted(b.h.acc.values(), key=lambda a: a.c5)
            if not q or q in " ".join(vars(a).values()).lower()]
    manual = {r.l5_code: r for r in b.db.scalars(select(LevelMaster).where(LevelMaster.source == "manual"))}
    for r in rows:
        m = manual.get(r["c5"])
        r["manual"] = bool(m)
        r["added_by"] = m.added_by if m else None
        r["added_at"] = m.added_at.isoformat() if m and m.added_at else None
    counts = {f"l{i}": len({n.code for n in b.h.tree.values() if n.lvl == i}) for i in range(1, 6)}
    return {"counts": counts, "rows": rows}


@router.get("/level-master/groups")
def level_master_groups(b: Books = Depends(get_books)):
    nodes = [{"id": n.id, "code": n.code, "name": n.name, "lvl": n.lvl, "parent": n.parent,
              "l1": b.h.acc[b.h.leaf[n.id][0]].n1} for n in b.h.tree.values() if n.lvl in (3, 4)]
    return sorted(nodes, key=lambda n: (n["lvl"], n["code"]))


@router.get("/level-master/reconciliation")
def lm_reconciliation(entity: str = "ALL", year: int = Year, b: Books = Depends(get_books)):
    Ls = b.all() if entity == "ALL" else [b.ledger(entity)]
    return {"entity": entity, "year": year, "level_master_accounts": len(b.h.acc),
            "summary": lmreco.summary(b.all()), "missing": lmreco.missing_codes(b.db, Ls, year)}


class NewAccount(BaseModel):
    code: str
    name: str
    l4_code: str | None = None
    new_l4_code: str | None = None
    new_l4_name: str | None = None
    l3_code: str | None = None


@router.post("/level-master/accounts", status_code=201)
def add_account(body: NewAccount, b: Books = Depends(get_books)):
    try:
        r = lmreco.add_account(b.db, b.h, **body.model_dump())
    except lmreco.LMError as e:
        raise HTTPException(400, str(e))
    invalidate()
    return {"code": r.l5_code, "name": r.l5_name, "l4": r.l4_code, "l3": r.l3_code, "l1": r.l1_name,
            "message": f"{r.l5_code} added to the Level Master. It applies to every entity."}


@router.post("/level-master/accounts/add-suggested")
def add_suggested(entity: str = "ALL", year: int = Year, b: Books = Depends(get_books)):
    Ls = b.all() if entity == "ALL" else [b.ledger(entity)]
    added, skipped, seen = [], [], set()
    for r in lmreco.missing_codes(b.db, Ls, year):
        if r["code"] in seen:
            continue
        seen.add(r["code"])
        s = r["suggestion"]
        if "l4" not in s:
            skipped.append(r["code"])
            continue
        lmreco.add_account(b.db, b.h, r["code"], r["name"] or f"Account {r['code']}", l4_code=s["l4"])
        added.append(r["code"])
    invalidate()
    return {"added": added, "needs_manual_placement": skipped}


@router.delete("/level-master/accounts/{code}")
def remove_account(code: str, db: Session = Depends(get_db)):
    row = db.get(LevelMaster, code)
    if not row:
        raise HTTPException(404, "Not in the Level Master")
    if row.source != "manual":
        raise HTTPException(400, "Only accounts added in the application can be removed here. Upload a new Level Master to change the rest.")
    db.delete(row)
    db.commit()
    invalidate()
    return {"removed": code}


class Tags(BaseModel):
    tags: dict[str, str]


@router.put("/cost-tags")
def set_tags(body: Tags, db: Session = Depends(get_db)):
    for code, tag in body.tags.items():
        if tag not in ("Fixed", "Variable", "Other"):
            raise HTTPException(400, f"Tag for {code} must be Fixed, Variable or Other")
        db.execute(delete(CostTag).where(CostTag.l3_code == code))
        if tag != "Other":
            db.add(CostTag(l3_code=code, tag=tag))
    db.commit()
    invalidate()
    return {"updated": len(body.tags)}


# ---------- uploads ----------
# Large files are sent in parts (see frontend api.upload) because proxies in front of the
# app, such as GitHub Codespaces port forwarding, refuse big request bodies with HTTP 413.
PARTS_DIR = Path(tempfile.gettempdir()) / "frms-parts"
PART_MAX = 16 * 1024 * 1024
UPLOAD_MAX = 600 * 1024 * 1024


def _part_path(upload_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", upload_id or ""):
        raise HTTPException(400, "Bad upload id")
    return PARTS_DIR / upload_id


@router.post("/uploads/parts/{upload_id}/{index}")
async def upload_part(upload_id: str, index: int, request: Request):
    path = _part_path(upload_id)
    PARTS_DIR.mkdir(parents=True, exist_ok=True)
    if index == 0:
        cutoff = time.time() - 86400
        for old in PARTS_DIR.iterdir():
            if old.stat().st_mtime < cutoff:
                old.unlink(missing_ok=True)
        path.unlink(missing_ok=True)
    elif not path.exists():
        raise HTTPException(400, "Upload parts arrived out of order. Try the upload again.")
    data = await request.body()
    if len(data) > PART_MAX:
        raise HTTPException(413, "Upload part too large")
    if (path.stat().st_size if path.exists() else 0) + len(data) > UPLOAD_MAX:
        path.unlink(missing_ok=True)
        raise HTTPException(413, "File is larger than 600 MB")
    with open(path, "ab") as f:
        f.write(data)
    return {"received": path.stat().st_size}


async def _payload(file: UploadFile | None, upload_id: str | None, filename: str | None, default: str) -> tuple[bytes, str]:
    """The uploaded file, sent either whole or in parts."""
    if file is not None:
        return await file.read(), file.filename or default
    if upload_id:
        path = _part_path(upload_id)
        if not path.exists():
            raise HTTPException(400, "Upload not found. Try the upload again.")
        try:
            return path.read_bytes(), filename or default
        finally:
            path.unlink(missing_ok=True)
    raise HTTPException(422, "No file uploaded")


def _entity_required(b: Books, entity: str | None) -> str:
    if not entity:
        raise HTTPException(422, "Select the legal entity before uploading a JV dump or TB.")
    if entity not in b.entities:
        raise HTTPException(422, f"Unknown legal entity {entity}")
    return entity


@router.post("/uploads/tb")
async def upload_tb(entity: str | None = Form(None), file: UploadFile | None = File(None),
                    upload_id: str | None = Form(None), filename: str | None = Form(None), b: Books = Depends(get_books)):
    ent = _entity_required(b, entity)
    data, name = await _payload(file, upload_id, filename, "tb.csv")

    def work(db, log):
        log(f"{ent} TB: reading {name} …")
        res = ingest.load_tb(db, ent, ingest.read_rows(data, name, "TB Engine"), name)
        return {"entity": ent, **res}
    return {"job": jobs.start("tb", ent, name, work, invalidate)}


@router.post("/uploads/jv")
async def upload_jv(entity: str | None = Form(None), file: UploadFile | None = File(None),
                    upload_id: str | None = Form(None), filename: str | None = Form(None), b: Books = Depends(get_books)):
    ent = _entity_required(b, entity)
    data, name = await _payload(file, upload_id, filename, "jv.csv")

    def work(db, log):
        log(f"{ent} JV: reading {name} (a large dump can take a few minutes) …")
        rows = ingest.read_rows(data, name, "Data JV")
        log(f"{ent} JV: {len(rows):,} rows read, loading …")
        res = ingest.load_jv(db, ent, rows, name)
        invalidate()
        L = Books(db).ledger(ent)
        return {"entity": ent, **res, "status": {y: L.status(y) for y in res["years"]}}
    return {"job": jobs.start("jv", ent, name, work, invalidate)}


@router.post("/uploads/level-master")
async def upload_lm(file: UploadFile | None = File(None), upload_id: str | None = Form(None),
                    filename: str | None = Form(None)):
    data, name = await _payload(file, upload_id, filename, "lm.csv")

    def work(db, log):
        log(f"Level Master: reading {name} …")
        return ingest.load_level_master(db, ingest.read_rows(data, name, "LEVEL MASTER"), name)
    return {"job": jobs.start("level-master", None, name, work, invalidate)}


@router.get("/uploads")
def uploads(entity: str | None = None, db: Session = Depends(get_db)):
    q = select(Upload).order_by(Upload.id.desc()).limit(100)
    if entity:
        q = q.where(Upload.entity_code == entity)
    ups = list(db.scalars(q))
    ids = [u.id for u in ups]
    live: dict[int, list[int]] = {}
    for model in (TBBalance, JVLine):  # years each upload still provides (a later upload may have replaced them)
        for uid, yr in db.execute(select(model.upload_id, model.year).where(model.upload_id.in_(ids)).distinct()):
            live.setdefault(uid, []).append(yr)
    return [{"id": u.id, "entity": u.entity_code, "kind": u.kind, "filename": u.filename, "rows": u.rows, "years": u.years,
             "live_years": sorted(live.get(u.id, [])) if u.kind != "LM" else None,
             "created_at": u.created_at.isoformat() if u.created_at else None, "note": u.note} for u in ups]


@router.delete("/uploads/{upload_id}")
def delete_upload(upload_id: int, db: Session = Depends(get_db)):
    up = db.get(Upload, upload_id)
    if not up:
        raise HTTPException(404, "Upload not found")
    try:
        res = ingest.delete_upload(db, up)
    except ingest.UploadError as e:
        raise HTTPException(400, str(e))
    invalidate()
    return res


@router.post("/uploads/workbook")
async def upload_workbook(entity: str | None = Form(None), file: UploadFile | None = File(None),
                    upload_id: str | None = Form(None), filename: str | None = Form(None), b: Books = Depends(get_books)):
    """The whole Financial Pack (LEVEL MASTER, TB Engine, Data JV sheets) for one entity, loaded in the background."""
    ent = _entity_required(b, entity)
    data, name = await _payload(file, upload_id, filename, "workbook.xlsx")
    if not name.lower().endswith((".xlsx", ".xlsm")):
        raise HTTPException(400, "Upload the Financial Pack as an .xlsx file.")
    jid = jobs.start_workbook_import(data, name, ent, invalidate)
    return {"job": jid}


@router.get("/uploads/jobs/{jid}")
def upload_job(jid: str):
    job = jobs.JOBS.get(jid)
    if not job:
        raise HTTPException(404, "Unknown upload job")
    return job
