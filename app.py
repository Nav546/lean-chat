"""Lean chat agent: few tokens, cheap model, hard limits."""
import os
import time
from collections import defaultdict

from anthropic import Anthropic
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

# ---- Config (all tunable via environment variables) ----
MODEL = os.getenv("MODEL", "claude-haiku-5-5")
MAX_OUTPUT_TOKENS = int(os.getenv("MAX_OUTPUT_TOKENS", "300"))   # cap answer length
MAX_INPUT_CHARS = int(os.getenv("MAX_INPUT_CHARS", "1000"))      # cap question length
DAILY_LIMIT = int(os.getenv("DAILY_LIMIT", "20"))                # messages per visitor per day
GLOBAL_DAILY_LIMIT = int(os.getenv("GLOBAL_DAILY_LIMIT", "500")) # kill switch for the whole site
KEEP_RECENT = 4                                                  # last N messages kept verbatim
SUMMARISE_AFTER = 8                                              # fold older turns into summary

SYSTEM = (
    "You are a concise assistant. Answer in at most 4 short sentences unless "
    "asked for more. If unsure, say so briefly."
)

client = Anthropic()  # reads ANTHROPIC_API_KEY from the environment
app = FastAPI()

# ---- Simple in-memory rate limiting (resets on restart; fine for a demo) ----
usage = defaultdict(int)   # (ip, day) -> count
global_usage = defaultdict(int)  # day -> count


def today() -> str:
    return time.strftime("%Y-%m-%d", time.gmtime())


def check_limits(ip: str) -> None:
    day = today()
    if global_usage[day] >= GLOBAL_DAILY_LIMIT:
        raise HTTPException(429, "Daily demo budget reached. Please come back tomorrow.")
    if usage[(ip, day)] >= DAILY_LIMIT:
        raise HTTPException(429, f"Limit of {DAILY_LIMIT} messages per day reached.")
    usage[(ip, day)] += 1
    global_usage[day] += 1


# ---- Token saving: rolling summary ----
def compact(summary: str, history: list[dict]) -> tuple[str, list[dict]]:
    """When history gets long, fold the old part into a short summary."""
    if len(history) <= SUMMARISE_AFTER:
        return summary, history
    old, recent = history[:-KEEP_RECENT], history[-KEEP_RECENT:]
    text = "\n".join(f"{m['role']}: {m['content']}" for m in old)
    resp = client.messages.create(
        model=MODEL,
        max_tokens=150,
        system="Update the running summary in under 80 words. Keep only facts needed to continue the chat.",
        messages=[{"role": "user", "content": f"Summary so far: {summary or 'none'}\n\nNew turns:\n{text}"}],
    )
    return resp.content[0].text, recent


class Msg(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=2000)


class ChatIn(BaseModel):
    message: str = Field(min_length=1)
    summary: str = Field(default="", max_length=1000)
    history: list[Msg] = Field(default_factory=list, max_length=20)


@app.post("/chat")
def chat(body: ChatIn, request: Request):
    ip = request.headers.get("x-forwarded-for", request.client.host).split(",")[0].strip()
    check_limits(ip)

    message = body.message[:MAX_INPUT_CHARS]
    history = [m.model_dump() for m in body.history]
    summary, history = compact(body.summary, history)

    system = SYSTEM + (f"\nConversation so far: {summary}" if summary else "")
    messages = history + [{"role": "user", "content": message}]

    resp = client.messages.create(
        model=MODEL,
        max_tokens=MAX_OUTPUT_TOKENS,
        system=system,
        messages=messages,
    )
    reply = resp.content[0].text
    history += [{"role": "user", "content": message}, {"role": "assistant", "content": reply}]
    return {
        "reply": reply,
        "summary": summary,
        "history": history,
        "tokens": {"in": resp.usage.input_tokens, "out": resp.usage.output_tokens},
    }


@app.get("/")
def index():
    return FileResponse("index.html")
