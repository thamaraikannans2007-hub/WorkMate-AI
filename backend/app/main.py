import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.cors import CORSMiddleware

from app.agent.router import router as chat_router
from app.config import settings
from app.rag.router import router as rag_router
from app.voice.routes import router as voice_router

logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)
logger.info("Starting %s", settings.app_name)

app = FastAPI(title=settings.app_name, version="0.1.0", debug=False)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in settings.frontend_origins.split(",")
        if origin.strip()
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
)
app.include_router(chat_router)
app.include_router(rag_router)
app.include_router(voice_router)


@app.exception_handler(RequestValidationError)
async def request_validation_error_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    logger.warning("Request validation failed (%s)", type(exc).__name__)
    return JSONResponse(
        status_code=422,
        content={"detail": "The request is invalid."},
    )


@app.middleware("http")
async def voice_upload_size_limit(request: Request, call_next):
    if request.url.path == "/api/voice/chat":
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                request_size = int(content_length)
            except ValueError:
                return JSONResponse(
                    status_code=400,
                    content={"detail": "The request size is invalid."},
                )
            maximum_request_bytes = settings.voice_max_audio_size_mb * 1024 * 1024 + 65536
            if request_size > maximum_request_bytes:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "The audio recording is too large."},
                )
    return await call_next(request)


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    return {"status": "healthy", "application": settings.app_name}


@app.get("/voice-demo", include_in_schema=False)
def voice_demo() -> FileResponse:
    page = Path(__file__).resolve().parent / "voice" / "voice-demo.html"
    return FileResponse(page, media_type="text/html; charset=utf-8")
