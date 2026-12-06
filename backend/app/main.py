import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.database import SessionLocal
from app.routers import ai, analytics, auth, emails, followups, knowledge, leads
from app.services.rag import vector_index

settings = get_settings()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("crm")


@asynccontextmanager
async def lifespan(_: FastAPI):
    weak_secret = len(settings.jwt_secret) < 32 or settings.jwt_secret.startswith(("change-me", "replace-with"))
    if weak_secret and settings.environment == "production":
        raise RuntimeError("Set JWT_SECRET to a random value of at least 32 characters in production")
    with SessionLocal() as db:
        try:
            count = vector_index.rebuild(db)
            logger.info("Vector index ready with %d chunks", count)
        except Exception:
            logger.exception("Could not build vector index (has the database been migrated?)")
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="AI-powered lead qualification, CRM and sales automation API. "
                "Authenticate via POST /api/auth/login and use the bearer token.",
    lifespan=lifespan,
)

@app.get("/")
def home():
    return {
        "message": "AI Sales & CRM Agent API is running!"
    }

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    if request.url.path.startswith("/api"):
        logger.info("%s %s -> %s (%.0f ms)", request.method, request.url.path, response.status_code,
                    (time.perf_counter() - start) * 1000)
    return response


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    errors = [{"field": ".".join(str(p) for p in e["loc"] if p != "body"), "message": e["msg"]} for e in exc.errors()]
    message = "; ".join(f"{e['field']}: {e['message']}" if e["field"] else e["message"] for e in errors)
    return JSONResponse(status_code=422, content={"detail": message, "errors": errors})


@app.exception_handler(Exception)
async def unhandled_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error. The error has been logged."})


for r in (auth.router, leads.router, followups.router, emails.router, knowledge.router, analytics.router, ai.router):
    app.include_router(r)
