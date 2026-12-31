"""Rules for playlist plans. A plan is untrusted until it passes plan_problem()."""

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

MAX_PLAN_TRACKS = 200


@dataclass(frozen=True)
class PlanTrack:
    id: str
    title: str
    artist: str | None
    duration_seconds: int | None
    rights_status: str


@dataclass(frozen=True)
class Brief:
    name: str
    description: str | None
    genres: tuple[str, ...]
    mood: str | None
    target_seconds: int


def clean_text(text: str) -> str:
    """A model's text without control characters and broken ones, which Postgres can refuse."""
    return "".join(c for c in text if c in "\n\t" or unicodedata.category(c) not in ("Cc", "Cs"))


def plan_problem(track_ids: Sequence[str], library: Sequence[PlanTrack]) -> str | None:
    """Why this plan cannot be offered for review, or None. The text is safe to show."""
    if not track_ids:
        return "The planner did not choose any tracks."
    if len(track_ids) > MAX_PLAN_TRACKS:
        return f"The planner chose more than {MAX_PLAN_TRACKS} tracks."
    if len(set(track_ids)) != len(track_ids):
        return "The planner chose the same track twice."
    if not set(track_ids) <= {t.id for t in library}:
        return "The planner chose a track that is not in your library."
    return None


def plan_output(
    *,
    brief: Brief,
    library: Sequence[PlanTrack],
    current: Sequence[PlanTrack],
    track_ids: Sequence[str],
    summary: str,
    provider: str,
) -> dict:
    """What the plan step stores. The review screen shows it and the apply step follows it."""
    by_id = {t.id: t for t in library}
    before = [t.id for t in current]
    chosen = [by_id[i] for i in track_ids]
    return {
        "provider": provider,
        "summary": clean_text(summary)[:1000],
        "target_seconds": brief.target_seconds,
        "known_seconds": sum(t.duration_seconds or 0 for t in chosen),
        "tracks": [
            {
                "id": t.id,
                "title": t.title,
                "artist": t.artist,
                "duration_seconds": t.duration_seconds,
                "rights_status": t.rights_status,
                "is_new": t.id not in before,
            }
            for t in chosen
        ],
        "removed": [{"id": t.id, "title": t.title} for t in current if t.id not in track_ids],
        # The playlist the reviewer compared the plan with. Applying it checks nothing has changed.
        "previous_track_ids": before,
    }
