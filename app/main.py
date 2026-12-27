from contextlib import asynccontextmanager
import hashlib
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import models  # noqa: F401  (register tables)
from app.config import MAX_BODY_BYTES
from app.db import SessionLocal, ensure_schema
from app.demo import ensure_demo_accounts
from app.errors import BookingError
from app.routers import appointments, auth, doctors, patients
from app.seed import seed

STATIC = Path(__file__).parent / "static"


def _index_html() -> str:
    """index.html with ?v=<content hash> on css/js so browsers can never run stale assets against new markup."""
    html = (STATIC / "index.html").read_text()
    for name in ("app.css", "app.js"):
        digest = hashlib.md5((STATIC / name).read_bytes()).hexdigest()[:10]
        html = html.replace(f"/static/{name}", f"/static/{name}?v={digest}")
    return html


INDEX_HTML = _index_html()


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_schema()
    with SessionLocal() as db:
        seed(db)
        ensure_demo_accounts(db)
    yield


app = FastAPI(title="Clinic Booking API", version="2.0.0", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(doctors.router)
app.include_router(patients.router)
app.include_router(appointments.router)
app.mount("/static", StaticFiles(directory=STATIC), name="static")

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)


@app.middleware("http")
async def hardening(request: Request, call_next):
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_BODY_BYTES:
        return JSONResponse(status_code=413, content={"detail": "Request body too large.", "code": "payload_too_large"})
    response = await call_next(request)
    h = response.headers
    h["X-Content-Type-Options"] = "nosniff"
    h["X-Frame-Options"] = "DENY"
    h["Referrer-Policy"] = "no-referrer"
    h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    h["Cross-Origin-Opener-Policy"] = "same-origin"
    path = request.url.path
    if not path.startswith(("/docs", "/redoc", "/openapi.json")):  # Swagger UI needs CDN + inline scripts
        h["Content-Security-Policy"] = CSP
    h["Cache-Control"] = "no-cache" if path.startswith("/static") else "no-store"
    return response


@app.exception_handler(BookingError)
async def booking_error_handler(_: Request, exc: BookingError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail, "code": exc.code}, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    # Default handler echoes the submitted input back (passwords included); don't.
    parts = []
    for e in exc.errors():
        loc = ".".join(str(p) for p in e["loc"] if p not in ("body", "query", "path"))
        parts.append(f"{loc}: {e['msg'].removeprefix('Value error, ')}" if loc else e["msg"])
    return JSONResponse(status_code=422, content={"detail": "; ".join(parts), "code": "validation_error"})


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"detail": "Internal server error.", "code": "internal_error"})


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def root():
    return HTMLResponse(INDEX_HTML)
