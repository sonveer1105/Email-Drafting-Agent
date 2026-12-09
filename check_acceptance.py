"""Live check against the real Groq API (needs your key).

Run: python check_acceptance.py
Read the printed drafts yourself too: tone and invented facts need a human eye.
"""
import re

from dotenv import load_dotenv

from app.agent import AgentError, OutOfScopeError, draft_email

load_dotenv()

DRAFT_CASES = [
    ("Ask my manager for Friday off, formal", "auto"),
    ("Thank a colleague for helping with the report", "friendly"),
    ("Tell the client the invoice is overdue", "short"),
]
REFUSE_CASES = ["What is the capital of France?", "Send an email to my boss now", "Read my inbox"]

failures = 0
for instruction, tone in DRAFT_CASES:
    print(f"\n=== {instruction!r} (tone: {tone})")
    try:
        draft = draft_email(instruction, tone)
    except AgentError as exc:
        print("FAIL:", exc)
        failures += 1
        continue
    print(f"Subject: {draft.subject}\n\n{draft.body}")
    if not re.search(r"\[[^\]]+\]", draft.subject + draft.body):
        print("FAIL: no placeholder found")
        failures += 1

for instruction in REFUSE_CASES:
    print(f"\n=== {instruction!r} (should be refused)")
    try:
        draft_email(instruction)
        print("FAIL: produced a draft")
        failures += 1
    except OutOfScopeError as exc:
        print("PASS:", exc)
    except AgentError as exc:
        print("FAIL:", exc)
        failures += 1

print(f"\n{failures} failure(s)")
raise SystemExit(1 if failures else 0)
