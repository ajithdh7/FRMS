import io

import openpyxl

from .conftest import JV, TB
from .test_api import up

BASE = "/api/entities/AAA/je-review"
NC = "NON-COMPLIANT"
ADD = {"code": "2201010199", "name": "Service Revenue", "l4_code": "22010101"}
HEAD = JV.splitlines()[0]


def ready(client, jv=JV, tb=TB):
    up(client, "tb", tb, "AAA")
    up(client, "jv", jv, "AAA")
    client.post("/api/level-master/accounts", json=ADD)


def get(client, month, **kw):
    r = client.get(BASE, params={"year": 2025, "month": month, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def test_integrity_failure_stops_the_review(client):
    ready(client, JV.rsplit("\n", 2)[0] + "\n")  # April's entry loses its credit line
    r = get(client, 4)
    assert r["stopped"] and "exceptions" not in r
    failed = {c["test"] for c in r["integrity"]["checks"] if c["result"] == "Fail"}
    assert {"Total debits = total credits", "Each entry balances"} <= failed
    on = get(client, 4, proceed=True)
    assert not on["stopped"] and on["summary"]["rating"] == "Critical"
    assert on["assumptions"][0].startswith("The data integrity step failed")


def test_every_entry_gets_one_nature_and_totals_agree(client):
    ready(client)
    r = get(client, 2)
    assert not r["stopped"]
    rows = {x["nature"]: x for x in r["natures"]["rows"]}
    assert rows["Revenue"]["count"] == 1 and rows["Revenue"]["value"] == 1000
    assert sum(x["count"] for x in rows.values()) == r["integrity"]["entries"] == 1
    assert sum(x["value"] for x in rows.values()) == r["integrity"]["debit"]
    assert get(client, 4)["natures"]["rows"][3]["count"] == 1  # salaries paid: payroll


def test_missing_narration_is_unclear_and_optional_columns_are_read(client):
    ready(client)
    r = get(client, 2, trivial=1)
    assert r["natures"]["material"][0]["purpose"] == "purpose unclear"
    assert any("remarks" in c["detail"] for c in r["integrity"]["checks"])
    lines = [HEAD + ",Remarks,Document Date,Currency"] + [ln + ",Progress invoice 4,2025-02-09,AED" for ln in JV.splitlines()[1:]]
    up(client, "jv", "\n".join(lines) + "\n", "AAA")
    r = get(client, 2, trivial=1)
    assert r["natures"]["material"][0]["purpose"] == "Progress invoice 4"
    missing = next(c["detail"] for c in r["integrity"]["checks"] if c["test"].startswith("Fields"))
    assert "remarks" not in missing and "creation date" in missing


def test_reversals_are_paired_and_repeats_are_flagged(client):
    row = "2025-05-{d},JE-2025,{n},JE,{n},tester,{a},x,{dr},{cr},{a}"
    extra = []
    for d, n, dr, cr in (("05", 11, 5000, 0), ("06", 12, 0, 5000), ("07", 13, 7000, 0), ("08", 14, 7000, 0)):
        extra += [row.format(d=d, n=n, a="2302010101", dr=dr, cr=cr), row.format(d=d, n=n, a="2102020101", dr=cr, cr=dr)]
    ready(client, JV + "\n".join(extra) + "\n")
    r = get(client, 5, proceed=True, trivial=1000)
    e = {x["tn"]: x for x in r["entries"]}
    assert e["11"]["nature"] == e["12"]["nature"] == "Reversal/correction"
    assert e["13"]["nature"] == "Payroll"
    dup = next(h for h in r["health"] if h["test"].startswith("Possible duplicate"))
    assert dup["exceptions"] == 1 and dup["value"] == 7000


def test_materiality_placeholders_are_declared_until_given(client):
    ready(client)
    assert len(get(client, 2)["params"]["placeholders"]) == 3
    r = get(client, 2, overall=500, trivial=25, mom_amount=50)
    assert r["params"]["placeholders"] == [] and r["params"]["overall"] == 500
    assert not any("Placeholders" in m["effect"] for m in r["missing_info"])


def test_findings_trace_to_entries_and_corrections_balance(client):
    ready(client)
    r = get(client, 4, overall=100, trivial=5)
    known = {e["tn"] for e in r["entries"]}
    for x in r["exceptions"]:
        assert x["tns"] or x["je"] in ("Missing entry", "Balance", "All entries", "Pattern for the year", "All manual journals"), x["title"]
        assert x["issue"] and x["treatment"] and x["evidence"] and x["standard"]
        assert abs(sum(c["dr"] - c["cr"] for c in x["corrections"])) < .01
    assert all(set(e["refs"]) <= {x["ref"] for x in r["exceptions"]} for e in r["entries"]) and known
    s = r["summary"]["effect"]
    assert abs(s["assets"] - s["liabilities"] - s["equity"]) < .01
    assert r["summary"]["counts"][NC] == sum(x["status"] == NC for x in r["exceptions"])


def test_workbook_has_the_sheets_and_the_full_listing(client):
    ready(client)
    r = client.get(BASE + "/workbook", params={"year": 2025, "month": 2})
    assert r.status_code == 200 and "AAA_JE_Review_2025-02.xlsx" in r.headers["content-disposition"]
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert [s[:1] for s in wb.sheetnames] == list("123456789")
    head = [c.value for c in wb["3 IFRS Exceptions"][4]]
    assert head == ["Ref", "JE No.", "Date", "Entity", "GL accounts", "Dr", "Cr", "Narration", "Issue", "Standard and paragraph", "Status", "Risk",
                    "Profit impact", "Recommended treatment", "Evidence required"]
    listing = list(wb["8 JE Listing"].iter_rows(min_row=5, values_only=True))
    assert len(listing) == 3 and listing[-1][10] == listing[-1][11] == 1000


def test_periods_entry_and_unknown_month(client):
    ready(client)
    assert client.get(BASE + "/periods").json()[0] == {"year": 2025, "month": 4}
    e = client.get(BASE + "/entries/2", params={"year": 2025, "month": 2}).json()
    assert [ln["code"] for ln in e["lines"]] == ["2002020101", "2201010101"]
    assert client.get(BASE, params={"year": 2025, "month": 9}).status_code == 404
    client.cookies.clear()
    assert client.get(BASE, params={"year": 2025, "month": 2}).status_code == 401


def test_columns_are_added_to_an_older_database(tmp_path):
    from sqlalchemy import create_engine, inspect, text

    from app.db import Base, add_missing_columns
    eng = create_engine(f"sqlite:///{tmp_path}/old.db")
    Base.metadata.create_all(eng)
    with eng.begin() as con:
        con.execute(text("ALTER TABLE jv_line DROP COLUMN remarks"))
    assert add_missing_columns(eng) == ["jv_line.remarks"]
    assert add_missing_columns(eng) == [] and "remarks" in {c["name"] for c in inspect(eng).get_columns("jv_line")}
