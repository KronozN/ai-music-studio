"""Planner providers. Each one turns a brief and a library into an ordered list of track IDs."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from ams_core.enums import RightsStatus
from ams_core.planning import MAX_PLAN_TRACKS, Brief, PlanTrack

from ams_worker.errors import AgentReply


@dataclass(frozen=True)
class Draft:
    track_ids: list[str]
    summary: str
    cost_aud: Decimal | None  # None if the provider did not say
    reply: AgentReply | None = None


class PlannerProvider(Protocol):
    name: str

    def highest_cost_aud(self, brief: Brief, library: Sequence[PlanTrack]) -> Decimal:
        """The most that draft() could cost for this input."""
        ...

    def draft(self, brief: Brief, library: Sequence[PlanTrack]) -> Draft:
        """Raise StepError with the cost, if it is known, when there is no usable plan."""
        ...


class FakePlanner:
    """No AI, no network and no cost. The same input always gives the same plan."""

    name = "fake"

    def highest_cost_aud(self, brief: Brief, library: Sequence[PlanTrack]) -> Decimal:
        return Decimal(0)

    def draft(self, brief: Brief, library: Sequence[PlanTrack]) -> Draft:
        approved = RightsStatus.APPROVED.value
        ordered = sorted(
            library, key=lambda t: (t.rights_status != approved, t.title.lower(), t.id)
        )
        chosen, seconds = [], 0
        for track in ordered[:MAX_PLAN_TRACKS]:
            if seconds >= brief.target_seconds:
                break
            chosen.append(track.id)
            seconds += track.duration_seconds or 0
        return Draft(
            track_ids=chosen,
            summary="Approved tracks first, then by title, until the target length is reached.",
            cost_aud=Decimal(0),
        )
