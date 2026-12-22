"""Reading and storing uploads: Level Master, final TB and JV dump (CSV or Excel)."""
import csv
import io
import re
from collections import defaultdict
from datetime import date, datetime, timedelta

import openpyxl
from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import CostTag, JVLine, JVMonthly, JVYearStat, LevelMaster, TBBalance, Upload

LM_COLS = ["Level 5 Code", "Level 5 Name", "Level 4 Code", "Level 4 Name", "Level 3 Code", "Level 3 Name",
           "Level 2 Code", "Level 2 Name", "Level 1 Code", "Level 1 Name"]


class UploadError(ValueError):
    pass


def norm(k) -> str:
    return re.sub(r"[^a-z0-9#]", "", str(k or "").lower())


def code_str(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = str(v).strip()
    return re.sub(r"\.0+$", "", s)


def num(v) -> float:
    if v is None or v == "":
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace(",", "").replace(" ", "")
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    try:
        return float(s)
    except ValueError:
        return 0.0


def to_date(v) -> date | None:
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)):
        return date(1899, 12, 30) + timedelta(days=float(v))
    s = str(v).strip()
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s[:19] if "%H" in fmt else s[:10], fmt).date()
        except ValueError:
            continue
    return None


def read_rows(content: bytes, filename: str, prefer_sheet: str) -> list[dict]:
    """Rows as dicts keyed by the header row. Excel: the sheet named prefer_sheet, else the first sheet."""
    name = filename.lower()
    if name.endswith(".csv"):
        text = content.decode("utf-8-sig", errors="replace")
        return list(csv.DictReader(io.StringIO(text)))
    if not name.endswith((".xlsx", ".xlsm")):
        raise UploadError("Upload a .csv or .xlsx file.")
    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    sn = next((s for s in wb.sheetnames if s.lower() == prefer_sheet.lower()), wb.sheetnames[0])
    it = wb[sn].iter_rows(values_only=True)
    header = [str(h).strip() if h is not None else f"col{i}" for i, h in enumerate(next(it, []))]
    rows = []
    for r in it:
        if r is None or all(c is None for c in r):
            continue
        rows.append({header[i]: r[i] for i in range(min(len(header), len(r)))})
    return rows


def pick(row: dict, names: list[str]):
    for k, v in row.items():
        if norm(k) in names:
            return v
    return None


# ---------- Level Master ----------
def load_level_master(db: Session, rows: list[dict], filename: str) -> dict:
    if not rows or any(c not in rows[0] for c in LM_COLS):
        raise UploadError("Expected columns: " + ", ".join(LM_COLS))
    seen, out = set(), []
    for r in rows:
        c5 = code_str(r["Level 5 Code"])
        if not c5 or c5 in seen:
            continue
        seen.add(c5)
        vals = [code_str(r[c]) if "Code" in c else str(r[c] or "").strip() for c in LM_COLS]
        out.append(dict(zip(["l5_code", "l5_name", "l4_code", "l4_name", "l3_code", "l3_name", "l2_code", "l2_name",
                             "l1_code", "l1_name"], vals), source="upload"))
    manual = {m.l5_code for m in db.scalars(select(LevelMaster).where(LevelMaster.source == "manual"))}
    db.execute(delete(LevelMaster).where((LevelMaster.source != "manual") | LevelMaster.l5_code.in_(seen)))
    db.execute(insert(LevelMaster), out)
    up = Upload(kind="LM", filename=filename, rows=len(out), note=f"{len(manual - seen)} manual additions kept")
    db.add(up)
    db.commit()
    return {"accounts": len(out), "manual_kept": len(manual - seen)}


def load_cost_tags(db: Session, tags: dict[str, str]) -> int:
    db.execute(delete(CostTag))
    if tags:
        db.execute(insert(CostTag), [{"l3_code": k, "tag": v} for k, v in tags.items()])
    db.commit()
    return len(tags)


# ---------- Trial balance ----------
def load_tb(db: Session, entity: str, rows: list[dict], filename: str) -> dict:
    if not rows:
        raise UploadError("The file has no rows.")
    keys = list(rows[0].keys())
    yc = [(k, int(m.group(1)), m.group(2).lower()) for k in keys if (m := re.match(r"^\s*(\d{4}) (Activity|Balance)\s*$", str(k), re.I))]
    vals: dict[tuple[int, str], list[float]] = {}
    names: dict[str, str] = {}
    years = set(settings.years)
    if yc:
        for r in rows:
            c = code_str(r.get("Level 5 Code") if "Level 5 Code" in r else pick(r, ["level5code", "accountcode"]))
            if not c or c.lower() in ("none", "nan"):
                continue
            names[c] = str(r.get("Level 5 Name") or pick(r, ["accountname", "level5name"]) or "")[:200]
            for k, y, kind in yc:
                if y not in years:
                    continue
                v = vals.setdefault((y, c), [0.0, 0.0])
                v[0 if kind == "activity" else 1] = num(r.get(k))
    else:
        for r in rows:
            c = code_str(pick(r, ["accountcode", "glaccountcode", "level5code", "code"]))
            y = pick(r, ["year", "financialyear"])
            try:
                y = int(float(y))
            except (TypeError, ValueError):
                continue
            if not c or y not in years:
                continue
            names[c] = str(pick(r, ["accountname", "name", "level5name", "description"]) or "")[:200]
            vals[(y, c)] = [num(pick(r, ["activity", "movement", "periodmovement"])),
                            num(pick(r, ["closingbalance", "closing", "balance"]))]
    if not vals:
        raise UploadError("No TB rows recognised. Columns found: " + ", ".join(map(str, keys)))
    yrs = sorted({y for y, _ in vals})
    up = Upload(entity_code=entity, kind="TB", filename=filename, rows=len({c for _, c in vals}), years=", ".join(map(str, yrs)))
    db.add(up)
    db.flush()
    db.execute(delete(TBBalance).where(TBBalance.entity_code == entity, TBBalance.year.in_(yrs)))
    db.execute(insert(TBBalance), [{"entity_code": entity, "year": y, "code": c, "name": names.get(c, ""), "activity": a, "balance": b, "upload_id": up.id}
                                   for (y, c), (a, b) in vals.items() if a or b])
    db.commit()
    lm = set(db.scalars(select(LevelMaster.l5_code)))
    unm = sorted({c for (y, c), (a, b) in vals.items() if c not in lm and (abs(a) > .5 or abs(b) > .5)})
    return {"upload_id": up.id, "accounts": up.rows, "years": yrs, "not_in_level_master": unm}


# ---------- JV dump ----------
REMARKS = ["remarks", "narration", "details", "linememo", "memo", "description"]


def load_jv(db: Session, entity: str, rows: list[dict], filename: str, chunk: int = 5000) -> dict:
    if not rows:
        raise UploadError("The file has no rows.")
    keys = {norm(k) for k in rows[0]}
    miss = [n for n in ("date", "debit", "credit") if n not in keys]
    if miss or not ({"mapcode", "controlacct", "glacctbpcode"} & keys):
        raise UploadError("Missing columns: " + ", ".join(miss + ([] if {"mapcode", "controlacct", "glacctbpcode"} & keys
                                                                  else ["MapCode or G/L Acct/BP Code"])))
    lm = set(db.scalars(select(LevelMaster.l5_code)))
    years = set(settings.years)
    out, bad, outside = [], 0, set()
    stat: dict[int, dict] = defaultdict(lambda: {"lines": 0, "nonzero": 0, "debit": 0.0, "credit": 0.0, "dup_lines": 0, "dup_amount": 0.0})
    seen: dict[int, set] = defaultdict(set)
    monthly: dict[tuple[int, int, str], float] = defaultdict(float)
    for r in rows:
        d = to_date(pick(r, ["date", "postingdate"]))
        if not d:
            bad += 1
            continue
        if d.year not in years:
            outside.add(d.year)
            continue
        gl, ctl = code_str(pick(r, ["glacctbpcode", "glaccountcode"])), code_str(pick(r, ["controlacct"]))
        mc = code_str(pick(r, ["mapcode"]))
        if not mc:
            mc = gl if gl in lm else ctl
        dr, cr = num(pick(r, ["debit", "debitamount"])), num(pick(r, ["credit", "creditamount"]))
        st = stat[d.year]
        st["lines"] += 1
        if not dr and not cr:
            continue
        st["nonzero"] += 1; st["debit"] += dr; st["credit"] += cr
        series, number, tn = str(pick(r, ["series"]) or ""), code_str(pick(r, ["number", "documentnumber"])), code_str(pick(r, ["trans#", "transno"]))
        key = (d, series, number, tn, gl, dr, cr)
        dup = key in seen[d.year]
        if dup:
            st["dup_lines"] += 1; st["dup_amount"] += dr + cr
        else:
            seen[d.year].add(key)
        monthly[(d.year, d.month, mc or "0")] += dr - cr
        out.append({"entity_code": entity, "year": d.year, "month": d.month, "date": d, "series": series[:40], "number": number[:40],
                    "jtype": str(pick(r, ["type", "journaltype"]) or "")[:20], "trans_no": tn[:40],
                    "creator": str(pick(r, ["creator"]) or "")[:100], "gl_code": gl[:40],
                    "gl_name": str(pick(r, ["glacctbpname", "glaccountdescription"]) or "")[:200],
                    "map_code": (mc or "0")[:20], "debit": dr, "credit": cr, "dup": dup,
                    "remarks": str(pick(r, REMARKS) or "").strip()[:500] or None, "doc_date": to_date(pick(r, ["documentdate", "docdate"])),
                    "created_date": to_date(pick(r, ["creationdate", "createdate", "createddate"])),
                    "currency": str(pick(r, ["currency", "transactioncurrency", "fccurrency"]) or "").strip()[:10] or None,
                    "project": str(pick(r, ["project", "projectcode", "costcentre", "costcenter"]) or "").strip()[:100] or None})
    yrs = sorted(stat)
    if not yrs:
        raise UploadError("No JV lines with a readable date inside the TB years.")
    up = Upload(entity_code=entity, kind="JV", filename=filename, rows=len(out), years=", ".join(map(str, yrs)))
    db.add(up)
    db.flush()
    for model in (JVLine, JVMonthly, JVYearStat):
        db.execute(delete(model).where(model.entity_code == entity, model.year.in_(yrs)))
    for i in range(0, len(out), chunk):
        part = out[i:i + chunk]
        for x in part:
            x["upload_id"] = up.id
        db.execute(insert(JVLine), part)
    db.execute(insert(JVMonthly), [{"entity_code": entity, "year": y, "month": m, "code": c, "net": v}
                                   for (y, m, c), v in monthly.items() if abs(v) > 1e-9])
    db.execute(insert(JVYearStat), [{"entity_code": entity, "year": y, **s} for y, s in stat.items()])
    db.commit()
    unmapped = sorted({c for (_, _, c) in monthly if c not in lm})
    return {"upload_id": up.id, "lines": len(out), "years": yrs, "unreadable_dates": bad,
            "years_outside_range": sorted(outside), "codes_not_in_level_master": unmapped,
            "duplicates": {y: stat[y]["dup_lines"] for y in yrs}}


def delete_upload(db: Session, up: Upload) -> dict:
    """Remove a TB or JV upload and the figures it still provides.

    Years that a later upload has since replaced belong to that later upload and are left alone.
    The Level Master is shared by every entity, so it is corrected by loading a new file, not deleted."""
    if up.kind == "LM":
        raise UploadError("The Level Master is shared by every entity and can't be deleted. Load a corrected Level Master file instead.")
    if up.kind == "TB":
        years = sorted(db.scalars(select(TBBalance.year).where(TBBalance.upload_id == up.id).distinct()))
        rows = db.execute(delete(TBBalance).where(TBBalance.upload_id == up.id)).rowcount
    else:
        years = sorted(db.scalars(select(JVLine.year).where(JVLine.upload_id == up.id).distinct()))
        rows = db.execute(delete(JVLine).where(JVLine.upload_id == up.id)).rowcount
        for model in (JVMonthly, JVYearStat):
            db.execute(delete(model).where(model.entity_code == up.entity_code, model.year.in_(years)))
    res = {"id": up.id, "kind": up.kind, "entity": up.entity_code, "filename": up.filename, "rows_removed": rows, "years_cleared": years}
    db.delete(up)
    db.commit()
    return res
