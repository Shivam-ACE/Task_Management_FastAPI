from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from src.projects.router import project_routes
from src.tasks.router import task_routes
from src.user.router import limiter, user_routes


frontend = Path(__file__).resolve().parent / "frontend"
app = FastAPI(title="Task Management Application", version="1.0.0")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.include_router(project_routes)
app.include_router(task_routes)
app.include_router(user_routes)
app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="frontend-assets")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(frontend / "index.html")


@app.get("/health")
def health():
    return {"status": "OK"}


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, exc: RequestValidationError):
    # Keep passwords and Google credentials out of validation responses.
    detail = [{key: issue[key] for key in ("loc", "msg", "type")} for issue in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": detail})
