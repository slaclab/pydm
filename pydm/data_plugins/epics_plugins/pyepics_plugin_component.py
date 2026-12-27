import logging
import threading

import epics
import numpy as np
from pydm.data_plugins import is_read_only
from pydm.data_plugins.plugin import PyDMConnection, PyDMPlugin
from qtpy.QtCore import Qt, Signal, Slot
from qtpy.QtWidgets import QApplication

try:
    from epics import utils3

    utils3.EPICS_STR_ENCODING = "latin-1"
except Exception:
    pass

logger = logging.getLogger(__name__)

int_types = set(
    (
        epics.dbr.INT,
        epics.dbr.CTRL_INT,
        epics.dbr.TIME_INT,
        epics.dbr.ENUM,
        epics.dbr.CTRL_ENUM,
        epics.dbr.TIME_ENUM,
        epics.dbr.TIME_LONG,
        epics.dbr.LONG,
        epics.dbr.CTRL_LONG,
        epics.dbr.CHAR,
        epics.dbr.TIME_CHAR,
        epics.dbr.CTRL_CHAR,
        epics.dbr.TIME_SHORT,
        epics.dbr.CTRL_SHORT,
    )
)

float_types = set(
    (
        epics.dbr.CTRL_FLOAT,
        epics.dbr.FLOAT,
        epics.dbr.TIME_FLOAT,
        epics.dbr.CTRL_DOUBLE,
        epics.dbr.DOUBLE,
        epics.dbr.TIME_DOUBLE,
    )
)


def is_same(old, new):
    """
    Check if a new value is the same as the last one, in which case there is no need to tell the widgets about it.

    NaN is considered to be the same as NaN. It is what EPICS uses for alarm limits which are not set, so treating it as
    a change would mean sending those limits again along with every single update of the PV.
    """
    if isinstance(old, np.ndarray) or isinstance(new, np.ndarray):
        return np.array_equal(old, new)
    return old == new or (old != old and new != new)


class Connection(PyDMConnection):
    # Requests a call of _update_new_listeners() from the event loop of the thread this object lives in.
    _new_listeners_signal = Signal()

    def __init__(self, channel, pv, protocol=None, parent=None):
        super().__init__(channel, pv, protocol, parent)
        self.app = QApplication.instance()
        self.pv = None
        self._write_access = None
        self.clear_cache()

        # Channel access callbacks run in a thread of their own. This makes sure that the order in which signals are
        # emitted by that thread and by the main thread always matches the actual state of the PV. It must not be held
        # while calling into channel access.
        self._state_lock = threading.RLock()
        self._update_pending = False
        self._joined_late = False
        self._new_listeners_signal.connect(self._update_new_listeners, Qt.QueuedConnection)

        # The listener and all of the callbacks are set up before there is a PV, so that nothing can be missed. The PV
        # is monitored in its "ctrl" form, which means that every event has all of the metadata. There is no need to
        # request any of it separately.
        self.add_listener(channel)
        self.pv = epics.PV(
            pv,
            callback=self.send_new_value,
            connection_callback=self.send_connection_state,
            form="ctrl",
            auto_monitor=epics.dbr.DBE_VALUE | epics.dbr.DBE_ALARM | epics.dbr.DBE_PROPERTY,
            access_callback=self.send_access_state,
        )

    def clear_cache(self):
        self._value = None
        self._char_value = None
        self._ftype = None
        self._severity = None
        self._precision = None
        self._enum_strs = None
        self._unit = None
        self._upper_ctrl_limit = None
        self._lower_ctrl_limit = None
        self._upper_alarm_limit = None
        self._lower_alarm_limit = None
        self._upper_warning_limit = None
        self._lower_warning_limit = None
        self._timestamp = None

    def send_new_value(self, value=None, char_value=None, count=None, ftype=None, *args, **kws):
        with self._state_lock:
            self.update_ctrl_vars(**kws)

            if value is not None and not is_same(self._value, value):
                self._value = value
                self._char_value = char_value
                self._ftype = ftype
                self._emit_value()

    def _emit_value(self):
        """Emit the last value that was received, using the signal which matches its type."""
        if isinstance(self._value, np.ndarray):
            self.new_value_signal[np.ndarray].emit(self._value)
        elif self._ftype in int_types:
            try:
                self.new_value_signal[int].emit(int(self._value))
            except (ValueError, TypeError):  # This happens when a string is empty
                # HACK since looks like for PyEpics a 1 element array
                # is in fact a scalar. =( I will try to address this
                # with Matt Newville
                self.new_value_signal[str].emit(self._char_value)
        elif self._ftype in float_types:
            self.new_value_signal[float].emit(float(self._value))
        else:
            self.new_value_signal[str].emit(self._char_value)

    def update_ctrl_vars(
        self,
        units=None,
        enum_strs=None,
        severity=None,
        upper_ctrl_limit=None,
        lower_ctrl_limit=None,
        precision=None,
        upper_alarm_limit=None,
        lower_alarm_limit=None,
        upper_warning_limit=None,
        lower_warning_limit=None,
        timestamp=None,
        *args,
        **kws,
    ):
        """Callback invoked when there is a change any of these variables. For a full description see:
        https://cars9.uchicago.edu/software/python/pyepics3/pv.html#user-supplied-callback-functions
        """
        if severity is not None and self._severity != severity:
            self._severity = severity
            self.new_severity_signal.emit(int(severity))
        if precision is not None and self._precision != precision:
            self._precision = precision
            self.prec_signal.emit(precision)
        if enum_strs is not None:
            try:
                enum_strs = tuple(b.decode(encoding="ascii") for b in enum_strs)
            except AttributeError:
                pass
            if self._enum_strs != enum_strs:
                self._enum_strs = enum_strs
                self.enum_strings_signal.emit(enum_strs)
        if units is not None and len(units) > 0:
            if isinstance(units, bytes):
                units = units.decode()
            if self._unit != units:
                self._unit = units
                self.unit_signal.emit(units)
        if upper_ctrl_limit is not None and not is_same(self._upper_ctrl_limit, upper_ctrl_limit):
            self._upper_ctrl_limit = upper_ctrl_limit
            self.upper_ctrl_limit_signal.emit(upper_ctrl_limit)
        if lower_ctrl_limit is not None and not is_same(self._lower_ctrl_limit, lower_ctrl_limit):
            self._lower_ctrl_limit = lower_ctrl_limit
            self.lower_ctrl_limit_signal.emit(lower_ctrl_limit)
        if upper_alarm_limit is not None and not is_same(self._upper_alarm_limit, upper_alarm_limit):
            self._upper_alarm_limit = upper_alarm_limit
            self.upper_alarm_limit_signal.emit(upper_alarm_limit)
        if lower_alarm_limit is not None and not is_same(self._lower_alarm_limit, lower_alarm_limit):
            self._lower_alarm_limit = lower_alarm_limit
            self.lower_alarm_limit_signal.emit(lower_alarm_limit)
        if upper_warning_limit is not None and not is_same(self._upper_warning_limit, upper_warning_limit):
            self._upper_warning_limit = upper_warning_limit
            self.upper_warning_limit_signal.emit(upper_warning_limit)
        if lower_warning_limit is not None and not is_same(self._lower_warning_limit, lower_warning_limit):
            self._lower_warning_limit = lower_warning_limit
            self.lower_warning_limit_signal.emit(lower_warning_limit)
        if timestamp is not None and self._timestamp != timestamp:
            self._timestamp = timestamp
            self.timestamp_signal.emit(timestamp)

    def _emit_state(self):
        """Emit everything that is known about the PV, for the benefit of listeners that were not there from the start."""
        self.connection_state_signal.emit(True)
        if self._write_access is not None:
            self.write_access_signal.emit(self._write_access)

        state = {
            "units": self._unit,
            "enum_strs": self._enum_strs,
            "severity": self._severity,
            "upper_ctrl_limit": self._upper_ctrl_limit,
            "lower_ctrl_limit": self._lower_ctrl_limit,
            "precision": self._precision,
            "upper_alarm_limit": self._upper_alarm_limit,
            "lower_alarm_limit": self._lower_alarm_limit,
            "upper_warning_limit": self._upper_warning_limit,
            "lower_warning_limit": self._lower_warning_limit,
            "timestamp": self._timestamp,
            "value": self._value,
            "char_value": self._char_value,
            "ftype": self._ftype,
        }
        # Without anything in the cache, all of this is considered to be new.
        self.clear_cache()
        self.send_new_value(**state)

    def send_access_state(self, read_access, write_access, *args, **kws):
        if is_read_only():
            write_access = False

        with self._state_lock:
            if write_access is not None and self._write_access != write_access:
                self._write_access = write_access
                self.write_access_signal.emit(write_access)

    def send_connection_state(self, conn=None, pv=None, *args, **kws):
        with self._state_lock:
            self.connected = conn
            if conn:
                # Channel access is going to send an event with the current value and all of the metadata next.
                self.clear_cache()
            self.connection_state_signal.emit(conn)
        if conn and pv is not None:
            # Do not rely on there being an access rights event, since PyEpics does not do so either.
            self.send_access_state(epics.ca.read_access(pv.chid) == 1, epics.ca.write_access(pv.chid) == 1)

    @Slot(int)
    @Slot(float)
    @Slot(str)
    @Slot(np.ndarray)
    def put_value(self, new_val):
        if is_read_only():
            return

        if self.pv.write_access:
            try:
                self.pv.put(new_val)
            except Exception as e:
                logger.exception("Unable to put %s to %s.  Exception: %s", new_val, self.pv.pvname, str(e))

    def add_listener(self, channel):
        super().add_listener(channel)
        with self._state_lock:
            if self.pv is not None:
                self._joined_late = True
            # Many widgets may be added while a display is being created. Waiting for that to be finished means that the
            # state is sent once to all of them, instead of being sent to every one of them for each one that is added.
            if not self._update_pending:
                self._update_pending = True
                self._new_listeners_signal.emit()
        # If the channel is used for writing to PVs, hook it up to the 'put' methods.
        if channel.value_signal is not None:
            for signal_type in (str, int, float, np.ndarray):
                try:
                    channel.value_signal[signal_type].connect(self.put_value, Qt.QueuedConnection)
                # When signal type can't be found, PyQt5 throws KeyError here, but PySide6 index error.
                # If signal type exists but doesn't match the slot, TypeError gets thrown.
                except (KeyError, IndexError, TypeError):
                    pass

    @Slot()
    def _update_new_listeners(self):
        """Tell the listeners that were added since the last call about the state of the PV."""
        with self._state_lock:
            joined_late = self._joined_late
            self._update_pending = False
            self._joined_late = False
            if not self.connected:
                self.connection_state_signal.emit(False)
            elif joined_late:
                self._emit_state()

    def close(self):
        try:
            self.pv.clear_callbacks()
            self.pv.access_callbacks = []
            self.pv.connection_callbacks = []
            self.pv.disconnect()
        except KeyError:
            # The PV was no longer available.
            pass


class PyEPICSPlugin(PyDMPlugin):
    # NOTE: protocol is intentionally "None" to keep this plugin from getting directly imported.
    # If this plugin is chosen as the One True EPICS Plugin in epics_plugin.py, the protocol will
    # be properly set before it is used.
    protocol = None
    connection_class = Connection
