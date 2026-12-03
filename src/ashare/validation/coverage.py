"""Coverage gates shared by collectors and analysis stages."""

from dataclasses import dataclass

from ashare.constants import INTRADAY_MAX_MISSING_RATE


@dataclass(frozen=True)
class CoverageResult:
    expected: int
    received: int

    @property
    def missing(self) -> int:
        return max(self.expected - self.received, 0)

    @property
    def missing_rate(self) -> float:
        if self.expected <= 0:
            raise ValueError("expected must be greater than zero")
        return self.missing / self.expected

    def passes(self, max_missing_rate: float = INTRADAY_MAX_MISSING_RATE) -> bool:
        if not 0 <= max_missing_rate < 1:
            raise ValueError("max_missing_rate must be in [0, 1)")
        return self.missing_rate < max_missing_rate
