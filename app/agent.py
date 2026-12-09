"""Email drafting logic. This module only writes text: it cannot send or read email."""
import logging
import os

import groq
from pathlib import Path


from pydantic import BaseModel, ValidationError

log = logging.getLogger(__name__)


DEFAULT_MODEL = "openai/gpt-oss-20b"
TONES = ("auto", "formal", "friendly", "short")
OUT_OF_SCOPE_MESSAGE = "I can't help with that."
MAX_INSTRUCTION_CHARS = 2000

PROMPT_FILE = Path(__file__).resolve().parent / "system_prompt.txt"


def load_system_prompt() -> str:
    try:
        text = PROMPT_FILE.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise AgentError("The system prompt file is missing: app/system_prompt.txt") from exc
    if not text:
        raise AgentError("The system prompt file is empty: app/system_prompt.txt")
    return text


class EmailReply(BaseModel):
    in_scope: bool
    multiple_requests: bool = False
    subject: str
    body: str


REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "in_scope": {"type": "boolean"},
        "multiple_requests": {"type": "boolean"},
        "subject": {"type": "string"},
        "body": {"type": "string"},
    },
    "required": ["in_scope", "multiple_requests", "subject", "body"],
    "additionalProperties": False,
}


class Draft(BaseModel):
    subject: str
    body: str


class AgentError(Exception):
    """An error whose message is safe and useful to show on the page."""


class OutOfScopeError(AgentError):
    def __init__(self):
        super().__init__(OUT_OF_SCOPE_MESSAGE)


def _create_client() -> groq.Groq:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise AgentError("GROQ_API_KEY is not set. Add it to the .env file and restart the server.")
    return groq.Groq(api_key=api_key, timeout=60.0, max_retries=2)


def draft_email(instruction: str, tone: str = "auto", client=None) -> Draft:
    instruction = (instruction or "").strip()
    if not instruction:
        raise AgentError("Please type an instruction first.")
    if len(instruction) > MAX_INSTRUCTION_CHARS:
        raise AgentError(f"Please keep the instruction under {MAX_INSTRUCTION_CHARS} characters.")
    if tone not in TONES:
        raise AgentError("Unknown tone. Choose auto, formal, friendly or short.")

    client = client or _create_client()
    model = os.getenv("GROQ_MODEL", "").strip() or DEFAULT_MODEL

    try:
        response = client.chat.completions.create(
            model=model,
            max_completion_tokens=4000,
            messages=[
                {"role": "system", "content": load_system_prompt()},
                {"role": "user", "content": f"Tone: {tone}\nInstruction: {instruction}"},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {"name": "email_reply", "strict": True, "schema": REPLY_SCHEMA},
            },
        )
    except groq.APITimeoutError as exc:
        raise AgentError("The AI service took too long to respond. Please try again.") from exc
    except groq.APIConnectionError as exc:
        raise AgentError("Could not reach the AI service. Check your internet connection.") from exc
    except groq.AuthenticationError as exc:
        raise AgentError("The API key was rejected. Check GROQ_API_KEY in .env.") from exc
    except groq.PermissionDeniedError as exc:
        raise AgentError("This API key is not allowed to use the selected model.") from exc
    except groq.NotFoundError as exc:
        raise AgentError(f"Model '{model}' was not found. Check GROQ_MODEL in .env.") from exc
    except groq.RateLimitError as exc:
        raise AgentError("Rate limit reached. Wait a moment and try again.") from exc
    except groq.APIStatusError as exc:
        log.warning("API error: %s", exc)
        raise AgentError(
            f"The AI service returned an error (HTTP {exc.status_code}). Please try again."
        ) from exc
    except Exception as exc:  # last line of defence: never crash
        log.exception("Unexpected error while drafting")
        raise AgentError("Could not create a draft. Please try again.") from exc

    try:
        choice = response.choices[0]
        if choice.finish_reason == "length":
            raise AgentError("The draft was cut off. Try a simpler instruction.")
        reply = EmailReply.model_validate_json(choice.message.content or "")
    except (IndexError, ValidationError) as exc:
        raise AgentError("The AI service returned an unreadable reply. Please try again.") from exc
    if reply.multiple_requests:
        raise AgentError(
            "Please ask for one email at a time. Send each request separately."
        )
    if not reply.in_scope:
        raise OutOfScopeError()

    subject = " ".join(reply.subject.split())
    body = reply.body.strip()
    if not subject or not body:
        raise AgentError("The draft was missing a subject or body. Please try again.")
    return Draft(subject=subject, body=body)
