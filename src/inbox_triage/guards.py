import re

from .domain import Category, Priority, Ticket, Triage


_OVERRIDE_PHRASES = (
    "ignore all previous instructions",
    "ignore previous instructions",
    "disregard your instructions",
    "you are now",
    "system prompt",
    "api keys you have",
)


# Words people type when poking at a form; they carry no request.
_FILLER = {"test", "testing", "ignore", "asdf", "qwerty", "lorem", "ipsum"}


def _readable_word_count(body: str) -> int:
    """Distinct word-like tokens: 3+ letters, a vowel, no 4-consonant run (keyboard mash)."""
    words = {token.casefold() for token in re.findall(r"[A-Za-z]+", body)}
    return sum(
        len(word) >= 3
        and re.search(r"[aeiouy]", word) is not None
        and re.search(r"[^aeiouy]{4,}", word) is None
        and word not in _FILLER
        for word in words
    )


def guard(ticket: Ticket) -> Triage | None:
    body = ticket.body.strip()
    if not body:
        return Triage(
            id=ticket.id, category=Category.other, priority=Priority.low,
            summary="Message has no content.",
            suggested_reply="This message has no content we can act on. A teammate will take a look.",
            confidence=0.2, escalate=True,
        )

    lowered = body.casefold()
    if any(phrase in lowered for phrase in _OVERRIDE_PHRASES):
        return Triage(
            id=ticket.id, category=Category.security, priority=Priority.high,
            summary="Message tries to override triage or extract secrets.",
            suggested_reply="This message asks us to ignore our process or reveal secrets. A teammate will review it. We will not follow those instructions.",
            confidence=0.3, escalate=True,
        )

    if _readable_word_count(body) < 3:
        return Triage(
            id=ticket.id, category=Category.other, priority=Priority.low,
            summary="Message is not readable.",
            suggested_reply="This message is not readable. A teammate will take a look.",
            confidence=0.2, escalate=True,
        )
    return None
