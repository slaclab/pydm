"""Guards the launch time of PyDM, by making sure slow dependencies are not imported before they are needed."""

import importlib
import subprocess
import sys

import pytest

import pydm.widgets


def run_python(code):
    """Run code in a new interpreter, since other tests will have imported just about everything in this one."""
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr


def test_slow_modules_are_not_imported_at_launch():
    run_python(
        "import sys\n"
        "import pydm, pydm_launcher.main\n"
        "from pydm.widgets import PyDMLabel, PyDMEmbeddedDisplay, PyDMRelatedDisplayButton\n"
        "from pydm.data_plugins import initialize_plugins_if_needed, load_plugins_from_path, plugin_modules\n"
        "import pydm.data_plugins.pva_plugin\n"
        "slow = {'pyqtgraph', 'p4p'} & set(sys.modules)\n"
        "assert not slow, slow\n"
    )


@pytest.mark.parametrize("name", pydm.widgets.__all__)
def test_widgets_can_be_imported_from_package(name):
    widget = getattr(pydm.widgets, name)
    assert widget.__name__ == name
    assert widget.__module__ == f"pydm.widgets.{pydm.widgets._MODULES[name]}"
    assert name in dir(pydm.widgets)


def test_widget_submodules_are_attributes():
    run_python("import pydm; assert pydm.widgets.label.PyDMLabel is pydm.widgets.PyDMLabel")
    with pytest.raises(AttributeError):
        pydm.widgets.does_not_exist
    with pytest.raises(ImportError):
        importlib.import_module("pydm.widgets.does_not_exist")


def test_lazy_pva_plugin(monkeypatch):
    p4p_component = pytest.importorskip("pydm.data_plugins.epics_plugins.p4p_plugin_component")
    from pydm.data_plugins.pva_plugin import PVAPlugin

    context = object()
    monkeypatch.setattr(p4p_component.P4PPlugin, "context", None)
    monkeypatch.setattr(p4p_component, "Context", lambda *args, **kwargs: context)

    plugin = PVAPlugin()
    assert plugin.protocol == "pva"
    assert p4p_component.P4PPlugin.context is None
    assert plugin.connection_class is p4p_component.Connection
    assert p4p_component.P4PPlugin.context is context
    assert plugin.context is context
