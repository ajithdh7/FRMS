"""Level Master reconciliation: TB and JV codes that are not in the shared Level Master."""
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import JVLine, LevelMaster, TBBalance
from .hierarchy import Hierarchy
from .ledger import Ledger


class LMError(ValueError):
    pass


def suggestion(h: Hierarchy, code: str) -> dict:
    if h.has(f"4:{code[:8]}"):
        n = h.tree[f"4:{code[:8]}"]
        return {"l4": n.code, "l4_name": n.name, "l3_name": h.tree[n.parent].name}
    if h.has(f"3:{code[:6]}"):
        n = h.tree[f"3:{code[:6]}"]
        return {"new_l4_under_l3": n.code, "l3_name": n.name}
    return {}


def file_names(db: Session, entity: str, codes: list[str]) -> dict[str, str]:
    if not codes:
        return {}
    q = (select(JVLine.map_code, func.max(JVLine.gl_name)).where(JVLine.entity_code == entity, JVLine.map_code.in_(codes),
                                                               JVLine.gl_code == JVLine.map_code)
         .group_by(JVLine.map_code))
    out = {c: n for c, n in db.execute(q) if n}
    q2 = (select(TBBalance.code, func.max(TBBalance.name)).where(TBBalance.entity_code == entity, TBBalance.code.in_(codes))
          .group_by(TBBalance.code))
    for c, n in db.execute(q2):
        if n and n.lower() not in ("none", "nan"):
            out[c] = n
    return out


def missing_codes(db: Session, ledgers: list[Ledger], year: int) -> list[dict]:
    rows = []
    for L in ledgers:
        h = L.h
        codes = []
        for c in sorted(set(L.tb) | set(L.jvm)):
            if c in ("0", "") or c in h.acc:
                continue
            t = L.tb.get(c, {})
            tb_years = sorted(y for y, (a, b) in t.items() if abs(a) > .5 or abs(b) > .5)
            jv_years = sorted(y for y, v in L.jvm.get(c, {}).items() if any(abs(x) > .5 for x in v))
            if not tb_years and not jv_years:
                continue
            codes.append((c, tb_years, jv_years))
        names = file_names(db, L.entity.code, [c for c, _, _ in codes])
        for c, tb_years, jv_years in codes:
            rows.append({"entity": L.entity.code, "code": c, "name": names.get(c, ""),
                         "found_in": " and ".join(x for x, ok in (("TB", tb_years), ("JV", jv_years)) if ok),
                         "first_year": min(tb_years or jv_years), "closing": round(L.tb_b(c, year), 2),
                         "activity": round(L.tb_a(c, year), 2), "suggestion": suggestion(h, c)})
    rows.sort(key=lambda r: (r["code"], r["entity"]))
    return rows


def summary(ledgers: list[Ledger]) -> list[dict]:
    out = []
    for L in ledgers:
        used = [c for c, yrs in L.tb.items() if any(abs(a) > .5 or abs(b) > .5 for a, b in yrs.values())]
        inlm = [c for c in used if c in L.h.acc]
        out.append({"entity": L.entity.code, "name": L.entity.name, "tb_codes": len(used), "in_master": len(inlm),
                    "missing": len(used) - len(inlm), "master_not_used": len(set(L.h.acc) - set(used))})
    return out


def add_account(db: Session, h: Hierarchy, code: str, name: str, l4_code: str | None = None,
                new_l4_code: str | None = None, new_l4_name: str | None = None, l3_code: str | None = None,
                user: str = "preview user") -> LevelMaster:
    code, name = code.strip(), name.strip()
    if not code or not name:
        raise LMError("Enter the account code and name.")
    if code in h.acc:
        raise LMError(f"{code} is already in the Level Master.")
    if new_l4_code:
        if not new_l4_name or not l3_code:
            raise LMError("Enter the new Level 4 code and name, and choose its Level 3 group.")
        if h.has(f"4:{new_l4_code}"):
            raise LMError(f"Level 4 code {new_l4_code} already exists ({h.tree['4:' + new_l4_code].name}). Choose it instead.")
        if not h.has(f"3:{l3_code}"):
            raise LMError(f"Level 3 code {l3_code} is not in the Level Master.")
        t = h.acc[h.leaf[f"3:{l3_code}"][0]]
        c4, n4 = new_l4_code, new_l4_name
    else:
        if not l4_code or not h.has(f"4:{l4_code}"):
            raise LMError("Choose the Level 4 group.")
        t = h.acc[h.leaf[f"4:{l4_code}"][0]]
        c4, n4 = t.c4, t.n4
    row = LevelMaster(l5_code=code, l5_name=name, l4_code=c4, l4_name=n4, l3_code=t.c3, l3_name=t.n3, l2_code=t.c2,
                      l2_name=t.n2, l1_code=t.c1, l1_name=t.n1, source="manual", added_by=user, added_at=datetime.now(UTC).replace(tzinfo=None))
    db.add(row)
    db.commit()
    return row
