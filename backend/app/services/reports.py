"""Reports for one entity: statements, cash flow, trial balance, ratios, break-even, trend, monthly, drill-down."""
import math

from .hierarchy import L1
from .ledger import Ledger

MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def period_label(y: int, m: int) -> str:
    return f"FY {y}" if m == 12 else f"Jan–{MON[m - 1]} {y}"


def _safe(v: float) -> float | None:
    return None if v is None or not math.isfinite(v) else round(v, 8)


def _div(a: float, b: float) -> float | None:
    return _safe(a / b) if b else None


def tree_rows(L: Ledger, roots: list[str], val) -> list[dict]:
    out: list[dict] = []

    def walk(nid: str):
        n = L.h.tree[nid]
        v = val(nid)
        out.append({"id": nid, "code": n.code, "name": n.name, "lvl": n.lvl, "parent": n.parent,
                    "leaf": n.lvl == 5, "values": [round(x, 2) for x in v],
                    "tag": L.h.tags.get(n.code) if n.lvl == 3 else None})
        for k in n.kids:
            walk(k)
    for r in roots:
        if L.h.has(r):
            walk(r)
    return out


def income_statement(L: Ledger, y: int, m: int) -> dict:
    a, b = L.key_figures(y, m), L.key_figures(y - 1, m)
    val = lambda nid: [L.isv(nid, y, m), L.isv(nid, y - 1, m)]  # noqa: E731
    order = [L1["rev"], L1["cos"], ("GROSS PROFIT", "gp"), L1["opc"], ("OPERATING PROFIT (EBIT)", "ebit"),
             L1["nonop"], ("PROFIT BEFORE TAX", "pbt"), L1["tax"], ("NET PROFIT", "np")]
    sections = []
    for o in order:
        if isinstance(o, tuple):
            sections.append({"type": "total", "label": o[0], "key": o[1], "values": [round(a[o[1]], 2), round(b[o[1]], 2)]})
        elif L.h.has(o):
            sections.append({"type": "tree", "rows": tree_rows(L, [o], val)})
    return {"columns": [f"CY {period_label(y, m)}", f"PY {period_label(y - 1, m)}"], "sections": sections}


def balance_sheet(L: Ledger, y: int, m: int) -> dict:
    a, b = L.key_figures(y, m), L.key_figures(y - 1, m)
    pos = lambda nid: [L.bsv(nid, y, m), L.bsv(nid, y - 1, m)]  # noqa: E731
    neg = lambda nid: [L.bsv(nid, y, m, True), L.bsv(nid, y - 1, m, True)]  # noqa: E731
    t = lambda label, k: {"type": "total", "label": label, "key": k, "values": [round(a[k], 2), round(b[k], 2)]}  # noqa: E731
    sections = [{"type": "tree", "rows": tree_rows(L, [L1["assets"]], pos)}, t("TOTAL ASSETS", "ta"),
                {"type": "tree", "rows": tree_rows(L, [L1["liab"]], neg)}, t("TOTAL LIABILITIES", "tl"),
                {"type": "heading", "label": "EQUITY", "values": [round(a["te"], 2), round(b["te"], 2)]},
                {"type": "tree", "rows": tree_rows(L, [L1["cap"]], neg), "indent": 1},
                {"type": "line", "label": "Retained earnings (accumulated P&L)", "key": "reacc",
                 "values": [round(a["reacc"], 2), round(b["reacc"], 2)]},
                t("TOTAL EQUITY", "te"),
                {"type": "total", "label": "TOTAL LIABILITIES AND EQUITY", "key": "tle",
                 "values": [round(a["tl"] + a["te"], 2), round(b["tl"] + b["te"], 2)]},
                {"type": "check", "label": "Check: assets − liabilities − equity", "key": "check",
                 "values": [round(a["check"], 2), round(b["check"], 2)]}]
    return {"columns": [f"CY {y}" if m == 12 else f"CY {MON[m - 1]} {y}", f"PY {y - 1}"], "sections": sections}


CF_ROWS = [("g", "CASH FLOW FROM OPERATING ACTIVITIES"), ("np", "Profit for the period (net income)", "i"),
           ("dep", "Depreciation (non-cash)", "i"), ("inv", "(Increase) / decrease in inventories", "i"),
           ("rec", "(Increase) / decrease in trade and other receivables", "i"),
           ("dfc", "(Increase) / decrease in due from customers", "i"),
           ("pay", "Increase / (decrease) in trade and other payables", "i"),
           ("dtc", "Increase / (decrease) in due to customers", "i"), ("prov", "Increase / (decrease) in provisions", "i"),
           ("cfo", "Net cash from operating activities", "s"), ("g", "CASH FLOW FROM INVESTING ACTIVITIES"),
           ("fa", "Purchase of fixed assets (net of depreciation)", "i"), ("ia", "Investment in associates", "i"),
           ("ij", "Investment in joint ventures", "i"), ("is", "Investment in subsidiaries", "i"),
           ("olt", "Other long-term assets", "i"), ("cfi", "Net cash used in investing activities", "s"),
           ("g", "CASH FLOW FROM FINANCING ACTIVITIES"), ("ho", "Head office account movement", "i"),
           ("ltb", "Long-term borrowings, net", "i"), ("stb", "Short-term borrowings, net", "i"),
           ("dfr", "Due from related parties", "i"), ("dtr", "Due to related parties", "i"),
           ("cap", "Capital and reserves movement", "i"), ("obo", "Opening balance offset movement", "i"),
           ("oth", "Other balance sheet movements", "i"), ("cff", "Net cash from financing activities", "s"),
           ("net", "NET INCREASE / (DECREASE) IN CASH", "t"), ("open", "Cash and bank at beginning of year", ""),
           ("close", "Cash and bank at end of period (computed)", "s"), ("bs", "Cash and bank per balance sheet", ""),
           ("diff", "Unreconciled difference", "")]
_CF_USED = {"200101", "200102", "200103", "200104", "200105", "200201", "200202", "200203", "200204", "200205",
            "210101", "210102", "210103", "210201", "210202", "210203", "210204", "210205"}


def cash_flow_figures(L: Ledger, y: int, m: int) -> dict:
    a, py = L.key_figures(y, m), y - 1

    def d3(c: str) -> float:
        nid = f"3:{c}"
        if not L.h.has(nid):
            return 0.0
        return -(L.sum_node(nid, lambda x: L.bal(x, y, m)) - L.sum_node(nid, lambda x: L.bal(x, py, 12)))

    r = {"np": a["np"], "dep": a["dep"], "inv": d3("200201"), "rec": d3("200202"), "dfc": d3("200203"),
         "pay": d3("210202"), "dtc": d3("210203"), "prov": d3("210103")}
    r["cfo"] = sum(r[k] for k in ("np", "dep", "inv", "rec", "dfc", "pay", "dtc", "prov"))
    r["fa"] = d3("200101") - r["dep"]
    r.update(ia=d3("200102"), ij=d3("200103"), is_=d3("200104"), olt=d3("200105"))
    r["is"] = r.pop("is_")
    r["cfi"] = r["fa"] + r["ia"] + r["ij"] + r["is"] + r["olt"]
    cap = L1["cap"]
    r.update(ho=d3("210101"), ltb=d3("210102"), stb=d3("210201"), dfr=d3("200204"), dtr=d3("210204"),
             cap=-(L.sum_node(cap, lambda x: L.bal(x, y, m)) - L.sum_node(cap, lambda x: L.bal(x, py, 12))),
             obo=d3("210205"))
    oth = 0.0
    for nid, n in L.h.tree.items():
        if n.lvl == 3 and n.code not in _CF_USED:
            first = L.h.acc[L.h.leaf[nid][0]]
            if f"1:{first.c1}" in L.h.bs_roots and first.c1 != "300000000000000":
                oth += d3(n.code)
    r["oth"] = oth
    r["cff"] = sum(r[k] for k in ("ho", "ltb", "stb", "dfr", "dtr", "cap", "obo", "oth"))
    r["net"] = r["cfo"] + r["cfi"] + r["cff"]
    r["open"] = L.sum_node("3:200205", lambda x: L.bal(x, py, 12))
    r["close"] = r["open"] + r["net"]
    r["bs"] = a["cash"]
    r["diff"] = r["close"] - r["bs"]
    return r


def cash_flow(L: Ledger, y: int, m: int) -> dict:
    a, b = cash_flow_figures(L, y, m), cash_flow_figures(L, y - 1, m)
    rows = []
    for row in CF_ROWS:
        k, label = row[0], row[1]
        if k == "g":
            rows.append({"type": "group", "label": label})
        else:
            rows.append({"type": row[2] if len(row) > 2 else "", "key": k, "label": label,
                         "values": [round(a[k], 2), round(b[k], 2)]})
    return {"columns": [f"CY {period_label(y, m)}", f"PY {period_label(y - 1, m)}"], "rows": rows}


def trial_balance(L: Ledger, y: int, m: int) -> dict:
    rows = []
    codes = sorted(set(L.h.acc) | set(L.tb))
    for c in codes:
        op = (L.tb_b(c, y - 1) if y > L.y0 else 0.0) if m == 12 else L.bal(c, y - 1, 12)
        ac, cl = L.act(c, y, m), L.bal(c, y, m)
        if abs(op) < .5 and abs(ac) < .5 and abs(cl) < .5:
            continue
        a = L.h.acc.get(c)
        rows.append({"code": c, "name": a.n5 if a else "Not in Level Master", "group": a.n3 if a else "",
                     "in_master": bool(a), "opening": round(op, 2), "activity": round(ac, 2), "closing": round(cl, 2)})
    tot = {k: round(sum(r[k] for r in rows), 2) for k in ("opening", "activity", "closing")}
    return {"rows": rows, "totals": tot}


# ratio definitions: (key, name, fn, kind, basis, healthy range, assessment)
def _assess_gpm(v): return "Healthy" if v >= .2 else "Below range"
def _assess_npm(v): return "Healthy" if v >= .05 else "Low" if v >= 0 else "Loss-making"
def _assess_cr(v): return "Strong" if v >= 2 else "Healthy" if v >= 1.5 else "Adequate - monitor" if v >= 1 else "Weak"
def _assess_de(v): return "Negative equity" if v < 0 else "Conservative" if v <= 1 else "Moderate" if v <= 2 else "Highly geared"
def _assess_roe(v): return "Healthy" if v >= .15 else "Moderate" if v >= .05 else "Low"


BENCH = [
    ("gpm", "Gross profit margin", lambda r: _div(r["gp"], r["rev"]), "pct", "Gross profit ÷ revenue", "20% – 40%", _assess_gpm),
    ("npm", "Net profit margin", lambda r: _div(r["np"], r["rev"]), "pct", "Net profit ÷ revenue", "5% – 10%+", _assess_npm),
    ("cr", "Current ratio", lambda r: _div(r["ca"], r["cl"]), "x", "Current assets ÷ current liabilities", "1.50 : 1 – 2.00 : 1", _assess_cr),
    ("de", "Debt to equity", lambda r: _div(r["tl"], r["te"]), "x", "Total liabilities ÷ total equity", "≤ 2.00 : 1 (ideal 1.00 : 1)", _assess_de),
    ("roe", "Return on equity (ROE)", lambda r: _div(r["np"] * 365 / r["days"], r["te"]), "pct", "Net profit ÷ total equity", "15% – 20%+", _assess_roe),
]


def _dpo(r):
    return _div(r["tpay"] * r["days"], -(r["cos"] + r["odx"]))


MORE = [
    ("ebitm", "Operating (EBIT) margin", lambda r: _div(r["ebit"], r["rev"]), "pct", "Operating profit ÷ revenue"),
    ("ebitdam", "EBITDA margin", lambda r: _div(r["pbt"] + r["fin"] + r["dep"], r["rev"]), "pct", "(PBT + net finance costs + depreciation) ÷ revenue"),
    ("roa", "Return on assets (ROA)", lambda r: _div(r["np"] * 365 / r["days"], r["ta"]), "pct", "Net profit ÷ total assets"),
    ("qr", "Quick ratio", lambda r: _div(r["ca"] - r["inv"], r["cl"]), "x", "(Current assets − inventories) ÷ current liabilities"),
    ("cash", "Cash ratio", lambda r: _div(r["cash"], r["cl"]), "x", "Cash and bank ÷ current liabilities"),
    ("icov", "Interest cover", lambda r: _div(r["pbt"] + r["fin"], r["fin"]), "times", "(PBT + net finance costs) ÷ net finance costs"),
    ("at", "Asset turnover", lambda r: _div(r["rev"] * 365 / r["days"], r["ta"]), "times", "Revenue ÷ total assets"),
    ("eq", "Equity ratio", lambda r: _div(r["te"], r["ta"]), "pct", "Total equity ÷ total assets"),
    ("dso", "Receivable days (DSO)", lambda r: _div(r["trec"] * r["days"], r["rev"]), "days", "Trade receivables ÷ revenue × days"),
    ("dio", "Inventory days (DIO)", lambda r: _div(r["inv"] * r["days"], -r["cos"]), "days", "Inventories ÷ cost of sales × days"),
    ("dpo", "Payable days (DPO)", _dpo, "days", "Trade payables ÷ (cost of sales + other direct expenses) × days"),
    ("ccc", "Cash conversion cycle", lambda r: (None if None in (_div(r["trec"] * r["days"], r["rev"]), _div(r["inv"] * r["days"], -r["cos"]), _dpo(r))
                                               else _div(r["trec"] * r["days"], r["rev"]) + _div(r["inv"] * r["days"], -r["cos"]) - _dpo(r)), "days", "DSO + DIO − DPO"),
    ("rpd", "Related-party receivables to total assets", lambda r: _div(r["rpd"], r["ta"]), "pct", "Due from related parties ÷ total assets"),
    ("rpc", "Related-party payables to total liabilities", lambda r: _div(r["rpc"], r["tl"]), "pct", "Due to related parties ÷ total liabilities"),
]


def ratios(L: Ledger, y: int, m: int) -> dict:
    a, b = L.key_figures(y, m), L.key_figures(y - 1, m)
    major = []
    for key, name, fn, kind, basis, rng, ass in BENCH:
        x, z = fn(a), fn(b)
        major.append({"key": key, "name": name, "kind": kind, "cy": x, "py": z, "basis": basis, "range": rng,
                      "assessment": ass(x) if x is not None else "n/a"})
    other = [{"key": k, "name": n, "kind": kind, "cy": fn(a), "py": fn(b), "basis": basis} for k, n, fn, kind, basis in MORE]
    return {"major": major, "other": other, "annualised": m < 12}


def break_even(L: Ledger, y: int, m: int, overrides: dict[str, str] | None = None) -> dict:
    r = L.key_figures(y, m)
    roots = {L1["cos"], L1["opc"], L1["nonop"]}
    lines = []
    for nid, n in L.h.tree.items():
        if n.lvl != 3:
            continue
        if f"1:{L.h.acc[L.h.leaf[nid][0]].c1}" not in roots:
            continue
        v = L.isv(nid, y, m)
        tag = (overrides or {}).get(n.code) or L.h.tags.get(n.code) or "Other"
        if abs(v) > .5 or n.code in L.h.tags:
            lines.append({"code": n.code, "name": n.name, "value": round(v, 2), "tag": tag})
    lines.sort(key=lambda x: x["code"])
    tv = sum(x["value"] for x in lines if x["tag"] == "Variable")
    tf = sum(x["value"] for x in lines if x["tag"] == "Fixed")
    to = sum(x["value"] for x in lines if x["tag"] == "Other")
    contrib = r["rev"] + tv
    cm_raw = contrib / r["rev"] if r["rev"] else None
    cm = _safe(cm_raw)
    be = _safe(-tf / cm_raw) if cm_raw else None
    return {"revenue": round(r["rev"], 2), "variable": round(tv, 2), "fixed": round(tf, 2), "other": round(to, 2),
            "contribution": round(contrib, 2), "cm": cm, "break_even": be,
            "be_pct": _div(be, r["rev"]) if be is not None else None,
            "mos": round(r["rev"] - be, 2) if be is not None else None,
            "mos_pct": _div(r["rev"] - be, r["rev"]) if be is not None else None,
            "model_profit": round(contrib + tf, 2), "pbt": round(r["pbt"], 2),
            "check": round(contrib + tf + to - r["pbt"], 2), "lines": lines}


def trend(L: Ledger, y: int) -> dict:
    ys = [z for z in range(y - 4, y + 1) if z >= L.y0]
    out = []
    for z in ys:
        r = L.key_figures(z, 12)
        out.append({"year": z, "status": L.status(z), **{k: round(r[k], 2) for k in ("rev", "gp", "ebit", "np", "ta", "tl", "te")},
                    "gpm": _div(r["gp"], r["rev"]), "npm": _div(r["np"], r["rev"]), "cr": _div(r["ca"], r["cl"]),
                    "de": _div(r["tl"], r["te"]), "roe": _div(r["np"], r["te"])})
    return {"years": out}


def monthly(L: Ledger, y: int) -> dict:
    if not L.has_months(y):
        return {"available": False, "rows": [], "gp": [], "np": []}
    mv = lambda nid, mm: L.isv(nid, y, mm) - (L.isv(nid, y, mm - 1) if mm > 1 else 0.0)  # noqa: E731
    rows = []

    def walk(nid: str):
        n = L.h.tree[nid]
        tot = L.isv(nid, y, 12)
        vals = [round(mv(nid, i), 2) for i in range(1, 13)]
        rows.append({"id": nid, "code": n.code, "name": n.name, "lvl": n.lvl, "parent": n.parent, "leaf": n.lvl == 5,
                     "months": vals, "total": round(tot, 2)})
        for k in n.kids:
            walk(k)
    for r in L.h.pl_roots:
        walk(r)
    kf = [L.key_figures(y, mm) for mm in range(1, 13)]
    gp = [round(kf[i]["gp"] - (kf[i - 1]["gp"] if i else 0), 2) for i in range(12)]
    np_ = [round(kf[i]["np"] - (kf[i - 1]["np"] if i else 0), 2) for i in range(12)]
    rev = [round(kf[i]["rev"] - (kf[i - 1]["rev"] if i else 0), 2) for i in range(12)]
    return {"available": True, "rows": rows, "rev": rev, "gp": gp, "np": np_}


def dashboard(L: Ledger, y: int, m: int) -> dict:
    a, b = L.key_figures(y, m), L.key_figures(y - 1, m)
    keys = ["rev", "gp", "ebit", "np", "ta", "tl", "te", "cash", "rpd", "rpc"]
    fig = {k: {"cy": round(a[k], 2), "py": round(b[k], 2)} for k in keys}
    fig["wc"] = {"cy": round(a["ca"] - a["cl"], 2), "py": round(b["ca"] - b["cl"], 2)}
    be = break_even(L, y, m)
    return {"entity": L.entity.code, "period": period_label(y, m), "status": L.status(y), "figures": fig,
            "ratios": ratios(L, y, m)["major"], "break_even": {k: be[k] for k in ("break_even", "be_pct", "mos", "mos_pct", "cm")},
            "trend": trend(L, y)["years"], "monthly": monthly(L, y) if L.has_months(y) else None}


def recon_report(L: Ledger, y: int) -> dict:
    r = L.recon.get(y)
    years = [{"year": z, "status": L.status(z)} for z in reversed(L.years)]
    if not r:
        return {"year": y, "loaded": False, "years": years, "status": L.status(y)}
    tol = 1.0
    checks = [
        {"control": "Opening balance", "rule": "Prior-year TB closing + TB activity = TB closing",
         "result": "Pass" if r.breaks_real == 0 else "Fail",
         "detail": f"{r.breaks_real} accounts" if r.breaks_real else (f"0 ({r.breaks} year-end close entries explained)" if r.breaks else "0")},
        {"control": "Total debit = total credit", "rule": "JV debits against JV credits",
         "result": "Pass" if abs(r.drcr) < tol else "Fail", "detail": f"Dr {r.stat['debit']:,.2f} · Cr {r.stat['credit']:,.2f}"},
        {"control": "GL-wise movement", "rule": "JV net movement per account against TB activity",
         "result": "Pass" if not r.rows else "Fail", "detail": f"{len(r.rows)} accounts · {r.abs_diff:,.2f}" if r.rows else "0.00"},
        {"control": "Account mapping", "rule": "Every TB and JV code is in the Level Master",
         "result": "Pass" if not (r.unmapped_tb or r.unmapped_jv or r.unmapped_jv_lines) else "Fail",
         "detail": f"{len(set(r.unmapped_tb) | set(r.unmapped_jv))} codes not in Level Master" if (r.unmapped_tb or r.unmapped_jv) else "100%"},
        {"control": "Duplicates", "rule": "Same date, document, transaction, account and amount",
         "result": "Pass" if not r.stat["dup_lines"] else "Review",
         "detail": f"{r.stat['dup_lines']:,} possible · {r.stat['dup_amount']:,.2f}" if r.stat["dup_lines"] else "None"},
        {"control": "Year-end close", "rule": "Retained earnings ↔ P&L A/c transfer in JV, not in TB",
         "result": "Pass", "detail": f"Explained: {abs(r.closing[0]['diff']):,.2f}" if r.closing else "None"},
    ]
    return {"year": y, "loaded": True, "status": L.status(y), "years": years, "stat": r.stat, "drcr": round(r.drcr, 2),
            "accounts": len(L.tb), "accounts_reconciled": len(L.tb) - len(r.rows), "checks": checks,
            "exceptions": [{**x, "jv": round(x["jv"], 2), "tb": round(x["tb"], 2), "diff": round(x["diff"], 2)} for x in r.rows[:200]],
            "exception_count": len(r.rows), "unmapped_tb": r.unmapped_tb, "unmapped_jv": r.unmapped_jv}
