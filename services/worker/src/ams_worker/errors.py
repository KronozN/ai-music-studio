from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class AgentReply:
    """One reply from an AI model, kept in agent_runs whether or not it was usable."""

    model: str
    messages: list[dict]
    answer: str | None
    input_tokens: int | None
    output_tokens: int | None


class StepError(Exception):
    """A step failed for a reason that is safe to show to the user. It is tried again."""

    def __init__(
        self,
        message: str,
        *,
        cost_aud: Decimal | None = None,
        reply: AgentReply | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.cost_aud = cost_aud  # what a paid call really cost, or None if that is unknown
        self.reply = reply
        self.retry_after = retry_after  # seconds to wait before the next attempt


class PermanentStepError(StepError):
    """Trying again would not help, so the job fails at once."""
