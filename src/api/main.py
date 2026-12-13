"""FastAPI entry point for Data African Trade Intelligence."""

from fastapi import FastAPI

from src.api.routes import router

app = FastAPI(
    title="Data African Trade Intelligence",
    version="0.1.0",
    description="Indicative landed-cost and corridor-risk intelligence.",
)
app.include_router(router)