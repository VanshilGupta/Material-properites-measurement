from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QSpinBox, QLabel, QPushButton
from PySide6.QtCore import QTimer
from .test import LockinAmplifier, tau_map, sens_map
import pyqtgraph as pg 
from collections import deque
import numpy as np


def tau_changed(value):
    lockin.changeTau(value)

def sens_changed(value):
    lockin.changeSens(value)

def get_readings():
    r, x, y = map(float, lockin.query("SNAP? 3,1,2").split(','))
    return {"R": r, "X": x, "Y": y}

def start_acquisition():
    timer.start()
    start.setDisabled(True)
    stop.setDisabled(False)
    clear.setDisabled(True)

def stop_acquisition():
    timer.stop()
    stop.setDisabled(True)
    start.setDisabled(False)
    clear.setDisabled(False)

def change_rate():
    timer.setInterval(round(1000/rate.value()))

def clear_graph():
    graph.clear()
    reading_numbers.clear()
    for i in data:
        data[i].clear()

lockin = LockinAmplifier()
lockin.ping()

app = QApplication([])
window = QWidget()
window.setWindowTitle('LockIN Amplifier Control')
window.resize(1000,600)
layout = QVBoxLayout()

settings = QHBoxLayout()
buttons = QHBoxLayout()

tau_label = QLabel("Time Constant")
tau_dropdown = QComboBox()
tau_dropdown.addItems(list(tau_map.keys()))
tau_dropdown.setCurrentIndex(int(lockin.query("OFLT?")))
tau_dropdown.currentTextChanged.connect(tau_changed)

sens_label = QLabel("Sensitivity")
sens_dropdown = QComboBox()
sens_dropdown.addItems(list(sens_map.keys()))
sens_dropdown.setCurrentIndex(int(lockin.query("SENS?")))
sens_dropdown.currentTextChanged.connect(sens_changed)

rate_label = QLabel("Readings/s")
rate = QSpinBox()
rate.setRange(1,100)
rate.setValue(10)
rate.valueChanged.connect(change_rate)

settings.addWidget(tau_label)
settings.addWidget(tau_dropdown)

settings.addWidget(sens_label)
settings.addWidget(sens_dropdown)

settings.addWidget(rate_label)
settings.addWidget(rate)



start = QPushButton("Start")
start.clicked.connect(start_acquisition)

stop = QPushButton("Stop")
stop.clicked.connect(stop_acquisition)

clear = QPushButton("Clear")
clear.clicked.connect(clear_graph)

buttons.addWidget(start)
buttons.addWidget(stop)
buttons.addWidget(clear)

graph = pg.PlotWidget()
graph.setTitle("Live Lock-in Measurements")
graph.setLabel("left", "Amplitude", units="V")
graph.setLabel("bottom", "Reading Number")
graph.showGrid(x=True, y=True)
graph.addLegend()

curves = {
    "R": graph.plot(pen="g", name="R"),
    "X": graph.plot(pen="b", name="X"),
    "Y": graph.plot(pen="r", name="Y")
}

count = 0
reading_numbers = deque(maxlen = 100)
data = {
    "R": deque(maxlen=100),
    "X": deque(maxlen=100),
    "Y": deque(maxlen=100)
}

def update_graph():
    global count 
    count += 1
    reading_numbers.append(count)
    readings = get_readings()
    print("Readings are", readings)
    for i in curves:
        data[i].append(readings[i])
        curves[i].setData(np.array(reading_numbers), np.array(data[i]))


timer = QTimer()
timer.timeout.connect(update_graph)
timer.setInterval(round(1000/rate.value()))

layout.addLayout(settings)
layout.addLayout(buttons)
layout.addWidget(graph)

window.setLayout(layout)
window.show()


app.exec()













