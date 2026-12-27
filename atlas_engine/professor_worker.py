"""Opt-in supervised dispatcher for the Professor's bounded local task queue.

This first worker deliberately delegates claiming, lease heartbeats, cancellation,
execution and evaluation to TaskAPI.run_task. It does not add a second queue or
bypass the existing executor/capability controls. It is not a general job runner.
"""
from __future__ import annotations

import logging
import os
import signal
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


def _enabled(value: str | None) -> bool:
    return (value or "").strip().lower() == "true"


@dataclass(frozen=True)
class WorkerSnapshot:
    worker_id: str
    state: str
    started_at: float | None
    last_poll_at: float | None
    last_task_id: str | None
    completed_count: int
    error_count: int


class ProfessorTaskWorker:
    """Sequential, opt-in dispatcher for already-authorised local tasks."""

    def __init__(
        self,
        task_api: Any,
        *,
        worker_id: str | None = None,
        poll_interval_seconds: float = 3.0,
        max_tasks_per_cycle: int = 5,
        enabled: bool | None = None,
        stop_event: threading.Event | None = None,
    ) -> None:
        if poll_interval_seconds < 0.5:
            raise ValueError("poll_interval_seconds must be at least 0.5")
        if not 1 <= max_tasks_per_cycle <= 25:
            raise ValueError("max_tasks_per_cycle must be between 1 and 25")
        self.task_api = task_api
        self.worker_id = worker_id or f"professor-worker-{uuid.uuid4().hex[:12]}"
        self.poll_interval_seconds = poll_interval_seconds
        self.max_tasks_per_cycle = max_tasks_per_cycle
        self.enabled = _enabled(os.getenv("ATLAS_AUTOPILOT_ENABLED")) if enabled is None else enabled
        self.stop_event = stop_event or threading.Event()
        self._state = "stopped"
        self._started_at: float | None = None
        self._last_poll_at: float | None = None
        self._last_task_id: str | None = None
        self._completed_count = 0
        self._error_count = 0

    def snapshot(self) -> WorkerSnapshot:
        return WorkerSnapshot(
            worker_id=self.worker_id,
            state=self._state,
            started_at=self._started_at,
            last_poll_at=self._last_poll_at,
            last_task_id=self._last_task_id,
            completed_count=self._completed_count,
            error_count=self._error_count,
        )

    def run_once(self) -> int:
        """Process at most one bounded batch; TaskAPI performs atomic lease claims."""
        if not self.enabled:
            self._state = "disabled"
            return 0
        self._last_poll_at = time.time()
        processed = 0
        tasks = self.task_api.manager.list_tasks(limit=100)
        for task in tasks:
            if self.stop_event.is_set() or processed >= self.max_tasks_per_cycle:
                break
            if getattr(task, "status", None) != "pending":
                continue
            self._last_task_id = task.id
            try:
                outcome = self.task_api.run_task(task.id)
                # A lost claim is a normal race with another worker, not a task result.
                if isinstance(outcome, dict) and outcome.get("error") == (
                    "Task is already running, awaiting recovery, or is not pending."
                ):
                    continue
                processed += 1
                self._completed_count += 1
            except Exception as exc:  # keep dispatcher alive; TaskAPI owns persistence
                self._error_count += 1
                logger.exception(
                    "Professor worker task dispatch failed task_id=%s error_type=%s",
                    task.id,
                    type(exc).__name__,
                )
        return processed

    def run_forever(self) -> None:
        if not self.enabled:
            self._state = "disabled"
            logger.warning("Professor autopilot worker is disabled; set ATLAS_AUTOPILOT_ENABLED=true after review")
            return
        self._state = "running"
        self._started_at = time.time()
        logger.info("Professor task worker started worker_id=%s", self.worker_id)
        try:
            while not self.stop_event.is_set():
                self.run_once()
                self.stop_event.wait(self.poll_interval_seconds)
        finally:
            self._state = "stopped"
            logger.info("Professor task worker stopped worker_id=%s", self.worker_id)

    def stop(self) -> None:
        self.stop_event.set()


def main() -> None:
    """Run as a separate process: python -m atlas_engine.professor_worker."""
    from app import api  # import application wiring only when the worker is launched

    worker = ProfessorTaskWorker(api)
    if not worker.enabled:
        worker.run_forever()
        return

    def request_stop(_signum: int, _frame: Any) -> None:
        worker.stop()

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    worker.run_forever()


if __name__ == "__main__":
    logging.basicConfig(level=os.getenv("ATLAS_LOG_LEVEL", "INFO"))
    main()
