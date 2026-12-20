"""Drill-down from an account to its monthly movement and JV lines."""
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..models import JVLine
from .ledger import Ledger


def account_detail(L: Ledger, code: str, y: int) -> dict:
    jm = L.jvm.get(code, {}).get(y, [0.0] * 12)
    op = L.tb_b(code, y - 1) if y > L.y0 else 0.0
    run, months = op, []
    for i, v in enumerate(jm):
        run += v
        months.append({"month": i + 1, "movement": round(v, 2), "balance": round(run, 2)})
    a = L.h.acc.get(code)
    return {"entity": L.entity.code, "code": code, "name": a.n5 if a else "Not in Level Master", "in_master": bool(a),
            "path": L.h.path_names(code), "year": y, "opening": round(op, 2), "jv_movement": round(sum(jm), 2),
            "tb_activity": round(L.tb_a(code, y), 2), "tb_closing": round(L.tb_b(code, y), 2), "months": months,
            "jv_loaded": y in L.stat}


def jv_lines(db: Session, entity: str, code: str, y: int, month: int = 0, q: str = "", page: int = 0, size: int = 100) -> dict:
    cond = [JVLine.entity_code == entity, JVLine.year == y, JVLine.map_code == code]
    if month:
        cond.append(JVLine.month == month)
    if q:
        like = f"%{q.lower()}%"
        cond.append(or_(*[func.lower(c).like(like) for c in (JVLine.series, JVLine.number, JVLine.jtype, JVLine.trans_no,
                                                                JVLine.creator, JVLine.gl_code, JVLine.gl_name)]))
    total, dr, cr = db.execute(select(func.count(), func.coalesce(func.sum(JVLine.debit), 0), func.coalesce(func.sum(JVLine.credit), 0))
                               .where(*cond)).one()
    rows = db.scalars(select(JVLine).where(*cond).order_by(JVLine.date, JVLine.id).offset(page * size).limit(size)).all()
    return {"total": total, "debit": round(dr, 2), "credit": round(cr, 2), "page": page, "pages": max(1, -(-total // size)),
            "lines": [{"date": r.date.isoformat(), "series": r.series, "number": r.number, "type": r.jtype, "trans_no": r.trans_no,
                       "gl_code": r.gl_code, "gl_name": r.gl_name, "debit": r.debit, "credit": r.credit, "creator": r.creator,
                       "dup": r.dup} for r in rows]}
