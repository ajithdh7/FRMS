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

from .auth import bootstrap
from .db import Base, SessionLocal, add_missing_columns, engine
from .models import Entity, LevelMaster, TBBalance
from .services import ingest

SEED = Path(__file__).resolve().parent.parent / "seed"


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


def load_workbook(db, path: str, entity: str = "FMB", name: str | None = None, log=print) -> dict:
    """Load a Financial Pack workbook: Level Master and cost tags (if present), then the entity's TB and JV."""
    name = name or Path(path).name
    log(f"Reading {name} …")
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    out: dict = {}
    if "LEVEL MASTER" in wb.sheetnames:
        out["level_master"] = ingest.load_level_master(db, sheet_rows(wb, "LEVEL MASTER"), name)
        log(f"Level Master: {out['level_master']['accounts']} accounts")
    if "Income Statement" in wb.sheetnames:
        out["cost_tags"] = ingest.load_cost_tags(db, cost_tags(wb))
    if "TB Engine" in wb.sheetnames:
        tb = ingest.load_tb(db, entity, sheet_rows(wb, "TB Engine"), name)
        out["tb"] = {k: tb[k] for k in ("accounts", "years", "not_in_level_master")}
        log(f"{entity} TB: {tb['accounts']} accounts, years {tb['years'][0]}–{tb['years'][-1]}")
    if "Data JV" in wb.sheetnames:
        log(f"{entity} JV: reading the Data JV sheet (this can take a few minutes) …")
        jv = ingest.load_jv(db, entity, sheet_rows(wb, "Data JV"), name)
        out["jv"] = {k: jv[k] for k in ("lines", "years", "codes_not_in_level_master")}
        log(f"{entity} JV: {jv['lines']:,} lines, years {jv['years']}")
    if not out:
        raise ingest.UploadError("The workbook has none of the sheets LEVEL MASTER, TB Engine or Data JV.")
    return out


def load_sample(db, only_empty: bool = False, log=print) -> list[str]:
    """Load sample TB and JV for the sample entities (FEN, FCO). With only_empty, skip entities that already have data."""
    if not db.scalar(select(LevelMaster.l5_code).limit(1)):
        sys.exit("Load the Level Master first (--workbook, or upload it in the app).")
    done = []
    for code in ("FEN", "FCO"):
        e = db.get(Entity, code)
        if not e or (only_empty and db.scalar(select(TBBalance.id).where(TBBalance.entity_code == code).limit(1))):
            continue
        data = json.load(gzip.open(SEED / f"sample_{code}.json.gz", "rt"))
        tb_rows = [{"Account Code": c, "Account Name": n, "Year": y, "Activity": a, "Closing Balance": b} for y, c, n, a, b in data["tb"]]
        ingest.load_tb(db, code, tb_rows, f"sample_{code}_tb")
        cols = ["Date", "Series", "Number", "Type", "Trans. #", "Creator", "G/L Acct/BP Code", "G/L Acct/BP Name", "MapCode", "Debit", "Credit"]
        ingest.load_jv(db, code, [dict(zip(cols, r)) for r in data["jv"]], f"sample_{code}_jv")
        log(f"{code}: sample TB and JV loaded ({len(data['jv']):,} JV lines)")
        done.append(code)
    return done


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--workbook", help="Path to the FMB Financial Pack workbook")
    p.add_argument("--sample", action="store_true", help="Load FEN and FCO sample data")
    p.add_argument("--sample-if-empty", action="store_true", help="With --sample: skip entities that already have data")
    a = p.parse_args(argv)
    Base.metadata.create_all(engine)
    add_missing_columns(engine)
    with SessionLocal() as db:
        bootstrap(db)
        if a.workbook:
            load_workbook(db, a.workbook)
        if a.sample:
            load_sample(db, only_empty=a.sample_if_empty)
    print("Done.")


if __name__ == "__main__":
    main()
