"""FastAPI web page for the Email Drafting Agent."""
import logging
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app import agent, storage

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR.parent / ".env")
log = logging.getLogger(__name__)

app = FastAPI(title="Email Drafting Agent")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


def render(request: Request, **context) -> HTMLResponse:
    values = {
        "instruction": "", "tone": "auto", "tones": agent.TONES,
        "draft": None, "error": None, "notice": None,
    }
    values.update(context)
    return templates.TemplateResponse(request, "index.html", values)


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return render(request)


@app.post("/", response_class=HTMLResponse)
def create_draft(request: Request, instruction: str = Form(""), tone: str = Form("auto")):
    try:
        draft = agent.draft_email(instruction, tone)
    except agent.AgentError as exc:
        return render(request, instruction=instruction, tone=tone, error=str(exc))
    return render(request, instruction=instruction, tone=tone, draft=draft)


@app.post("/save", response_class=HTMLResponse)
def save(
    request: Request,
    subject: str = Form(""),
    body: str = Form(""),
    instruction: str = Form(""),
    tone: str = Form("auto"),
):
    context = {"instruction": instruction, "tone": tone,
               "draft": agent.Draft(subject=subject, body=body)}
    try:
        path = storage.save_draft(subject, body)
    except agent.AgentError as exc:
        return render(request, error=str(exc), **context)
    return render(request, notice=f"Draft saved to drafts/{path.name}", **context)


@app.exception_handler(Exception)
def unexpected_error(request: Request, exc: Exception):
    log.error("Unhandled error", exc_info=exc)
    return render(request, error="Something went wrong. Please try again.")
