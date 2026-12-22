"""Errors raised across the provider and quota ports. Messages never hold secrets."""

from datetime import datetime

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
