"""Safe adapter from independently approved Professor strategies to paper-only config.

This boundary never submits an order or starts a simulation. It converts a
reviewed, immutable candidate into a bounded configuration object that a later
paper-simulation integration can consume.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType
from typing import Mapping

from .professor_strategy_review import (
    StrategyCandidateRecord,
    TenantStrategyReviewRepository,
)
from .professor_strategy_workshop import AdaptiveStrategySpecification


PAPER_ASSET_CLASS_MAPPING = {
    "crypto": ("crypto",),
    "equities": ("equity", "etf"),
    "forex": ("fx",),
    "commodities": ("commodity",),
    "indices": ("index",),
}
PAPER_TIMEFRAMES = frozenset({"5m", "15m", "1h", "4h", "1d"})


@dataclass(frozen=True)
class ApprovedPaperStrategyContract:
    candidate_id: str
    candidate_sha256: str
    candidate_version: str
    strategy_family: str
    paper_asset_classes: tuple[str, ...]
    timeframes: tuple[str, ...]
    parameters: Mapping[str, int | Decimal]
    reviewer_issuer: str
    reviewer_subject: str
    review_decision: str
    review_rationale: str
    reviewed_at: str
    paper_only: bool = True
    execution_enabled: bool = False


class ProfessorPaperStrategyAdapter:
    """Translate only a separately approved owned candidate into a paper contract."""

    def __init__(self, repository: TenantStrategyReviewRepository):
        if not isinstance(repository, TenantStrategyReviewRepository):
            raise TypeError("A tenant strategy review repository is required.")
        self.repository = repository

    def prepare(self, candidate_id: str) -> ApprovedPaperStrategyContract:
        """Load an independently approved candidate and map its allowlisted parameters."""
        record: StrategyCandidateRecord = self.repository.get_approved_owned(candidate_id)
        if (
            record.status != "approved"
            or record.decision != "approved"
            or not record.reviewer_issuer
            or not record.reviewer_subject
            or not record.decided_at
            or record.runtime_promotion != "disabled"
        ):
            raise ValueError("An independently approved, non-promoted strategy candidate is required.")

        candidate = record.candidate
        if (
            candidate.get("approval_status") != "pending_review"
            or candidate.get("execution_enabled") is not False
        ):
            raise ValueError("Strategy candidate execution state is not eligible for paper review.")

        requested_assets = candidate.get("market_scope")
        if (
            not isinstance(requested_assets, list)
            or not requested_assets
            or any(not isinstance(asset, str) or asset not in PAPER_ASSET_CLASS_MAPPING
                   for asset in requested_assets)
            or len(set(requested_assets)) != len(requested_assets)
        ):
            raise ValueError("Strategy candidate contains an unsupported paper asset scope.")

        requested_timeframes = candidate.get("timeframes")
        if (
            not isinstance(requested_timeframes, list)
            or not requested_timeframes
            or any(not isinstance(interval, str) or interval not in PAPER_TIMEFRAMES
                   for interval in requested_timeframes)
            or len(set(requested_timeframes)) != len(requested_timeframes)
        ):
            raise ValueError("Strategy candidate contains an unsupported paper timeframe.")

        try:
            specification = AdaptiveStrategySpecification(**candidate["strategy_specification"])
        except (KeyError, TypeError, ValueError):
            raise ValueError("Strategy candidate specification is not supported by the paper adapter.") from None

        paper_assets = tuple(sorted({
            paper_asset
            for requested_asset in requested_assets
            for paper_asset in PAPER_ASSET_CLASS_MAPPING[requested_asset]
        }))
        parameters = MappingProxyType({
            "fast_window": specification.fast_window,
            "slow_window": specification.slow_window,
            "momentum_window": specification.momentum_window,
            "trend_threshold": Decimal(specification.trend_threshold_bps) / Decimal("10000"),
            "momentum_threshold": Decimal(specification.momentum_threshold_bps) / Decimal("10000"),
            "high_volatility_threshold": Decimal(specification.high_volatility_threshold_bps) / Decimal("10000"),
        })
        return ApprovedPaperStrategyContract(
            candidate_id=record.candidate_id,
            candidate_sha256=record.content_sha256,
            candidate_version=candidate["candidate_version"],
            strategy_family=specification.family,
            paper_asset_classes=paper_assets,
            timeframes=tuple(sorted(requested_timeframes)),
            parameters=parameters,
            reviewer_issuer=record.reviewer_issuer,
            reviewer_subject=record.reviewer_subject,
            review_decision=record.decision,
            review_rationale=record.rationale or "",
            reviewed_at=record.decided_at,
        )
