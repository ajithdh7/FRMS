"""The shared Level Master as a five-level tree.

Node ids are "<level>:<code>", e.g. "1:400000000000000" (Turnover) or "3:230204".
"""
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import CostTag, LevelMaster

L1 = {
    "assets": "1:100000000000000", "liab": "1:200000000000000", "cap": "1:300000000000000",
    "rev": "1:400000000000000", "cos": "1:500000000000000", "opc": "1:600000000000000",
    "nonop": "1:700000000000000", "tax": "1:800000000000000",
}


@dataclass
class Account:
    c5: str; n5: str; c4: str; n4: str; c3: str; n3: str; c2: str; n2: str; c1: str; n1: str


@dataclass
class Node:
    id: str
    name: str
    code: str
    lvl: int
    parent: str | None
    kids: list[str] = field(default_factory=list)


def _num_key(code: str):
    return (len(code), code) if code.isdigit() else (99, code)


class Hierarchy:
    def __init__(self, rows: list[Account], tags: dict[str, str]):
        self.acc: dict[str, Account] = {}
        self.tree: dict[str, Node] = {}
        self.leaf: dict[str, list[str]] = {}
        self.tags = tags
        for a in rows:
            self.acc[a.c5] = a
            path = [(f"1:{a.c1}", a.n1, a.c1), (f"2:{a.c2}", a.n2, a.c2), (f"3:{a.c3}", a.n3, a.c3),
                    (f"4:{a.c4}", a.n4, a.c4), (f"5:{a.c5}", a.n5, a.c5)]
            for i, (nid, name, code) in enumerate(path):
                if nid not in self.tree:
                    self.tree[nid] = Node(nid, name, code, i + 1, path[i - 1][0] if i else None)
                    if i:
                        self.tree[path[i - 1][0]].kids.append(nid)
                self.leaf.setdefault(nid, []).append(a.c5)
        for n in self.tree.values():
            n.kids.sort(key=lambda k: _num_key(self.tree[k].code))
        l1 = sorted((n for n in self.tree.values() if n.lvl == 1), key=lambda n: _num_key(n.code))
        self.pl_roots = [n.id for n in l1 if int(n.code) >= 4 * 10**14]
        self.bs_roots = [n.id for n in l1 if int(n.code) < 4 * 10**14]

    def has(self, nid: str) -> bool:
        return nid in self.tree

    def path_names(self, code: str) -> list[str]:
        a = self.acc.get(code)
        return [a.n1, a.n2, a.n3, a.n4] if a else []


def load_hierarchy(db: Session) -> Hierarchy:
    rows = [Account(r.l5_code, r.l5_name, r.l4_code, r.l4_name, r.l3_code, r.l3_name, r.l2_code, r.l2_name,
                    r.l1_code, r.l1_name) for r in db.scalars(select(LevelMaster))]
    tags = {t.l3_code: t.tag for t in db.scalars(select(CostTag))}
    return Hierarchy(rows, tags)
