"""What each Level Master account is, for the purposes of the journal entry review.

Categories follow the shared Level Master codes, with the account name deciding the few accounts
(goods received not invoiced, cheque clearing, VAT, corporate tax) that share a group with others.
"""
import re

from ..hierarchy import Hierarchy

PREFIX = [  # longest prefix wins
    ("20010102", "acc_dep"), ("20010103", "fa_clearing"), ("200101", "fixed_asset"), ("2001", "investment"),
    ("200201", "inventory"), ("20020201", "trade_rec"), ("20020202", "deposit"), ("20020203", "supplier_adv"),
    ("20020204", "prepaid"), ("20020205", "other_rec"), ("20020206", "tax_rec"), ("200203", "contract_asset"),
    ("200204", "rp_rec"), ("20020504", "bank"), ("200205", "bank"),
    ("210101", "head_office"), ("210102", "borrowing"), ("210103", "provision"),
    ("210201", "borrowing"), ("21020201", "trade_pay"), ("21020202", "provision"), ("21020203", "accrual"),
    ("21020204", "other_pay"), ("21020205", "tax_pay"), ("210203", "contract_liab"), ("210204", "rp_pay"),
    ("210205", "opening_offset"), ("2103", "equity"),
    ("2201", "revenue"), ("2202", "other_income"), ("2301", "material"), ("230201", "staff_cost"), ("230301", "staff_cost"),
    ("230202", "rent"), ("230203", "depreciation"), ("230302", "depreciation"), ("230204", "project_cost"),
    ("230402", "bank_charge"), ("2304", "finance_cost"), ("2303", "overhead"), ("2305", "other_income"), ("2306", "other_income"),
]
PREFIX.sort(key=lambda p: -len(p[0]))
NAMED = [  # (category it applies to, pattern in the account name, category it becomes)
    ("other_rec", r"tax", "vat"), ("other_pay", r"tax|vat", "vat"), ("tax_rec", r"vat", "vat"),
    ("trade_pay", r"not invoiced", "grni"), ("trade_rec", r"cheque clearing", "cheque_clearing"),
    ("trade_pay", r"cheque clearing", "cheque_clearing"), ("trade_rec", r"doubtful", "ecl"), ("provision", r"bad debt", "ecl"),
    ("trade_rec", r"retention", "retention"), ("other_pay", r"hired labour|accrued", "accrual"),
    ("other_pay", r"advance from customer", "contract_liab"), ("overhead", r"corporate tax", "income_tax"),
    ("fixed_asset", r"right to use|right.of.use", "rou"), ("borrowing", r"lease", "lease_liab"), ("tax_pay", r"lease", "lease_liab"),
    ("finance_cost", r"exchange|conversion", "fx"), ("bank_charge", r"exchange|conversion", "fx"),
    ("staff_cost", r"accom+odation", "rent"), ("trade_pay", r"retention", "retention"),
]
PL = {"revenue", "other_income", "material", "staff_cost", "rent", "depreciation", "project_cost", "bank_charge", "finance_cost",
      "overhead", "income_tax", "fx"}
COST = PL - {"revenue", "other_income"}


class Accounts:
    def __init__(self, h: Hierarchy):
        self.h = h
        self._cat: dict[str, str] = {}

    def name(self, code: str) -> str:
        a = self.h.acc.get(code)
        return a.n5 if a else "Not in Level Master"

    def cat(self, code: str) -> str:
        if code not in self._cat:
            c = next((v for p, v in PREFIX if code.startswith(p)), "unknown")
            a = self.h.acc.get(code)
            if a:
                n = a.n5.lower()
                c = next((new for old, pat, new in NAMED if old == c and re.search(pat, n)), c)
            self._cat[code] = c
        return self._cat[code]

    def codes(self, *cats: str) -> list[str]:
        return [c for c in self.h.acc if self.cat(c) in cats]

    def side(self, code: str) -> str:
        """Statement side by the Level Master: asset, liability, equity or pl."""
        a = self.h.acc.get(code)
        if not a:
            return "unknown"
        return {"1": "asset", "2": "liability", "3": "equity"}.get(a.c1[:1], "pl")

    def party(self, code: str) -> str:
        a = self.h.acc.get(code)
        return a.n4 if a else code
