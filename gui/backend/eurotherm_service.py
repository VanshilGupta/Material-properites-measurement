"""
Eurotherm Service — Thread-safe furnace temperature control.

Wraps the existing EurothermController so that serial communication
runs on a background QThread and never blocks the GUI.

Architecture
------------
GUI thread                          Worker thread
───────────                         ─────────────
EurothermService  ──signals──►  _EurothermWorker
   (public API)                   (serial I/O)
                  ◄──signals──

All cross-thread calls use Qt's queued signal→slot mechanism.
The GUI thread never touches the serial port directly.

Sharing the furnace with measurements
-------------------------------------
This service owns the ONE connection to the furnace (Windows allows only one
open handle per COM port).  Other worker threads — e.g. the temperature
cycle in ``MeasurementService`` — must reuse it rather than open their own:

    if service.connect_blocking():          # from a worker thread
        service.controller.set_temperature(150.0)

``EurothermController`` serialises every MODBUS transaction with an
internal lock, so those calls interleave safely with the 1 s polling here.

Signals (emitted on the GUI thread)
------------------------------------
temperature_read : float
    Emitted periodically (every POLL_INTERVAL_MS) with the current
    furnace temperature in °C.
set_point_reached : float
    Emitted when the furnace accepts the new set-point.
error_occurred : str
    Emitted on any communication error.
connection_changed : bool
    Emitted when connection state changes (True = connected).
"""

from PySide6.QtCore import QObject, QThread, QTimer, Qt, Signal, Slot
import sys
import pathlib
import threading

# Make the project root importable so we can reuse eurotherm_control.py
_project_root = str(pathlib.Path(__file__).resolve().parent.parent.parent)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from eurotherm_control import EurothermController          # noqa: E402
from constants import (                                    # noqa: E402
    EUROTHERM_COM_PORT,
    EUROTHERM_DEVICE_ADDRESS,
    EUROTHERM_BAUD_RATE,
    EUROTHERM_TIMEOUT,
)
from seebeck_measurement.instruments import get_eurotherm  # noqa: E402

# How long to wait between successive temperature reads.
# Using a single-shot pattern (reschedule *after* each read completes)
# so reads never pile up when the serial port is slow or the furnace
# is under load.  1 s gives a smooth live display at 9600 baud —
# each MODBUS float read is only ~20 bytes each way (~20 ms on wire).
POLL_INTERVAL_MS = 1000


# =====================================================================
# Worker (lives on the background QThread)
# =====================================================================

class _EurothermWorker(QObject):
    """
    Worker that lives on a QThread and owns the serial connection.

    All serial I/O happens here — the GUI never touches the controller
    directly; it invokes slots via queued signal-slot connections.
    """

    # Outbound signals (forwarded to EurothermService → GUI)
    temperature_read        = Signal(float)
    temperature_read_failed = Signal()      # read succeeded protocol-wise but returned None
    set_point_reached       = Signal(float)
    error_occurred          = Signal(str)
    connection_changed      = Signal(bool)
    shutdown_request_finished = Signal()

    def __init__(self):
        super().__init__()
        # get_eurotherm() returns EurothermController (local) or
        # RemoteEurothermController (remote) depending on REMOTE_MODE.
        self._controller = get_eurotherm()
        self._connect_cancel_event = threading.Event()
        # _polling flag controls whether single-shot reschedule continues.
        self._polling: bool = False

    # -- slots invoked from the GUI thread via queued connections -----------

    @Slot()
    def connect_to_furnace(self):
        """Open the serial port and begin periodic temperature polling."""
        try:
            ok = self._controller.connect(
                cancel_event=self._connect_cancel_event
            )
            self.connection_changed.emit(ok)
            if ok:
                # Emit one immediate reading so the UI updates right away.
                temp = self._controller.read_temperature()
                if temp is not None:
                    self.temperature_read.emit(temp)
                self._start_polling()
        except Exception as exc:
            self.error_occurred.emit(str(exc))
            self.connection_changed.emit(False)

    @Slot()
    def ensure_connected(self):
        """Connect only if not already connected.

        Re-opening an already-open port would fail with "Access is denied",
        so callers that merely need a live connection come through here.
        """
        if not self._controller.is_connected():
            self.connect_to_furnace()

    @Slot()
    def disconnect_from_furnace(self):
        """Stop polling and close the serial port."""
        self._stop_polling()
        try:
            self._controller.disconnect()
        except Exception as exc:
            self.error_occurred.emit(str(exc))
        finally:
            self.connection_changed.emit(False)

    @Slot(float)
    def set_temperature(self, target: float):
        """Set the furnace set-point to *target* °C."""
        try:
            if not self._controller.is_connected():
                self.error_occurred.emit("Eurotherm not connected")
                return
            ok = self._controller.set_temperature(target)
            if ok:
                self.set_point_reached.emit(target)
            else:
                self.error_occurred.emit(
                    f"Failed to set temperature to {target:.1f} °C"
                )
        except Exception as exc:
            self.error_occurred.emit(str(exc))

    @Slot(float)
    def set_shutdown_temperature(self, target: float):
        """Best-effort final set-point without reconnecting or waiting long."""
        connected = False
        try:
            connected = bool(self._controller.is_connected())
            if not connected:
                self.error_occurred.emit(
                    f"Eurotherm is not connected; skipping the {target:.1f} °C "
                    "shutdown request"
                )
                return

            # Shutdown must not wait on the normal long instrument timeout.
            # Local serial and remote HTTP controllers expose these timeout
            # values on their active connection/client objects.
            serial_port = getattr(self._controller, "serial", None)
            if serial_port is not None and hasattr(serial_port, "timeout"):
                serial_port.timeout = min(
                    float(serial_port.timeout or 0.4), 0.4
                )
                reconfigure = getattr(serial_port, "_reconfigure_port", None)
                if callable(reconfigure):
                    try:
                        reconfigure()
                    except Exception:
                        pass
            elif hasattr(self._controller, "_req_timeout"):
                self._controller._req_timeout = min(
                    float(self._controller._req_timeout), 0.4
                )

            ok = self._controller.set_temperature(target)
            if ok is False:
                self.error_occurred.emit(
                    f"Failed to request shutdown set-point {target:.1f} °C"
                )
            else:
                self.set_point_reached.emit(target)
        except Exception as exc:
            self.error_occurred.emit(
                f"Could not request shutdown set-point: {exc}"
            )
        finally:
            self._stop_polling()
            if connected:
                self.disconnect_from_furnace()
            self.shutdown_request_finished.emit()

    @Slot(float)
    def set_ramp_rate(self, rate: float):
        """Set the furnace ramp rate in °C/min."""
        try:
            if not self._controller.is_connected():
                self.error_occurred.emit("Eurotherm not connected")
                return
            self._controller.set_ramp_rate(rate)
        except Exception as exc:
            self.error_occurred.emit(str(exc))

    @Slot()
    def read_temperature(self):
        """Read current furnace temperature, emit it, then reschedule."""
        try:
            if not self._controller.is_connected():
                return
            temp = self._controller.read_temperature()
            if temp is not None:
                self.temperature_read.emit(temp)
            else:
                # Controller responded but returned no usable value
                # (bad CRC, short frame, timeout, etc.).
                self.temperature_read_failed.emit()
        except Exception as exc:
            self.error_occurred.emit(str(exc))
        finally:
            # Reschedule only after this read is fully done — prevents overlap.
            if self._polling:
                QTimer.singleShot(POLL_INTERVAL_MS, self.read_temperature)

    # -- internal helpers --------------------------------------------------

    def _start_polling(self):
        """Begin the single-shot polling chain."""
        if self._polling:
            return  # already running
        self._polling = True
        QTimer.singleShot(POLL_INTERVAL_MS, self.read_temperature)

    def _stop_polling(self):
        """Signal the polling chain to stop after the current read."""
        self._polling = False

    def cancel_pending_connection(self):
        """Ask an in-progress port scan/connection attempt to stop."""
        self._connect_cancel_event.set()


# =====================================================================
# Service (public API — lives on the GUI thread)
# =====================================================================

class EurothermService(QObject):
    """
    Public API that the GUI uses.

    Usage
    -----
    >>> service = EurothermService()
    >>> service.temperature_read.connect(update_label)
    >>> service.start()                 # spawns the worker thread
    >>> service.set_temperature(150.0)  # non-blocking, thread-safe
    """

    # Re-export worker signals so the GUI only talks to this object.
    temperature_read        = Signal(float)
    temperature_read_failed = Signal()
    set_point_reached       = Signal(float)
    error_occurred          = Signal(str)
    connection_changed      = Signal(bool)
    shutdown_complete       = Signal()

    # Private signals used to invoke worker slots across threads.
    # Qt delivers these via the worker thread's event loop (queued).
    _request_connect = Signal()
    _request_ensure_connected = Signal()   # blocking — see connect_blocking()
    _request_disconnect = Signal()
    _request_set_temp = Signal(float)
    _request_set_rate = Signal(float)
    _request_read_temp = Signal()
    _request_shutdown_temp = Signal(float)

    def __init__(self, parent: QObject = None):
        super().__init__(parent)
        self._thread = QThread()
        self._worker = _EurothermWorker()
        self._worker.moveToThread(self._thread)

        # Forward worker signals → our own signals (auto-queued because
        # the worker lives on a different thread).
        self._worker.temperature_read.connect(self.temperature_read)
        self._worker.temperature_read_failed.connect(self.temperature_read_failed)
        self._worker.set_point_reached.connect(self.set_point_reached)
        self._worker.error_occurred.connect(self.error_occurred)
        self._worker.connection_changed.connect(self.connection_changed)

        # Wire private request signals → worker slots (queued delivery).
        self._request_connect.connect(self._worker.connect_to_furnace)
        # Blocking: the emitting thread waits until the slot has finished.
        self._request_ensure_connected.connect(
            self._worker.ensure_connected, Qt.ConnectionType.BlockingQueuedConnection
        )
        self._request_disconnect.connect(self._worker.disconnect_from_furnace)
        self._request_set_temp.connect(self._worker.set_temperature)
        self._request_set_rate.connect(self._worker.set_ramp_rate)
        self._request_read_temp.connect(self._worker.read_temperature)
        self._request_shutdown_temp.connect(self._worker.set_shutdown_temperature)
        self._worker.shutdown_request_finished.connect(
            self._on_shutdown_request_finished
        )
        self._thread.finished.connect(self._on_thread_finished)
        self._shutdown_pending = False

    # -- public methods (safe to call from any thread) ---------------------

    def start(self):
        """Start the background thread and connect to the furnace."""
        if self._thread.isRunning():
            return
        self._worker._connect_cancel_event.clear()
        self._thread.start()
        # Emit a signal; Qt queues it for the worker's event loop.
        self._request_connect.emit()

    def stop(self):
        """Disconnect and stop the background thread gracefully."""
        if not self._thread.isRunning():
            return
        self._request_disconnect.emit()
        self._thread.quit()
        self._thread.wait(3000)

    def shutdown_at_temperature(self, target_celsius: float):
        """Try a final set-point asynchronously, then stop the service."""
        if self._shutdown_pending:
            return
        self._shutdown_pending = True

        # Do not reconnect on exit: an unavailable controller must not make
        # application shutdown wait for a port scan or connection timeout.
        if not self._worker._controller.is_connected():
            self._worker.cancel_pending_connection()
            if self._thread.isRunning():
                self._thread.quit()
            else:
                self._shutdown_pending = False
                self.shutdown_complete.emit()
            return

        if not self._thread.isRunning():
            self._worker._connect_cancel_event.clear()
            self._thread.start()
        self._request_shutdown_temp.emit(float(target_celsius))

    @Slot()
    def _on_shutdown_request_finished(self):
        self._thread.quit()

    @Slot()
    def _on_thread_finished(self):
        if self._shutdown_pending:
            self._shutdown_pending = False
            self.shutdown_complete.emit()

    def set_temperature(self, target_celsius: float):
        """Request the furnace to ramp to *target_celsius* °C."""
        self._request_set_temp.emit(target_celsius)

    def set_ramp_rate(self, rate_per_min: float):
        """Set the furnace ramp rate in °C/min before sending a setpoint."""
        self._request_set_rate.emit(rate_per_min)

    def read_temperature(self):
        """Request a single temperature reading (result via signal)."""
        self._request_read_temp.emit()

    # -- sharing the connection with other worker threads ------------------

    @property
    def controller(self):
        """The shared furnace controller (local or remote).

        Safe to call from any worker thread — transactions are serialised
        inside the controller.  Do NOT connect/disconnect it directly; use
        :meth:`connect_blocking` and :meth:`stop` so the live display and
        status indicators stay in sync.
        """
        return self._worker._controller

    def connect_blocking(self) -> bool:
        """Make sure the furnace is connected; wait for the outcome.

        Runs the connect on this service's thread (so polling and the
        status indicator start as usual) and blocks the CALLER until it is
        done.  Call it from a worker thread only: from the GUI thread it
        would freeze the UI while the port is probed, and from this
        service's own thread it would deadlock.

        Returns:
            True if the controller is connected afterwards.
        """
        if not self._thread.isRunning():
            return False
        if QThread.currentThread() in (self._thread, self.thread()):
            raise RuntimeError(
                "connect_blocking() must be called from a worker thread"
            )
        self._request_ensure_connected.emit()
        return self.controller.is_connected()
