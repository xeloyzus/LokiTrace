from __future__ import annotations
from typing import List
import time
import threading

from PyQt6 import QtCore

try:
    import serial
    import serial.tools.list_ports as list_ports
except Exception:
    serial = None
    list_ports = None

class Sample(QtCore.QObject):
    def __init__(self, t: float, values: List[float]):
        super().__init__()
        self.t = t
        self.values = values

class SerialReader(QtCore.QThread):
    sample_received = QtCore.pyqtSignal(object)  # Sample
    header_detected = QtCore.pyqtSignal(list)    # list[str]
    error = QtCore.pyqtSignal(str)

    def __init__(self, port: str, baud: int, delimiter: str, parent=None):
        super().__init__(parent)
        self.port = port
        self.baud = baud
        self.delimiter = delimiter
        self._stop = threading.Event()
        self._start_time = None

    def run(self):
        if serial is None:
            self.error.emit("pyserial not installed. Run: pip install pyserial")
            return
        try:
            with serial.Serial(self.port, self.baud, timeout=1) as ser:
                self._start_time = time.perf_counter()
                saw_header = False
                while not self._stop.is_set():
                    line = ser.readline()
                    if not line:
                        continue
                    try:
                        text = line.decode(errors='ignore').strip()
                    except Exception:
                        continue
                    if not text:
                        continue
                    parts = text.split(self.delimiter)
                    floats = []
                    numeric = True
                    for p in parts:
                        try:
                            floats.append(float(p.strip()))
                        except ValueError:
                            numeric = False
                            break
                    if numeric and floats:
                        t = time.perf_counter() - self._start_time
                        self.sample_received.emit(Sample(t, floats))
                    else:
                        if not saw_header:
                            labels = [p.strip() for p in parts if p.strip()]
                            if labels:
                                self.header_detected.emit(labels)
                                saw_header = True
        except Exception as e:
            self.error.emit(str(e))

    def stop(self):
        self._stop.set()
        self.wait(1500)

def list_serial_ports():
    if list_ports is None:
        return []
    return [p.device for p in list_ports.comports()]
