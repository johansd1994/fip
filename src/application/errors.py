"""Errors raised across the provider and quota ports. Messages never hold secrets."""

from datetime import datetime
from pathlib import Path

from src.domain.quota import DenialReason


class QuotaExceeded(Exception):
    def __init__(self, reason: DenialReason, retry_at: datetime | None) -> None:
        super().__init__(f"Quota exceeded: {reason.value}")
        self.reason = reason
        self.retry_at = retry_at


class ProviderError(Exception):
    """Base class for failures talking to a data provider."""


class ProviderConfigError(ProviderError):
    """The request is not allowed by local configuration; nothing was sent."""


class ProviderAuthError(ProviderError):
    pass


class ProviderPlanError(ProviderError):
    """The provider plan does not cover the requested data."""


class ProviderContractError(ProviderError):
    pass


class ProviderUnavailable(ProviderError):
    """Timeouts or transport failures persisted after the bounded retries."""


class ProviderHTTPError(ProviderError):
    def __init__(self, status: int) -> None:
        super().__init__(f"Provider returned HTTP {status}")
        self.status = status


class RateLimited(ProviderError):
    def __init__(self, retry_at: datetime) -> None:
        super().__init__("Provider rate limit reached")
        self.retry_at = retry_at


class DailyLimitReached(ProviderError):
    def __init__(self, retry_at: datetime) -> None:
        super().__init__("Provider daily request limit reached")
        self.retry_at = retry_at


class SnapshotIntegrityError(ProviderError):
    """A stored file or its manifest does not match; nothing was overwritten."""

    def __init__(self, path: Path, problem: str) -> None:
        super().__init__(f"{problem}: {path}")
        self.path = path


class SnapshotFieldError(ProviderContractError):
    """A required field is missing or has the wrong type. Holds no payload values."""

    def __init__(self, path: Path, field: str) -> None:
        super().__init__(f"Invalid field {field} in {path}")
        self.path = path
        self.field = field


class DataUnavailable(Exception):
    """The database cannot answer now. Carries no detail on purpose."""


class ResourceNotFound(Exception):
    pass


class IdempotencyConflict(Exception):
    """The key was already used for another kind of job."""


class InvalidCursor(Exception):
    """A cursor that is malformed or was issued for another query."""
