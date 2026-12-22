"""Step 5: the review as an Excel workbook, eight sheets plus one for scope and UAE regulatory points."""
import io
from math import ceil

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .rules import CO, MONTHS, NC, PO

FILL = {NC: PatternFill("solid", fgColor="F8CBCB"), PO: PatternFill("solid", fgColor="FCE0B0"), CO: PatternFill("solid", fgColor="FFF7B8")}
HEAD, BAND = PatternFill("solid", fgColor="0B4F8A"), PatternFill("solid", fgColor="E8F0F8")
LINE = Border(bottom=Side(style="thin", color="D5DAE3"))
MONEY, PCT = '#,##0.00;(#,##0.00);"-"', "0.0%"
WRAP = Alignment(horizontal="left", wrap_text=True, vertical="top", indent=1)
TOP = Alignment(vertical="top")
NUMERIC = {"Number", "Amount", "Profit", "Assets", "Liabilities", "Equity (including profit)", "Entries", "Value (AED)", "% of total", "Manual entries", "Manual value",
           "System entries", "System value", "Dr", "Cr", "Entries or accounts tested", "Exceptions", "This month", "Last month", "Change",
           "Indicative amount (AED)", "Debit", "Credit", "Findings that cite it"}


def put(ws, row: int, col: int, v):
    """Write a value. Text from the ledger that starts with '=' stays text and is never read as a formula."""
    c = ws.cell(row, col, v)
    if isinstance(v, str) and v.startswith("="):
        c.data_type = "s"
    return c


class Sheet:
    def __init__(self, wb: Workbook, title: str, heading: str, sub: str, widths: list[float], landscape: bool = True):
        self.ws = wb.create_sheet(title)
        self.widths = widths
        for i, w in enumerate(widths, 1):
            self.ws.column_dimensions[get_column_letter(i)].width = w
        self.ws.sheet_view.showGridLines = False
        self.ws.page_setup.orientation = "landscape" if landscape else "portrait"
        self.ws.page_setup.fitToWidth, self.ws.page_setup.fitToHeight = 1, 0
        self.ws.sheet_properties.pageSetUpPr.fitToPage = True
        self.ws["A1"], self.ws["A2"] = heading, sub
        self.ws["A1"].font = Font(name="Calibri", bold=True, size=15, color="0B4F8A")
        self.ws["A2"].font = Font(name="Calibri", size=10, color="5B6170")
        self.r = 4

    def head(self, cols: list[str], freeze: bool = False, filt: int = 0, text: tuple = ()):
        """text names columns that hold words here although their heading is usually numeric."""
        for i, c in enumerate(cols, 1):
            x, num = self.ws.cell(self.r, i, c), c in NUMERIC and c not in text
            x.font, x.fill, x.alignment = Font(name="Calibri", bold=True, color="FFFFFF"), HEAD, Alignment(
                horizontal="right" if num else "left", wrap_text=True, vertical="center", indent=0 if num else 1)
        self.ws.row_dimensions[self.r].height = 32
        if freeze:
            self.ws.freeze_panes = self.ws.cell(self.r + 1, 1)
            self.ws.print_title_rows = f"{self.r}:{self.r}"
        if filt:
            self.ws.auto_filter.ref = f"A{self.r}:{get_column_letter(len(cols))}{self.r + filt}"
        self.r += 1

    def row(self, vals: list, fmts: dict[int, str] | None = None, fill=None, bold: bool = False):
        tall = 1
        for i, v in enumerate(vals, 1):
            x = put(self.ws, self.r, i, v)
            x.border, x.alignment = LINE, WRAP if isinstance(v, str) else TOP
            if fmts and i in fmts and isinstance(v, (int, float)):
                x.number_format = fmts[i]
            if fill:
                x.fill = fill
            if bold:
                x.font = Font(name="Calibri", bold=True)
            if isinstance(v, str) and i <= len(self.widths):
                tall = max(tall, sum(ceil(max(len(p), 1) * 1.12 / (self.widths[i - 1] - 1.5)) for p in v.split("\n")))
        self.ws.row_dimensions[self.r].height = min(409, 15 * tall + 2)
        self.r += 1

    def title(self, t: str, note: str = ""):
        self.r += 1
        self.ws.cell(self.r, 1, t).font = Font(name="Calibri", bold=True, size=12, color="0B4F8A")
        self.r += 1
        if note:
            self.ws.cell(self.r, 1, note).font = Font(name="Calibri", size=10, color="5B6170")
            self.r += 1

    def text(self, t: str, cols: int):
        self.ws.merge_cells(start_row=self.r, start_column=1, end_row=self.r, end_column=cols)
        put(self.ws, self.r, 1, t).alignment = WRAP
        self.ws.row_dimensions[self.r].height = 15 * ceil(len(t) * 1.12 / sum(self.widths[:cols])) + 2
        self.r += 1


def profit_text(i: dict):
    """A figure where there is one; otherwise the reason there is none."""
    return i["profit"] if i["profit"] else i["profit_note"] or "Nil"


def build(r: dict) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    p, e = r["params"], r["entity"]
    sub = f"{e['name']} ({e['code']}) | {MONTHS[p['month'] - 1]} {p['year']} | {e['currency']}" + (" | SAMPLE DATA, NOT REAL" if e["sample"] else "")

    s = Sheet(wb, "1 Executive Summary", "Journal entry review: executive summary", sub, [30, 46, 26, 20, 20, 44], False)
    ok = r["integrity"]
    if r["stopped"]:
        s.text("REVIEW STOPPED: the data integrity step failed. Correct the data and run the review again, or continue knowing that the figures are provisional.", 6)
    else:
        sm = r["summary"]
        s.row(["Overall rating", sm["rating"]], fill=FILL[{"Critical": NC, "Needs Attention": PO}.get(sm["rating"], "")] if sm["rating"] != "Healthy" else None, bold=True)
        for w in sm["reasons"]:
            s.text("• " + w, 6)
        s.title("Findings by status")
        s.head(["Status", "Meaning", "Number"])
        for k, m in ((NC, "The data itself shows the breach"), (PO, "Signs of a breach; documents are needed"), (CO, "Poor practice, not an IFRS breach")):
            s.row([k, m, sm["counts"][k]], fill=FILL[k])
        s.title("Top 10 issues")
        s.head(["Ref and status", "Issue", "JE No.", "Amount", "Profit impact", "What to do"])
        by = {i["ref"]: i for i in r["exceptions"]}
        for ref in sm["top"]:
            i = by[ref]
            s.row([f"{ref} {i['status']} ({i['risk']})", i["title"], i["je"], max(i["dr"], i["cr"]) or "Missing entry", profit_text(i), i["treatment"]], {4: MONEY, 5: MONEY}, FILL[i["status"]])
        s.title("Net effect of the proposed corrections (AED)", "Increase / (decrease). Nothing has been posted.")
        s.head(["", "Basis", "Profit", "Assets", "Liabilities", "Equity (including profit)"])
        for t, b, k in (("Supported by the data", "Tax charge is an estimate on accounting profit", "effect"), ("Only if evidence confirms", "Full reversal of the entries in question", "effect_conditional")):
            v = sm[k]
            s.row([t, b, v["profit"], v["assets"], v["liabilities"], v["equity"]], {n: MONEY for n in range(3, 7)})
        s.title("Profit in the ledger before corrections (AED)")
        s.row(["Month", "", sm["profit_month"]], {3: MONEY})
        s.row(["Year to date", "", sm["profit_ytd"]], {3: MONEY})
    s.title("Step 1: data integrity")
    s.head(["Test", "Detail", "Result"])
    for c in ok["checks"]:
        s.row([c["test"], c["detail"], c["result"]], fill=FILL[NC] if c["result"] == "Fail" else None)
    s.title("Missing information that would change the conclusions")
    s.head(["Not available", "What it affects"])
    for m in r["missing_info"]:
        s.row([m["item"], m["effect"]])
    if r["stopped"]:
        return _bytes(wb)

    n = r["natures"]
    s = Sheet(wb, "2 Transaction Nature", "Nature of transactions", sub, [30, 26, 18, 15, 16, 18, 16, 18, 60])
    s.head(["Category", "Entries", "Value (AED)", "% of total", "Manual entries", "Manual value", "System entries", "System value"])
    for x in n["rows"]:
        s.row([x["nature"], x["count"], x["value"], x["pct"], x["manual_count"], x["manual_value"], x["system_count"], x["system_value"]], {3: MONEY, 4: PCT, 6: MONEY, 8: MONEY})
    tot = lambda k: sum(x[k] for x in n["rows"])  # noqa: E731
    s.row(["Total", tot("count"), tot("value"), 1.0, tot("manual_count"), tot("manual_value"), tot("system_count"), tot("system_value")], {3: MONEY, 4: PCT, 6: MONEY, 8: MONEY}, BAND, True)
    s.title(f"Entries of AED {p['trivial']:,.0f} or more: business purpose", "Purpose is stated only where the narration supports it. The last column is what the document type and accounts suggest, not evidence.")
    s.head(["JE No.", "Nature", "Value (AED)", "Date", "Manual / system", "Purpose from narration", "", "", "What the accounts suggest"])
    for x in n["material"]:
        s.row([x["je"], x["nature"], x["amount"], x["date"], "Manual" if x["manual"] else "System", x["purpose"], "", "", x["suggests"]], {3: MONEY})

    s = Sheet(wb, "3 IFRS Exceptions", "IFRS exceptions and control issues", sub + " | Red = non-compliant, amber = potential, yellow = control issue",
              [7, 30, 11, 8, 38, 16, 16, 16, 58, 30, 18, 9, 28, 48, 42])
    s.head(["Ref", "JE No.", "Date", "Entity", "GL accounts", "Dr", "Cr", "Narration", "Issue", "Standard and paragraph", "Status", "Risk", "Profit impact", "Recommended treatment", "Evidence required"], True, len(r["exceptions"]))
    for i in r["exceptions"]:
        s.row([i["ref"], i["je"], i["date"], i["entity"], i["accounts"], i["dr"] or None, i["cr"] or None, i["narration"], i["title"].rstrip(".") + ".\n" + i["issue"], i["standard"], i["status"], i["risk"],
               i["profit_note"] if not i["profit"] else f"{i['profit']:,.2f}. {i['profit_note']}", i["treatment"] + ("\nAlternatives: " + i["alternatives"] if i["alternatives"] else ""), i["evidence"]], {6: MONEY, 7: MONEY}, FILL[i["status"]])
    s.ws.freeze_panes = "C5"

    s = Sheet(wb, "4 Correcting Entries", "Proposed correcting entries", sub + " | Proposals only; nothing has been posted", [14, 40, 40, 16, 18, 60, 14, 34])
    s.head(["Exception ref", "Dr", "Cr", "GL code", "Amount", "Narration", "Reversing next month (Y/N)", "Basis"], True, text=("Dr", "Cr"))
    st = {i["ref"]: i["status"] for i in r["exceptions"]}
    for c in r["corrections"]:
        s.row([c["ref"], c["name"] if c["dr"] else "", c["name"] if c["cr"] else "", c["code"], c["dr"] or c["cr"], c["narration"], c["reversing"], c["basis"]], {5: MONEY}, FILL[st[c["ref"]]])

    s = Sheet(wb, "5 Health Checks", "Health check results", sub, [58, 26, 18, 20, 76, 14])
    s.head(["Test", "Entries or accounts tested", "Exceptions", "Value (AED)", "Conclusion"])
    for h in r["health"]:
        s.row([h["test"], h["tested"], "Not testable" if h["exceptions"] is None else h["exceptions"], h["value"], h["conclusion"]], {4: MONEY})
    s.title("Largest month-on-month movements", f"Accounts that moved by more than {p['mom_pct']:g}% and AED {p['mom_amount']:,.0f} against the previous month. Debit positive.")
    s.head(["Account", "This month", "Last month", "Change", "Change %"])
    for m in r["movements"]:
        s.row([f"{m['code']} {m['name']}", m["this"], m["last"], m["diff"], "New this month" if m["pct"] is None else f"{m['pct']:,.0f}%"], {2: MONEY, 3: MONEY, 4: MONEY})

    s = Sheet(wb, "6 Missing Entries", "Missing or expected entries", sub, [46, 46, 34, 16, 20, 62, 22])
    s.head(["Expected entry", "Account", "Period", "Last posted", "Indicative amount (AED)", "Why it is expected", "Standard"], True)
    for m in r["missing"]:
        s.row([m["entry"], m["account"], m["expected"], m["last"], m["amount"] if m["amount"] is not None else "Not quantifiable", m["why"], m["standard"]], {5: MONEY})
    for i in (i for i in r["exceptions"] if i["je"] == "Missing entry"):
        s.row([f"{i['title']} ({i['ref']})", i["accounts"], f"{MONTHS[p['month'] - 1]} {p['year']}", "", abs(i["profit"]) if i["profit"] else "Not quantifiable", i["issue"], i["standard"]], {5: MONEY})

    s = Sheet(wb, "7 Queries", "Queries for the finance team", sub, [7, 12, 10, 70, 62, 34, 18])
    s.head(["No.", "Exception", "Priority", "Query", "Please provide", "Response", "Answered by / date"], True)
    for q in r["queries"]:
        s.row([q["no"], q["ref"], q["priority"], q["query"], q["needed"], "", ""])

    s = Sheet(wb, "8 JE Listing", "Full journal entry listing", sub + (" | The export has no narration" if "remarks / narration" in "".join(c["detail"] for c in ok["checks"]) else ""),
              [11, 26, 10, 18, 22, 24, 10, 15, 40, 18, 16, 16, 30, 18, 28])
    lines = sum(len(t.lines) for t in r["_txns"])
    s.head(["Date", "JE No.", "Trans. #", "Origin", "User", "Nature", "Manual / system", "GL code", "GL / partner name", "Partner code", "Debit", "Credit", "Narration", "Exception refs", "Status"], True, lines)
    ws, stat = s.ws, {x["tn"]: x for x in r["entries"]}
    for t in r["_txns"]:
        x = stat[t.tn]
        fill = FILL.get(x["status"])
        for ln in t.lines:
            vals = [t.date, f"{t.series} {t.number}", t.tn, x["origin"], t.creator, t.nature, "Manual" if t.manual else "System", ln.code, ln.name,
                    ln.gl if ln.gl != ln.code else "", ln.dr or None, ln.cr or None, ln.remarks, ", ".join(t.refs), x["status"]]
            for k, v in enumerate(vals, 1):
                if v is None or v == "":
                    if fill:
                        ws.cell(s.r, k).fill = fill
                    continue
                c = put(ws, s.r, k, v)
                if k in (11, 12):
                    c.number_format = MONEY
                elif k == 1:
                    c.number_format = "yyyy-mm-dd"
                if fill:
                    c.fill = fill
            s.r += 1
    s.row(["Total"] + [""] * 9 + [ok["debit"], ok["credit"]], {11: MONEY, 12: MONEY}, BAND, True)
    ws.freeze_panes = "C5"

    s = Sheet(wb, "9 Scope and UAE Points", "Assumptions, standards coverage and UAE regulatory points", sub, [26, 58, 76, 60])
    s.title("UAE regulatory points", "Reported separately. These are not IFRS breaches.")
    s.head(["Area", "Point", "JE No.", "Action"])
    for x in r["regulatory"]:
        s.row([x["area"], x["point"], x["je"], x["action"]])
    s.title("Standards coverage")
    s.head(["Standard", "Area", "What was and was not tested", "Findings that cite it"])
    for x in r["standards"]:
        s.row([x["standard"], x["scope"], x["coverage"], x["findings"]])
    s.title("Assumptions")
    for a in r["assumptions"]:
        s.text("• " + a, 4)
    return _bytes(wb)


def _bytes(wb: Workbook) -> bytes:
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()
