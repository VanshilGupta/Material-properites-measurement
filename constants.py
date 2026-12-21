"""Shared constants and a small temperature-reading helper.

Holds VISA resource strings, Eurotherm serial settings, sample defaults,
and the parameters used by ``measure_sigma.py``.  Seebeck-specific
parameters live in ``seebeck_measurement/config.py``.

Settings come from ``settings.ini``
-----------------------------------
Every machine-specific value below (remote mode, host/token, VISA strings,
Eurotherm COM port, sample defaults) is read from ``settings.ini`` via
``app_config`` — edit that file, not this one.  The constant *names* are
unchanged, so ``from constants import ...`` works as always.  See
``settings.example.ini`` for the documented template.

Remote Mode
-----------
``[mode] remote = true`` runs the GUI on a separate PC while the instruments
stay on the lab PC.  The lab PC must be running ``instrument_server.py``.
Point ``[remote] host`` at its LAN IP (or ``localhost`` for testing) and set
``[remote] token`` to the same value used by the server.
"""

import math
from typing import Optional

from app_config import settings as _settings

# ============================================================================
# Remote Instrument Mode
# ============================================================================

# Set True on your PC when instruments live on a remote lab PC.
REMOTE_MODE = _settings.remote_mode

# IP address (or hostname) of the lab PC running instrument_server.py.
INSTRUMENT_SERVER_HOST = _settings.remote_host

# Port the instrument server listens on.
INSTRUMENT_SERVER_PORT = _settings.remote_port

# Shared secret token — must match instrument_server.py on the lab PC.
INSTRUMENT_SERVER_TOKEN = _settings.remote_token

# ============================================================================
# Instrument Resource Strings (VISA Addresses)
# ============================================================================

# DAQ (Data Acquisition) - Keithley DAQ6510 Multimeter
DAQ_RESOURCE = _settings.daq_resource

# Power Supply - Keithley 2230-30-1 Power Supply
PS_RESOURCE = _settings.ps_resource

# ============================================================================
# Eurotherm Temperature Controller Configuration
# ============================================================================

# COM port number for Eurotherm (e.g., 5 for COM5) — tried first on connect
EUROTHERM_COM_PORT = _settings.eurotherm_com_port

# MODBUS device address (default: 1)
EUROTHERM_DEVICE_ADDRESS = _settings.eurotherm_device_address

# Serial communication settings
EUROTHERM_BAUD_RATE = _settings.eurotherm_baud_rate
EUROTHERM_TIMEOUT = _settings.eurotherm_timeout  # seconds

# Port auto-detection: if the configured COM port doesn't answer, scan every
# serial port on the PC and probe each for a Eurotherm (see eurotherm_control).
EUROTHERM_AUTO_DETECT = _settings.eurotherm_auto_detect
EUROTHERM_PROBE_TIMEOUT = _settings.eurotherm_probe_timeout  # seconds per probe

# Temperature stabilization parameters
EUROTHERM_STABILITY_TOLERANCE = 1.0    # °C deviation allowed
EUROTHERM_STABILITY_TIME = 60.0        # seconds to hold within tolerance
EUROTHERM_STABILITY_TIMEOUT = 1800.0   # 30 min max wait time
EUROTHERM_CHECK_INTERVAL = 5.0         # seconds between temperature checks

# Default temperature sweep parameters
DEFAULT_START_TEMP = 50.0    # °C
DEFAULT_END_TEMP = 200.0     # °C
DEFAULT_TEMP_STEP = 25.0     # °C
DEFAULT_RAMP_RATE = 10.0     # °C/min
MAX_FURNACE_TEMP_C = 500.0  # °C — GUI setpoint and cycle limit

# ============================================================================
# Sigma (Conductivity) Measurement - Van der Pauw
# ============================================================================

# Default sample dimensions
DEFAULT_SAMPLE_THICKNESS = _settings.default_sample_thickness_mm  # mm
DEFAULT_SAMPLE_DIAMETER = _settings.default_sample_diameter_mm  # mm

# Known resistor value for current measurement (Ohms)
KNOWN_RESISTOR = 0.1029

# Power supply voltage for sigma measurement (Volts)
SIGMA_PS_VOLTAGE = 0.5

# Van der Pauw iteration parameters
VDP_MAX_ITERATIONS = 100
VDP_TOLERANCE = 1e-6

# Measurement current (Amps)
MEASUREMENT_CURRENT = 0.1

# Current measurement voltage limit (Volts)
CURRENT_MEASUREMENT_VOLTAGE = 5.0

# ============================================================================
# DAQ Configuration for Sigma Measurement
# ============================================================================

# DAQ timeout (milliseconds)
DAQ_TIMEOUT = 20000
# The live thermocouple scan needs more time than a simple identity probe.
SAMPLE_DISPLAY_TIMEOUT_MS = 8000

# Integration time (number of power line cycles)
DAQ_NPLC = 5

# Voltage range (Volts)
DAQ_VOLTAGE_RANGE = 1.0


# ============================================================================
# Shared Helpers
# ============================================================================

# Plausible range for a real furnace/thermocouple reading (°C).  Anything
# outside it is an instrument fault, e.g. an open thermocouple, for which the
# DAQ reports an overflow of 9.9e37.
TEMP_VALID_MIN_C = -50.0
TEMP_VALID_MAX_C = 1400.0


def is_valid_temperature(value) -> bool:
    """True if ``value`` is a finite reading inside the plausible range."""
    try:
        t = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(t) and TEMP_VALID_MIN_C <= t <= TEMP_VALID_MAX_C


def reference_temperature_c(response: str) -> Optional[float]:
    """Cold-junction temperature (°C) for channel 111 from a REFTEMP? reply.

    ``:CAL:PROT:CARD1:REFTEMP?`` returns the card's junction sensors.
    Seebeck uses the same reply: index 4 is the junction for channel 111
    (thermocouple 2), index 1 is the other junction.
    """
    try:
        values = [float(x) for x in str(response).strip().split(",") if x.strip()]
    except (TypeError, ValueError):
        return None
    for idx in (4, 1):
        if idx < len(values) and is_valid_temperature(values[idx]) and values[idx] > 0:
            return float(values[idx])
    return None


def sample_temperature_to_record(reading, reference) -> Optional[float]:
    """Temperature (°C) to store for a channel-111 reading, or None.

    A type-K result of 0 °C is 0 mV. With the cold junction left at a
    simulated 0 °C, that is what the DAQ reports when the sample is at room
    temperature — the same temperature as the terminals. The card's
    reference-junction sensor is that temperature, so it replaces a
    non-positive reading. A failed read (no number, or an overflow) is not
    replaced: the sample is not known to be at the terminal temperature.
    """
    if not is_valid_temperature(reading):
        return None
    reading = round(float(reading), 1)
    if reading > 0:
        return reading
    if is_valid_temperature(reference):
        reference = round(float(reference), 1)
        if reference > 0:
            return reference
    return None


# Sigma sample temperature is the mean of these two type-K thermocouples.
# 101 is side A (Seebeck T₁), 111 is side B (Seebeck T₂).
SIGMA_SAMPLE_CHANNELS = (101, 111)

# Index into a ``:CAL:PROT:CARD1:REFTEMP?`` reply. Seebeck uses the same
# layout: index 1 is thermocouple 1 (channel 101), index 4 is thermocouple 2
# (channel 111).
_CHANNEL_REF_INDEX = {101: 1, 111: 4}


def reference_temperature_for_channel(response: str, channel: int) -> Optional[float]:
    """Cold-junction temperature (°C) for one sample thermocouple, or None."""
    idx = _CHANNEL_REF_INDEX.get(int(channel))
    if idx is None:
        return None
    try:
        values = [float(x) for x in str(response).strip().split(",") if x.strip()]
    except (TypeError, ValueError):
        return None
    if idx < len(values) and is_valid_temperature(values[idx]) and values[idx] > 0:
        return float(values[idx])
    return None


def thermocouple_temperature_c(voltage_volts, reference_c) -> Optional[float]:
    """One type-K temperature (°C).
    """
    if not is_valid_temperature(reference_c) or float(reference_c) <= 0:
        return None
    try:
        volts = float(voltage_volts)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(volts) or abs(volts) > DAQ_VOLTAGE_RANGE:
        return None
    from seebeck_measurement.temperature_conversion import (
        temp_to_voltage, voltage_to_temp,
    )
    millivolts = volts * 1e3
    cold_junction_mv = float(temp_to_voltage(float(reference_c)))
    temperature = float(voltage_to_temp(millivolts + cold_junction_mv))
    if not math.isfinite(temperature):
        return None
    return temperature


def sigma_temperature_from_voltages(v101, v111, ref101, ref111) -> Optional[float]:
    """Sigma sample temperature (°C): mean of channels 101 and 111.

    """
    kept = [
        temperature for temperature in (
            thermocouple_temperature_c(v101, ref101),
            thermocouple_temperature_c(v111, ref111),
        )
        if temperature is not None
    ]
    if not kept:
        return None
    return round(sum(kept) / len(kept), 2)


def mean_sigma_temperature(ch101, ch111, ref101=None, ref111=None) -> Optional[float]:
    """Mean of two DAQ temperature-mode readings (°C).


    Returns the mean of the channels that remain, the one remaining channel,
    or None when neither channel can be used.
    """
    direct101 = sample_temperature_to_record(ch101, None)
    direct111 = sample_temperature_to_record(ch111, None)

    def resolved(reading, reference, other_direct):
        direct = sample_temperature_to_record(reading, None)
        if direct is not None:
            return direct
        if other_direct is not None:
            return None
        return sample_temperature_to_record(reading, reference)

    kept = [
        value for value in (
            resolved(ch101, ref101, direct111),
            resolved(ch111, ref111, direct101),
        )
        if value is not None
    ]
    if not kept:
        return None
    return round(sum(kept) / len(kept), 2)


def _configure_sample_thermocouple(daq, channel: int = 111) -> None:
    """One channel as a type-K thermocouple with the internal cold junction.

    The unqualified transducer commands are the ones this instrument already
    measures with. The channel-qualified commands, including the internal
    reference junction, are sent as well: a simulated 0 °C junction makes a
    room-temperature sample read 0 °C.
    """
    channel = int(channel)
    daq.write(f"ROUT:SCAN (@{channel})")
    daq.write(f'SENS:FUNC "TEMP", (@{channel})')
    daq.write("SENS:TEMP:TRAN TC")
    daq.write("SENS:TEMP:TYPE K")
    for command in (
        f"SENS:TEMP:TRAN TC, (@{channel})",
        f"SENS:TEMP:TC:TYPE K, (@{channel})",
        f"SENS:TEMP:TC:RJUN:RSEL INT, (@{channel})",
    ):
        try:
            daq.write(command)
        except Exception:
            pass


def _read_configured_channel(daq, channel: int):
    """Raw temperature from a channel, or None if that read failed."""
    try:
        _configure_sample_thermocouple(daq, channel)
        return float(daq.query("READ?").strip())
    except Exception:
        return None


def _read_display_channels(daq, *, native_temperature: bool = False):
    """Read channels 101 and 111 individually, without resetting the DAQ.

    Called only when no measurement is using the instrument. Closing one
    channel and making a direct reading avoids depending on the previous
    scan configuration or the instrument's reading buffer.
    """
    channels = "(@101,111)"
    readings = {}
    try:
        daq.write("ROUT:OPEN:ALL")
        daq.write("FORM:DATA ASC")
        if native_temperature:
            # DAQ6510's built-in type-K conversion and internal cold junction.
            daq.write(f'SENS:FUNC "TEMP", {channels}')
            daq.write(f"SENS:TEMP:TRAN TC, {channels}")
            daq.write(f"SENS:TEMP:TC:TYPE K, {channels}")
            daq.write(f"SENS:TEMP:TC:RJUN:RSEL INT, {channels}")
            daq.write(f"SENS:TEMP:UNIT CELS, {channels}")
            daq.write(f"SENS:TEMP:ODET ON, {channels}")
        else:
            daq.write(f'SENS:FUNC "VOLT:DC", {channels}')
            daq.write(f"VOLT:RANG {DAQ_VOLTAGE_RANGE:g}, {channels}")
            daq.write(f"VOLT:NPLC {DAQ_NPLC:g}, {channels}")
        daq.write("COUN 1")
        for channel in SIGMA_SAMPLE_CHANNELS:
            try:
                daq.write("ROUT:OPEN:ALL")
                daq.write(f"ROUT:CLOS (@{channel})")
                readings[channel] = float(daq.query("READ?").strip())
            except Exception:
                try:
                    daq.write("ABOR")
                except Exception:
                    pass
    except Exception:
        try:
            daq.write("ABOR")
        except Exception:
            pass
    finally:
        try:
            daq.write("ROUT:OPEN:ALL")
        except Exception:
            pass
    return tuple(readings.get(channel) for channel in SIGMA_SAMPLE_CHANNELS)


def _read_thermocouple_voltages(daq):
    """DC volts for channels 101 and 111, read the way Seebeck reads them.

    The cold-junction query has to be done before this. ``*RST`` opens every
    relay the conductivity measurement left closed, then one scan reads
    ``[101, 106, 111, 116, 111, 106, 101]`` — Seebeck's scan list. Each
    thermocouple is read twice and those two voltages are averaged, which is
    what Seebeck averages before converting to temperature.

    Returns ``(voltage_101, voltage_111)`` in volts, or ``(None, None)``.
    """
    channels = [101, 106, 111, 116, 111, 106, 101]
    try:
        channel_str = ",".join(str(ch) for ch in channels)
        daq.write("*RST")
        daq.write(f"ROUT:SCAN (@{channel_str})")
        daq.write(f'SENS:FUNC "VOLT:DC", (@{channel_str})')
        daq.write(f"VOLT:RANG {DAQ_VOLTAGE_RANGE:g}, (@{channel_str})")
        daq.write(f"VOLT:NPLC {DAQ_NPLC:g}, (@{channel_str})")
        daq.write("INIT")
        daq.query("*OPC?")
        raw = daq.query(
            f'TRAC:DATA? 1,{len(channels)},"defbuffer1", READ, REL'
        )
        values = str(raw).strip().split(",")
        voltages = [float(values[i]) for i in range(0, len(values), 2)]
        if len(voltages) < len(channels):
            return None, None
        voltage_101 = (voltages[0] + voltages[6]) / 2.0
        voltage_111 = (voltages[2] + voltages[4]) / 2.0
        return voltage_101, voltage_111
    except Exception:
        return None, None


def read_thermocouple_temperature(daq) -> Optional[float]:
    """One channel-111 sample temperature (°C) from an open DAQ session."""
    reading = _read_configured_channel(daq, 111)
    reference = None
    if sample_temperature_to_record(reading, None) is None:
        try:
            reference = reference_temperature_for_channel(
                daq.query(":CAL:PROT:CARD1:REFTEMP?"), 111
            )
        except Exception:
            reference = None
    return sample_temperature_to_record(reading, reference)


def read_sigma_sample_temperature_from(daq, *, display_only: bool = False) -> Optional[float]:
    """Mean of channels 101 and 111 (°C), read and converted like Seebeck.

    The card's cold-junction temperatures are read first. The DAQ is then
    reset and channels 101 and 111 are scanned as DC voltage with Seebeck's
    scan list, range, and integration time. Each thermocouple voltage is the
    average of its two scans, and that channel's cold-junction voltage is
    added before the type-K conversion.

    Display reads use only channels 101 and 111, with the same cold-junction
    conversion. If the reference-junction query or voltage scan is unavailable,
    use the DAQ's internally compensated thermocouple mode for the display.
    """
    try:
        reply = daq.query(":CAL:PROT:CARD1:REFTEMP?")
    except Exception:
        reply = ""
    ref101 = reference_temperature_for_channel(reply, 101)
    ref111 = reference_temperature_for_channel(reply, 111)
    if display_only:
        if ref101 is not None or ref111 is not None:
            v101, v111 = _read_display_channels(daq)
            temperature = sigma_temperature_from_voltages(v101, v111, ref101, ref111)
            if temperature is not None and is_valid_temperature(temperature):
                return temperature
        # Some cards/firmware do not return the protected reference query.
        # The instrument can still measure the thermocouples directly.
        readings = _read_display_channels(daq, native_temperature=True)
        valid = [float(t) for t in readings if is_valid_temperature(t)]
        return round(sum(valid) / len(valid), 2) if valid else None

    v101, v111 = _read_thermocouple_voltages(daq)
    return sigma_temperature_from_voltages(v101, v111, ref101, ref111)


def read_sigma_sample_temperature(
    *, timeout_ms: Optional[int] = None, display_only: bool = False
) -> Optional[float]:
    """Sample temperature for σ: mean of thermocouple channels 101 and 111.

    Each channel is read as a voltage and converted the way Seebeck converts
    it, with that channel's cold-junction voltage added. Local mode reads
    both channels on one DAQ session. Remote mode asks
    ``instrument_server.py`` for ``/sample_temperature``. Returns None when
    neither channel has a voltage and a cold junction.

    ``timeout_ms`` optionally limits local VISA operations for display
    polling. Remote reads retain their normal HTTP timeout.
    ``display_only`` selects the two-channel scan for the live temperature.
    """
    if REMOTE_MODE:
        try:
            import requests
            base_url = f"http://{INSTRUMENT_SERVER_HOST}:{INSTRUMENT_SERVER_PORT}"
            endpoint = "/display_sample_temperature" if display_only else "/sample_temperature"
            resp = requests.get(
                base_url + endpoint,
                headers={"X-Token": INSTRUMENT_SERVER_TOKEN},
                timeout=45 if display_only else 20,
            )
            if display_only and resp.status_code in (404, 405):
                # An older instrument server has only the experimental sample
                # endpoint. This polling call is still made while the DAQ is idle.
                resp = requests.get(
                    base_url + "/sample_temperature",
                    headers={"X-Token": INSTRUMENT_SERVER_TOKEN},
                    timeout=45,
                )
            resp.raise_for_status()
            temperature = resp.json()["temperature"]
            return float(temperature) if is_valid_temperature(temperature) else None
        except Exception:
            return None

    try:
        import pyvisa
        rm = pyvisa.ResourceManager()
        if timeout_ms is None:
            daq = rm.open_resource(DAQ_RESOURCE)
        else:
            daq = rm.open_resource(
                DAQ_RESOURCE, open_timeout=timeout_ms, timeout=timeout_ms,
            )
        try:
            return read_sigma_sample_temperature_from(daq, display_only=display_only)
        finally:
            daq.close()
    except Exception:
        return None


def read_current_temperature() -> Optional[float]:
    """Read the current sample temperature from the DAQ's type-K thermocouple.

    Local mode: opens the DAQ via pyvisa, configures channel 111 as a
    type-K thermocouple, and queries one reading.

    Remote mode: forwards the request to ``instrument_server.py`` over
    HTTP.

    Returns:
        Temperature in °C, or ``None`` if the read failed or the value is
        not a plausible temperature. A 0 °C reading is not returned: it is
        replaced with the card's reference-junction temperature when that
        sensor has a real value, and dropped otherwise. Callers must handle
        ``None``: a made-up value would end up in folder names and data
        files as if it had been measured.
    """
    t = _read_daq_temperature()
    return float(t) if is_valid_temperature(t) and float(t) > 0 else None


def _read_daq_temperature():
    """Sample temperature from channel 111, or ``None`` if the read failed."""
    if REMOTE_MODE:
        try:
            import requests
            url = f"http://{INSTRUMENT_SERVER_HOST}:{INSTRUMENT_SERVER_PORT}/temperature"
            resp = requests.get(
                url,
                headers={"X-Token": INSTRUMENT_SERVER_TOKEN},
                timeout=10,
            )
            resp.raise_for_status()
            return float(resp.json()["temperature"])
        except Exception:
            return None

    try:
        import pyvisa
        rm = pyvisa.ResourceManager()
        daq = rm.open_resource(DAQ_RESOURCE)
        try:
            return read_thermocouple_temperature(daq)
        finally:
            daq.close()
    except Exception:
        return None
