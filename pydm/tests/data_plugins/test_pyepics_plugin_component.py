from unittest import mock

import epics
import numpy as np
import pytest
from qtpy.QtCore import QObject
from qtpy.QtWidgets import QApplication

from pydm.data_plugins.epics_plugins import pyepics_plugin_component
from pydm.data_plugins.epics_plugins.pyepics_plugin_component import Connection, is_same
from pydm.tests.conftest import ConnectionSignals
from pydm.widgets.channel import PyDMChannel


def test_update_ctrl_vars(signals: ConnectionSignals):
    """Invoke our callback for updating the control values for a PV as if we had a monitor on it. Verify
    that the signals sent are received as expected.
    """
    values_received = []
    mock_channel = PyDMChannel()
    mock_pyepics_connection = Connection(mock_channel, "Test:PV:1")
    mock_pyepics_connection.upper_alarm_limit_signal.connect(lambda x: values_received.append(x))
    mock_pyepics_connection.lower_alarm_limit_signal.connect(lambda x: values_received.append(x))
    mock_pyepics_connection.lower_warning_limit_signal.connect(lambda x: values_received.append(x))
    mock_pyepics_connection.upper_warning_limit_signal.connect(lambda x: values_received.append(x))
    mock_pyepics_connection.upper_ctrl_limit_signal.connect(lambda x: values_received.append(x))
    mock_pyepics_connection.lower_ctrl_limit_signal.connect(lambda x: values_received.append(x))

    mock_pyepics_connection.update_ctrl_vars(
        upper_ctrl_limit=70,
        lower_ctrl_limit=20,
        upper_alarm_limit=100,
        lower_alarm_limit=2,
        upper_warning_limit=90,
        lower_warning_limit=10,
    )

    expected_values = [70, 20, 100, 2, 90, 10]
    assert values_received == expected_values


CTRL_VARS = {
    "severity": 0,
    "precision": 3,
    "units": "mm",
    "upper_ctrl_limit": 10.0,
    "lower_ctrl_limit": -10.0,
    "upper_alarm_limit": float("nan"),
    "lower_alarm_limit": float("nan"),
    "upper_warning_limit": float("nan"),
    "lower_warning_limit": float("nan"),
}


class Listener(QObject):
    """Records everything that is received from a channel."""

    def __init__(self):
        super().__init__()
        self.received = []
        self.channel = PyDMChannel(
            connection_slot=self.connection_changed,
            value_slot=self.value_changed,
            write_access_slot=self.write_access_changed,
            unit_slot=self.unit_changed,
            upper_alarm_limit_slot=self.upper_alarm_limit_changed,
        )

    def connection_changed(self, value):
        self.received.append(("connection", value))

    def value_changed(self, value):
        self.received.append(("value", value))

    def write_access_changed(self, value):
        self.received.append(("write_access", value))

    def unit_changed(self, value):
        self.received.append(("unit", value))

    def upper_alarm_limit_changed(self, value):
        self.received.append(("upper_alarm_limit", str(value)))

    def take(self):
        """Process all of the queued signals, and return what was received since the last call."""
        # Handling the first batch of signals can cause more of them to be emitted.
        for _ in range(3):
            QApplication.processEvents()
        received, self.received = self.received, []
        return received


@pytest.fixture
def make_connection(qapp, monkeypatch):
    """Make connections to PVs which only exist as mocks, so that the tests are in control of all of the events."""
    monkeypatch.setattr(pyepics_plugin_component.epics, "PV", mock.Mock())
    monkeypatch.setattr(pyepics_plugin_component.epics.ca, "read_access", lambda chid: 1)
    monkeypatch.setattr(pyepics_plugin_component.epics.ca, "write_access", lambda chid: 1)
    monkeypatch.setattr(pyepics_plugin_component, "is_read_only", lambda: False)
    return lambda listener: Connection(listener.channel, "Test:PV:1")


def go_online(connection, value=1.5):
    connection.send_connection_state(conn=True, pv=connection.pv)
    connection.send_new_value(value=value, ftype=epics.dbr.CTRL_DOUBLE, **CTRL_VARS)


FULL_STATE = [
    ("connection", True),
    ("write_access", True),
    ("unit", "mm"),
    ("upper_alarm_limit", "nan"),
    ("value", 1.5),
]


def test_listener_of_disconnected_pv(make_connection):
    listener = Listener()
    make_connection(listener)
    assert listener.take() == [("connection", False)]


def test_events_right_after_pv_creation_are_not_lost(make_connection):
    """The PV may connect before the event loop gets to run for the first time."""
    listener = Listener()
    connection = make_connection(listener)
    go_online(connection)
    assert listener.take() == FULL_STATE


def test_unchanged_metadata_is_sent_once(make_connection):
    """Limits which are not set are NaN. They must not be mistaken for a change on every update."""
    listener = Listener()
    connection = make_connection(listener)
    go_online(connection)
    listener.take()

    connection.send_new_value(value=2.5, ftype=epics.dbr.CTRL_DOUBLE, **CTRL_VARS)
    connection.send_new_value(value=2.5, ftype=epics.dbr.CTRL_DOUBLE, **CTRL_VARS)
    connection.send_access_state(True, True)
    assert listener.take() == [("value", 2.5)]


def test_late_listeners_receive_full_state_once(make_connection):
    listener = Listener()
    connection = make_connection(listener)
    go_online(connection)
    listener.take()

    late_listeners = [Listener() for _ in range(3)]
    for late_listener in late_listeners:
        connection.add_listener(late_listener.channel)
    for late_listener in late_listeners:
        assert late_listener.take() == FULL_STATE


def test_reconnect_sends_everything_again(make_connection):
    listener = Listener()
    connection = make_connection(listener)
    go_online(connection)
    listener.take()

    connection.send_connection_state(conn=False, pv=connection.pv)
    assert listener.take() == [("connection", False)]

    go_online(connection)
    received = listener.take()
    assert [item for item in received if item[0] != "write_access"] == [i for i in FULL_STATE if i[0] != "write_access"]


def test_no_write_access_in_read_only_mode(make_connection, monkeypatch):
    monkeypatch.setattr(pyepics_plugin_component, "is_read_only", lambda: True)
    listener = Listener()
    connection = make_connection(listener)
    go_online(connection)
    connection.send_access_state(True, True)
    assert [item for item in listener.take() if item[0] == "write_access"] == [("write_access", False)]


@pytest.mark.parametrize(
    "old, new, expected",
    [
        (1, 1, True),
        (1, 2, False),
        (None, 0, False),
        (float("nan"), float("nan"), True),
        (float("nan"), 1.0, False),
        (np.array([1, 2]), np.array([1, 2]), True),
        (np.array([1, 2]), np.array([1, 3]), False),
        (None, np.array([1, 2]), False),
    ],
)
def test_is_same(old, new, expected):
    assert is_same(old, new) == expected
