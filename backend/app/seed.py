"""Load starting data.

    python -m app.seed --workbook "/data/FMB FInancial Pack.xlsx"   # Level Master, cost tags, FMB TB and JV
    python -m app.seed --sample                                      # FEN and FCO sample data (needs the Level Master)

The workbook holds real company data, so it is not kept in the repository.
"""
import argparse
import gzip
import json
import sys
from pathlib import Path

import openpyxl
from sqlalchemy import select

from .db import Base, SessionLocal, engine
from .models import Entity, LevelMaster
from .services import ingest

ENTITIES = [("FMB", "Fabtech Modular Building LLC", False), ("FEN", "Fabtech Engineering LLC", True),
            ("FCO", "Fabtech Coating LLC", True)]
SEED = Path(__file__).resolve().parent.parent / "seed"


def ensure_entities(db):
    for code, name, sample in ENTITIES:
        e = db.get(Entity, code)
        if not e:
            db.add(Entity(code=code, name=name, currency="AED", year_end_month=12, is_sample=sample))
    db.commit()


def sheet_rows(wb, name):
    it = wb[name].iter_rows(values_only=True)
    header = [str(h).strip() if h is not None else f"col{i}" for i, h in enumerate(next(it))]
    return [{header[i]: r[i] for i in range(min(len(header), len(r)))} for r in it if r and any(c is not None for c in r)]


def cost_tags(wb) -> dict[str, str]:
    tags = {}
    for r in wb["Income Statement"].iter_rows(values_only=True):
        if r and len(r) > 6 and r[0] is not None and r[6] in ("Fixed", "Variable"):
            c = ingest.code_str(r[0])
            if len(c) == 6:
                tags[c] = r[6]
    return tags


def load_workbook(db, path: str, entity: str = "FMB"):
    print(f"Reading {path} …")
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    print("Level Master:", ingest.load_level_master(db, sheet_rows(wb, "LEVEL MASTER"), Path(path).name))
    print("Cost tags:", ingest.load_cost_tags(db, cost_tags(wb)))
    tb = ingest.load_tb(db, entity, sheet_rows(wb, "TB Engine"), Path(path).name)
    print(f"{entity} TB: {tb['accounts']} accounts, years {tb['years'][0]}–{tb['years'][-1]}")
    print(f"{entity} JV: reading the Data JV sheet (this can take a few minutes) …")
    jv = ingest.load_jv(db, entity, sheet_rows(wb, "Data JV"), Path(path).name)
    print(f"{entity} JV: {jv['lines']:,} lines, years {jv['years']}")


def load_sample(db):
    if not db.scalar(select(LevelMaster.l5_code).limit(1)):
        sys.exit("Load the Level Master first (--workbook, or upload it in the app).")
    for code in ("FEN", "FCO"):
        data = json.load(gzip.open(SEED / f"sample_{code}.json.gz", "rt"))
        tb_rows = [{"Account Code": c, "Account Name": n, "Year": y, "Activity": a, "Closing Balance": b} for y, c, n, a, b in data["tb"]]
        ingest.load_tb(db, code, tb_rows, f"sample_{code}_tb")
        cols = ["Date", "Series", "Number", "Type", "Trans. #", "Creator", "G/L Acct/BP Code", "G/L Acct/BP Name", "MapCode", "Debit", "Credit"]
        ingest.load_jv(db, code, [dict(zip(cols, r)) for r in data["jv"]], f"sample_{code}_jv")
        print(f"{code}: sample TB and JV loaded ({len(data['jv']):,} JV lines)")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--workbook", help="Path to the FMB Financial Pack workbook")
    p.add_argument("--sample", action="store_true", help="Load FEN and FCO sample data")
    a = p.parse_args(argv)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        ensure_entities(db)
        if a.workbook:
            load_workbook(db, a.workbook)
        if a.sample:
            load_sample(db)
    print("Done.")


if __name__ == "__main__":
    main()
