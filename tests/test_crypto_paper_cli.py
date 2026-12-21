import json
from types import SimpleNamespace

import atlas_trading.cli as cli


def fake_record():
    result = SimpleNamespace(
        initial_cash=1_000.0, final_equity=1_025.0,
        total_return_fraction=0.025, max_drawdown_fraction=0.01,
        trade_count=2, win_rate_fraction=0.5,
        gross_pnl=30.0, fees_paid=5.0, net_pnl=25.0,
    )
    return SimpleNamespace(
        run_id="paper-test", instrument="BTC_USD", timeframe="1h",
        candle_count=250, candles_sha256="a" * 64,
        result=result,
    )


def test_cli_runs_paper_workflow_and_emits_non_execution_summary(monkeypatch, capsys):
    captured = {}

    def fake_runner(**kwargs):
        captured.update(kwargs)
        return fake_record()

    monkeypatch.setattr(cli, "run_crypto_spot_paper_backtest", fake_runner)
    status = cli.main([
        "--db-path", "./paper.sqlite",
        "--instrument", "BTC_USD",
        "--timeframe", "1h",
        "--count", "250",
        "--initial-cash", "1000",
        "--run-id", "paper-test",
        "--end-ts-ms", "1700000000000",
    ])
    output = json.loads(capsys.readouterr().out)
    assert status == 0
    assert captured["database_path"] == "./paper.sqlite"
    assert captured["instrument_name"] == "BTC_USD"
    assert captured["initial_cash"] == 1000
    assert output["status"] == "paper_backtest_completed"
    assert output["execution_enabled"] is False
    assert "no orders were placed" in output["notice"]


def test_cli_returns_nonzero_for_market_data_or_storage_error(monkeypatch, capsys):
    def fail_runner(**kwargs):
        raise ValueError("invalid paper run request")

    monkeypatch.setattr(cli, "run_crypto_spot_paper_backtest", fail_runner)
    status = cli.main([
        "--db-path", "./paper.sqlite",
        "--initial-cash", "1000",
    ])
    output = json.loads(capsys.readouterr().err)
    assert status == 2
    assert output["status"] == "error"


def test_cli_rejects_unknown_timeframe_before_running(monkeypatch):
    called = False

    def fake_runner(**kwargs):
        nonlocal called
        called = True
        return fake_record()

    monkeypatch.setattr(cli, "run_crypto_spot_paper_backtest", fake_runner)
    try:
        cli.main(["--db-path", "./paper.sqlite", "--initial-cash", "1000", "--timeframe", "3m"])
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("argparse should reject unsupported timeframe")
    assert called is False
