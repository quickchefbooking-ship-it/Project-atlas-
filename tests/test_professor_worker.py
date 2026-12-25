import threading
from types import SimpleNamespace

import pytest

from atlas_engine.professor_worker import ProfessorTaskWorker


class FakeManager:
    def __init__(self, tasks):
        self.tasks = tasks

    def list_tasks(self, limit=100):
        return self.tasks[:limit]


class FakeTaskAPI:
    def __init__(self, tasks):
        self.manager = FakeManager(tasks)
        self.runs = []

    def run_task(self, task_id):
        self.runs.append(task_id)
        return {"task_id": task_id, "status": "passed"}


def test_worker_is_disabled_by_default_when_environment_is_not_enabled(monkeypatch):
    monkeypatch.delenv("ATLAS_AUTOPILOT_ENABLED", raising=False)
    api = FakeTaskAPI([SimpleNamespace(id="t1", status="pending")])
    worker = ProfessorTaskWorker(api)
    assert worker.run_once() == 0
    assert worker.snapshot().state == "disabled"
    assert api.runs == []


def test_worker_dispatches_only_pending_tasks_and_respects_batch_limit():
    tasks = [
        SimpleNamespace(id="pending-1", status="pending"),
        SimpleNamespace(id="running", status="running"),
        SimpleNamespace(id="pending-2", status="pending"),
    ]
    api = FakeTaskAPI(tasks)
    worker = ProfessorTaskWorker(api, enabled=True, max_tasks_per_cycle=1)
    assert worker.run_once() == 1
    assert api.runs == ["pending-1"]
    assert worker.snapshot().completed_count == 1


def test_worker_stops_dispatching_when_stop_requested():
    stop = threading.Event()
    stop.set()
    api = FakeTaskAPI([SimpleNamespace(id="t1", status="pending")])
    worker = ProfessorTaskWorker(api, enabled=True, stop_event=stop)
    assert worker.run_once() == 0
    assert api.runs == []


def test_worker_validates_poll_interval_and_batch_size():
    api = FakeTaskAPI([])
    with pytest.raises(ValueError):
        ProfessorTaskWorker(api, poll_interval_seconds=0.1)
    with pytest.raises(ValueError):
        ProfessorTaskWorker(api, max_tasks_per_cycle=26)
