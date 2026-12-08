"""Isolated, read-only market-data contracts for Atlas Market Intelligence."""

from .backtest import (
    AdaptiveBacktestConfig,
    AdaptiveBacktestResult,
    PaperBacktestTrade,
    PaperEquityPoint,
    run_adaptive_backtest,
)
from .adaptive_strategy import (
    AdaptiveStrategyConfig,
    AdaptiveStrategyResult,
    evaluate_adaptive_strategy,
)
from .paper_trading import (
    PaperTradingAction,
    PaperTradingConfig,
    PaperTradingRunSummary,
    PaperTradingService,
)
from .risk import (
    PaperOrderIntent,
    PaperPortfolioSnapshot,
    PaperPosition,
    PaperRiskConfig,
    PaperRiskDecision,
    evaluate_paper_order_risk,
)
from .paper_ledger import (
    DuplicatePaperEvent,
    PaperLedgerError,
    PaperLedgerPosition,
    PaperLedgerScope,
    PaperLedgerSnapshot,
    PaperLedgerStore,
)
from .market_data import (
    ASSET_CLASSES,
    DATA_STATUSES,
    ChartPoint,
    Instrument,
    MarketDataProvenance,
    MarketDataValidationError,
    OHLCVBar,
    WatchlistItem,
    build_watchlist_read_model,
    validate_series,
)
from .serialization import serialize_watchlist_read_model
from .synthetic import build_synthetic_market_snapshot

__all__ = [
    "ASSET_CLASSES",
    "DATA_STATUSES",
    "AdaptiveBacktestConfig",
    "AdaptiveBacktestResult",
    "AdaptiveStrategyConfig",
    "AdaptiveStrategyResult",
    "ChartPoint",
    "Instrument",
    "MarketDataProvenance",
    "MarketDataValidationError",
    "OHLCVBar",
    "DuplicatePaperEvent",
    "PaperLedgerError",
    "PaperLedgerPosition",
    "PaperLedgerScope",
    "PaperLedgerSnapshot",
    "PaperLedgerStore",
    "PaperOrderIntent",
    "PaperPortfolioSnapshot",
    "PaperPosition",
    "PaperTradingAction",
    "PaperTradingConfig",
    "PaperTradingRunSummary",
    "PaperTradingService",
    "PaperRiskConfig",
    "PaperRiskDecision",
    "PaperBacktestTrade",
    "PaperEquityPoint",
    "WatchlistItem",
    "build_synthetic_market_snapshot",
    "build_watchlist_read_model",
    "evaluate_adaptive_strategy",
    "evaluate_paper_order_risk",
    "run_adaptive_backtest",
    "serialize_watchlist_read_model",
    "validate_series",
]
