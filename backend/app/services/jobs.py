"""Uploads are loaded in the background and the page polls for progress, because proxies in front of
the app (such as GitHub Codespaces port forwarding) end requests that stay open too long (HTTP 504)."""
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


def start(kind: str, entity: str | None, filename: str, work, on_done) -> str:
    """Run work(db, log) in a background thread; its return value becomes the job's result."""
    jid = uuid.uuid4().hex[:12]
    job = {"id": jid, "kind": kind, "entity": entity, "filename": filename, "state": "running", "log": [],
           "result": None, "error": None, "started": datetime.now().isoformat(timespec="seconds")}
    JOBS[jid] = job

    def run():
        from .ingest import UploadError
        try:
            with SessionLocal() as db:
                job.update(state="done", result=work(db, job["log"].append))
        except UploadError as e:
            job.update(state="failed", error=str(e))
        except Exception as e:  # noqa: BLE001 - reported to the user
            job.update(state="failed", error=f"The upload could not be loaded: {e}")
        finally:
            on_done()
    threading.Thread(target=run, daemon=True).start()
    return jid
