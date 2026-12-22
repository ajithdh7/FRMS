"""Steps 1 and 2 of the review: load the month's entries, prove the data, and classify every entry.

The JV dump is the evidence. Nothing here is estimated: every total is summed from the lines, and where
the export lacks a field (narration, document date, currency, project) the review says so.
"""
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...models import JVLine
from ..ledger import CLOSE_CODES, Ledger
from .accounts import PL, Accounts

NATURES = ["Revenue", "Purchases/inventory", "Project cost/WIP", "Payroll", "Accrual", "Provision", "Prepayment",
           "Depreciation/amortisation", "Lease", "Finance cost", "FX", "Tax/VAT", "Intercompany", "Reclassification",
           "Reversal/correction", "Cash/bank", "Other"]
TYPES = {"IN": "A/R invoice", "CN": "A/R credit memo", "RC": "Incoming payment", "PU": "A/P invoice", "PC": "A/P credit memo",
         "PD": "Goods receipt PO", "PR": "Goods return", "PS": "Outgoing payment", "DP": "Bank deposit", "DT": "A/P down payment",
         "SO": "Goods issue", "SI": "Goods receipt", "IM": "Inventory transfer", "JE": "Journal entry", "BN": "Bank clearing",
         "BC": "Period-end closing", "CP": "Cheque payment", "DR": "Depreciation run", "AC": "Asset capitalisation", "JR": "Reconciliation"}


class ReviewStopped(ValueError):
    pass


@dataclass
class Params:
    year: int
    month: int
    overall: float | None = None       # overall materiality, AED
    trivial: float | None = None       # clearly trivial, AED
    mom_pct: float = 10.0
    mom_amount: float | None = None
    proceed: bool = False              # carry on although the data integrity step failed
    placeholders: list[str] = field(default_factory=list)


@dataclass
class Line:
    code: str
    gl: str
    name: str
    dr: float
    cr: float
    remarks: str


@dataclass
class Txn:
    tn: str
    date: date
    series: str
    number: str
    jtype: str
    creator: str
    lines: list[Line]
    total: float = 0.0
    net: dict = field(default_factory=dict)      # Level 5 code -> debit less credit
    cats: dict = field(default_factory=dict)     # category -> debit less credit
    nature: str = "Other"
    manual: bool = False
    after_year_end: bool = False                 # created once next year's document numbering had started
    lag: int | None = None                       # days between posting date and estimated creation date
    mirror: str | None = None                    # entry that this one reverses, or that reverses it
    refs: list = field(default_factory=list)

    @property
    def label(self) -> str:
        return f"{self.series} {self.number} (#{self.tn})"

    @property
    def ino(self) -> int:
        return int(self.tn) if self.tn.isdigit() else 0

    def signature(self) -> tuple:
        by = defaultdict(float)
        for ln in self.lines:
            by[(ln.code, ln.gl)] += ln.dr - ln.cr
        return tuple(sorted((k, round(v, 2)) for k, v in by.items() if abs(v) >= .005))

    def side(self, dr: bool, n: int = 4) -> str:
        """The accounts on one side, largest first, for display."""
        by: dict[str, float] = defaultdict(float)
        for ln in self.lines:
            v = ln.dr if dr else ln.cr
            if v:
                by[f"{ln.code} {ln.name}"] += v
        top = sorted(by.items(), key=lambda x: -abs(x[1]))
        return "; ".join(k for k, _ in top[:n]) + (f"; +{len(top) - n} more" if len(top) > n else "")


FIELDS = [("posting date", "date"), ("transaction number", "trans_no"), ("series", "series"), ("document number", "number"), ("origin (type)", "jtype"),
          ("GL code", "gl_code"), ("GL name", "gl_name"), ("user", "creator"), ("remarks / narration", "remarks"),
          ("document date", "doc_date"), ("creation date", "created_date"), ("currency", "currency"), ("project / cost centre", "project")]


class Data:
    """The year's entries up to the month under review, the month itself, and the balances around it."""

    def __init__(self, db: Session, L: Ledger, p: Params):
        self.L, self.p, self.acc = L, p, Accounts(L.h)
        y, m = p.year, p.month
        cols = [JVLine.trans_no, JVLine.date, JVLine.series, JVLine.number, JVLine.jtype, JVLine.creator, JVLine.map_code,
                JVLine.gl_code, JVLine.gl_name, JVLine.debit, JVLine.credit, JVLine.remarks, JVLine.month, JVLine.dup]
        rows = db.execute(select(*cols).where(JVLine.entity_code == L.entity.code, JVLine.year == y).order_by(JVLine.id)).all()
        by: dict[str, Txn] = {}
        self.dup_lines = 0
        self.lines = 0
        self.no_tn = 0
        for r in rows:
            key = r.trans_no or f"{r.series}-{r.number}-{r.date}"
            t = by.get(key)
            if t is None:
                t = by[key] = Txn(key, r.date, r.series, r.number, r.jtype, r.creator, [])
            t.lines.append(Line(r.map_code, r.gl_code, r.gl_name, r.debit, r.credit, r.remarks or ""))
            if r.month == m:
                self.lines += 1
                self.dup_lines += r.dup
                self.no_tn += not r.trans_no
        self.year_txns = list(by.values())
        for t in self.year_txns:
            t.total = sum(ln.dr for ln in t.lines)
            net, cats = defaultdict(float), defaultdict(float)
            for ln in t.lines:
                net[ln.code] += ln.dr - ln.cr
                cats[self.acc.cat(ln.code)] += ln.dr - ln.cr
            t.net = dict(net)
            t.cats = dict(cats)
            t.manual = t.jtype == "JE" and not t.series.upper().startswith("AUTO")
        self.txns = sorted((t for t in self.year_txns if t.date.month == m), key=lambda t: (t.date, t.ino))
        self.prior = [t for t in self.year_txns if t.date.month == m - 1] if m > 1 else []
        self.missing_fields = self._missing(db)
        self.has_narration = "remarks / narration" not in self.missing_fields
        self._creation()
        self._mirrors()
        for t in self.txns:
            t.nature = classify(t, self.acc)

    # ---------- balances ----------
    def opening(self, c: str) -> float:
        """Balance at the end of the previous month: last year's TB plus this year's JV up to then."""
        return self.L.tb_b(c, self.p.year - 1) + sum(self.monthly(c)[:self.p.month - 1])

    def monthly(self, c: str, y: int | None = None) -> list[float]:
        return self.L.jvm.get(c, {}).get(y or self.p.year, [0.0] * 12)

    def move(self, c: str) -> float:
        return self.monthly(c)[self.p.month - 1]

    def closing(self, c: str) -> float:
        return self.opening(c) + self.move(c)

    def ytd(self, c: str) -> float:
        return sum(self.monthly(c)[:self.p.month])

    def all_codes(self) -> list[str]:
        return sorted(set(self.L.tb) | set(self.L.jvm))

    def bal_cat(self, *cats: str) -> float:
        return sum(self.closing(c) for c in self.all_codes() if self.acc.cat(c) in cats)

    # ---------- evidence about when an entry was made ----------
    def _missing(self, db: Session) -> list[str]:
        out = []
        for label, col in FIELDS:
            c = getattr(JVLine, col)
            cond = [JVLine.entity_code == self.L.entity.code, JVLine.year == self.p.year, JVLine.month == self.p.month, c.is_not(None)]
            if col not in ("date", "doc_date", "created_date"):
                cond.append(c != "")
            if db.scalar(select(JVLine.id).where(*cond).limit(1)) is None:
                out.append(label)
        return out

    def _creation(self):
        """SAP Business One numbers transactions in the order they are created. Two facts follow:
        entries above the first one that uses next year's document numbering were created after the year end,
        and an entry whose neighbours by number are dated much later was entered late."""
        seq = sorted((t for t in self.year_txns if t.ino), key=lambda t: t.ino)
        nxt = str(self.p.year + 1)[2:]
        docs = [t for t in seq if re.fullmatch(r"\d{9}", t.number) and not t.number.startswith("9")]
        new = [t.ino for t in docs if t.number.startswith(nxt)]
        old = [t.ino for t in docs if not t.number.startswith(nxt)]
        # only relied on when the two numberings do not overlap
        self.cutover = min(new) if new and old and min(new) > max(old) else None
        n, w = len(seq), 25
        days = [t.date.toordinal() for t in seq]
        for i, t in enumerate(seq):
            t.after_year_end = bool(self.cutover and t.ino >= self.cutover)
            if t.after_year_end:
                continue
            t.lag = int(median(days[max(0, i - w):min(n, i + w + 1)]) - days[i])

    def _mirrors(self):
        """Pair entries that exactly reverse one another, within the month or against the month before."""
        waiting: dict[tuple, list[Txn]] = defaultdict(list)
        self.repeats: list[list[Txn]] = []
        for t in sorted(self.prior + self.txns, key=lambda t: (t.date, t.ino)):
            sig = t.signature()
            if not sig:
                continue
            neg = tuple(sorted((k, -v if v else v) for k, v in sig))
            if waiting.get(neg):
                o = waiting[neg].pop()
                t.mirror, o.mirror = o.tn, t.tn
            else:
                waiting[sig].append(t)
        this = {t.tn for t in self.txns}
        for group in waiting.values():
            g = [t for t in group if t.tn in this]
            if len(g) > 1 and g[0].jtype not in ("IM", "SO", "SI", "DR"):
                self.repeats.append(g)


def classify(t: Txn, acc: Accounts) -> str:
    """One nature per entry, from its SAP document type and the accounts it touches."""
    c = {k for k, v in t.cats.items() if abs(v) >= .005}
    dr = {k for k, v in t.cats.items() if v >= .005}
    cr = {k for k, v in t.cats.items() if v <= -.005}
    rp = {"rp_rec", "rp_pay"}
    if t.mirror and t.jtype == "JE":
        return "Reversal/correction"
    if t.jtype in ("IN", "CN"):
        return "Revenue"
    if t.jtype in ("IM", "PD", "PR"):
        return "Purchases/inventory"
    if t.jtype in ("SO", "SI"):
        return "Project cost/WIP"
    if t.jtype == "DR" or "acc_dep" in cr:
        return "Depreciation/amortisation"
    if t.jtype in ("PU", "PC", "DT"):
        return "Project cost/WIP" if c & {"project_cost", "material"} else "Purchases/inventory"
    if t.jtype in ("PS", "RC", "DP", "BN", "CP"):
        if c & {"staff_cost"} or any(re.search("payroll", ln.name, re.I) for ln in t.lines):
            return "Payroll"
        return "Intercompany" if c & rp else "Cash/bank"
    if c and c <= {"vat"} | rp:
        return "Tax/VAT" if "vat" in c else "Intercompany"
    if "vat" in c and not c & PL or c & {"tax_pay", "income_tax"}:
        return "Tax/VAT"
    if c & {"rou", "lease_liab"}:
        return "Lease"
    if c & {"revenue", "contract_asset", "contract_liab"}:
        return "Revenue"
    if "provision" in cr and dr & PL:
        return "Provision"
    if "prepaid" in c:
        return "Prepayment"
    if "accrual" in cr and dr & PL:
        return "Accrual"
    if c & {"finance_cost", "bank_charge"}:
        return "Finance cost"
    if c == {"fx"} or "fx" in c:
        return "FX"
    if c & {"staff_cost"}:
        return "Payroll"
    if c & {"project_cost", "material"}:
        return "Project cost/WIP"
    if c & rp:
        return "Intercompany"
    if "bank" in c:
        return "Cash/bank"
    if c & {"inventory", "grni", "supplier_adv"}:
        return "Purchases/inventory"
    if "accrual" in c and c & PL:
        return "Accrual"
    if c and not c & PL:
        return "Reclassification"
    if not c and len({ln.code for ln in t.lines}) <= 1:
        return "Reclassification"
    return "Other"


# ---------- step 1 ----------
def integrity(d: Data) -> dict:
    L, p = d.L, d.p
    dr = sum(ln.dr for t in d.txns for ln in t.lines)
    cr = sum(ln.cr for t in d.txns for ln in t.lines)
    unbal = [t for t in d.txns if abs(sum(ln.dr - ln.cr for ln in t.lines)) >= .01]
    checks = []

    def add(test, result, detail, hard=False):
        checks.append({"test": test, "result": result, "detail": detail, "hard": hard})

    add("Record count", "Pass" if d.lines else "Fail", f"{d.lines:,} lines in {len(d.txns):,} entries with a value", True)
    add("Total debits = total credits", "Pass" if abs(dr - cr) < 1 else "Fail", f"Debits {dr:,.2f}; credits {cr:,.2f}; difference {dr - cr:,.2f}", True)
    add("Each entry balances", "Fail" if unbal else "Pass",
        f"{len(unbal):,} entries out of balance: {', '.join(t.label for t in unbal[:5])}" if unbal else f"All {len(d.txns):,} entries balance to within 0.01", True)

    r = L.recon.get(p.year)
    tb_loaded = L.has_data(p.year)
    if not tb_loaded:
        add("GL movement to trial balance", "Not tested", f"No trial balance is loaded for {p.year}")
    else:
        bad = r and not r.ok
        add(f"GL movement to trial balance, full year {p.year}", "Fail" if bad else "Pass",
            (f"{len(r.rows)} accounts differ by {r.abs_diff:,.2f} in total; {len(set(r.unmapped_tb) | set(r.unmapped_jv))} codes are missing from the Level Master"
             if bad else "Every account's JV movement agrees to the TB activity"
             + (f", except the year-end transfer between {' and '.join(sorted(x['code'] for x in r.closing))}" if r and r.closing else "")), True)
        if p.month == 12:
            off = [(c, d.closing(c) - L.tb_b(c, p.year)) for c in d.all_codes()]
            off = [(c, v) for c, v in off if abs(v) > 1 and c not in CLOSE_CODES]
            close = sorted(c for c in CLOSE_CODES if abs(d.closing(c) - L.tb_b(c, p.year)) > 1)
            add("Opening + movement = closing, by account", "Fail" if off else "Pass",
                f"{len(off)} accounts do not roll forward to the TB: {', '.join(c for c, _ in off[:8])}" if off
                else f"The month's opening balance (last year's TB plus the JV) and movement agree to the 31 December {p.year} TB for every account"
                + (f". Retained earnings accounts {' and '.join(close)} differ by the year-end profit transfer" if close else ""), True)
        else:
            add("Opening + movement = closing, by account", "Not tested",
                "Only the annual TB is loaded, so the closing balances shown are last year's TB plus the JV. A monthly TB is needed to prove them")
    add("Fields missing from the export", "Exception" if d.missing_fields else "Pass",
        "Not in the JV export: " + ", ".join(d.missing_fields) if d.missing_fields else "All requested fields are present")
    add("Duplicate lines", "Exception" if d.dup_lines else "Pass",
        f"{d.dup_lines:,} lines repeat the same date, document, account and amount within one entry (normal for multi-item goods issues; tested at entry level in step 3)")
    gaps, first, last, je_gap = numbering(d)
    add("Gaps in transaction numbers", "Exception" if gaps else "Pass",
        f"{gaps:,} numbers between {first} and {last} are not in the export for {p.year}" if first else "No numeric transaction numbers")
    add("Gaps in manual journal numbers", "Exception" if je_gap else "Pass",
        f"Missing: {', '.join(je_gap[:12])}{' …' if len(je_gap) > 12 else ''}" if je_gap else "The manual journal series is continuous")
    stopped = any(c["hard"] and c["result"] == "Fail" for c in checks)
    return {"checks": checks, "failed": stopped, "lines": d.lines, "entries": len(d.txns), "debit": round(dr, 2), "credit": round(cr, 2)}


def numbering(d: Data):
    """Holes in the transaction numbers and the manual journal series. After the year-end numbering change the
    missing transactions belong to next year, so that range is not tested."""
    ids = {t.ino for t in d.year_txns if t.ino}
    mine = sorted(t.ino for t in d.txns if t.ino and not t.after_year_end and (t.lag is None or abs(t.lag) <= 10))
    gaps, first, last = 0, None, None
    if mine:
        first, last = mine[0], mine[-1]
        gaps = last - first + 1 - sum(first <= i <= last for i in ids)
    everyone = {(t.series, int(t.number)) for t in d.year_txns if t.jtype != "" and t.number.isdigit()}
    out = []
    for s in {t.series for t in d.txns if t.manual}:
        nums = sorted(int(t.number) for t in d.txns if t.series == s and t.number.isdigit())
        if len(nums) > 5 and nums[-1] - nums[0] < 20 * len(nums):  # otherwise the numbers are not one sequence
            out += [f"{s} {n}" for n in range(nums[0], nums[-1] + 1) if (s, n) not in everyone]
    return gaps, first, last, out


# ---------- step 2 ----------
def purpose(t: Txn, d: Data) -> tuple[str, str]:
    """(what the narration supports, what the document type and accounts suggest)."""
    said = next((ln.remarks for ln in t.lines if ln.remarks.strip()), "")
    parties = [ln.name for ln in t.lines if not ln.gl.isdigit() and ln.name]
    who = f" with {parties[0]}" if parties else ""
    hint = f"{TYPES.get(t.jtype, t.jtype)}{who}: Dr {t.side(True, 2)} / Cr {t.side(False, 2)}"
    return (said or "purpose unclear"), hint


def natures(d: Data) -> dict:
    tot = sum(t.total for t in d.txns) or 1
    rows = []
    for n in NATURES:
        ts = [t for t in d.txns if t.nature == n]
        if not ts:
            rows.append({"nature": n, "count": 0, "value": 0.0, "pct": 0.0, "manual_count": 0, "manual_value": 0.0, "system_count": 0, "system_value": 0.0})
            continue
        man = [t for t in ts if t.manual]
        v, mv = sum(t.total for t in ts), sum(t.total for t in man)
        rows.append({"nature": n, "count": len(ts), "value": round(v, 2), "pct": v / tot, "manual_count": len(man), "manual_value": round(mv, 2),
                     "system_count": len(ts) - len(man), "system_value": round(v - mv, 2)})
    material = []
    for t in sorted(d.txns, key=lambda t: -t.total):
        if t.total < d.p.trivial:
            break
        said, hint = purpose(t, d)
        material.append({"tn": t.tn, "je": t.label, "date": t.date.isoformat(), "nature": t.nature, "amount": round(t.total, 2),
                         "manual": t.manual, "purpose": said, "suggests": hint})
    return {"rows": rows, "material": material}


def default_params(L: Ledger, p: Params) -> Params:
    """Materiality is the reviewer's judgement. Until it is given, 1% of the year's revenue stands in and is labelled as a placeholder."""
    rev = abs(L.key_figures(p.year)["rev"])
    if p.overall is None:
        p.overall = max(1000.0, round(rev * .01, -4)) if rev else 100000.0
        p.placeholders.append("overall materiality (1% of the year's revenue)")
    if p.trivial is None:
        p.trivial = round(p.overall * .05, -2) or p.overall * .05
        p.placeholders.append("clearly trivial threshold (5% of overall materiality)")
    if p.mom_amount is None:
        p.mom_amount = round(p.overall * .1, -2) or p.overall * .1
        p.placeholders.append("month-on-month movement threshold (10% of overall materiality)")
    return p


def review(db: Session, L: Ledger, p: Params) -> dict:
    from . import rules
    p = default_params(L, p)
    d = Data(db, L, p)
    if not d.txns:
        raise ReviewStopped(f"No JV lines are loaded for {L.entity.code} in this month.")
    step1 = integrity(d)
    out = {"entity": {"code": L.entity.code, "name": L.entity.name, "currency": L.entity.currency, "sample": L.entity.is_sample},
           "params": asdict(p), "integrity": step1, "missing_info": rules.missing_information(d)}
    if step1["failed"] and not p.proceed:
        return out | {"stopped": True}
    out |= {"stopped": False, "natures": natures(d)}
    out |= rules.run(d, step1)
    out["entries"] = [{"tn": t.tn, "je": t.label, "date": t.date.isoformat(), "type": t.jtype, "origin": TYPES.get(t.jtype, t.jtype), "user": t.creator,
                       "nature": t.nature, "manual": t.manual, "amount": round(t.total, 2), "lines": len(t.lines), "refs": t.refs,
                       "status": out["entry_status"].get(t.tn, "Compliant / no exception"), "dr": t.side(True, 2), "cr": t.side(False, 2)} for t in d.txns]
    out["_txns"] = d.txns   # for the workbook; removed before the API answers
    del out["entry_status"]
    return out


def creators(txns: list[Txn]) -> dict[str, Counter]:
    by: dict[str, Counter] = defaultdict(Counter)
    for t in txns:
        by[t.creator or "(blank)"][t.jtype] += 1
    return by
