from importlib import metadata

import pytest

from pydm_launcher import main


@pytest.mark.parametrize(
    "api, version, expected",
    [
        ("PyQt5", "5.15.7", True),
        ("PyQt5", "5.15.6", True),
        ("PyQt5", "5.15.5", False),
        ("PyQt5", "5.12", False),
        ("PyQt5", "unknown", False),
        ("PyQt5", None, False),
        ("PySide6", "5.15.7", False),
    ],
)
def test_can_defer_web_engine_import(monkeypatch, api, version, expected):
    def get_version(name):
        if version is None:
            raise metadata.PackageNotFoundError(name)
        return version

    monkeypatch.setattr(main.qtpy, "API_NAME", api)
    monkeypatch.setattr(main.metadata, "version", get_version)
    assert main.can_defer_web_engine_import() is expected
