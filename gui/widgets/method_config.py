"""Method Configuration panel — experiment mode, cycle direction, measurements."""

import sys

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QGroupBox, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QPushButton, QRadioButton,
    QCheckBox, QButtonGroup, QWidget, QDoubleSpinBox, QFrame,
)


class MethodConfigPanel(QGroupBox):
    """Experiment mode, cycle direction, and measurement selection.

    Signals
    -------
    mode_changed(bool)
        True when Temperature Cycle mode is active, False for Current Temperature.
    settings_changed()
        Emitted whenever any setting changes (for RUN button validation).
    """

    mode_changed     = Signal(bool)
    settings_changed = Signal()

    def __init__(self, parent=None):
        super().__init__("MEASUREMENT CONFIGURATION", parent)
        # PyInstaller sets ``sys.frozen`` in packaged builds. Keep developer
        # testing controls available when running from source, but out of the
        # user-facing application build.
        self._developer_controls_visible = not getattr(sys, "frozen", False)
        self._build_ui()

    # ── UI construction ──────────────────────────────────────────────────

    def _build_ui(self):
        vbox = QVBoxLayout(self)
        vbox.setContentsMargins(10, 18, 10, 10)
        vbox.setSpacing(14)

        # ── Experiment Mode (segmented toggle) ────────────────────────────
        mode_lbl = QLabel("Experiment Mode:")
        mode_lbl.setStyleSheet("font-weight: bold; background: transparent;")
        vbox.addWidget(mode_lbl)

        toggle = QWidget()
        toggle.setObjectName("SegmentedToggle")
        # Buttons grow with the panel up to this cap; beyond it the section
        # box simply gets more whitespace on the right.
        toggle.setMaximumWidth(460)
        t_hl = QHBoxLayout(toggle)
        t_hl.setContentsMargins(3, 3, 3, 3)
        t_hl.setSpacing(2)

        self.btn_current_t = QPushButton("Current Temperature")
        self.btn_current_t.setCheckable(True)
        self.btn_current_t.setChecked(True)
        self.btn_current_t.setObjectName("SegmentBtn")
        self.btn_current_t.setCursor(Qt.PointingHandCursor)

        self.btn_temp_cycle = QPushButton("Temperature Cycle")
        self.btn_temp_cycle.setCheckable(True)
        self.btn_temp_cycle.setObjectName("SegmentBtn")
        self.btn_temp_cycle.setCursor(Qt.PointingHandCursor)

        self._mode_group = QButtonGroup(self)
        self._mode_group.setExclusive(True)
        self._mode_group.addButton(self.btn_current_t, 0)
        self._mode_group.addButton(self.btn_temp_cycle, 1)
        self._mode_group.idToggled.connect(self._on_mode_toggled)

        t_hl.addWidget(self.btn_current_t, stretch=1)
        t_hl.addWidget(self.btn_temp_cycle, stretch=1)
        vbox.addWidget(toggle)

        # ── Cycle Mode + Measure — shared grid for column alignment ───────
        #
        #   Col 0 (left)                  Col 1 (right)
        #   ────────────────────────────────────────────
        #   "Cycle Mode:" header (spans 2 cols)
        #   [○ Heating Only]              [○ Heating + Cooling]
        #   "Measure:" header (spans 2 cols)
        #   [☐ Seebeck (S)]               [☐ Electrical Conductivity (σ)]
        #
        align_grid = QGridLayout()
        align_grid.setHorizontalSpacing(10)
        align_grid.setVerticalSpacing(6)
        # Col 2 is empty and absorbs all extra width → cols 0 & 1 hug their content
        align_grid.setColumnStretch(0, 0)
        align_grid.setColumnStretch(1, 0)
        align_grid.setColumnStretch(2, 1)

        # — Cycle Mode header —
        cycle_lbl = QLabel("Cycle Mode:")
        cycle_lbl.setStyleSheet("font-weight: bold; background: transparent;")
        align_grid.addWidget(cycle_lbl, 0, 0, 1, 2)

        # — Radio buttons —
        self.radio_heat_only = QRadioButton("Heating Only")
        self.radio_heat_only.setCursor(Qt.PointingHandCursor)

        self.radio_heat_cool = QRadioButton("Heating + Cooling")
        self.radio_heat_cool.setCursor(Qt.PointingHandCursor)

        # Non-exclusive group so we can uncheck all when in Current T mode
        self._cycle_group = QButtonGroup(self)
        self._cycle_group.setExclusive(False)
        self._cycle_group.addButton(self.radio_heat_only)
        self._cycle_group.addButton(self.radio_heat_cool)

        # Manual mutual exclusion + notify RUN-button validator
        self.radio_heat_only.toggled.connect(self._on_heat_only_toggled)
        self.radio_heat_cool.toggled.connect(self._on_heat_cool_toggled)
        self.radio_heat_only.toggled.connect(self.settings_changed)
        self.radio_heat_cool.toggled.connect(self.settings_changed)

        align_grid.addWidget(self.radio_heat_only, 1, 0)
        align_grid.addWidget(self.radio_heat_cool, 1, 1)

        # — Measure header —
        meas_lbl = QLabel("Measure:")
        meas_lbl.setStyleSheet("font-weight: bold; background: transparent;")
        align_grid.addWidget(meas_lbl, 2, 0, 1, 2)

        # — Checkboxes —
        self.chk_seebeck = QCheckBox("Seebeck  (S)")
        self.chk_seebeck.setChecked(False)
        self.chk_seebeck.setCursor(Qt.PointingHandCursor)

        self.chk_conductivity = QCheckBox("Electrical Conductivity  (σ)")
        self.chk_conductivity.setCursor(Qt.PointingHandCursor)

        self.chk_seebeck.stateChanged.connect(self.settings_changed)
        self.chk_conductivity.stateChanged.connect(self.settings_changed)

        align_grid.addWidget(self.chk_seebeck, 3, 0)
        align_grid.addWidget(self.chk_conductivity, 3, 1)

        vbox.addLayout(align_grid)

        # ── Stability wait (visible in Temperature Cycle mode) ───────────
        self._stability_time_row = QWidget()
        stab_hl = QHBoxLayout(self._stability_time_row)
        stab_hl.setContentsMargins(0, 0, 0, 0)
        stab_hl.setSpacing(6)
        stab_lbl = QLabel("Stability wait:")
        stab_lbl.setStyleSheet("background: transparent;")
        stab_tip = (
            "Time to wait after each new temperature set-point before\n"
            "measuring (default 20 min).  The start temperature has no\n"
            "wait — it is measured as soon as the furnace reaches it."
        )
        stab_lbl.setToolTip(stab_tip)
        self.stability_time_spin = QDoubleSpinBox()
        self.stability_time_spin.setRange(1.0, 120.0)
        self.stability_time_spin.setValue(20.0)
        self.stability_time_spin.setSuffix(" min")
        self.stability_time_spin.setDecimals(1)
        self.stability_time_spin.setSingleStep(1.0)
        self.stability_time_spin.setFixedWidth(100)
        self.stability_time_spin.setToolTip(stab_tip)
        stab_note = QLabel("per point · none at start")
        stab_note.setStyleSheet("background: transparent; color: #8a8a8a;")
        stab_hl.addWidget(stab_lbl)
        stab_hl.addWidget(self.stability_time_spin)
        stab_hl.addWidget(stab_note)
        stab_hl.addStretch()
        self._stability_time_row.setVisible(False)
        vbox.addWidget(self._stability_time_row)

        # ── Simulation (no instruments) ──────────────────────────────────
        sim_sep = QFrame()
        sim_sep.setFrameShape(QFrame.Shape.HLine)
        sim_sep.setStyleSheet("background: #404040; max-height: 1px;")
        sim_sep.setVisible(self._developer_controls_visible)
        vbox.addWidget(sim_sep)

        self.chk_simulation = QCheckBox("Simulation mode")
        self.chk_simulation.setCursor(Qt.PointingHandCursor)
        self.chk_simulation.setToolTip(
            "Run without the furnace, power supply, or multimeter.\n"
            "Generates realistic σ and Seebeck data and saves it in\n"
            "the same files and graphs as a real measurement."
        )
        self.chk_simulation.stateChanged.connect(self._on_simulation_toggled)
        self.chk_simulation.stateChanged.connect(self.settings_changed)
        self.chk_simulation.setVisible(self._developer_controls_visible)
        vbox.addWidget(self.chk_simulation)

        self._sim_note = QLabel("No instruments — data is simulated")
        self._sim_note.setStyleSheet("background: transparent; color: #E0A040;")
        self._sim_note.setVisible(False)
        vbox.addWidget(self._sim_note)

        # ── Testing Mode ─────────────────────────────────────────────────
        test_sep = QFrame()
        test_sep.setFrameShape(QFrame.Shape.HLine)
        test_sep.setStyleSheet("background: #404040; max-height: 1px;")
        test_sep.setVisible(self._developer_controls_visible)
        vbox.addWidget(test_sep)

        self.chk_testing = QCheckBox("Testing Mode")
        self.chk_testing.setCursor(Qt.PointingHandCursor)
        self.chk_testing.setToolTip(
            "Enable testing mode to adjust measurement parameters"
        )
        self.chk_testing.stateChanged.connect(self._on_testing_toggled)
        self.chk_testing.stateChanged.connect(self.settings_changed)
        self.chk_testing.setVisible(self._developer_controls_visible)
        vbox.addWidget(self.chk_testing)

        # Seebeck time row (visible only when testing mode is ON)
        self._test_time_row = QWidget()
        test_hl = QHBoxLayout(self._test_time_row)
        test_hl.setContentsMargins(0, 0, 0, 0)
        test_hl.setSpacing(6)
        test_time_lbl = QLabel("Seebeck time:")
        test_time_lbl.setStyleSheet("background: transparent;")
        self.seebeck_time_spin = QDoubleSpinBox()
        self.seebeck_time_spin.setRange(1.0, 60.0)
        self.seebeck_time_spin.setValue(8.0)
        self.seebeck_time_spin.setSuffix(" min")
        self.seebeck_time_spin.setDecimals(1)
        self.seebeck_time_spin.setSingleStep(1.0)
        self.seebeck_time_spin.setFixedWidth(100)
        test_hl.addWidget(test_time_lbl)
        test_hl.addWidget(self.seebeck_time_spin)
        test_hl.addStretch()
        self._test_time_row.setVisible(False)
        vbox.addWidget(self._test_time_row)

        # Initial state: cycle radios disabled, none checked
        self._set_cycle_widgets_enabled(False)

    # ── Slots ─────────────────────────────────────────────────────────────

    def _on_mode_toggled(self, button_id: int, checked: bool):
        if not checked:
            return
        is_cycle = (button_id == 1)
        if is_cycle:
            # Default to Heating Only when switching into cycle mode
            self.radio_heat_only.setChecked(True)
        else:
            # Switching to Current Temperature — uncheck all radios
            self._uncheck_all_radios()
        self._set_cycle_widgets_enabled(is_cycle)
        self.mode_changed.emit(is_cycle)

    def _on_heat_only_toggled(self, checked: bool):
        """Enforce mutual exclusion manually."""
        if checked and self.radio_heat_cool.isChecked():
            self.radio_heat_cool.setChecked(False)

    def _on_heat_cool_toggled(self, checked: bool):
        """Enforce mutual exclusion manually."""
        if checked and self.radio_heat_only.isChecked():
            self.radio_heat_only.setChecked(False)

    def _uncheck_all_radios(self):
        for btn in self._cycle_group.buttons():
            btn.setChecked(False)

    def _set_cycle_widgets_enabled(self, enabled: bool):
        self.radio_heat_only.setEnabled(enabled)
        self.radio_heat_cool.setEnabled(enabled)
        # The stability wait only applies to temperature cycles.
        self._stability_time_row.setVisible(enabled)
        if not enabled:
            self._uncheck_all_radios()

    def _on_testing_toggled(self, state):
        """Show or hide testing-mode parameters."""
        self._test_time_row.setVisible(
            self._developer_controls_visible and bool(state)
        )

    def _on_simulation_toggled(self, state):
        self._sim_note.setVisible(
            self._developer_controls_visible and bool(state)
        )

    # ── Public API ────────────────────────────────────────────────────────

    def is_cycle_mode(self) -> bool:
        return self.btn_temp_cycle.isChecked()

    def is_heating_only(self) -> bool:
        return self.radio_heat_only.isChecked()

    def get_settings(self) -> dict:
        """Return method configuration as a plain dict."""
        return {
            "cycle_mode":           self.is_cycle_mode(),
            "heating_only":         self.is_heating_only(),
            "measure_seebeck":      self.chk_seebeck.isChecked(),
            "measure_conductivity": self.chk_conductivity.isChecked(),
            "testing_mode":         (
                self._developer_controls_visible and self.chk_testing.isChecked()
            ),
            "simulation":           (
                self._developer_controls_visible and self.chk_simulation.isChecked()
            ),
            "seebeck_time_min":     self.seebeck_time_spin.value(),
            "stability_time_min":   self.stability_time_spin.value(),
        }
