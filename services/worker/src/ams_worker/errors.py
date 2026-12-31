class StepError(Exception):
    """A step failed for a reason that is safe to show to the user. It is tried again."""


class PermanentStepError(StepError):
    """Trying again would not help, so the job fails at once."""
