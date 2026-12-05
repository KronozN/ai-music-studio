"""Rights checklist entry point. The rules live in ams_core.licences (ADR-0019)."""

from ams_core.licences import unmet_licence_requirements as unmet_requirements

__all__ = ["unmet_requirements"]
