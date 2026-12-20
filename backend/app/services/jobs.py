"""Background import of a whole Financial Pack workbook (large files take a minute or more)."""
import os
import tempfile
import threading
import uuid
from datetime import datetime

from ..db import SessionLocal

JOBS: dict[str, dict] = {}


def start_workbook_import(content: bytes, filename: str, entity: str, on_done) -> str:
    jid = uuid.uuid4().hex[:12]
    job = {"id": jid, "entity": entity, "filename": filename, "state": "running", "log": [], "result": None,
           "error": None, "started": datetime.now().isoformat(timespec="seconds")}
    JOBS[jid] = job
    fd, path = tempfile.mkstemp(suffix=".xlsx")
    with os.fdopen(fd, "wb") as f:
        f.write(content)

    def run():
        from ..seed import load_sample, load_workbook
        try:
            with SessionLocal() as db:
                res = load_workbook(db, path, entity, name=filename, log=job["log"].append)
                res["samples_loaded"] = load_sample(db, only_empty=True, log=job["log"].append)
            job.update(state="done", result=res)
        except Exception as e:  # noqa: BLE001 - reported to the user
            job.update(state="failed", error=str(e))
        finally:
            os.unlink(path)
            on_done()
    threading.Thread(target=run, daemon=True).start()
    return jid
