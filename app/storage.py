"""Save drafts as local text files."""
import uuid
from datetime import datetime
from pathlib import Path

from app.agent import AgentError

DRAFTS_DIR = Path(__file__).resolve().parent.parent / "drafts"


def save_draft(subject: str, body: str) -> Path:
    subject = " ".join((subject or "").split())
    body = (body or "").replace("\r\n", "\n").strip()
    if not subject or not body:
        raise AgentError("Nothing to save: both a subject and a body are needed.")

    # The file name is generated here, never taken from user input.
    name = f"draft-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}.txt"
    path = DRAFTS_DIR / name
    try:
        DRAFTS_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(f"Subject: {subject}\n\n{body}\n", encoding="utf-8")
    except OSError as exc:
        raise AgentError(f"Could not save the draft: {exc.strerror or exc}") from exc
    return path
