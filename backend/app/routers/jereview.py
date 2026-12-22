"""Journal entry review: one entity, one month."""
from threading import Lock

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from ..auth import current_user
from ..config import settings
from ..deps import Books, _fingerprint, get_books
from ..services.jereview import Params, ReviewStopped, review
from ..services.jereview.workbook import build

router = APIRouter(prefix="/api/entities/{entity}/je-review", dependencies=[Depends(current_user)])
_cache: dict = {}
_lock = Lock()


def _params(year: int = Query(ge=settings.first_year, le=settings.last_year), month: int = Query(ge=1, le=12),
            overall: float | None = Query(None, gt=0), trivial: float | None = Query(None, gt=0), mom_pct: float = Query(10, ge=0),
            mom_amount: float | None = Query(None, gt=0), proceed: bool = False) -> Params:
    return Params(year, month, overall, trivial, mom_pct, mom_amount, proceed)


def _review(b: Books, entity: str, p: Params) -> dict:
    L = b.ledger(entity)
    key = (entity, p.year, p.month, p.overall, p.trivial, p.mom_pct, p.mom_amount, p.proceed, _fingerprint(b.db))
    with _lock:
        if key not in _cache:
            try:
                res = review(b.db, L, p)
            except ReviewStopped as e:
                raise HTTPException(404, str(e))
            while len(_cache) >= 4:  # a month holds thousands of entries; keep only the latest few
                _cache.pop(next(iter(_cache)))
            _cache[key] = res
        return _cache[key]


@router.get("/periods")
def periods(entity: str, b: Books = Depends(get_books)):
    """Months that have JV lines, newest first."""
    L = b.ledger(entity)
    have = {(y, m + 1) for yrs in L.jvm.values() for y, v in yrs.items() for m, x in enumerate(v) if x}
    return [{"year": y, "month": m} for y, m in sorted(have, reverse=True)]


@router.get("")
def run_review(entity: str, p: Params = Depends(_params), b: Books = Depends(get_books)):
    return {k: v for k, v in _review(b, entity, p).items() if not k.startswith("_")}


@router.get("/entries/{tn}")
def entry(entity: str, tn: str, p: Params = Depends(_params), b: Books = Depends(get_books)):
    t = next((t for t in _review(b, entity, p).get("_txns", []) if t.tn == tn), None)
    if not t:
        raise HTTPException(404, "That entry is not in the month under review")
    return {"tn": t.tn, "je": t.label, "date": t.date.isoformat(), "user": t.creator, "nature": t.nature, "refs": t.refs, "reverses": t.mirror,
            "lines": [vars(ln) for ln in t.lines]}


@router.get("/workbook")
def workbook(entity: str, p: Params = Depends(_params), b: Books = Depends(get_books)):
    r = _review(b, entity, p)
    name = f"{entity}_JE_Review_{p.year}-{p.month:02d}.xlsx"
    return Response(build(r), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
