from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from pathlib import Path

from fastapi.responses import FileResponse, JSONResponse

from app import models  # noqa: F401  (register tables)
from app.db import Base, SessionLocal, engine
from app.errors import BookingError
from app.routers import appointments, doctors, patients
from app.seed import seed


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed(db)
    yield


app = FastAPI(title="Clinic Booking API", version="1.0.0", lifespan=lifespan)
app.include_router(doctors.router)
app.include_router(patients.router)
app.include_router(appointments.router)


@app.exception_handler(BookingError)
async def booking_error_handler(_: Request, exc: BookingError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail, "code": exc.code})


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}


STATIC = Path(__file__).parent / "static"


@app.get("/", include_in_schema=False)
def root():
    return FileResponse(STATIC / "index.html")
