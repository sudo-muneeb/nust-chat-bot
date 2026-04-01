from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from chat import chat_service
from model import model

BASE_DIR = Path(__file__).resolve().parents[1]
UI_DIR = BASE_DIR / "ui"

app = FastAPI(title="NUST Offline Admissions Assistant", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if UI_DIR.exists():
    app.mount("/ui", StaticFiles(directory=UI_DIR, html=True), name="ui")


class Query(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    conversation_id: str | None = Field(default=None, max_length=100)


@app.get("/")
def root() -> RedirectResponse:
    return RedirectResponse(url="/ui/")


@app.get("/health")
def health() -> dict[str, str | bool]:
    model_diagnostics = model.get_diagnostics()
    return {
        "status": "ok",
        "model_available": model.is_healthy(),
        "model_error": model_diagnostics.get("error", ""),
    }


@app.post("/chat")
def chat(q: Query) -> dict[str, str | float | int | list[dict[str, Any]]]:
    if not model.is_healthy():
        return {
            "error": "Model is not available",
            "model_error": model.get_diagnostics().get("error", ""),
        }
    return chat_service.chat(q.question, q.conversation_id)

    