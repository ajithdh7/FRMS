from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .auth import bootstrap
from .db import Base, SessionLocal, add_missing_columns, engine
from .routers import api, auth, jereview


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    add_missing_columns(engine)
    with SessionLocal() as db:
        bootstrap(db)
    yield


app = FastAPI(title="FRMS: Multi-Entity Financial & Management Reporting System", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(auth.router)
app.include_router(api.router)
app.include_router(jereview.router)


@app.get("/api/health")
def health():
    return {"ok": True}
