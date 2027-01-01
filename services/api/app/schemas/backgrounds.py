from typing import Literal

from ams_core.enums import RightsBasis
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import UtcDatetime


class BackgroundEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    event: Literal["ADDED", "APPROVED", "REJECTED", "REVOKED", "REMOVED"]
    actor: str
    comments: str | None
    self_approved: bool
    created_at: UtcDatetime


class BackgroundRead(BaseModel):
    """The picture behind a playlist's videos."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    file_name: str
    size_bytes: int
    width: int
    height: int
    basis: RightsBasis
    source_ref: str
    attribution_text: str | None
    status: Literal["PENDING_REVIEW", "APPROVED", "REJECTED"]
    added_by: str
    created_at: UtcDatetime
    removed_at: UtcDatetime | None  # set while its file still has to be erased
    erased_at: UtcDatetime | None
    events: list[BackgroundEventRead]


class PlaylistBackgroundsRead(BaseModel):
    current: BackgroundRead | None  # null: videos use the plain background
    earlier: list[BackgroundRead]  # replaced ones, and removed ones that are not erased yet


class BackgroundDecision(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    comments: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def rejection_needs_reason(self) -> "BackgroundDecision":
        self.comments = (self.comments or "").strip() or None
        if self.decision == "REJECTED" and self.comments is None:
            raise ValueError("say why the picture is rejected")
        return self
