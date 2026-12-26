import pytest

from pydm.utilities import entry_points


def make_package(folder, name, entry_points_text=None, version="1.0"):
    dist_info = folder / f"{name.replace('-', '_')}-{version}.dist-info"
    dist_info.mkdir(parents=True)
    (dist_info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n")
    if entry_points_text is not None:
        (dist_info / "entry_points.txt").write_text(entry_points_text)


@pytest.fixture
def clean_cache(monkeypatch):
    monkeypatch.setattr(entry_points, "_entry_points_by_path", {})


def test_get_entry_points(clean_cache, monkeypatch, tmp_path):
    make_package(tmp_path, "one", "[pydm.tool]\na = os:path\n[console_scripts]\nx = y:z\n[pydm.widget]\nb = os:sep\n")
    make_package(tmp_path, "two", "[pydm.tool]\na = os:name\n")
    monkeypatch.setattr("sys.path", [str(tmp_path)])

    assert sorted(entry.value for entry in entry_points.get_entry_points("pydm.tool")) == ["os:name", "os:path"]
    assert [entry.name for entry in entry_points.get_entry_points("pydm.widget")] == ["b"]
    assert entry_points.get_entry_points("pydm.data_plugin") == []


@pytest.mark.parametrize(
    "first_entry_points, expected",
    [
        pytest.param("[pydm.tool]\na = os:path\n", ["os:path"], id="changed"),
        pytest.param("[pydm.tool]\nrenamed = os:path\n", ["os:path"], id="renamed"),
        pytest.param("[console_scripts]\nx = y:z\n", [], id="removed"),
        pytest.param(None, [], id="no entry points left"),
    ],
)
def test_first_installation_of_a_package_wins(clean_cache, monkeypatch, tmp_path, first_entry_points, expected):
    make_package(tmp_path / "first", "my-package", first_entry_points, version="2.0")
    make_package(tmp_path / "second", "My_Package", "[pydm.tool]\na = os:name\n", version="1.0")
    make_package(tmp_path / "second", "other", "[pydm.tool]\na = os:sep\n")
    monkeypatch.setattr("sys.path", [str(tmp_path / "first"), str(tmp_path / "second")])

    values = [entry.value for entry in entry_points.get_entry_points("pydm.tool")]
    assert values == expected + ["os:sep"]


def test_paths_are_scanned_once(clean_cache, monkeypatch, tmp_path):
    scanned = []
    scan_path = entry_points._scan_path
    monkeypatch.setattr(entry_points, "_scan_path", lambda path: scanned.append(path) or scan_path(path))
    make_package(tmp_path / "late", "one", "[pydm.tool]\na = os:path\n")

    monkeypatch.setattr("sys.path", [str(tmp_path)])
    assert entry_points.get_entry_points("pydm.tool") == []
    entry_points.get_entry_points("pydm.widget")
    assert scanned == [str(tmp_path)]

    # Directories which are added to sys.path afterwards still have to be found.
    monkeypatch.setattr("sys.path", [str(tmp_path), str(tmp_path / "late")])
    assert len(entry_points.get_entry_points("pydm.tool")) == 1
    assert scanned == [str(tmp_path), str(tmp_path / "late")]


def test_unknown_group():
    with pytest.raises(ValueError):
        entry_points.get_entry_points("console_scripts")
