import os
import subprocess
import sys

from pydm import exception


def raise_and_report(message="test"):
    """Pass an error to the current hook, like Qt does it after an error in an event handler"""
    try:
        raise ValueError(message)
    except ValueError:
        exc_info = sys.exc_info()
    sys.excepthook(*exc_info)


def test_errors_are_logged(qapp, monkeypatch, caplog):
    monkeypatch.setattr(sys, "excepthook", sys.__excepthook__)
    exception.ErrorLogger().install()
    for _ in range(12):
        raise_and_report()
    messages = [record.getMessage() for record in caplog.records if "Unhandled error" in record.getMessage()]
    # Errors that occur again and again are only logged now and then
    assert len(messages) == 2 and "10 times" in messages[1]
    assert "ValueError: test" in caplog.text


def test_error_logger_does_not_replace_others(monkeypatch):
    def hook(*args):
        pass

    monkeypatch.setattr(sys, "excepthook", hook)
    exception.ErrorLogger().install()
    assert sys.excepthook is hook


def test_process_survives_errors():
    """This needs a real process, since an error that is not handled aborts it."""
    path = os.path.join(os.path.dirname(os.path.realpath(__file__)), "test_data", "slot_error.py")
    # pyqtgraph prevents this too, but only if something happens to import it
    code = (
        "import sys; from pydm import PyDMApplication; sys.excepthook = sys.__excepthook__;"
        f"PyDMApplication(ui_file={path!r}).exec_()"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert "still running" in result.stdout
    assert "ValueError: test" in result.stderr
