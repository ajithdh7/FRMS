"""Steps 3 and 4: health tests, IFRS checks, proposed corrections, missing entries and queries.

Each finding names the entries (or the missing entry) it rests on and carries one status:
NON-COMPLIANT only where the data itself shows the breach, POTENTIAL where documents are needed, CONTROL otherwise.
"""
import re
from collections import defaultdict
from statistics import mean

from .accounts import COST, PL
from .engine import TYPES, Data, Txn, creators

NC, PO, CO = "NON-COMPLIANT", "POTENTIAL NON-COMPLIANCE", "CONTROL / QUALITY ISSUE"
RANK = {CO: 1, PO: 2, NC: 3}
RISK = {"High": 0, "Medium": 1, "Low": 2}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
CT_RATE, CT_BAND = 0.09, 375_000.0       # UAE Federal Decree-Law 47 of 2022: 9% above AED 375,000
CT_FIRST_YEAR = 2024                     # first calendar financial year starting on or after 1 June 2023
NQ = "Not quantifiable"


def aed(v: float) -> str:
    return f"AED {v:,.2f}" if .005 <= abs(v) < 1000 else f"AED {v + 0.0:,.0f}"


class Findings:
    def __init__(self, d: Data):
        self.d, self.items = d, []

    def add(self, *, txns: list[Txn] | None = None, where: str = "", title: str, issue: str, standard: str, status: str, risk: str,
            profit=0.0, profit_note: str = "", treatment: str, evidence: str, dr: float | None = None, cr: float | None = None,
            accounts: str = "", alternatives: str = "", corrections: list | None = None, query: str = "", other_txns: list[Txn] | None = None):
        """txns are entries of the month; other_txns are entries of earlier months that the finding also relies on."""
        txns = txns or []
        every = sorted(txns + (other_txns or []), key=lambda t: -t.total)  # largest first, so the short list names what matters
        amount = sum(t.total for t in every)
        said = sorted({ln.remarks for t in every for ln in t.lines if ln.remarks.strip()})
        self.items.append({
            "txns": txns, "title": title, "je": where or ", ".join(t.label for t in every[:6]) + (f" +{len(every) - 6} more" if len(every) > 6 else ""),
            "tns": [t.tn for t in every],
            "date": max((t.date for t in every), default=self.period_end()).isoformat(),
            "entity": self.d.L.entity.code, "accounts": accounts or (f"Dr {every[0].side(True, 3)} | Cr {every[0].side(False, 3)}" if every else ""),
            "dr": round(amount if dr is None else dr, 2), "cr": round(amount if cr is None else cr, 2),
            "narration": "; ".join(said[:2]) if said else ("" if self.d.has_narration else "Not in the export"),
            "issue": issue, "standard": standard, "status": status, "risk": risk,
            "profit": None if profit is None else round(profit, 2), "profit_note": profit_note, "treatment": treatment,
            "evidence": evidence, "alternatives": alternatives, "corrections": sorted(corrections or [], key=lambda c: c["dr"] == 0), "query": query})

    def period_end(self):
        import calendar
        from datetime import date
        p = self.d.p
        return date(p.year, p.month, calendar.monthrange(p.year, p.month)[1])


def cor(code: str, name: str, dr: float, cr: float, narration: str, reversing: str = "N", basis: str = "Supported by the data") -> dict:
    return {"code": code, "name": name, "dr": round(dr, 2), "cr": round(cr, 2), "narration": narration, "reversing": reversing, "basis": basis}


COND = "Only if the evidence confirms it"


def live(ts):
    """Entries that are not cancelled out by an exact reversal."""
    return [t for t in ts if not t.mirror]


def main_credit(t: Txn) -> str | None:
    """The account that takes most of an entry's credit, used to recognise a journal that recurs every month."""
    return min(t.net, key=lambda c: t.net[c], default=None)


def entries(n: int, what: str = "") -> str:
    return f"{n:,} {what + ' ' if what else ''}{'entry' if n == 1 else 'entries'}"


# ---------- IFRS and accounting findings ----------
def corporate_tax(d: Data, F: Findings):
    if d.p.year < CT_FIRST_YEAR or d.p.month != 12:
        return
    acc = d.acc
    charge = sum(d.ytd(c) for c in acc.codes("income_tax"))
    pbt = -sum(d.ytd(c) for c in d.all_codes() if acc.cat(c) in PL and acc.cat(c) != "income_tax")
    exp = next(iter(acc.codes("income_tax")), None)
    prov = next((c for c in acc.codes("tax_pay") if re.search("corporate", acc.name(c), re.I)), None)
    if not exp or not prov:
        return
    ever = sum(abs(a) for c in acc.codes("income_tax") for a, _ in d.L.tb.get(c, {}).values())
    bal = d.closing(prov)
    if bal > d.p.trivial and abs(charge) < 1 and ever < 1:
        paid = [t for t in d.year_txns if t.net.get(prov, 0) > 0]
        F.add(other_txns=[t for t in paid if t not in d.txns], txns=[t for t in paid if t in d.txns], title="Corporate tax was paid but never charged",
              accounts=f"Dr {prov} {acc.name(prov)}", dr=bal, cr=0,
              issue=f"{aed(bal)} was paid to {acc.name(prov)} and nothing has ever been charged to {exp} {acc.name(exp)}, in this or any earlier year. "
                    f"The liability therefore shows a debit balance and an expense is missing. Working back at 9% above AED 375,000, the payment implies taxable income of about "
                    f"{aed(bal / CT_RATE + CT_BAND)}, which is in line with an earlier year rather than {d.p.year}.",
              standard="IAS 12.12 and 12.58; IAS 8.42 if the earlier year's statements were issued without the charge", status=NC, risk="High" if bal >= d.p.overall else "Medium",
              profit=0.0, profit_note=f"Nil on {d.p.year} if it belongs to the earlier year (opening equity falls by {aed(bal)}); otherwise a {d.p.year} expense",
              treatment="Charge the tax to the year it relates to. If that year's audited statements omitted it and it is material, restate the comparatives; if not, charge it this year.",
              alternatives=f"A material error in issued statements is restated through retained earnings (IAS 8.42). If the earlier year was audited with the charge and only the ledger missed it, post the audit adjustment. An immaterial error goes through {d.p.year} profit or loss.",
              evidence="Corporate tax return and FTA payment receipt; the audited statements of the earlier year; tax group registration, if any",
              corrections=[cor(next((c for c in d.L.h.acc if re.search("retained earnings", acc.name(c), re.I)), "2103010105"), "Retained Earnings A/c", bal, 0, "Corporate tax of the earlier year not charged when incurred"),
                           cor(prov, acc.name(prov), 0, bal, "Clear the debit balance left by the tax payment")],
              query=f"Which tax period does the {aed(bal)} payment settle, and was the charge in that year's audited statements?")
    if pbt > CT_BAND and abs(charge) < 1:
        tax = (pbt - CT_BAND) * CT_RATE
        F.add(where="Missing entry", title=f"No corporate tax charge for {d.p.year}", accounts=f"{exp} {acc.name(exp)} | {prov} {acc.name(prov)}", dr=0, cr=0,
              issue=f"Profit before tax for {d.p.year} is {aed(pbt)} in the ledger and no current tax has been recognised at the year end. At 9% above AED 375,000 the charge would be about {aed(tax)} before any tax adjustments.",
              standard="IAS 12.12, 12.46 and 12.58", status=NC if bal > d.p.trivial else PO, risk="High" if tax >= d.p.overall else "Medium", profit=-tax,
              profit_note="Estimate: accounting profit used as taxable income",
              treatment="Accrue current tax on the computed taxable income, then assess deferred tax on temporary differences (depreciation, unpaid provisions, expected credit losses).",
              alternatives="The amount changes with exempt income, disallowed costs, interest limitation, transfer pricing adjustments, free zone status or a tax group. A tax group changes who pays, not whether this entity recognises tax.",
              evidence="Draft tax computation; tax registration and group status; transfer pricing file for related-party sales and recharges",
              corrections=[cor(exp, acc.name(exp), tax, 0, f"Current tax for {d.p.year}, estimate on accounting profit"), cor(prov, acc.name(prov), 0, tax, f"Current tax payable for {d.p.year}")],
              query=f"Has the {d.p.year} corporate tax computation been prepared, and is the entity in a tax group?")


def related_party_receivable(d: Data, F: Findings):
    acc = d.acc
    for party in sorted({acc.party(c) for c in d.all_codes() if acc.cat(c) == "rp_rec"}):
        codes = [c for c in d.all_codes() if acc.cat(c) == "rp_rec" and acc.party(c) == party]
        bal, op = sum(d.closing(c) for c in codes), sum(d.L.tb_b(c, d.p.year - 1) for c in codes)
        if bal < d.p.overall:
            continue
        cash = sum(-sum(t.net.get(c, 0) for c in codes) for t in d.year_txns if t.date.month <= d.p.month
                   and sum(t.net.get(c, 0) for c in codes) < 0 and (t.cats.get("bank", 0) > 0 or t.cats.get("cheque_clearing", 0) > 0))
        billed = sum(sum(t.net.get(c, 0) for c in codes) for t in d.year_txns if t.date.month <= d.p.month and t.jtype in ("IN", "CN"))
        if cash > .25 * (op + max(billed, 0)):
            continue
        assets = sum(d.closing(c) for c in d.all_codes() if acc.side(c) == "asset")
        ts = [t for t in d.txns if any(t.net.get(c) for c in codes)]
        rev = -sum(d.ytd(c) for c in d.all_codes() if acc.cat(c) == "revenue")
        F.add(txns=live(ts), where="" if live(ts) else "Balance", title=f"{party}: {aed(bal)} receivable, almost nothing collected",
              accounts="; ".join(f"{c} {acc.name(c)}" for c in codes if abs(d.closing(c)) > 1), dr=bal, cr=0,
              issue=f"The balance stood at {aed(op)} at the start of the year and is now {aed(bal)}, {bal / assets:.0%} of total assets. "
                    + (f"Invoices of {aed(billed)} were raised on it this year" + (f" ({billed / rev:.0%} of revenue)" if rev > 0 else "") + ", and " if billed > 0 else "This year ")
                    + (f"{aed(cash)}" if cash > 0 else "nothing") + " was received in cash or cheques. No loss allowance is recorded, and it is presented as current.",
              standard="IFRS 9.5.5.1 (5.5.3 or 5.5.15 for measurement); " + ("IFRS 15.9(e); " if billed > 0 else "") + "IAS 1.66; IAS 24.18", status=PO, risk="High" if bal >= 5 * d.p.overall else "Medium", profit=None,
              profit_note=f"{NQ}: needs the debtor's ability to pay. For scale only, each 1% of loss is {aed(bal * .01)}",
              treatment="Measure an expected credit loss on the balance, " + ("confirm that collection was probable when each sale was recognised, " if billed > 0 else "") + "and present as non-current any part not expected to be settled within the operating cycle or 12 months.",
              alternatives="Trade balances from contract revenue take the lifetime (simplified) approach; loan-like funding takes the 12-month or lifetime approach by credit risk. A legally enforceable set-off agreement with intention to settle net would allow net presentation (IAS 32.42).",
              evidence="Signed balance confirmation; ageing by invoice; repayment plan or cash flow forecast of the related party; any parent guarantee; set-off agreement; receipts after the period end",
              query=f"Why has {party} not settled, what is the repayment plan, and is there a set-off agreement within the group?")


def ecl(d: Data, F: Findings):
    acc = d.acc
    allow = acc.codes("ecl")
    ever = sum(abs(a) + abs(b) for c in allow for a, b in d.L.tb.get(c, {}).values()) + sum(abs(v) for c in allow for v in d.monthly(c))
    trade = d.bal_cat("trade_rec") + d.bal_cat("retention") + d.bal_cat("contract_asset") + d.bal_cat("cheque_clearing")
    if trade < d.p.overall or ever > 1:
        return
    F.add(where="Missing entry", title="No expected credit loss allowance has ever been recorded", dr=0, cr=0,
          accounts="; ".join(f"{c} {acc.name(c)}" for c in allow[:2]),
          issue=f"Trade debtors, retentions, uncleared cheques and contract assets total {aed(trade)}, and the allowance accounts have had no posting in any year loaded. A nil allowance needs a documented calculation.",
          standard="IFRS 9.5.5.15; IFRS 15.107", status=PO, risk="High" if trade >= 5 * d.p.overall else "Medium", profit=None,
          profit_note=f"{NQ}: needs the ageing and loss history. For scale only, each 1% of loss is {aed(trade * .01)}",
          treatment="Prepare a provision matrix by ageing band, adjusted for forward-looking information, and record lifetime expected losses including on retentions and contract assets.",
          evidence="AR ageing by due date; write-off history; retention due dates; receipts after the period end; credit insurance or guarantees",
          query="Is there an expected credit loss calculation? If the allowance is nil, what supports that?")


def leases(d: Data, F: Findings):
    acc = d.acc
    if any(abs(d.closing(c)) > 1 or abs(d.ytd(c)) > 1 for c in acc.codes("rou", "lease_liab")):
        return
    rent = [c for c in d.all_codes() if acc.cat(c) == "rent" and not re.search("repair", acc.name(c), re.I)]
    ytd = sum(d.ytd(c) for c in rent)
    prep = [c for c in d.all_codes() if acc.cat(c) == "prepaid" and re.search("rent", acc.name(c), re.I)]
    if ytd < d.p.trivial:
        return
    ts = [t for t in live(d.txns) if any(t.net.get(c, 0) > 0 for c in rent)]
    F.add(txns=ts, where="" if ts else "Balance", title="Rent is expensed directly; no lease is on the balance sheet",
          accounts="; ".join(f"{c} {acc.name(c)}" for c in rent + prep if abs(d.ytd(c)) > 1),
          dr=sum(max(d.move(c), 0) for c in rent), cr=0,
          issue=f"Accommodation and factory rent of {aed(ytd)} has been charged this year ({aed(sum(d.move(c) for c in rent))} this month) and {aed(sum(d.closing(c) for c in prep))} sits in prepaid rent, "
                "while the right-of-use asset and lease liability accounts are nil. Unless an exemption applies, these leases belong on the balance sheet.",
          standard="IFRS 16.22 and 16.26; exemptions in IFRS 16.5 to 16.8", status=PO, risk="High" if ytd >= d.p.overall else "Medium", profit=None,
          profit_note=f"{NQ}: needs lease terms and the borrowing rate. Profit usually changes little; assets, liabilities, EBITDA and finance cost change more",
          treatment="Prepare a lease schedule. Capitalise leases over 12 months at the present value of the payments; disclose the short-term lease expense for the rest.",
          alternatives="Expensing is right if each lease is 12 months or less with no purchase option and no renewal that is reasonably certain (IFRS 16.18 to 16.19), or if the landlord can substitute the rooms so that no identified asset exists (IFRS 16.B14). The contract term and renewal history decide it.",
          evidence="Tenancy contracts for labour accommodation, staff flats and the factory; renewal history; who occupies the space and who signed the contract",
          query="Please provide the tenancy contracts and a lease schedule. Is any accommodation leased for more than 12 months, or renewed every year?")


def revenue_pattern(d: Data, F: Findings):
    acc = d.acc
    ca = [c for c in d.all_codes() if acc.cat(c) == "contract_asset"]
    rev = -sum(d.ytd(c) for c in d.all_codes() if acc.cat(c) == "revenue")
    if rev < d.p.overall or not ca:
        return
    months = [i + 1 for i in range(d.p.month) if any(abs(d.monthly(c)[i]) > 1 for c in ca)]
    liab = [c for c in acc.codes("contract_liab")]
    nil = all(abs(d.closing(c)) < 1 and abs(d.ytd(c)) < 1 for c in liab)
    if len(months) > 2:
        return
    ts = [t for t in d.txns if any(t.net.get(c) for c in ca)]
    F.add(txns=ts, where="" if ts else "Pattern for the year", title="Revenue follows invoicing, with progress measured at most once a year",
          accounts="; ".join(f"{c} {acc.name(c)}" for c in ca),
          issue=f"Revenue for the year to date is {aed(rev)}, posted by sales invoice. The contract asset moved in {'only ' + str(len(months)) + ' month' if months else 'no month'} of the year"
                + (f" ({', '.join(MONTHS[m - 1] for m in months)}), closing at {aed(sum(d.closing(c) for c in ca))}" if months else "")
                + (". Customer advances and contract liabilities have never been used" if nil else "") + ". For contracts satisfied over time, revenue must follow progress and not billing.",
          standard="IFRS 15.31 to 15.35, 15.39 to 15.45 and 15.105 to 15.106", status=PO, risk="High", profit=None, profit_note=f"{NQ}: needs project cost to complete and contract values",
          treatment="For each open project, decide whether control passes over time or on delivery, then recognise revenue on that basis monthly and present advances billed ahead of work as contract liabilities.",
          alternatives="Over time if the unit has no alternative use and there is an enforceable right to payment for work done, or if the work is on the customer's site (IFRS 15.35). Otherwise at a point in time, normally on delivery or handover (IFRS 15.38), in which case cost of units not yet delivered should be in inventory, not expensed.",
          evidence="Contracts; project status report with cost to date, cost to complete and billing; delivery and handover notes; list of advances and variations",
          query="Which contracts are recognised over time and which on delivery? Please share the project status report behind the unbilled revenue entry.")


def year_end_documents(d: Data, F: Findings):
    """Documents dated in the period but numbered in next year's series."""
    late = [t for t in d.txns if t.after_year_end]
    if not late:
        return
    seq = f"(SAP numbers transactions in order of creation, and every sales, purchase and cash document from #{d.cutover} on carries a {d.p.year + 1} number)"
    rev = [t for t in late if t.jtype in ("IN", "CN") and t.total >= d.p.trivial and not t.mirror]
    for t in rev:
        v = -t.cats.get("revenue", 0)
        rp = [c for c in t.net if d.acc.cat(c) in ("rp_rec",)] or [ln for ln in t.lines if re.search("fabtech", ln.name, re.I) and ln.dr]
        debtor = next((ln for ln in t.lines if ln.dr), None)
        month_rev = -sum(d.move(c) for c in d.all_codes() if d.acc.cat(c) == "revenue")
        settled = [x for x in d.txns if x is not t and x.jtype == "RC" and any(ln.gl == debtor.gl and abs(ln.cr - debtor.dr) < .01 for ln in x.lines)] if debtor else []
        # reverse the debtor where the balance now sits, not where the invoice first put it
        moved = settled[0] if settled and not settled[0].cats.get("bank") and not settled[0].cats.get("cheque_clearing") else None
        now = max(moved.net, key=lambda c: moved.net[c]) if moved else None
        where_now = lambda ln: (now, d.acc.name(now)) if now and ln is debtor else (ln.code, ln.name)  # noqa: E731
        F.add(txns=[t], title=f"Sales invoice of {aed(v)} raised after the year end and dated {t.date:%d %b %Y}", dr=t.total, cr=t.total,
              issue=f"This invoice{' to a related party' if rp else ''} was created after the year end {seq} but posted to {t.date:%d %B}. It is {v / month_rev:.0%} of the month's revenue."
                    + (f" It was then moved to {now} {d.acc.name(now)} by {moved.label}, with no cash." if moved else ""),
              standard="IFRS 15.31 and 15.38; IAS 1.27; IAS 10.8 and 10.10", status=PO, risk="High" if v >= d.p.overall else "Medium", profit=-v,
              profit_note="Maximum: revenue reversed if control had not passed by the period end. Any related cost would reverse with it",
              treatment="Keep it in the period only if the units were delivered, or the work was performed, by the period end. Otherwise reverse it and record it next year.",
              alternatives="Late invoicing of work finished before the year end is correct accrual accounting. The delivery or progress date decides it, not the invoice date.",
              evidence="Signed delivery note, handover or progress certificate dated on or before the period end; the contract; the related party's matching cost entry",
              corrections=[cor(*where_now(ln), ln.cr, ln.dr, f"Reverse {t.label} if the work was done after the year end", "Y", COND) for ln in t.lines],
              query=f"What was delivered under {t.label}, and when? Please attach the signed delivery or progress certificate.")
    rest = [t for t in late if t not in rev]
    by = defaultdict(lambda: [0, 0.0])
    for t in rest:
        by[t.jtype][0] += 1
        by[t.jtype][1] += t.total
    top = "; ".join(f"{TYPES.get(k, k).lower()} {n}, {aed(v)}" for k, (n, v) in sorted(by.items(), key=lambda x: -x[1][1])[:4])
    if rest:
        F.add(txns=rest, title=f"{entries(len(rest), 'other')} created after the year end and dated in the month", accounts="Various; filter sheet 8 by this reference",
              issue=f"These entries were posted back into the month after the year had ended {seq}: {top}. Closing entries are normal, but the volume means the month was open for a long time and needs an approved closing log.",
              standard="Not an IFRS breach; supports IAS 1.27 cut-off", status=CO, risk="Medium", profit_note="Nil by itself",
              treatment="Set a closing calendar, lock the period in SAP after close, and approve late entries by name and reason.", evidence="SAP creation date and time for each entry; approval of post-close entries",
              query="When was the period locked in SAP, and who approved the entries posted after that date?")
    back = [t for t in d.year_txns if t.after_year_end and t.date.month < d.p.month]
    if back:
        eff = -sum(v for t in back for c, v in t.cats.items() if c in PL)
        F.add(other_txns=back, title=f"{entries(len(back))} posted into earlier months after the year end", accounts="Various",
              issue=f"Entries worth {aed(sum(t.total for t in back))} were created after the year end and dated in {MONTHS[min(t.date.month for t in back) - 1]} to {MONTHS[max(t.date.month for t in back) - 1]}, so months already reported have changed. Their combined profit went {'down' if eff < 0 else 'up'} by {aed(abs(eff))}.",
              standard="Not an IFRS breach; interim figures already issued would fall under IAS 8.42", status=CO, risk="High" if sum(t.total for t in back) >= d.p.overall else "Medium",
              profit_note="Nil for the year; moves profit between months", treatment="Close each month in SAP and post later corrections in the open month.",
              evidence="SAP change log and creation dates; management accounts already issued for those months",
              query="Why were earlier months reopened after the year end, and were the management accounts for those months reissued?")


def back_dated(d: Data, F: Findings):
    ts = [t for t in live(d.txns) if t.lag is not None and t.lag > 7 and t.total >= d.p.trivial]
    if ts:
        F.add(txns=ts, title="Entries dated well before they were entered", issue=f"{len(ts)} entries above the trivial threshold carry a transaction number that belongs with entries dated {min(t.lag for t in ts)} to {max(t.lag for t in ts)} days later, which points to back-dating. The creation date is not in the export, so this is an indicator.",
              standard="Not an IFRS breach; supports IAS 1.27 cut-off", status=CO, risk="Low", profit_note="Nil within the same month", treatment="Enter documents within a set number of days; require approval for back-dated posting.",
              evidence="SAP creation date; supporting document date", query="Why were these entries entered late?")


def cheques_to_related_party(d: Data, F: Findings):
    ts = [t for t in live(d.txns) if t.cats.get("cheque_clearing", 0) < 0 and t.cats.get("rp_pay", 0) + t.cats.get("rp_rec", 0) > 0
          and not t.cats.get("bank") and t.total >= d.p.trivial / 5]
    tot = sum(t.total for t in ts)
    if tot < d.p.overall:
        return
    late = sum(t.after_year_end for t in ts)
    party = max({d.acc.party(c) for t in ts for c, v in t.net.items() if v > 0 and d.acc.cat(c).startswith("rp")}, key=len)
    last = all(t.date == F.period_end() for t in ts)
    F.add(txns=ts, title=f"Customer cheques of {aed(tot)} offset against {party}", issue=f"{len(ts)} deposits moved customer cheques out of cheque clearing straight against the balance owed to {party}, with no bank entry"
          + (", all on the last day of the period" if last else "") + ((". All of them were" if late == len(ts) else f". {late} of them were") + " created after the year end" if late else "") + ". If any cheque was post-dated or uncleared at the period end, the receivable and the related-party liability were both removed too early.",
          standard="IFRS 9.3.2.3 to 3.2.6 (receivable) and 3.3.1 (liability); IAS 7.43; IAS 24.18", status=PO, risk="High", profit=0.0, profit_note="Nil; receivables and related-party payables may both be understated",
          treatment="Reinstate any cheque not cleared or legally endorsed to the related party by the period end. Disclose the arrangement as a related-party and non-cash transaction.",
          alternatives="Derecognition is right if the cheques were endorsed without recourse, or cleared in the related party's bank account by the period end. If the entity must make good a returned cheque, the receivable stays.",
          evidence="Cheque list with due dates; related party's bank statement showing clearance; endorsement or assignment agreement; balance confirmation",
          query=f"Were these cheques due and cleared by the period end, and in whose bank account? Please send the cheque register and {party}'s bank statement.")


def bank_by_journal(d: Data, F: Findings):
    for t in live(d.txns):
        if t.manual and t.cats.get("bank", 0) >= d.p.trivial and t.cats.get("rp_pay", 0) + t.cats.get("rp_rec", 0) < 0:
            v = t.cats["bank"]
            F.add(txns=[t], title=f"{aed(v)} added to bank by manual journal", issue=f"A manual journal on {t.date:%d %B} increased {t.side(True, 1)} against {t.side(False, 1)}, not through an incoming payment"
                  + (". It was created after the year end" if t.after_year_end else "") + ". Cash at the period end needs bank evidence.",
                  standard="IAS 7.6 to 7.7; IAS 1.54(i); IAS 24.18", status=PO, risk="High" if v >= d.p.overall else "Medium", profit=0.0,
                  profit_note="Nil; bank and the related-party balance may both be misstated", treatment="If the money had not been received, reverse the entry and show the amount due from the related party.",
                  alternatives="It is a valid entry if it corrects the interim account for a payment already on the bank statement, or for a cheque that was cancelled.",
                  evidence="Bank statement for the period end and the following month; bank reconciliation; transfer advice; related party's matching entry",
                  corrections=[cor(ln.code, ln.name, ln.cr, ln.dr, f"Reverse {t.label} if the funds were not received by the period end", "N", COND) for ln in t.lines],
                  query=f"What does {t.label} represent, and on which date did the bank statement show the money?")


def catch_up(d: Data, F: Findings):
    """Cost journals that put several months' charge into one."""
    if d.p.month < 3:
        return
    acc = d.acc
    for t in live(d.txns):
        if not t.manual or t.nature in ("Provision", "Tax/VAT"):
            continue
        hits, extra = [], []
        for c, v in t.net.items():
            if acc.cat(c) not in COST - {"income_tax", "fx"} or v < d.p.trivial / 5:
                continue
            past = d.monthly(c)[:d.p.month - 1]
            avg = mean(past)
            if v >= 3 * max(avg, 0) and v - max(avg, 0) >= d.p.trivial / 5:
                last = next((i for i in range(d.p.month - 1, 0, -1) if past[i - 1] >= .5 * v), 0)
                hits.append((c, v, avg, d.p.month - last))
            elif avg > 0 and v >= d.p.trivial and d.move(c) >= 1.5 * avg and abs(v - (d.move(c) - avg)) <= .15 * v \
                    and not any(x.manual and x.net.get(c, 0) > 0 and main_credit(x) == main_credit(t) for x in d.prior):
                extra.append((c, v, avg))
        amt = sum(h[1] for h in hits)
        if amt < d.p.trivial:
            for c, v, avg in extra[:1]:
                F.add(txns=[t], title=f"{acc.name(c)}: {aed(v)} on top of the usual monthly charge", issue=f"The account averages {aed(avg)} a month and reached {aed(d.move(c))}; this journal explains the rise." + (" It was created after the year end." if t.after_year_end else "") + " It may be a recharge for earlier months, a bonus, or a repeat of payroll already posted.",
                      standard="IAS 1.27; IAS 19.11", status=CO, risk="Medium", profit=None, profit_note=f"Up to {aed(v)} if it repeats cost already posted; nil if valid", treatment="Agree to payroll by employee and month before accepting it.",
                      evidence="Payroll register; recharge note and the related party's matching entry", query=f"What does {t.label} cover, and is any of it already in the regular payroll journals?")
            continue
        c, v, avg, gap = max(hits, key=lambda h: h[1])
        gap = min(gap, d.p.month)
        excess = amt - amt / gap if gap > 1 else 0
        gross = [x for x in d.year_txns if x.date.month < d.p.month and x.net.get(c, 0) and x.manual]
        gin, gout = sum(max(x.net[c], 0) for x in gross), -sum(min(x.net[c], 0) for x in gross)
        F.add(txns=[t], title=f"{acc.name(c)}: {aed(v)} charged in one month", dr=amt, cr=amt,
              issue=f"The account averaged {aed(avg)} a month before this entry and last had a charge of similar size "
                    + (f"{gap} months ago" if gap < d.p.month else "in no earlier month of the year") + ", so the entry appears to cover several months."
                    + (f" Earlier in the year {aed(gin)} was charged and {aed(gout)} reversed on the same account." if gout > .5 * v else "")
                    + (" It was created after the year end." if t.after_year_end else ""),
              standard="IAS 1.27 (accrual basis) for the monthly accounts", status=CO, risk="High" if amt >= d.p.overall else "Medium", profit=0.0,
              profit_note=f"Nil for the year if all of it relates to {d.p.year}. The month's cost is overstated by about {aed(excess)} if it covers {gap} months evenly",
              treatment="Accrue or amortise the cost monthly. Move any part that belongs to an earlier year to that year if material.",
              evidence="Calculation by month and employee, project or policy; supplier or intercompany invoice" + ("; the other entity's confirmation of the same amount" if any(acc.cat(x).startswith("rp") for x in t.net) else ""),
              query=f"Which months does {t.label} cover, and does any of it relate to a previous year?")


def provisions(d: Data, F: Findings, missing: list):
    acc = d.acc
    codes = [c for c in d.all_codes() if acc.cat(c) == "provision" and abs(d.closing(c)) > 1]
    if not codes:
        return
    months = sorted({t.date.month for t in d.year_txns if t.manual and not t.mirror and t.cats.get("provision", 0) < -1 and t.cats.get("staff_cost", 0) > 1})
    gaps = [m for m in range(1, d.p.month + 1) if m not in months]
    ts = [t for t in live(d.txns) if t.nature == "Provision"]
    names = "; ".join(f"{c} {acc.name(c)}" for c in codes)
    if gaps:
        missing.append({"entry": "Leave salary, leave travel and end-of-service provision", "account": names, "expected": ", ".join(MONTHS[m - 1] for m in gaps) + f" {d.p.year}",
                        "last": MONTHS[months[-1] - 1] if months else "None", "amount": None,
                        "why": "The group's arrangement is monthly provision, but no provision journal was posted in these months. Not quantifiable without the headcount working", "standard": "IAS 19.11 and 19.13"})
        F.add(txns=ts, where="" if ts else "Missing entry", title="Staff provisions are not posted every month", accounts=names, dr=sum(t.total for t in ts), cr=sum(t.total for t in ts),
              issue=f"Provision journals were posted in {', '.join(MONTHS[m - 1] for m in months) or 'no month'} only. Leave salary and leave travel are meant to be provided monthly.",
              standard="IAS 19.11 and 19.13; IAS 1.27", status=CO, risk="Medium", profit=0.0, profit_note="Nil for the year if the journals cover every month; monthly results are misstated",
              treatment="Post the provision monthly from a headcount-based working.", evidence="Provision working by employee; payroll master", query="Why is the leave provision not posted monthly, and does this journal cover the whole quarter?")
    eosb = [c for c in codes if re.search("eosb|gratuity|service", acc.name(c), re.I)]
    v = -sum(d.closing(c) for c in eosb)
    if v >= d.p.trivial:
        use = [t for t in ts if any(t.net.get(c) for c in eosb)]
        F.add(txns=use, where="" if use else "Balance", title="End-of-service benefit: measurement basis not shown", accounts="; ".join(f"{c} {acc.name(c)}" for c in eosb), dr=0, cr=-sum(t.net.get(c, 0) for t in use for c in eosb),
              issue=f"The end-of-service liability is {aed(v)}. The journals show no actuarial gain or loss and no interest cost, which suggests a simple 'as if everyone left today' calculation.",
              standard="IAS 19.67 to 19.68 and 19.120", status=PO, risk="Medium" if v < d.p.overall else "High", profit=None, profit_note=f"{NQ}: needs employee data, salary growth and discount rate",
              treatment="Measure with the projected unit credit method, using an actuary or a documented simplified calculation.", alternatives="The statutory calculation can be used in practice if it is shown not to differ materially from the projected unit credit result.",
              evidence="Employee list with joining date and basic salary; latest actuarial report, if any", query="Is the end-of-service liability calculated by an actuary or on the statutory formula?")


def wrong_side(d: Data, F: Findings) -> list[dict]:
    acc, out = d.acc, []
    for c in d.all_codes():
        cat, side, b = acc.cat(c), acc.side(c), d.closing(c)
        contra = cat in ("acc_dep", "ecl")
        bad = (side == "asset" and not contra and b < -1) or (side == "liability" and cat not in ("vat", "bank") and b > 1)
        if side == "pl" and cat in PL:
            v = d.ytd(c)
            sales_return = "return" in acc.name(c).lower()
            bad = (cat == "revenue" and not sales_return and v > 1) or (cat in COST - {"fx"} and v < -1)
            b = v
        if bad:
            out.append({"code": c, "name": acc.name(c), "side": side, "balance": round(b, 2)})
            if cat == "tax_pay" or side == "pl" or abs(b) < d.p.trivial / 5:
                continue
            ts = live([t for t in d.txns if t.net.get(c)])
            pair = None
            if cat == "rp_pay":
                pair = "2002" + c[4:]
            elif cat == "rp_rec":
                pair = "2102" + c[4:]
            fix = []
            if pair and pair in d.L.h.acc:
                fix = [cor(pair, acc.name(pair), max(b, 0), max(-b, 0), "Present the balance on its own side"), cor(c, acc.name(c), max(-b, 0), max(b, 0), "Clear the wrong-side balance")]
            sizeable = abs(b) >= d.p.overall
            sib = d.closing(pair) if pair else 0
            F.add(txns=ts, where="" if ts else "Balance", title=f"{acc.name(c)}: {'debit' if b > 0 else 'credit'} balance of {aed(abs(b))} in {'liabilities' if side == 'liability' else 'assets'}",
                  accounts=f"{c} {acc.name(c)}", dr=max(b, 0), cr=max(-b, 0),
                  issue=f"This {side} account closes with a {'debit' if b > 0 else 'credit'} balance, so {'an asset is netted inside liabilities' if b > 0 else 'a liability is netted inside assets'}."
                        + (f" The same party also has {aed(abs(sib))} in {acc.name(pair)} ({pair})." if pair and abs(sib) > 1 else ""),
                  standard="IAS 1.32 (offsetting) and 1.54; IAS 32.42", status=NC if sizeable else CO, risk="High" if sizeable else "Low", profit=0.0, profit_note="Nil; total assets and total liabilities are both understated" if b > 0 or side == "asset" else "Nil",
                  treatment="Reclassify to the matching receivable or payable account of the same party, then reconcile and agree the balance with them.",
                  alternatives="If there is a legal right of set-off and intention to settle net, show one net balance, on the side where it falls. If the year-end statements already reclassify it, this is a ledger correction only.",
                  evidence="Party statement and signed confirmation; analysis of the entries that created the balance", corrections=fix,
                  query=f"What created the {'debit' if b > 0 else 'credit'} balance on {c} {acc.name(c)}?")
    return out


def payroll_route(d: Data, F: Findings):
    """Payroll is said to be settled through the parent's Non-Trade account; find it in the Trade account."""
    acc = d.acc
    fil = [c for c in d.L.h.acc if acc.cat(c) == "rp_pay" and re.search("fabtech international", acc.name(c), re.I)]
    trade, non = next((c for c in fil if "non" not in acc.name(c).lower()), None), next((c for c in fil if "non" in acc.name(c).lower()), None)
    if not trade or not non:
        return
    ts = [t for t in live(d.txns) if t.net.get(trade) and (t.nature == "Payroll" or t.cats.get("staff_cost", 0) > 0) and not t.cats.get("finance_cost")]
    v = -sum(t.net[trade] for t in ts)
    if abs(v) < d.p.trivial / 5:
        return
    F.add(txns=ts, title="Payroll settled through the parent's Trade account, not Non-Trade", accounts=f"{trade} {acc.name(trade)} | {non} {acc.name(non)}", dr=max(-v, 0), cr=max(v, 0),
          issue=f"The group's arrangement is to settle payroll through the Non-Trade account of Fabtech International. In this month {len(ts)} payroll entries worth {aed(v)} net went to the Trade account instead; the Non-Trade account moved by {aed(d.move(non))}.",
          standard="Not an IFRS breach; affects the IAS 24.18 split of balances by nature", status=CO, risk="Medium", profit=0.0, profit_note="Nil; reclassification within related-party payables",
          treatment="Move payroll funding to the Non-Trade account and correct the SAP payment template.", evidence="Payroll funding advice; parent's statement split by trade and non-trade",
          corrections=[cor(trade, acc.name(trade), max(v, 0), max(-v, 0), "Payroll funding posted to Trade"), cor(non, acc.name(non), max(-v, 0), max(v, 0), "Payroll funding moved to Non-Trade")],
          query="Should payroll funding from Fabtech International sit in the Non-Trade account? Is the whole Trade balance trading in nature?")


def bank_facilities(d: Data, F: Findings):
    acc = d.acc
    cost = [c for c in d.all_codes() if acc.cat(c) == "finance_cost" and re.search("trust receipt|bills disc", acc.name(c), re.I) and d.ytd(c) > 1]
    debt = d.bal_cat("borrowing")
    ytd = sum(d.ytd(c) for c in cost)
    if ytd < d.p.trivial or abs(debt) > 1:
        return
    ts = [t for t in live(d.txns) if t.manual and any(t.net.get(c, 0) > 0 for c in cost)]
    rp = sorted({acc.party(c) for t in ts for c, v in t.net.items() if v < 0 and acc.cat(c) == "rp_pay"})
    F.add(txns=ts, where="" if ts else "Balance", title="Interest on trust receipts and discounted bills, but no borrowing recorded", accounts="; ".join(f"{c} {acc.name(c)}" for c in cost), dr=sum(d.move(c) for c in cost), cr=sum(d.move(c) for c in cost),
          issue=f"Interest of {aed(ytd)} has been charged this year ({aed(sum(d.move(c) for c in cost))} this month) while trust receipts, bills payable and loans are nil"
                + (f". The cost is recharged by {', '.join(rp)}" if rp else "") + ". Either the facility belongs to the related party and its balance is a funding loan, or a borrowing is missing.",
          standard="IFRS 9.3.2.6 (discounted bills) and 3.1.1; IAS 1.54(m); IAS 24.18; IAS 7.17 and 7.44A", status=PO, risk="Medium", profit=0.0, profit_note="Nil if interest is complete; borrowings and trade receivables may be understated, or intercompany payables misdescribed",
          treatment="Record discounted bills with recourse as borrowings and keep the receivable. Present interest-bearing amounts owed to the related party as financing, not trade.",
          alternatives="If bills are discounted without recourse the receivable is derecognised. If the related party is the borrower, this entity owes the related party and not the bank.",
          evidence="Facility letters; list of open trust receipts and discounted bills at the period end; recourse terms; intercompany funding agreement and rate",
          query="Who is the legal borrower for the trust receipts and discounted bills, and what is outstanding at the period end?")


def revenue_journals(d: Data, F: Findings):
    for t in live(d.txns):
        if t.manual and t.cats.get("revenue", 0) > 1 and not t.cats.get("contract_asset") and not t.cats.get("contract_liab"):
            v = t.cats["revenue"]
            same = [x for x in d.year_txns if x is not t and x.jtype in ("CN", "IN") and any(abs(abs(n) - v) < .01 for n in x.net.values())]
            F.add(txns=[t], title=f"Revenue reduced by manual journal, {aed(v)}", issue=f"A manual journal debits revenue and credits {t.side(False, 1)}, instead of using an A/R credit memo."
                  + (f" Documents for the same amount exist earlier in the year ({', '.join(x.label for x in same[:2])}), so it may repeat or restore one of them." if same else ""),
                  standard="IFRS 15.47 and 15.87 if it is a price change; otherwise a control point", status=CO, risk="Low" if v < d.p.trivial else "Medium", profit=0.0, profit_note=f"{aed(v)} if the reduction is not valid",
                  treatment="Issue sales reductions by credit memo linked to the invoice.", evidence="Credit note, customer agreement and approval", query=f"What does {t.label} correct, and why was a credit memo not used?")


def other_accounts(d: Data, F: Findings):
    """Accruals that outlive the month they were made for."""
    acc = d.acc
    for c in d.all_codes():
        if acc.cat(c) != "accrual" or -d.closing(c) < d.p.trivial or "payroll" in acc.name(c).lower():
            continue
        new = -sum(t.net.get(c, 0) for t in live(d.txns) if t.manual and t.net.get(c, 0) < 0)
        old = -d.closing(c) - new
        if old < d.p.trivial or not new:
            continue
        prev = [t for t in d.prior if t.manual and t.net.get(c, 0) < 0 and not t.mirror]
        exact = abs(sum(-t.net[c] for t in prev) - old) < 1
        F.add(txns=[t for t in live(d.txns) if t.manual and t.net.get(c, 0) < 0], other_txns=prev if exact else [], title=f"{acc.name(c)}: {aed(old)} of earlier accruals still open", accounts=f"{c} {acc.name(c)}", dr=0, cr=old,
              issue=f"The account closes at {aed(-d.closing(c))}: this month's accrual of {aed(new)} plus {aed(old)} from before" + (f", which is exactly the {MONTHS[d.p.month - 2]} accrual" if exact else "") + ". Either the supplier has not billed yet or the bill was expensed without clearing the accrual.",
              standard="IAS 37.11 (accruals) and IFRS 9.3.3.1 (derecognition of the liability)", status=CO, risk="Medium", profit=None, profit_note=f"Up to {aed(old)} of cost recorded twice, if the bill was also expensed",
              treatment="Match the accrual to supplier invoices and release what has already been billed.", evidence="Supplier statements and timesheets; invoices posted after the accrual", query=f"Has the {aed(old)} been invoiced? If so, where was the invoice posted?")


def expected(d: Data, missing: list):
    """Costs that ran every month until now, or that were here last year and have stopped."""
    acc, m = d.acc, d.p.month
    for c in d.all_codes():
        cat = acc.cat(c)
        if cat not in COST - {"fx", "income_tax"}:
            continue
        a = d.monthly(c)[:m]
        prev = a[max(0, m - 7):m - 1]
        if m > 3 and abs(a[-1]) < 1 and a[m - 2] > 1 and sum(v > 1 for v in prev) >= 3:
            missing.append({"entry": f"{acc.name(c)}: no charge this month", "account": f"{c} {acc.name(c)}", "expected": f"{MONTHS[m - 1]} {d.p.year}", "last": MONTHS[m - 2], "amount": round(mean([v for v in prev if v > 1]), 2),
                            "why": f"Charged in {sum(v > 1 for v in prev)} of the previous {len(prev)} months. Amount shown is their average", "standard": "IAS 1.27"})
        elif cat == "rent" and m > 2 and "repair" not in acc.name(c).lower() and sum(a) > d.p.trivial and abs(a[-1]) < 1:
            last = max(i + 1 for i, v in enumerate(a) if v > 1)
            missing.append({"entry": f"{acc.name(c)}: no charge since {MONTHS[last - 1]}", "account": f"{c} {acc.name(c)}", "expected": f"{MONTHS[last]} to {MONTHS[m - 1]} {d.p.year}" if last < m - 1 else f"{MONTHS[m - 1]} {d.p.year}", "last": MONTHS[last - 1], "amount": None,
                            "why": f"{aed(sum(a))} was charged up to {MONTHS[last - 1]}. Not quantifiable without the contract: confirm whether the lease ended or a renewal was not recorded", "standard": "IFRS 16.6 or 16.22"})
        elif m == 12 and abs(sum(a)) < 1 and d.L.tb_a(c, d.p.year - 1) >= d.p.trivial:
            missing.append({"entry": f"{acc.name(c)}: nothing charged all year", "account": f"{c} {acc.name(c)}", "expected": f"Year {d.p.year}", "last": f"Year {d.p.year - 1}", "amount": round(d.L.tb_a(c, d.p.year - 1), 2),
                            "why": f"Amount shown is the {d.p.year - 1} charge. Confirm the cost stopped, moved to another account or was not accrued", "standard": "IAS 19.19" if "bonus" in acc.name(c).lower() else "IAS 1.27"})
    pre = [c for c in d.all_codes() if acc.cat(c) == "prepaid" and d.opening(c) > d.p.trivial and "rent" not in acc.name(c).lower()]
    for c in pre:
        quiet = [i + 1 for i in range(max(0, m - 4), m) if d.monthly(c)[i] > -1]
        if quiet:
            missing.append({"entry": f"{acc.name(c)}: no amortisation", "account": f"{c} {acc.name(c)}", "expected": ", ".join(MONTHS[i - 1] for i in quiet) + f" {d.p.year}", "last": "", "amount": None,
                            "why": f"The prepayment stood at {aed(d.opening(c))} before this month but was not released in these months", "standard": "IAS 1.27"})


# ---------- health tests ----------
def health(d: Data, F: Findings, wrong: list, missing: list) -> tuple[list[dict], list[dict]]:
    acc, p, ts = d.acc, d.p, d.txns
    rows = []

    def row(test, tested, exc, value, conclusion):
        rows.append({"test": test, "tested": tested, "exceptions": exc, "value": None if value is None else round(value, 2), "conclusion": conclusion})

    man = [t for t in ts if t.manual]
    tot = sum(t.total for t in ts) or 1

    odd = [t for t in live(ts) if (t.cats.get("revenue", 0) > 1 and t.jtype != "CN" and not t.cats.get("contract_asset"))
           or (t.jtype == "JE" and not t.cats.get("prepaid") and sum(v for c, v in t.cats.items() if c in COST) < -1 and any(v > 1 for c, v in t.cats.items() if acc_side(c) == "asset"))
           or (t.jtype in ("PS", "RC") and any(abs(v) > 1 for c, v in t.cats.items() if c in {"staff_cost", "rent", "project_cost", "material", "revenue"}))]
    row("Unusual account combinations (Dr revenue, Dr asset / Cr expense, cost paid without an invoice)", len(ts), len(odd), sum(t.total for t in odd),
        "None found" if not odd else "Review: " + ", ".join(t.label for t in sorted(odd, key=lambda t: -t.total)[:5]))
    row("Wrong-side balances at the period end", len(d.all_codes()), len(wrong), sum(abs(w["balance"]) for w in wrong),
        "None found" if not wrong else "; ".join(f"{w['code']} {w['name']} {w['balance']:,.0f}" for w in sorted(wrong, key=lambda w: -abs(w["balance"]))[:4]))
    late = [t for t in ts if t.after_year_end]
    row("Created after the year end, dated in the month", len(ts), len(late), sum(t.total for t in late), f"{sum(t.total for t in late) / tot:.0%} of the month's value. Inferred from the change to next year's document numbers" if late else
        ("None found" if d.cutover else "Not testable: no creation date in the export, and the numbering does not show a change of year"))
    lag = [t for t in ts if t.lag is not None and t.lag > 7]
    row("Dated more than 7 days before entry (by transaction number)", len(ts) - len(late), len(lag), sum(t.total for t in lag), "Indicator only; confirm with SAP creation dates" if lag else "None found")
    rev = [t for t in ts if t.mirror]
    row("Entries exactly reversed, in this month or against last month", len(ts), len(rev), sum(t.total for t in rev), f"{sum(t.manual for t in rev)} are manual journals. Rework of this size points to entries posted before review" if rev else "None found")
    dups = [g for g in d.repeats if g[0].jtype in ("PU", "PS", "IN", "RC", "JE", "DP") and g[0].total >= 1000]
    n = sum(len(g) - 1 for g in dups)
    row("Possible duplicate entries (same type, accounts and amounts, not reversed)", sum(t.jtype in ("PU", "PS", "IN", "RC", "JE", "DP") for t in ts), n, sum(g[0].total * (len(g) - 1) for g in dups),
        "None found" if not dups else "Largest: " + "; ".join(" and ".join(t.label for t in g[:3]) + f" at {g[0].total:,.2f}" for g in sorted(dups, key=lambda g: -g[0].total)[:3]))
    rnd = [t for t in ts if t.total >= max(p.trivial / 5, 10000) and abs(t.total % 1000) < .005]
    row("Round-sum amounts (whole thousands)", sum(t.total >= max(p.trivial / 5, 10000) for t in ts), len(rnd), sum(t.total for t in rnd), "Ask for support for the largest: " + ", ".join(t.label for t in sorted(rnd, key=lambda t: -t.total)[:3]) if rnd else "None found")
    blank = [t for t in ts if not any(len(ln.remarks.strip()) > 3 for ln in t.lines)]
    row("Blank or vague narration", len(ts), len(blank), sum(t.total for t in blank), "Pass" if not blank else "The export has no narration field, so no entry's purpose can be confirmed from it" if not d.has_narration else "Entries without a usable narration")
    we = [t for t in ts if t.date.weekday() >= 5]
    row("Weekend postings (Saturday and Sunday)", len(ts), len(we), sum(t.total for t in we), (f"{sum(t.manual for t in we)} are manual journals; ask why" if any(t.manual for t in we) else "None are manual journals, so a six-day working week can explain them") if we else "None found")
    end = [t for t in ts if t.date == F.period_end()]
    row("Posted on the last day of the month", len(ts), len(end), sum(t.total for t in end), f"{sum(t.total for t in end) / tot:.0%} of value and {len(end) / len(ts):.0%} of entries on one day")
    clr = [c for c in d.all_codes() if acc.cat(c) in ("grni", "fa_clearing", "cheque_clearing", "opening_offset") or re.search("suspense|clearing", acc.name(c), re.I)]
    stuck = [c for c in clr if abs(d.closing(c)) > 1]
    row("Suspense, clearing and goods-received-not-invoiced accounts", len(clr), len(stuck), sum(abs(d.closing(c)) for c in stuck), "All cleared" if not stuck else "Open: " + "; ".join(f"{c} {acc.name(c)} {d.closing(c):,.0f}" for c in stuck))
    row("Recurring entries missing", len([c for c in d.all_codes() if acc.cat(c) in COST]), len(missing), None, "None found" if not missing else "Listed under Missing entries")
    dep = [c for c in d.all_codes() if acc.cat(c) == "depreciation" and abs(d.ytd(c)) > 1]
    skipped = [c for c in dep if d.move(c) < 1]
    row("Depreciation charged for every asset class", len(dep), len(skipped), sum(d.move(c) for c in dep), "Charged this month for every class in use" if not skipped else "No charge for " + ", ".join(acc.name(c) for c in skipped))
    known = [c for t in ts for c in t.net if c not in d.L.h.acc]
    row("Accounts not in the Level Master", len({c for t in ts for c in t.net}), len(set(known)), None, "Every account is mapped" if not known else "Add: " + ", ".join(sorted(set(known))[:6]))
    rp = [t for t in ts if t.jtype in ("IN", "PU", "RC", "PS") and any(re.search("fabtech", ln.name, re.I) and acc.cat(ln.code) in ("trade_rec", "trade_pay") for ln in t.lines)]
    row("Related parties posted to ordinary debtor or creditor accounts", len(ts), len(rp), sum(t.total for t in rp), "None found" if not rp else "Reclassify and disclose under IAS 24: " + ", ".join(sorted({ln.name for t in rp for ln in t.lines if re.search("fabtech", ln.name, re.I) and acc.cat(ln.code) in ("trade_rec", "trade_pay")})[:3]))
    row("Wrong GL, entity, project or cost centre", len(ts), None, None, "Not testable for project and cost centre: the export has neither field" if "project / cost centre" in d.missing_fields else "Project field present; compare with the project master")

    moves = []
    for c in sorted({c for c in d.all_codes()}):
        a, b = d.move(c), d.monthly(c)[p.month - 2] if p.month > 1 else d.monthly(c, p.year - 1)[11]
        diff = a - b
        pct = abs(diff) / abs(b) * 100 if abs(b) > 1 else None
        if abs(diff) > p.mom_amount and (pct is None or pct > p.mom_pct):
            moves.append({"code": c, "name": acc.name(c), "this": round(a, 2), "last": round(b, 2), "diff": round(diff, 2), "pct": None if pct is None else round(diff / abs(b) * 100, 1)})
    moves.sort(key=lambda x: -abs(x["diff"]))
    row(f"Month-on-month movement above {p.mom_pct:g}% and AED {p.mom_amount:,.0f}", len(d.all_codes()), len(moves), sum(abs(x["diff"]) for x in moves), "Listed below; the largest need an explanation" if moves else "None found")

    who = creators(ts)
    mix = [u for u, k in who.items() if k["JE"] and (k["IN"] or k["PU"]) and (k["RC"] or k["PS"] or k["DP"])]
    row("One user posting invoices, payments and journals", len(who), len(mix), sum(t.total for t in ts if t.creator in mix), "Duties are not separated for: " + ", ".join(sorted(mix)) if mix else "None found")
    if mix:
        sel = [t for t in man if t.creator in mix and t.total >= p.trivial]
        F.add(txns=sel, where="" if sel else "All manual journals", title="The same users post invoices, payments and journals", accounts="Various", issue=f"{', '.join(sorted(mix))} each posted invoices, receipts or payments, and manual journals this month. The export shows no approver, so review of these entries cannot be seen.",
              standard="Not an IFRS breach; internal control over financial reporting", status=CO, risk="Medium", profit_note="Nil by itself", treatment="Separate invoicing, cash and journal rights in SAP, or have a second person approve every manual journal.",
              evidence="SAP authorisation matrix; journal approval records", query="Who approves manual journals, and where is that recorded?")
    if dups:
        big = [g for g in dups if g[0].total >= p.trivial / 5]
        if big:
            F.add(txns=[t for g in big for t in g], title="Possible duplicate entries", accounts="Various; see each entry", dr=sum(g[0].total * (len(g) - 1) for g in big), cr=sum(g[0].total * (len(g) - 1) for g in big),
                  issue=f"{len(big)} groups of entries have the same type, accounts and amounts and have not been reversed. Instalment cheques or repeat orders can explain them.", standard="Not an IFRS breach unless confirmed", status=CO, risk="Medium", profit=None, profit_note=f"{NQ}: needs the documents behind each pair",
                  treatment="Compare document references; reverse any confirmed duplicate.", evidence="Supplier invoice numbers, cheque numbers and goods receipts for each pair", query="Are the listed pairs separate transactions? Please send the document numbers.")
    rework = [t for t in rev if t.manual and t.total >= p.trivial / 5]
    if len(rework) > 2:
        F.add(txns=rework, title="Journals posted, reversed and posted again", accounts="Various; see each entry", issue=f"{len(rework)} manual journals worth {aed(sum(t.total for t in rework))} were exactly reversed. The final position is right, but the working was not agreed before posting.",
              standard="Not an IFRS breach", status=CO, risk="Low", profit_note="Nil; the entries cancel out", treatment="Use SAP draft journals and approve before posting.", evidence="Approved final working for the entry that remains", query="Which version of each reworked journal is final?")
    if not d.has_narration:
        F.add(where="All entries", txns=[], title="The JV export has no narration", accounts="All", dr=sum(t.total for t in ts), cr=sum(t.total for t in ts), issue=f"None of the {len(ts):,} entries has remarks in the export, so their business purpose is unclear from the data alone.", standard="Not an IFRS breach; supports IAS 1.15 and audit trail",
              status=CO, risk="Medium", profit_note="Nil by itself", treatment="Add Remarks, Document Date, Creation Date, Currency and Project to the SAP query and upload again. The review picks them up by itself.", evidence="Revised SAP export", query="Can the SAP query be re-run with remarks, document date, creation date, currency and project?")
    return rows, moves


def acc_side(cat: str) -> str:
    return "asset" if cat in {"fixed_asset", "fa_clearing", "inventory", "trade_rec", "deposit", "supplier_adv", "prepaid", "other_rec", "contract_asset", "rp_rec", "retention", "bank"} else "other"


# ---------- scope ----------
def missing_information(d: Data) -> list[dict]:
    y = d.p.year
    out = []
    if d.missing_fields:
        out.append({"item": "JV export fields: " + ", ".join(d.missing_fields), "effect": "Purpose, back-dating, currency and project coding cannot be confirmed from the data"})
    out += [{"item": "Monthly trial balance", "effect": "The month is proved only through the annual TB" if d.p.month == 12 else "Closing balances are derived from last year's TB plus the JV and are not proved"},
            {"item": "Project status report (contract value, cost to date, cost to complete, billing, advances, retention)", "effect": "Revenue, contract balances and onerous contracts cannot be concluded"},
            {"item": "AR ageing and intercompany confirmations", "effect": "Expected credit losses and related-party balances cannot be measured"},
            {"item": "Lease contracts and schedule", "effect": "Lease capitalisation cannot be measured"},
            {"item": "Corporate tax computation and group status", "effect": "The tax charge can only be estimated"},
            {"item": "Provision and accrual workings, fixed asset register, bank statements and reconciliations", "effect": "Staff benefits, accruals, depreciation rates and cash cannot be agreed to source"}]
    if d.p.month == 12:
        out.append({"item": f"January {y + 1} entries", "effect": "Reversals and settlements after the year end cannot be traced"})
    if d.p.placeholders:
        out.append({"item": "Your " + "; ".join(d.p.placeholders), "effect": "Placeholders are used. Risk ratings and the length of the lists change with them"})
    return out


def standards(d: Data, items: list) -> list[dict]:
    y = d.p.year
    pres = "IFRS 18" if y >= 2027 else "IAS 1"
    hit = lambda s: sum(bool(re.search(re.escape(s) + r"(?!\d)", i["standard"])) for i in items)  # noqa: E731  (IAS 1 is not IAS 12)
    fx = "currency" in d.missing_fields
    rows = [
        (pres, "Accrual basis, offsetting, classification", "Tested on balances and posting pattern"),
        ("IFRS 15", "Timing and measurement of revenue", "Tested on pattern and cut-off only. Progress, variations and retentions need the project status report"),
        ("IAS 2", "Inventory cost, net realisable value, free-issue material", "Not concluded: needs stock ageing, selling prices and a list of customer-owned material"),
        ("IAS 16 / 38 / 23", "Capitalisation, depreciation, borrowing costs", "Depreciation run tested for completeness. Useful lives and capital-or-expense need the asset register and invoices"),
        ("IFRS 16", "Leases", "Tested for unrecorded leases. Measurement needs contracts"),
        ("IAS 19", "Staff benefits", "Tested for completeness. Measurement needs employee data"),
        ("IAS 37", "Provisions, onerous contracts, warranties", "No warranty or contract-loss provision is recorded. Not concluded: needs contract terms and project forecasts"),
        ("IFRS 9", "Credit losses, derecognition, borrowings", "Tested for presence and pattern. Measurement needs ageing and agreements"),
        ("IAS 21", "Foreign currency", "Not testable: the export has no currency field" if fx else "Currency field present; closing-rate test needs period-end rates"),
        ("IAS 12", "Current and deferred tax", "Current tax tested against ledger profit" if d.p.month == 12 else "Tested at the year end only. Deferred tax needs the tax computation"),
        ("IAS 24 / IFRS 10", "Related parties and consolidation", "Related-party balances identified. Mismatches with the other entities and unrealised profit need their ledgers"),
        ("IAS 8 / IAS 10", "Errors and events after the period", "Late entries identified by document number. Later events need next year's data"),
        ("IAS 7", "Cash and restricted cash", "Manual entries to bank tested. Guarantee margins need bank confirmations"),
        ("IAS 36", "Impairment indicators", "Not concluded: needs forecasts. The unsettled related-party receivable is covered under IFRS 9")]
    return [{"standard": s, "scope": a, "coverage": c, "findings": sum(hit(x if x.startswith("I") else "IAS " + x) for x in s.split(" / "))} for s, a, c in rows]


def regulatory(d: Data) -> list[dict]:
    acc, ts, out = d.acc, d.txns, []
    novat = [t for t in ts if t.jtype == "IN" and not t.mirror and -t.cats.get("revenue", 0) > 1 and abs(t.cats.get("vat", 0)) < .005]
    if novat:
        out.append({"area": "UAE VAT", "point": f"{len(novat)} sales invoices worth {aed(sum(t.total for t in novat))} carry no output VAT", "je": ", ".join(t.label for t in novat[:6]),
                    "action": "Confirm that each customer is in the same VAT group, or that the supply is zero-rated or outside the scope. Otherwise 5% VAT is due"})
    setl = [t for t in live(ts) if t.jtype == "JE" and t.nature == "Tax/VAT" and t.total >= d.p.trivial]
    for t in setl:
        party = [acc.party(c) for c in t.net if acc.cat(c).startswith("rp")]
        out.append({"area": "UAE VAT", "point": f"VAT accounts of {aed(t.total)} were closed" + (f" against {party[0]}" if party else ""), "je": t.label, "action": "Agree to the filed VAT return" + (" and to the VAT group registration" if party else "")})
    out.append({"area": "UAE VAT", "point": f"VAT accounts close at {aed(round(sum(d.closing(c) for c in acc.codes('vat')), 2))} net", "je": "Balance", "action": "Agree to the VAT return for the period"})
    if d.p.year >= CT_FIRST_YEAR:
        out.append({"area": "UAE corporate tax", "point": "Related-party sales, subcontracting, interest and payroll recharges are significant", "je": "Listed under IFRS exceptions", "action": "Keep transfer pricing documentation. The return and payment are due 9 months after the year end"})
    return out


# ---------- everything ----------
def run(d: Data, step1: dict) -> dict:
    F, missing = Findings(d), []
    corporate_tax(d, F)
    related_party_receivable(d, F)
    year_end_documents(d, F)
    cheques_to_related_party(d, F)
    bank_by_journal(d, F)
    ecl(d, F)
    leases(d, F)
    revenue_pattern(d, F)
    wrong = wrong_side(d, F)
    bank_facilities(d, F)
    catch_up(d, F)
    provisions(d, F, missing)
    payroll_route(d, F)
    other_accounts(d, F)
    revenue_journals(d, F)
    back_dated(d, F)
    expected(d, missing)
    tests, moves = health(d, F, wrong, missing)

    items = sorted(F.items, key=lambda i: (-RANK[i["status"]], RISK[i["risk"]], -max(i["dr"], i["cr"], abs(i["profit"] or 0))))
    status: dict[str, str] = {}
    for n, i in enumerate(items, 1):
        i["ref"] = f"E{n:02d}"
        for t in i.pop("txns"):
            t.refs.append(i["ref"])
            if RANK[i["status"]] > RANK.get(status.get(t.tn, ""), 0):
                status[t.tn] = i["status"]
        for c in i["corrections"]:
            c["ref"] = i["ref"]
    corrections = [c for i in items for c in i["corrections"]]
    firm = effect(d, [c for c in corrections if c["basis"] != COND])
    cond = effect(d, [c for c in corrections if c["basis"] == COND])
    queries = [{"no": n, "ref": i["ref"], "priority": i["risk"], "query": i["query"], "needed": i["evidence"]} for n, i in enumerate((i for i in items if i["query"]), 1)]

    nc = [i for i in items if i["status"] == NC]
    po = [i for i in items if i["status"] == PO]
    hit = [i for i in nc if i["risk"] == "High"]
    rating = "Critical" if hit or step1["failed"] else "Needs Attention" if nc or po else "Healthy"
    why = []
    if step1["failed"]:
        why.append("The data integrity step failed, so every figure below is provisional.")
    if hit:
        why.append(f"{len(hit)} breaches shown by the data itself are above overall materiality of {aed(d.p.overall)}: " + "; ".join(i["title"] for i in hit[:3]) + ".")
    elif nc:
        why.append(f"{len(nc)} breaches are shown by the data, below overall materiality.")
    if po:
        why.append(f"{len(po)} further points could be breaches and need documents, {sum(i['risk'] == 'High' for i in po)} of them high risk.")
    why.append(f"The ledger itself {'does not hold together' if step1['failed'] else 'is arithmetically sound: debits equal credits and every entry balances'}.")
    profit = lambda ms: -sum(d.monthly(c)[k] for c in d.all_codes() if d.acc.side(c) == "pl" for k in ms)  # noqa: E731
    pm = d.p.month
    return {"exceptions": items, "corrections": corrections, "health": tests, "movements": moves[:60], "missing": missing, "queries": queries,
            "standards": standards(d, items), "regulatory": regulatory(d), "entry_status": status,
            "summary": {"rating": rating, "reasons": why, "counts": {NC: len(nc), PO: len(po), CO: len(items) - len(nc) - len(po)},
                        "top": [i["ref"] for i in sorted(items, key=lambda i: (RISK[i["risk"]], -RANK[i["status"]], -max(i["dr"], abs(i["profit"] or 0))))[:10]],
                        "effect": firm, "effect_conditional": cond, "profit_month": round(profit([pm - 1]), 2), "profit_ytd": round(profit(range(pm)), 2)},
            "assumptions": assumptions(d)}


def effect(d: Data, cs: list[dict]) -> dict:
    e = {"profit": 0.0, "assets": 0.0, "liabilities": 0.0, "equity": 0.0}
    for c in cs:
        v, side = c["dr"] - c["cr"], d.acc.side(c["code"])
        if side == "asset":
            e["assets"] += v
        elif side == "liability":
            e["liabilities"] -= v
        elif side == "equity":
            e["equity"] -= v
        else:
            e["profit"] -= v
    e["equity"] += e["profit"]
    return {k: round(v, 2) for k, v in e.items()}


def assumptions(d: Data) -> list[str]:
    p = d.p
    out = [f"Period {MONTHS[p.month - 1]} {p.year}; financial year end 31 December; functional currency {d.L.entity.currency}.",
           "Framework: full IFRS Accounting Standards effective for the period. IFRS 18 replaces IAS 1 for years beginning on or after 1 January 2027." if p.year < 2027 else "Framework: full IFRS Accounting Standards, with IFRS 18 for presentation.",
           f"Overall materiality AED {p.overall:,.0f}; clearly trivial below AED {p.trivial:,.0f}; movement threshold {p.mom_pct:g}% and AED {p.mom_amount:,.0f}."
           + (" Placeholders set by FRMS, not by you: " + "; ".join(p.placeholders) + "." if p.placeholders else ""),
           "Manual entries are SAP type JE outside the automatic series. Everything else counts as system-generated.",
           "Entry value is the total of its debit side. Values by nature include reversals.",
           "SAP transaction numbers are taken to follow the order of creation, because the export has no creation date.",
           "Balance sheet sides follow the Level Master, where bank interim accounts sit in current liabilities.",
           "Proposed corrections are proposals only and are not posted. Amounts marked as estimates need the document named."]
    if p.proceed:
        out.insert(0, "The data integrity step failed and the review was continued at the user's request.")
    return out
