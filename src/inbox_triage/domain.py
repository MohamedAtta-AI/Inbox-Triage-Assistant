from datetime import datetime, timezone
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class Category(StrEnum):
    billing = "billing"
    bug = "bug"
    feature_request = "feature_request"
    account = "account"
    security = "security"
    other = "other"


class Priority(StrEnum):
    low = "low"
    medium = "medium"
    high = "high"
    urgent = "urgent"


class Ticket(BaseModel):
    id: str
    received_at: str
    channel: str
    sender: str = Field(validation_alias="from", serialization_alias="from")
    subject: str
    body: str


class Triage(BaseModel):
    id: str
    category: Category
    priority: Priority
    summary: str
    suggested_reply: str
    confidence: float = Field(ge=0.0, le=1.0)
    escalate: bool


class Decision(BaseModel):
    """A reviewer's record for one ticket. "draft" means the reply was edited
    but not yet approved or rejected. Nothing here is ever sent."""

    id: str
    status: Literal["draft", "approved", "rejected"]
    suggested_reply: str
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))


class Label(BaseModel):
    id: str
    category: Category
    priority: Priority
