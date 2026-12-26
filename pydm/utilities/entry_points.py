"""Discovery of the entry points that packages use to extend PyDM."""

import logging
import sys
import threading
from importlib import metadata
from typing import Dict, List, Tuple

logger = logging.getLogger(__name__)

_PYDM_GROUP_PREFIX = "pydm."

# The PyDM related entry points found in each entry of sys.path, stored as (distribution name, entry point).
_entry_points_by_path: Dict[str, List[Tuple[str, metadata.EntryPoint]]] = {}
_scan_lock = threading.Lock()


def _scan_path(path: str) -> List[Tuple[str, metadata.EntryPoint]]:
    """Find every PyDM related entry point declared by the distributions in a single entry of sys.path."""
    found = []
    for dist in metadata.distributions(path=[path]):
        try:
            entries = [entry for entry in dist.entry_points if entry.group.startswith(_PYDM_GROUP_PREFIX)]
            if entries:
                # Looking up the name reads another file, so only do it for the few distributions that matter.
                name = dist.metadata["Name"]
                found.extend((name, entry) for entry in entries)
        except Exception:
            logger.warning("Unable to read the entry points of a package in %s", path, exc_info=True)
    return found


def _is_installed_in(paths: List[str], dist_name: str) -> bool:
    """Check if any version of a distribution is installed in one of the given entries of sys.path."""
    return any(True for _ in metadata.distributions(name=dist_name, path=paths))


def get_entry_points(group: str) -> List[metadata.EntryPoint]:
    """
    Get the entry points that installed packages declare for one of PyDM's entry point groups.

    Finding entry points means opening a file for every installed package, which is slow in large environments and on
    network file systems. The results are remembered, so each entry of ``sys.path`` is only ever scanned once, no
    matter how many groups are requested. This function is safe to call from any thread.

    Parameters
    ----------
    group : str
        The entry point group, which must start with "pydm.".

    Returns
    -------
    list of EntryPoint
        If a package is installed in more than one entry of ``sys.path``, only the first installation counts, since that
        is the one which gets imported. The others are ignored, even if they declare entry points that it does not.
    """
    if not group.startswith(_PYDM_GROUP_PREFIX):
        raise ValueError(f"{group!r} is not a PyDM entry point group")

    entries = []
    with _scan_lock:
        paths = list(dict.fromkeys(sys.path))
        for index, path in enumerate(paths):
            if path not in _entry_points_by_path:
                _entry_points_by_path[path] = _scan_path(path)
            for dist_name, entry in _entry_points_by_path[path]:
                if entry.group == group and not _is_installed_in(paths[:index], dist_name):
                    entries.append(entry)
    return entries
