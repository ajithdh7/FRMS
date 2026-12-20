"""Shared request dependencies: the Level Master tree and one Ledger per entity, cached until data changes."""
from threading import Lock

from fastapi import Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import get_db
from .models import CostTag, Entity, LevelMaster, Upload
from .services.hierarchy import Hierarchy, load_hierarchy
from .services.ledger import Ledger

_cache: dict = {"key": None, "h": None, "ledgers": {}}
_lock = Lock()


def _fingerprint(db: Session):
    return (db.scalar(select(func.max(Upload.id))), db.scalar(select(func.count()).select_from(LevelMaster)),
            db.scalar(select(func.max(LevelMaster.added_at))),
            tuple(sorted((t.l3_code, t.tag) for t in db.scalars(select(CostTag)))))


def invalidate():
    with _lock:
        _cache["key"] = None


class Books:
    """Hierarchy plus per-entity ledgers for one request."""

    def __init__(self, db: Session):
        self.db = db
        key = _fingerprint(db)
        with _lock:
            if _cache["key"] != key:
                _cache.update(key=key, h=load_hierarchy(db), ledgers={})
            self.h: Hierarchy = _cache["h"]
            self._ledgers = _cache["ledgers"]
        self.entities = {e.code: e for e in db.scalars(select(Entity).order_by(Entity.code))}

    def ordered(self) -> list[Entity]:
        order = {"FMB": 0, "FEN": 1, "FCO": 2}
        return sorted(self.entities.values(), key=lambda e: (order.get(e.code, 9), e.code))

    def ledger(self, code: str) -> Ledger:
        if code not in self.entities:
            raise HTTPException(404, f"Unknown legal entity {code}")
        with _lock:
            if code not in self._ledgers:
                self._ledgers[code] = Ledger(self.db, self.entities[code], self.h)
            return self._ledgers[code]

    def all(self) -> list[Ledger]:
        return [self.ledger(e.code) for e in self.ordered()]


def get_books(db: Session = Depends(get_db)) -> Books:
    return Books(db)
