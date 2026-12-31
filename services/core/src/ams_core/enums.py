from enum import StrEnum


class SourceType(StrEnum):
    AI_GENERATED = "AI_GENERATED"
    PUBLIC_DOMAIN = "PUBLIC_DOMAIN"
    LICENSED = "LICENSED"


class RightsStatus(StrEnum):
    PENDING = "PENDING"
    PENDING_REVIEW = "PENDING_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class RightsBasis(StrEnum):
    UNKNOWN = "UNKNOWN"
    PUBLIC_DOMAIN = "PUBLIC_DOMAIN"
    LICENSED = "LICENSED"
    OWNED = "OWNED"
    PROVIDER_TERMS = "PROVIDER_TERMS"


class EvidenceKind(StrEnum):
    LICENCE_DOCUMENT = "LICENCE_DOCUMENT"
    PROVIDER_TERMS_SNAPSHOT = "PROVIDER_TERMS_SNAPSHOT"
    PURCHASE_RECEIPT = "PURCHASE_RECEIPT"
    SOURCE_PAGE = "SOURCE_PAGE"
    CORRESPONDENCE = "CORRESPONDENCE"
    OTHER = "OTHER"


class RenderType(StrEnum):
    PREVIEW = "PREVIEW"
    FINAL = "FINAL"


class WorkspaceRole(StrEnum):
    OWNER = "OWNER"
    PRODUCER = "PRODUCER"
    REVIEWER = "REVIEWER"
    PUBLISHER = "PUBLISHER"
    VIEWER = "VIEWER"


class RemovalReason(StrEnum):
    """Why a track was taken out of the library for good."""

    COPYRIGHT = "COPYRIGHT"
    DUPLICATE = "DUPLICATE"
    MISTAKE = "MISTAKE"
    OTHER = "OTHER"
