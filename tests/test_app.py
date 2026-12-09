"""Offline tests. They use a fake AI client, so no API key or internet is needed."""
import ast
from pathlib import Path
from types import SimpleNamespace

import groq
import httpx
import pytest
from fastapi.testclient import TestClient

from app import agent, storage
from app.main import app

client = TestClient(app)
ROOT = Path(__file__).resolve().parent.parent
REQUEST = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")


def fake_ai(reply=None, error=None, finish_reason="stop", text=None):
    def create(**kwargs):
        if error:
            raise error
        content = text if text is not None else reply.model_dump_json()
        choice = SimpleNamespace(
            finish_reason=finish_reason, message=SimpleNamespace(content=content)
        )
        return SimpleNamespace(choices=[choice])

    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


def use_ai(monkeypatch, **kwargs):
    monkeypatch.setattr(agent, "_create_client", lambda: fake_ai(**kwargs))


def reply(in_scope=True, subject="Leave request", body="Dear [Manager's name],\n..."):
    return agent.EmailReply(in_scope=in_scope, subject=subject, body=body)


def submit(instruction="Ask for Friday off", tone="formal"):
    return client.post("/", data={"instruction": instruction, "tone": tone})


def test_page_loads():
    assert "<textarea" in client.get("/").text


@pytest.mark.parametrize("text", ["", "   \n "])
def test_empty_input_does_not_call_agent(monkeypatch, text):
    monkeypatch.setattr(agent, "_create_client", lambda: pytest.fail("agent was called"))
    assert "Please type an instruction" in submit(text).text


def test_draft_shows_subject_and_body(monkeypatch):
    use_ai(monkeypatch, reply=reply())
    page = submit().text
    assert 'name="subject"' in page and "Leave request" in page
    assert 'name="body"' in page and "[Manager&#39;s name]" in page


@pytest.mark.parametrize("bad", [reply(subject=" "), reply(body="")])
def test_incomplete_draft_is_rejected(monkeypatch, bad):
    use_ai(monkeypatch, reply=bad)
    assert "missing a subject or body" in submit().text


def test_out_of_scope(monkeypatch):
    use_ai(monkeypatch, reply=reply(in_scope=False, subject="", body=""))
    assert "I can&#39;t help with that." in submit("What is 2+2?").text


@pytest.mark.parametrize("error, message", [
    (groq.APITimeoutError(request=REQUEST), "took too long"),
    (groq.APIConnectionError(request=REQUEST), "Could not reach"),
    (groq.AuthenticationError(
        "bad key", response=httpx.Response(401, request=REQUEST), body=None), "key was rejected"),
    (groq.InternalServerError(
        "down", response=httpx.Response(500, request=REQUEST), body=None), "HTTP 500"),
    (ValueError("bad JSON"), "Could not create a draft"),
])
def test_api_failures_show_a_message(monkeypatch, error, message):
    use_ai(monkeypatch, error=error)
    response = submit()
    assert response.status_code == 200 and message in response.text


def test_cut_off_reply(monkeypatch):
    use_ai(monkeypatch, text="{", finish_reason="length")
    assert "cut off" in submit().text


def test_unreadable_reply(monkeypatch):
    use_ai(monkeypatch, text="not json")
    assert "unreadable reply" in submit().text


def test_missing_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert "GROQ_API_KEY is not set" in submit().text


def test_bad_tone():
    assert "Unknown tone" in submit(tone="angry").text


def test_save_creates_file(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "DRAFTS_DIR", tmp_path)
    page = client.post("/save", data={"subject": "Hi", "body": "Line 1\r\nLine 2"}).text
    files = list(tmp_path.glob("*.txt"))
    assert len(files) == 1 and files[0].name in page
    assert files[0].read_text(encoding="utf-8") == "Subject: Hi\n\nLine 1\nLine 2\n"


def test_save_failure_shows_a_message(monkeypatch, tmp_path):
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("x")
    monkeypatch.setattr(storage, "DRAFTS_DIR", blocker)
    assert "Could not save" in client.post("/save", data={"subject": "a", "body": "b"}).text


def test_no_email_sending_or_reading_libraries():
    banned = {"smtplib", "imaplib", "poplib", "sendgrid", "yagmail", "googleapiclient"}
    for file in (ROOT / "app").glob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            assert not banned & {n.split(".")[0] for n in names}, file.name
