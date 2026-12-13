"""FastAPI entry point for Data African Trade Intelligence."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from src.api.routes import router

app = FastAPI(
    title="Data African Trade Intelligence",
    version="0.1.0",
    description="Indicative landed-cost and corridor-risk intelligence.",
)
app.include_router(router)


@app.get("/", include_in_schema=False)
def dashboard() -> FileResponse:
    return FileResponse(Path(__file__).with_name("dashboard.html"))