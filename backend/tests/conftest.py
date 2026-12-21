import os
import tempfile

_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False).name
os.environ["FRMS_DATABASE_URL"] = f"sqlite:///{_db}"
os.environ["FRMS_FIRST_YEAR"] = "2023"
os.environ["FRMS_LAST_YEAR"] = "2025"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

LM = """Level 5 Code,Level 5 Name,Level 4 Code,Level 4 Name,Level 3 Code,Level 3 Name,Level 2 Code,Level 2 Name,Level 1 Code,Level 1 Name
2002050322,Bank AED,20020503,Banks,200205,Cash and Bank,2002,Current Assets,100000000000000,Assets
2002020101,Trade Debtors,20020201,Trade Receivables,200202,Receivables,2002,Current Assets,100000000000000,Assets
2102020101,Trade Creditors,21020201,Trade Payables,210202,Payables,2102,Current Liabilities,200000000000000,Liabilities
2103010101,Share Capital,21030101,Share Capital,210301,Capital,2103,Capital and Reserves,300000000000000,Capital and Reserves
2201010101,Contract Revenue,22010101,Revenue,220101,Revenue,2201,Revenue,400000000000000,Turnover
2301010101,Material Consumed,23010101,Materials Consumed,230101,Materials Consumed,2301,Direct Costs,500000000000000,Cost of Sales
2302010101,Salaries,23020101,Staff Costs,230201,Staff Costs - Direct,2302,Operating Cost,600000000000000,Operating Costs
"""
# 2025: capital 100 cash in, revenue 1000 on credit, materials 400 on credit, salaries 300 paid; 2201010199 is missing from the master
TB = """Account Code,Account Name,Year,Activity,Closing Balance
2002050322,Bank AED,2025,-200,-200
2002020101,Trade Debtors,2025,1100,1100
2102020101,Trade Creditors,2025,-400,-400
2103010101,Share Capital,2025,-100,-100
2201010101,Contract Revenue,2025,-1000,-1000
2201010199,Service Revenue,2025,-100,-100
2301010101,Material Consumed,2025,400,400
2302010101,Salaries,2025,300,300
"""
JV = """Date,Series,Number,Type,Trans. #,Creator,G/L Acct/BP Code,G/L Acct/BP Name,Debit,Credit,MapCode
2025-01-05,JE-2025,1,JE,1,tester,2002050322,Bank AED,100,0,2002050322
2025-01-05,JE-2025,1,JE,1,tester,2103010101,Share Capital,0,100,2103010101
2025-02-10,IN-2025,2,IN,2,tester,C001,Customer,1000,0,2002020101
2025-02-10,IN-2025,2,IN,2,tester,2201010101,Contract Revenue,0,1000,2201010101
2025-03-01,IN-2025,3,IN,3,tester,C001,Customer,100,0,2002020101
2025-03-01,IN-2025,3,IN,3,tester,2201010199,Service Revenue,0,100,2201010199
2025-03-15,PU-2025,4,PU,4,tester,2301010101,Material Consumed,400,0,2301010101
2025-03-15,PU-2025,4,PU,4,tester,V001,Supplier,0,400,2102020101
2025-04-30,PY-2025,5,PS,5,tester,2302010101,Salaries,300,0,2302010101
2025-04-30,PY-2025,5,PS,5,tester,2002050322,Bank AED,0,300,2002050322
"""


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    from app.db import SessionLocal
    from app.models import Entity
    with SessionLocal() as db:
        db.add_all([Entity(code="AAA", name="Alpha LLC"), Entity(code="BBB", name="Beta LLC", is_sample=True)])
        db.commit()
    from app.deps import invalidate
    invalidate()
    with TestClient(app) as c:
        assert c.post("/api/auth/login", json={"username": "admin", "password": "admin@123"}).status_code == 200
        r = c.post("/api/uploads/level-master", files={"file": ("lm.csv", LM, "text/csv")})
        assert r.status_code == 200, r.text
        import time
        for _ in range(200):  # uploads load in the background
            if c.get(f"/api/uploads/jobs/{r.json()['job']}").json()["state"] != "running":
                break
            time.sleep(0.05)
        assert c.get(f"/api/uploads/jobs/{r.json()['job']}").json()["state"] == "done"
        yield c
