from typing import Protocol


class ReadinessPort(Protocol):
    def is_ready(self) -> bool: ...
