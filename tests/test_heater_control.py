"""The gradient heater must be configured only once per heating phase."""

from unittest.mock import Mock, call

import pytest

from seebeck_measurement.measurement import SeebeckMeasurement


@pytest.fixture
def measurement():
    # Construct local controllers without opening any real VISA connections.
    measurement = SeebeckMeasurement(
        daq_resource="mock-daq", ps_resource="mock-ps", enable_plotting=False
    )
    measurement.ps = Mock()
    return measurement


@pytest.mark.parametrize("first, second", [(1, 2), (2, 1)])
def test_heaters_are_enabled_once_per_phase(measurement, first, second):
    measurement.T1 = [26.0 if first == 1 else 25.0]
    measurement.T2 = [25.0 if first == 1 else 26.0]

    # Simulate the control call after every reading in an entire 240 s run.
    for elapsed in range(241):
        measurement.control_heaters(elapsed, 240.0)

    assert measurement.ps.method_calls == [
        call.enable_heater(first),
        call.turn_off_all_channels(),
        call.enable_heater(second),
        call.turn_off_all_channels(),
    ]

    # The same measurement object can start another run independently.
    measurement.reset_data()
    measurement.ps.reset_mock()
    measurement.T1 = [26.0]
    measurement.T2 = [25.0]
    measurement.control_heaters(0.0, 240.0)
    measurement.control_heaters(1.0, 240.0)
    assert measurement.ps.method_calls == [call.enable_heater(1)]


def test_heater_is_not_activated_after_its_phase_has_elapsed(measurement):
    measurement.T1 = [26.0]
    measurement.T2 = [25.0]

    # A slow first reading arrives after the first heating window.
    measurement.control_heaters(61.0, 240.0)
    assert measurement.ps.method_calls == [call.turn_off_all_channels()]

    measurement.reset_data()
    measurement.ps.reset_mock()
    measurement.T1 = [26.0]
    measurement.T2 = [25.0]
    measurement.control_heaters(0.0, 240.0)
    measurement.control_heaters(60.0, 240.0)
    measurement.control_heaters(120.0, 240.0)

    # The second heating window is already over when the next reading arrives.
    measurement.control_heaters(181.0, 240.0)
    assert measurement.ps.method_calls == [
        call.enable_heater(1),
        call.turn_off_all_channels(),
        call.turn_off_all_channels(),
    ]
