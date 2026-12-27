import os
import sys
from importlib.metadata import EntryPoint

import pytest

from pydm import config, data_plugins
from pydm.data_plugins import (
    PyDMPlugin,
    initialize_plugins_if_needed,
    load_plugins_from_entrypoints,
    load_plugins_from_path,
    plugin_for_address,
    plugin_modules,
)


def test_data_plugin_add(qapp, test_plugin):
    # Check that adding this after import will be reflected in PyDMApp
    initialize_plugins_if_needed()
    assert isinstance(plugin_modules["tst"], test_plugin)
    assert isinstance(qapp.plugins["tst"], test_plugin)


def test_plugin_directory_loading(qapp, caplog):
    # Create a fake file
    cur_dir = os.getcwd()
    with open(os.path.join(cur_dir, "plugin_foo.py"), "w+") as handle:
        handle.write(fake_file)
        handle.flush()

    try:
        # Load plugins. One of them will raise an exception during initialization. This will
        # prevent it from being added to the available plugins, but the others should still load.
        load_plugins_from_path([cur_dir], "foo.py")
        assert "tst1" in plugin_modules
        assert "tst2" in plugin_modules
        assert "fail" not in plugin_modules

        # Check for the error logged when a plugin fails to load. Confirms that the plugin that failed to load
        # was the one expected to fail, and that there was only one failure total.
        assert "FailingTestPlugin'> failed to load and will not be available for use" in caplog.text
        assert caplog.text.count("failed to load and will not be available for use") == 1
    finally:
        os.remove(os.path.join(cur_dir, "plugin_foo.py"))


def test_plugin_for_address(test_plugin, monkeypatch):
    # Get by protocol
    assert isinstance(plugin_for_address("tst://tst:this"), test_plugin)
    assert plugin_for_address("tst:this") is None
    # Default protocol
    monkeypatch.setattr(config, "DEFAULT_PROTOCOL", "tst")
    assert isinstance(plugin_for_address("tst:this"), test_plugin)


fake_file = """\
from pydm.data_plugins import PyDMPlugin


class TestPlugin1(PyDMPlugin):
    protocol = 'tst1'


class FailingTestPlugin(PyDMPlugin):
    protocol = 'fail'

    def __init__(self, *args, **kwargs):
        raise Exception  # Purposefully fail to initialize for testing purposes

class TestPlugin2(PyDMPlugin):
    protocol = 'tst2'
"""


def test_entrypoint_import(monkeypatch):
    class MyTestPlugin(PyDMPlugin):
        protocol = "__test_suite_protocol__"

    class Entrypoint:
        name = "MyTestPlugin"

        def load(self):
            return MyTestPlugin

    def get_entry_points(group):
        yield Entrypoint()

    monkeypatch.setattr("pydm.data_plugins.get_entry_points", get_entry_points)
    loaded = load_plugins_from_entrypoints()

    assert "__test_suite_protocol__" in loaded
    assert isinstance(loaded["__test_suite_protocol__"], MyTestPlugin)


deferred_plugin_file = """\
from pydm.data_plugins import PyDMPlugin


class DeferredPlugin(PyDMPlugin):
    protocol = "{protocol}"
"""


@pytest.fixture
def install_plugin(tmp_path, monkeypatch):
    """Provides a function which 'installs' a package with a data plugin, and returns the name of its module."""
    monkeypatch.syspath_prepend(tmp_path)
    monkeypatch.setattr(data_plugins, "plugin_modules", dict(plugin_modules))
    monkeypatch.setattr(data_plugins, "__deferred_plugins", {})
    entries = []
    monkeypatch.setattr(data_plugins, "get_entry_points", lambda group: entries)
    initialize_plugins_if_needed()

    def install(package, protocol, source=deferred_plugin_file):
        (tmp_path / package).mkdir()
        (tmp_path / package / "__init__.py").touch()
        (tmp_path / package / "plugin.py").write_text(source.format(protocol=protocol))
        entries.append(EntryPoint(package, f"{package}.plugin:DeferredPlugin", config.ENTRYPOINT_DATA_PLUGIN))
        return f"{package}.plugin"

    yield install
    for entry in entries:
        sys.modules.pop(entry.module, None)
        sys.modules.pop(entry.name, None)


def test_entrypoint_plugin_is_loaded_when_needed(install_plugin):
    module = install_plugin("deferred_pkg", "deferred")
    data_plugins._defer_plugins_from_entrypoints()
    assert plugin_for_address("loc://something") is not None
    assert "deferred_pkg" not in sys.modules
    assert "deferred" not in data_plugins.plugin_modules

    plugin = plugin_for_address("DEFERRED://something")
    assert type(plugin).__module__ == module
    assert data_plugins.plugin_modules["deferred"] is plugin
    assert plugin_for_address("deferred://something else") is plugin


def test_load_deferred_plugins(install_plugin):
    install_plugin("deferred_pkg", "deferred")
    data_plugins._defer_plugins_from_entrypoints()
    data_plugins.load_deferred_plugins()
    plugin = data_plugins.plugin_modules["deferred"]
    data_plugins.load_deferred_plugins()
    assert data_plugins.plugin_modules["deferred"] is plugin


def test_entrypoint_plugin_replaces_existing_plugin(install_plugin):
    """There is no telling when the replacement would be needed, so it must not be deferred."""
    module = install_plugin("replacement_pkg", "loc")
    data_plugins._defer_plugins_from_entrypoints()
    assert type(data_plugins.plugin_modules["loc"]).__module__ == module


def test_last_entrypoint_plugin_for_a_protocol_wins(install_plugin):
    install_plugin("first_pkg", "deferred")
    last = install_plugin("second_pkg", "deferred")
    data_plugins._defer_plugins_from_entrypoints()
    assert type(plugin_for_address("deferred://something")).__module__ == last


def test_added_plugin_is_not_replaced_by_deferred_one(install_plugin):
    class AddedPlugin(PyDMPlugin):
        protocol = "deferred"

    install_plugin("deferred_pkg", "deferred")
    data_plugins._defer_plugins_from_entrypoints()
    plugin = data_plugins.add_plugin(AddedPlugin)
    data_plugins.load_deferred_plugins()
    assert plugin_for_address("deferred://something") is plugin


def test_deferred_plugin_which_can_not_be_imported(install_plugin, caplog):
    install_plugin("broken_pkg", "deferred", "import does_not_exist\n" + deferred_plugin_file)
    data_plugins._defer_plugins_from_entrypoints()
    assert plugin_for_address("deferred://something") is None
    assert "does_not_exist" in caplog.text


@pytest.mark.parametrize(
    "source",
    [
        # The protocol is not a literal
        "from pydm.data_plugins import PyDMPlugin\nNAME = 'deferred'\n"
        "class DeferredPlugin(PyDMPlugin):\n    protocol = NAME\n",
        # The protocol is inherited
        "from pydm.data_plugins import PyDMPlugin\nclass Base(PyDMPlugin):\n    protocol = 'deferred'\n"
        "class DeferredPlugin(Base):\n    pass\n",
        # The class is not always the same one
        "from pydm.data_plugins import PyDMPlugin\nif True:\n    class DeferredPlugin(PyDMPlugin):\n"
        "        protocol = 'deferred'\n",
        # The protocol is assigned more than once
        "from pydm.data_plugins import PyDMPlugin\nclass DeferredPlugin(PyDMPlugin):\n    protocol = 'other'\n"
        "    if True:\n        protocol = 'deferred'\n",
    ],
)
def test_plugin_with_unknown_protocol_is_not_deferred(install_plugin, source):
    module = install_plugin("unclear_pkg", "", source)
    data_plugins._defer_plugins_from_entrypoints()
    assert type(data_plugins.plugin_modules["deferred"]).__module__ == module
