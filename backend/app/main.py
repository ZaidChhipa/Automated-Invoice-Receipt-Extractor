from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import SessionLocal, initialize_database
from app.models import Invoice, LineItem, User  # noqa: F401
from app.routers.assistant import router as assistant_router
from app.routers.auth import router as auth_router
from app.routers.files import router as files_router
from app.routers.invoices import router as invoices_router
from app.services.processing import fail_interrupted_invoices


settings = get_settings()
settings.upload_dir.mkdir(parents=True, exist_ok=True)
initialize_database()
allowed_origins = [settings.frontend_origin]
if settings.frontend_origin in {"http://localhost:5173", "http://127.0.0.1:5173"}:
    allowed_origins = ["http://localhost:5173", "http://127.0.0.1:5173"]


@asynccontextmanager
async def lifespan(_: FastAPI):
    with SessionLocal() as db:
        fail_interrupted_invoices(db)
    yield


app = FastAPI(
    title="Automated Invoice & Receipt Extractor",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(invoices_router, prefix="/api/invoices", tags=["invoices"])
app.include_router(invoices_router, prefix="/api/v1/documents", tags=["documents"])
app.include_router(auth_router, prefix="/api/auth", tags=["authentication"])
app.include_router(assistant_router, prefix="/api/assistant", tags=["assistant"])
app.include_router(files_router, prefix="/uploads", tags=["uploaded files"])


@app.get("/api/health")
def health():
    return {"status": "ok"}
