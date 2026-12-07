from dataclasses import dataclass
import os
from pathlib import Path

from openai import BadRequestError, OpenAI
from dotenv import load_dotenv


load_dotenv(Path(__file__).resolve().parents[2] / ".env")


@dataclass(frozen=True)
class LlmSettings:
    base_url: str
    model: str
    api_key: str


def llm_settings() -> LlmSettings:
    return LlmSettings(
        base_url=os.getenv("LLM_BASE_URL") or "http://localhost:11434/v1",
        model=os.getenv("LLM_MODEL") or "llama3.2:3b",
        api_key=os.getenv("LLM_API_KEY") or "ollama",
    )


def _env_number(name: str, default: float) -> float:
    try:
        return float(os.getenv(name) or default)
    except ValueError:
        return default


def complete(messages: list[dict[str, str]], *, client=None) -> str:
    """Send chat messages to the configured endpoint and return the reply text.

    The SDK retries connection errors, timeouts, 429s and 5xx with backoff.
    JSON mode is requested; a server that rejects it gets one plain request,
    since the triage parser also accepts fenced or bare JSON text."""
    settings = llm_settings()
    if client is None:
        client = OpenAI(
            base_url=settings.base_url,
            api_key=settings.api_key,
            timeout=_env_number("LLM_TIMEOUT", 180),
            max_retries=int(_env_number("LLM_MAX_RETRIES", 3)),
        )
    request = {"model": settings.model, "messages": messages, "temperature": 0}
    try:
        response = client.chat.completions.create(**request, response_format={"type": "json_object"})
    except BadRequestError:
        response = client.chat.completions.create(**request)
    return response.choices[0].message.content or ""
