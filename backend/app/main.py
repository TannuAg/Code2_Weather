from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.errors import AppError, app_error_handler
from app.routers import auth, history, query

app = FastAPI(title="Weather Copilot API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_exception_handler(AppError, app_error_handler)
app.include_router(auth.router)
app.include_router(query.router)
app.include_router(history.router)


@app.get("/health")
async def health():
    return {"status": "ok"}
