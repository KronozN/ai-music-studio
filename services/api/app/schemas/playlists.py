from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import UtcDatetime


class PlaylistCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    genres: list[str] = Field(min_length=1, max_length=8)
    target_duration_minutes: int = Field(ge=30, le=60)
    mood: str | None = Field(default=None, max_length=80)

    @field_validator("genres")
    @classmethod
    def clean_genres(cls, value: list[str]) -> list[str]:
        cleaned = [g.strip() for g in value if g.strip()]
        if not cleaned:
            raise ValueError("at least one non-empty genre is required")
        return cleaned


class PlaylistRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    genres: list[str]
    target_duration_minutes: int
    mood: str | None
    status: str
    created_at: UtcDatetime
