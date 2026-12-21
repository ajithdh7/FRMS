import time

from .conftest import JV, TB


class Finished:
    """An upload's final answer: uploads are loaded in the background and polled, like the page does."""
    def __init__(self, c, r):
        self.status_code, self._json = r.status_code, r.json()
        if r.status_code == 200 and "job" in self._json:
            for _ in range(200):
                j = c.get(f"/api/uploads/jobs/{self._json['job']}").json()
                if j["state"] != "running":
                    break
                time.sleep(0.05)
            self.status_code, self._json = (200, j["result"]) if j["state"] == "done" else (400, {"detail": j["error"]})

    def json(self):
        return self._json


def post_upload(c, kind, **kw):
    return Finished(c, c.post(f"/api/uploads/{kind}", **kw))


def up(c, kind, body, entity=None, name=None):
    data = {"entity": entity} if entity else {}
    return post_upload(c, kind, data=data, files={"file": (name or f"{kind}.csv", body, "text/csv")})


def test_upload_requires_legal_entity(client):
    assert up(client, "tb", TB).status_code == 422
    assert up(client, "jv", JV).status_code == 422
    assert up(client, "tb", TB, "ZZZ").status_code == 422


def test_tb_flags_codes_missing_from_level_master(client):
    r = up(client, "tb", TB, "AAA").json()
    assert r["not_in_level_master"] == ["2201010199"]
    rec = client.get("/api/level-master/reconciliation", params={"entity": "AAA", "year": 2025}).json()
    miss = rec["missing"]
    assert [m["code"] for m in miss] == ["2201010199"]
    assert miss[0]["name"] == "Service Revenue"
    assert miss[0]["suggestion"]["l4"] == "22010101"


def test_adding_missing_code_balances_the_balance_sheet_for_every_entity(client):
    up(client, "tb", TB, "AAA"); up(client, "tb", TB, "BBB")
    bs = lambda e: client.get(f"/api/entities/{e}/reports/balance-sheet", params={"year": 2025}).json()["report"]["sections"]  # noqa: E731
    check = lambda e: [s for s in bs(e) if s["type"] == "check"][0]["values"][0]  # noqa: E731
    assert check("AAA") == 100 and check("BBB") == 100  # unmapped revenue is left out, so equity is 100 short
    r = client.post("/api/level-master/accounts", json={"code": "2201010199", "name": "Service Revenue", "l4_code": "22010101"})
    assert r.status_code == 201, r.text
    assert check("AAA") == 0 and check("BBB") == 0
    # duplicate add is refused; removing a manual account works
    assert client.post("/api/level-master/accounts", json={"code": "2201010199", "name": "x", "l4_code": "22010101"}).status_code == 400
    assert client.delete("/api/level-master/accounts/2201010199").status_code == 200
    assert client.delete("/api/level-master/accounts/2201010101").status_code == 400  # uploaded rows cannot be removed one by one


def test_new_level4_group(client):
    r = client.post("/api/level-master/accounts", json={"code": "2201020101", "name": "Other Sales", "new_l4_code": "22010201",
                                                        "new_l4_name": "Other Sales", "l3_code": "220101"})
    assert r.status_code == 201, r.text
    groups = client.get("/api/level-master/groups").json()
    assert any(g["code"] == "22010201" and g["lvl"] == 4 for g in groups)


def test_figures_and_reconciliation(client):
    up(client, "tb", TB, "AAA"); up(client, "jv", JV, "AAA")
    client.post("/api/level-master/accounts", json={"code": "2201010199", "name": "Service Revenue", "l4_code": "22010101"})
    d = client.get("/api/entities/AAA/reports/dashboard", params={"year": 2025}).json()["report"]["figures"]
    assert d["rev"]["cy"] == 1100 and d["gp"]["cy"] == 700 and d["np"]["cy"] == 400
    assert d["ta"]["cy"] == 900 and d["tl"]["cy"] == 400 and d["te"]["cy"] == 500
    rec = client.get("/api/entities/AAA/reports/reconciliation", params={"year": 2025}).json()["report"]
    assert rec["status"] == "Validated", rec
    cf = {r["key"]: r["values"][0] for r in client.get("/api/entities/AAA/reports/cash-flow", params={"year": 2025}).json()["report"]["rows"] if "key" in r}
    assert abs(cf["diff"]) < 0.01
    lines = client.get("/api/entities/AAA/accounts/2002020101/jv-lines", params={"year": 2025}).json()
    assert lines["total"] == 2 and lines["debit"] == 1100


def test_unreconciled_jv_is_an_exception(client):
    up(client, "tb", TB, "AAA"); up(client, "jv", JV.rsplit("\n", 2)[0] + "\n", "AAA")  # drop the last line
    rec = client.get("/api/entities/AAA/reports/reconciliation", params={"year": 2025}).json()["report"]
    assert rec["status"] == "Exceptions"
    assert rec["exception_count"] >= 1


def test_compare_is_side_by_side_never_summed(client):
    up(client, "tb", TB, "AAA"); up(client, "tb", TB, "BBB")
    r = client.get("/api/compare/dashboard", params={"year": 2025}).json()
    assert r["consolidated"] is False
    codes = [e["entity"]["code"] for e in r["entities"]]
    assert {"AAA", "BBB", "FMB", "FEN", "FCO"} <= set(codes)
    assert "total" not in r


def test_sign_in_is_required(client):
    client.post("/api/auth/logout")
    client.cookies.clear()
    assert client.get("/api/meta").status_code == 401
    assert client.post("/api/auth/login", json={"username": "admin", "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "admin", "password": "admin@123"}).status_code == 200
    assert client.get("/api/meta").status_code == 200
    assert client.post("/api/auth/change-password", json={"current_password": "admin@123", "new_password": "short"}).status_code == 400
    assert client.post("/api/auth/change-password", json={"current_password": "admin@123", "new_password": "a-better-one"}).status_code == 200
    client.cookies.clear()
    assert client.post("/api/auth/login", json={"username": "admin", "password": "a-better-one"}).status_code == 200


def test_upload_in_parts_matches_whole_upload(client):
    """Large files go up in parts so proxies with a body limit (HTTP 413) don't refuse them."""
    whole = up(client, "tb", TB, "AAA").json()
    body = TB.encode() if isinstance(TB, str) else TB
    uid = "0123456789abcdef0123456789abcdef"
    mid = len(body) // 2
    assert client.post(f"/api/uploads/parts/{uid}/0", content=body[:mid]).status_code == 200
    assert client.post(f"/api/uploads/parts/{uid}/1", content=body[mid:]).json()["received"] == len(body)
    parts = post_upload(client, "tb", data={"entity": "AAA", "upload_id": uid, "filename": "tb.csv"}).json()
    assert parts["not_in_level_master"] == whole["not_in_level_master"]
    assert {k: v for k, v in parts.items() if k != "upload_id"} == {k: v for k, v in whole.items() if k != "upload_id"}
    # the parts are removed once used, and bad ids are refused
    assert client.post("/api/uploads/tb", data={"entity": "AAA", "upload_id": uid, "filename": "tb.csv"}).status_code == 400
    assert client.post("/api/uploads/parts/../etc/0", content=b"x").status_code in (400, 404)


def test_delete_upload_removes_only_its_own_figures(client):
    tb = up(client, "tb", TB, "AAA").json()
    jv = up(client, "jv", JV, "AAA").json()
    hist = {u["id"]: u for u in client.get("/api/uploads", params={"entity": "AAA"}).json()}
    assert hist[jv["upload_id"]]["live_years"] == [2025]
    # a second TB for the same year replaces the first, which then provides nothing
    tb2 = up(client, "tb", TB, "AAA").json()
    hist = {u["id"]: u for u in client.get("/api/uploads", params={"entity": "AAA"}).json()}
    assert hist[tb["upload_id"]]["live_years"] == [] and hist[tb2["upload_id"]]["live_years"] == [2025]
    r = client.delete(f"/api/uploads/{tb['upload_id']}").json()
    assert r["rows_removed"] == 0
    assert client.get("/api/entities/AAA/reports/income-statement", params={"year": 2025}).status_code == 200

    # deleting the JV clears 2025's JV, so the year no longer reconciles, but the TB stays
    r = client.delete(f"/api/uploads/{jv['upload_id']}").json()
    assert r["rows_removed"] == 10 and r["years_cleared"] == [2025]
    rec = client.get("/api/entities/AAA/reports/reconciliation", params={"year": 2025}).json()
    assert not rec["report"]["loaded"]
    assert client.delete(f"/api/uploads/{jv['upload_id']}").status_code == 404

    r = client.delete(f"/api/uploads/{tb2['upload_id']}").json()
    assert r["rows_removed"] == 8
    ids = {u["id"] for u in client.get("/api/uploads", params={"entity": "AAA"}).json()}
    assert not ids & {tb["upload_id"], tb2["upload_id"], jv["upload_id"]}

    lm = [u for u in client.get("/api/uploads").json() if u["kind"] == "LM"][0]
    assert client.delete(f"/api/uploads/{lm['id']}").status_code == 400


def test_cfo_dashboard(client):
    up(client, "tb", TB, "AAA")
    up(client, "jv", JV, "AAA")
    r = client.get("/api/entities/AAA/reports/cfo", params={"year": 2025, "month": 12}).json()["report"]
    c = r["cy"]
    assert c["rev"] == 1000 and c["np"] == 300 and c["ebitda"] == 300
    assert abs(c["npm"] - .3) < 1e-9 and c["cash_conv"] is not None
    # the profit bridge starts at last year's profit and ends at this year's
    assert r["np_bridge"][0]["value"] == 0 and r["np_bridge"][-1]["value"] == 300
    assert sum(s["value"] for s in r["np_bridge"][1:-1]) == 300
    assert {q["topic"] for q in r["qa"]} >= {"Growth", "Profitability", "Cash", "Liquidity", "Leverage", "Returns", "Data quality"}
    assert all(q["tone"] in ("good", "watch", "bad") for q in r["qa"])
    many = client.get("/api/compare/cfo", params={"year": 2025}).json()
    assert {"AAA", "BBB"} <= {e["entity"]["code"] for e in many["entities"]} and many["consolidated"] is False and "total" not in many
