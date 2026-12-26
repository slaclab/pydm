import threading

import pytest

from pydm.utilities import preload


def test_tasks_stop_once_the_body_is_finished(monkeypatch):
    started = threading.Event()
    body_finished = threading.Event()
    completed = []

    def slow_task():
        started.set()
        body_finished.wait(10)
        completed.append("slow")

    monkeypatch.setattr(preload, "_PRELOAD_TASKS", (slow_task, lambda: completed.append("skipped")))
    # The task can only be released after the "finished" flag is set, which happens right before the thread is joined.
    join = threading.Thread.join

    def release_and_join(thread, *args):
        body_finished.set()
        join(thread, *args)

    monkeypatch.setattr(threading.Thread, "join", release_and_join)

    with preload.preload_in_background():
        assert started.wait(10)

    assert completed == ["slow"]


def test_failures_do_not_propagate(monkeypatch):
    completed = threading.Event()

    def failing_task():
        raise RuntimeError("This is expected")

    monkeypatch.setattr(preload, "_PRELOAD_TASKS", (failing_task, completed.set))
    with preload.preload_in_background():
        assert completed.wait(10)

    with pytest.raises(KeyError):
        with preload.preload_in_background():
            raise KeyError("Exceptions of the body do")
