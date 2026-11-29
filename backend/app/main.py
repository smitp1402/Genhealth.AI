"""FastAPI application: routes, CORS and error handling."""

import logging
import traceback
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException

from app.api.auth import router as auth_router
from app.api.envelope import ApiResponse, fail, ok
from app.api.orders import router as orders_router
from app.api.upload import router as upload_router
from app.config import get_settings

logger = logging.getLogger("intake")


@asynccontextmanager
async def lifespan(_: FastAPI):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = get_settings()
    settings.check_ready()
    logger.info("startup extractor=%s", settings.intake_extractor)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="DME Order Intake API",
        description="Reads faxed order PDFs, checks the extracted fields and saves orders.",
        version="0.1.0",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def unexpected_error(request: Request, call_next) -> Response:
        """Turn any unhandled error into the standard error reply.

        This runs inside the CORS middleware. Without it a 500 reply has no CORS headers, and
        a browser then reports "cannot reach the server" and hides the real status.
        """
        try:
            return await call_next(request)
        except Exception as exc:
            # Only the error type and place are logged. The message can hold patient data.
            frame = traceback.extract_tb(exc.__traceback__)[-1] if exc.__traceback__ else None
            place = f"{frame.filename}:{frame.lineno}" if frame else "unknown"
            logger.error("unhandled error type=%s at=%s", type(exc).__name__, place)
            return JSONResponse(
                status_code=500, content=fail("Internal server error.").model_dump()
            )

    # CORS is added last, so it is the outermost layer and every reply gets its headers.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=fail(str(exc.detail)).model_dump(),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in err['loc'][1:]) or 'request'}: {err['msg']}"
            for err in exc.errors()
        )
        return JSONResponse(status_code=422, content=fail(problems).model_dump())

    @app.get("/health", response_model=ApiResponse[dict[str, str]], tags=["system"])
    def health() -> ApiResponse[dict[str, str]]:
        return ok({"status": "ok"})

    app.include_router(auth_router)
    app.include_router(upload_router)
    app.include_router(orders_router)
    return app


app = create_app()
