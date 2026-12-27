"""Makes use of the time spent waiting for the window system while a QApplication is created."""

import importlib
import logging
import os
import threading
from contextlib import contextmanager

from pydm import config
from .entry_points import get_entry_points

logger = logging.getLogger(__name__)


def _scan_entry_points() -> None:
    get_entry_points(config.ENTRYPOINT_DATA_PLUGIN)


def _import_epics() -> None:
    # Only the import is done here. The channel access context is created later on, by the main thread.
    if os.getenv("PYDM_EPICS_LIB", "").upper() in ("", "PYEPICS"):
        importlib.import_module("epics")


def _import_p4p() -> None:
    if os.getenv("PYDM_PVA_LIB", "").upper() in ("", "P4P"):
        importlib.import_module("p4p.client.thread")


# Ordered by how likely the result is to be used. These run outside of the main thread, so they must not touch Qt.
_PRELOAD_TASKS = (_scan_entry_points, _import_epics, _import_p4p)


@contextmanager
def preload_in_background():
    """
    Do slow, commonly needed work in another thread for as long as the body of this context manager is running.

    This is meant to wrap the creation of the QApplication. On a remote X11 display that takes dozens of network round
    trips (easily a second), during which the main thread is idle and does not hold the GIL.

    No task is started once the body has finished, and any task already running is waited for. This means that nothing
    is preloaded needlessly when the display is fast, and that no imports happen concurrently with those of the
    display being opened.
    """
    finished = threading.Event()

    def run():
        for task in _PRELOAD_TASKS:
            if finished.is_set():
                return
            try:
                task()
            except Exception:
                # Whoever really needs this will run into the same problem, and is in a better position to report it.
                logger.debug("Preload task %s failed", task.__name__, exc_info=True)

    thread = threading.Thread(target=run, name="pydm-preload")
    thread.start()
    try:
        yield
    finally:
        finished.set()
        thread.join()
