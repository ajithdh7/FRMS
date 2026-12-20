"""Figures for one legal entity.

The final TB is the control source. Year figures come from the TB; part-year (month < 12)
figures come from the JV dump, but only for years whose JV reconciles to the TB.
Sign convention: debit positive. Income statement values are shown as -activity
(income positive, cost negative). Liabilities and equity are shown as -balance.
"""
from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Entity, JVMonthly, JVYearStat, TBBalance
from .hierarchy import L1, Hierarchy

CLOSE_CODES = {"2103010105", "2103010106"}  # Retained Earnings A/c <-> Profit & Loss A/c year-end transfer


@dataclass
class ReconResult:
    year: int
    ok: bool
    rows: list[dict]
    closing: list[dict]
    breaks: int
    breaks_real: int
    drcr: float
    unmapped_jv_lines: int
    unmapped_tb: list[str]
    unmapped_jv: list[str]
    abs_diff: float
    stat: dict


class Ledger:
    def __init__(self, db: Session, entity: Entity, h: Hierarchy):
        self.entity = entity
        self.h = h
        self.years = settings.years
        self.y0 = self.years[0]
        self.tb: dict[str, dict[int, tuple[float, float]]] = defaultdict(dict)
        for r in db.execute(select(TBBalance.code, TBBalance.year, TBBalance.activity, TBBalance.balance)
                            .where(TBBalance.entity_code == entity.code)):
            self.tb[r.code][r.year] = (r.activity or 0.0, r.balance or 0.0)
        self.jvm: dict[str, dict[int, list[float]]] = defaultdict(dict)
        for r in db.execute(select(JVMonthly.code, JVMonthly.year, JVMonthly.month, JVMonthly.net)
                            .where(JVMonthly.entity_code == entity.code)):
            self.jvm[r.code].setdefault(r.year, [0.0] * 12)[r.month - 1] += r.net
        self.stat: dict[int, JVYearStat] = {s.year: s for s in db.scalars(
            select(JVYearStat).where(JVYearStat.entity_code == entity.code))}
        self.recon: dict[int, ReconResult | None] = {}
        self.recon = {y: self._recon(y) for y in self.years}

    # ---------- raw figures ----------
    def tb_a(self, c: str, y: int) -> float:
        return self.tb.get(c, {}).get(y, (0.0, 0.0))[0]

    def tb_b(self, c: str, y: int) -> float:
        return self.tb.get(c, {}).get(y, (0.0, 0.0))[1]

    def has_months(self, y: int) -> bool:
        r = self.recon.get(y)
        return bool(y in self.stat and r and r.ok)

    def act(self, c: str, y: int, m: int = 12) -> float:
        if y < self.y0:
            return 0.0
        if m == 12 or not self.has_months(y):
            return self.tb_a(c, y)
        j = self.jvm.get(c, {}).get(y)
        return sum(j[:m]) if j else 0.0

    def bal(self, c: str, y: int, m: int = 12) -> float:
        if y < self.y0:
            return 0.0
        if m == 12 or not self.has_months(y):
            return self.tb_b(c, y)
        return (self.tb_b(c, y - 1) if y > self.y0 else 0.0) + self.act(c, y, m)

    def sum_node(self, nid: str, fn) -> float:
        return sum(fn(c) for c in self.h.leaf.get(nid, []))

    def isv(self, nid: str, y: int, m: int = 12) -> float:
        return -self.sum_node(nid, lambda c: self.act(c, y, m))

    def bsv(self, nid: str, y: int, m: int = 12, neg: bool = False) -> float:
        v = self.sum_node(nid, lambda c: self.bal(c, y, m))
        return -v if neg else v

    def _n(self, lvl: int, code: str, fn) -> float:
        nid = f"{lvl}:{code}"
        return fn(nid) if self.h.has(nid) else 0.0

    def key_figures(self, y: int, m: int = 12) -> dict:
        r: dict[str, float] = {}
        g = lambda k: self.isv(L1[k], y, m) if self.h.has(L1[k]) else 0.0  # noqa: E731
        r["rev"], r["cos"] = g("rev"), g("cos")
        r["gp"] = r["rev"] + r["cos"]
        r["opc"] = g("opc"); r["ebit"] = r["gp"] + r["opc"]
        r["nonop"] = g("nonop"); r["pbt"] = r["ebit"] + r["nonop"]
        r["tax"] = g("tax"); r["np"] = r["pbt"] + r["tax"]
        n3 = lambda c: self._n(3, c, lambda i: self.isv(i, y, m))  # noqa: E731
        r["dep"] = -(n3("230203") + n3("230302"))
        r["fin"] = -n3("230401") - n3("230402")
        r["odx"] = n3("230204")
        b = lambda k, neg=False: self.bsv(L1[k], y, m, neg) if self.h.has(L1[k]) else 0.0  # noqa: E731
        r["ta"], r["tl"], r["cr"] = b("assets"), b("liab", True), b("cap", True)
        r["reacc"] = -sum(self.sum_node(i, lambda c: self.bal(c, y, m)) for i in self.h.pl_roots)
        r["te"] = r["cr"] + r["reacc"]
        r["check"] = r["ta"] - r["tl"] - r["te"]
        bn = lambda lvl, c, neg=False: self._n(lvl, c, lambda i: self.bsv(i, y, m, neg))  # noqa: E731
        r["ca"], r["cl"] = bn(2, "2002"), bn(2, "2102", True)
        r["inv"], r["cash"] = bn(3, "200201"), bn(3, "200205")
        r["trec"], r["tpay"] = bn(4, "20020201"), bn(4, "21020201", True)
        r["rpd"], r["rpc"] = bn(3, "200204"), bn(3, "210204", True)
        r["bor"] = bn(3, "210102", True) + bn(3, "210201", True)
        r["days"] = 365 if m == 12 else round(m * 365 / 12)
        return r

    # ---------- data status ----------
    def unmapped_tb(self, y: int) -> list[str]:
        return sorted(c for c, yrs in self.tb.items() if c not in self.h.acc and y in yrs
                      and (abs(yrs[y][0]) > .5 or abs(yrs[y][1]) > .5))

    def has_data(self, y: int) -> bool:
        return any(abs(v[0]) > 0 or abs(v[1]) > 0 for yrs in self.tb.values() for yy, v in yrs.items() if yy == y)

    def status(self, y: int) -> str:
        if not self.has_data(y):
            return "No data"
        r = self.recon.get(y)
        if not r:
            return "Exceptions" if self.unmapped_tb(y) else "TB only"
        return "Validated" if r.ok else "Exceptions"

    def _recon(self, y: int) -> ReconResult | None:
        st = self.stat.get(y)
        if not st:
            return None
        tol = settings.recon_tolerance
        rows, breaks = [], []
        for c, yrs in self.tb.items():
            a = yrs.get(y, (0.0, 0.0))[0]
            jvn = sum(self.jvm.get(c, {}).get(y, []))
            d = jvn - a
            if abs(d) > tol:
                rows.append({"code": c, "name": self.name(c), "jv": jvn, "tb": a, "diff": d, "closing": c in CLOSE_CODES})
            if y > self.y0:
                op = yrs.get(y - 1, (0.0, 0.0))[1]
                if abs(op + a - yrs.get(y, (0.0, 0.0))[1]) > tol:
                    breaks.append(c)
        for c, yrs in self.jvm.items():
            if c not in self.tb and c not in ("0", ""):
                v = sum(yrs.get(y, []))
                if abs(v) > tol:
                    rows.append({"code": c, "name": "Not in TB", "jv": v, "tb": 0.0, "diff": v, "closing": False})
        rows.sort(key=lambda r: -abs(r["diff"]))
        real = [r for r in rows if not r["closing"]]
        closing = [r for r in rows if r["closing"]]
        tb_u = self.unmapped_tb(y)
        jv_u = sorted(c for c, yrs in self.jvm.items() if c not in ("0", "") and c not in self.h.acc
                      and abs(sum(yrs.get(y, []))) > .5)
        um_lines = sum(1 for k in ("0", "") for v in self.jvm.get(k, {}).get(y, []) if abs(v) > tol)
        drcr = st.debit - st.credit
        ok = abs(drcr) < tol and not real and not um_lines and not tb_u and not jv_u
        return ReconResult(y, ok, real, closing, len(breaks), len([c for c in breaks if c not in CLOSE_CODES]),
                           drcr, um_lines, tb_u, jv_u, sum(abs(r["diff"]) for r in real),
                           {"lines": st.lines, "nonzero": st.nonzero, "debit": st.debit, "credit": st.credit,
                            "dup_lines": st.dup_lines, "dup_amount": st.dup_amount})

    def name(self, c: str) -> str:
        a = self.h.acc.get(c)
        return a.n5 if a else "Not in Level Master"
