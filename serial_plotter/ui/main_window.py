from __future__ import annotations
from typing import List, Optional

from PyQt6 import QtWidgets, QtGui, QtCore
from PyQt6.QtCore import Qt

from ..plot.plot_canvas import PlotCanvas
from ..io.serial_reader import SerialReader, list_serial_ports, Sample
from ..util.demo_source import DemoSignal

import csv, time

class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Serial Plotter – PyQt6 + Matplotlib")
        self.resize(1100, 700)
        self.setWindowIcon(QtGui.QIcon())

        self.reader: Optional[SerialReader] = None
        self.connected = False
        self.running = False
        self.pause = False

        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        h = QtWidgets.QHBoxLayout(central)

        # Create canvas FIRST to avoid attribute errors for control signals
        self.canvas = PlotCanvas(self)

        # Build controls AFTER canvas exists (so we can connect signals to it)
        self.controls = self._build_controls()
        h.addWidget(self.controls, 0)
        h.addWidget(self.canvas, 1)

        self.status = self.statusBar()
        self._throughput_label = QtWidgets.QLabel("Idle")
        self.status.addPermanentWidget(self._throughput_label)

        # CSV
        self.csv_writer = None
        self.csv_file = None
        self.csv_path = None

        # Columns
        self.column_labels: List[str] = []
        self.selected_columns: List[int] = []

        # Throughput
        self._samples = 0
        self._last_tp = time.time()
        self._tp_timer = QtCore.QTimer(self)
        self._tp_timer.timeout.connect(self._update_tp)
        self._tp_timer.start(500)

        # Demo timer
        self.demo_timer = QtCore.QTimer(self)
        self.demo_timer.timeout.connect(self._demo_tick)
        self.demo_signal = DemoSignal()

        self._refresh_ports()

        # Connect grid checkbox now that canvas exists
        self.grid_chk.toggled.connect(self.canvas.set_grid)

    # ---------------------- UI ----------------------
    def _build_controls(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        v = QtWidgets.QVBoxLayout(w)
        v.setAlignment(Qt.AlignmentFlag.AlignTop)

        # Connection
        grp_conn = QtWidgets.QGroupBox("Connection")
        gv = QtWidgets.QGridLayout(grp_conn)
        self.port_combo = QtWidgets.QComboBox()
        self.btn_refresh = QtWidgets.QToolButton(text="⟲")
        self.btn_refresh.clicked.connect(self._refresh_ports)
        self.baud_combo = QtWidgets.QComboBox()
        self.baud_combo.addItems(["9600","19200","38400","57600","115200","230400","460800","921600"])
        self.baud_combo.setCurrentText("115200")
        self.delim_edit = QtWidgets.QLineEdit(",")
        self.delim_edit.setMaxLength(2)
        self.demo_toggle = QtWidgets.QCheckBox("Demo")
        self.btn_connect = QtWidgets.QPushButton("Connect")
        self.btn_connect.clicked.connect(self._toggle_connect)

        gv.addWidget(QtWidgets.QLabel("Port"), 0, 0)
        gv.addWidget(self.port_combo, 0, 1)
        gv.addWidget(self.btn_refresh, 0, 2)
        gv.addWidget(QtWidgets.QLabel("Baud"), 1, 0)
        gv.addWidget(self.baud_combo, 1, 1)
        gv.addWidget(QtWidgets.QLabel("Delimiter"), 2, 0)
        gv.addWidget(self.delim_edit, 2, 1)
        gv.addWidget(self.demo_toggle, 3, 0)
        gv.addWidget(self.btn_connect, 3, 1)
        v.addWidget(grp_conn)

        # Plot settings
        grp_plot = QtWidgets.QGroupBox("Plot Settings")
        pv = QtWidgets.QGridLayout(grp_plot)
        self.title_edit = QtWidgets.QLineEdit("Live Serial Plot")
        self.xlabel_edit = QtWidgets.QLineEdit("Time (s)")
        self.ylabel_edit = QtWidgets.QLineEdit("Value")
        self.autoscale_chk = QtWidgets.QCheckBox("Auto-scale"); self.autoscale_chk.setChecked(True)
        self.grid_chk = QtWidgets.QCheckBox("Grid"); self.grid_chk.setChecked(True)

        pv.addWidget(QtWidgets.QLabel("Title"), 0, 0)
        pv.addWidget(self.title_edit, 0, 1)
        pv.addWidget(QtWidgets.QLabel("X Label"), 1, 0)
        pv.addWidget(self.xlabel_edit, 1, 1)
        pv.addWidget(QtWidgets.QLabel("Y Label"), 2, 0)
        pv.addWidget(self.ylabel_edit, 2, 1)
        pv.addWidget(self.autoscale_chk, 3, 0)
        pv.addWidget(self.grid_chk, 3, 1)
        v.addWidget(grp_plot)

        # Series
        grp_series = QtWidgets.QGroupBox("Series & Columns")
        sv = QtWidgets.QGridLayout(grp_series)
        self.available_cols = QtWidgets.QListWidget()
        self.available_cols.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection)
        self.btn_use_cols = QtWidgets.QPushButton("Plot Selected →")
        self.btn_use_cols.clicked.connect(self._apply_selected_columns)
        self.series_table = QtWidgets.QTableWidget(0, 4)
        self.series_table.setHorizontalHeaderLabels(["Column","Line Width","Style","Color"])
        self.series_table.horizontalHeader().setStretchLastSection(True)
        self.series_table.verticalHeader().setVisible(False)

        sv.addWidget(QtWidgets.QLabel("Available columns"), 0, 0)
        sv.addWidget(self.available_cols, 1, 0, 3, 1)
        sv.addWidget(self.btn_use_cols, 1, 1)
        sv.addWidget(self.series_table, 1, 2, 3, 1)
        v.addWidget(grp_series)

        # Actions
        grp_act = QtWidgets.QGroupBox("Actions")
        av = QtWidgets.QGridLayout(grp_act)
        self.btn_start = QtWidgets.QPushButton("Start")
        self.btn_pause = QtWidgets.QPushButton("Pause")
        self.btn_clear = QtWidgets.QPushButton("Clear")
        self.btn_export = QtWidgets.QPushButton("Export PNG…")
        self.btn_savecsv = QtWidgets.QPushButton("Start CSV Log…")

        self.btn_start.clicked.connect(self._toggle_start)
        self.btn_pause.clicked.connect(self._toggle_pause)
        self.btn_clear.clicked.connect(self._clear_plot)
        self.btn_export.clicked.connect(self._export_png)
        self.btn_savecsv.clicked.connect(self._toggle_csv)

        av.addWidget(self.btn_start, 0, 0)
        av.addWidget(self.btn_pause, 0, 1)
        av.addWidget(self.btn_clear, 0, 2)
        av.addWidget(self.btn_export, 1, 0)
        av.addWidget(self.btn_savecsv, 1, 1)
        v.addWidget(grp_act)

        v.addStretch(1)
        return w

    # ---------------------- Helpers ----------------------
    def _refresh_ports(self):
        self.port_combo.clear()
        ports = list_serial_ports()
        self.port_combo.addItems(ports or ["(no ports detected)"])

    def _toggle_connect(self):
        if self.connected:
            self._disconnect()
        else:
            if self.demo_toggle.isChecked():
                self.connected = True
                self.status.showMessage("Demo connected – generating sample data")
                self.btn_connect.setText("Disconnect")
                self._start_demo()
                self._initialize_after_connect(["sine","cos","noise"])
                return
            port = self.port_combo.currentText()
            if not port or port.startswith("("):
                QtWidgets.QMessageBox.warning(self, "No port", "No serial port selected.")
                return
            baud = int(self.baud_combo.currentText())
            delim = self.delim_edit.text() or ","
            self.reader = SerialReader(port, baud, delim)
            self.reader.sample_received.connect(self._on_sample)
            self.reader.header_detected.connect(self._on_header)
            self.reader.error.connect(self._on_reader_error)
            self.reader.start()
            self.connected = True
            self.btn_connect.setText("Disconnect")
            self.status.showMessage(f"Connected to {port} @ {baud} baud")

    def _disconnect(self):
        if self.reader:
            self.reader.stop()
            self.reader = None
        self._stop_demo()
        self.connected = False
        self.running = False
        self.btn_connect.setText("Connect")
        self.btn_start.setText("Start")
        self.status.showMessage("Disconnected")

    def _on_reader_error(self, msg: str):
        QtWidgets.QMessageBox.critical(self, "Serial Error", msg)
        self._disconnect()

    def _on_header(self, labels: List[str]):
        self.column_labels = labels
        self._populate_available_cols()

    def _initialize_after_connect(self, labels: List[str] | None):
        if labels:
            self.column_labels = labels
        if not self.column_labels:
            self.column_labels = ["ch1","ch2","ch3","ch4"]
        self._populate_available_cols()

    def _populate_available_cols(self):
        self.available_cols.clear()
        for i, name in enumerate(self.column_labels):
            self.available_cols.addItem(f"{i}: {name}")

    def _apply_selected_columns(self):
        items = self.available_cols.selectedIndexes()
        if not items:
            QtWidgets.QMessageBox.information(self, "No selection", "Select one or more columns to plot.")
            return
        self.selected_columns = [i.row() for i in items]
        self.series_table.setRowCount(len(self.selected_columns))
        self.canvas.reset(nseries=len(self.selected_columns))
        styles = ["-", "--", ":", "-."]
        for r, col_idx in enumerate(self.selected_columns):
            lab = QtWidgets.QTableWidgetItem(self.column_labels[col_idx] if col_idx < len(self.column_labels) else f"col{col_idx}")
            lab.setFlags(lab.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.series_table.setItem(r, 0, lab)

            spin = QtWidgets.QDoubleSpinBox()
            spin.setRange(0.5, 10.0); spin.setSingleStep(0.5); spin.setValue(1.5)
            spin.valueChanged.connect(lambda val, rr=r: self.canvas.set_line_width(rr, val))
            self.series_table.setCellWidget(r, 1, spin)

            style = QtWidgets.QComboBox(); style.addItems(styles)
            style.currentTextChanged.connect(lambda s, rr=r: self.canvas.set_style(rr, s))
            self.series_table.setCellWidget(r, 2, style)

            col_edit = QtWidgets.QLineEdit(""); col_edit.setPlaceholderText("auto")
            col_edit.textChanged.connect(lambda txt, rr=r: self.canvas.set_color(rr, txt) if txt.strip() else None)
            self.series_table.setCellWidget(r, 3, col_edit)

        self.status.showMessage(f"Plotting columns: {self.selected_columns}")

    def _toggle_start(self):
        if not self.connected:
            QtWidgets.QMessageBox.warning(self, "Not connected", "Connect to a serial port or enable Demo mode first.")
            return
        self.running = not self.running
        self.btn_start.setText("Stop" if self.running else "Start")
        if self.running:
            self.pause = False
            self.btn_pause.setText("Pause")
            self.status.showMessage("Streaming…")
            self.canvas.set_labels(self.title_edit.text(), self.xlabel_edit.text(), self.ylabel_edit.text())
        else:
            self.status.showMessage("Stopped")

    def _toggle_pause(self):
        if not self.running:
            return
        self.pause = not self.pause
        self.btn_pause.setText("Resume" if self.pause else "Pause")

    def _clear_plot(self):
        if self.selected_columns:
            self.canvas.reset(nseries=len(self.selected_columns))
            self.status.showMessage("Cleared plot")

    def _export_png(self):
        fn, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Export Plot", "plot.png", "PNG Image (*.png)")
        if fn:
            try:
                self.canvas.export_png(fn)
                self.status.showMessage(f"Exported: {fn}")
            except Exception as e:
                QtWidgets.QMessageBox.critical(self, "Export failed", str(e))

    def _toggle_csv(self):
        if self.csv_writer is None:
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Start CSV Log", "data.csv", "CSV Files (*.csv)")
            if not path:
                return
            try:
                self.csv_file = open(path, 'w', newline='')
                self.csv_writer = csv.writer(self.csv_file)
                self.csv_path = path
                header = ["t"] + [self.column_labels[i] if i < len(self.column_labels) else f"col{i}" for i in self.selected_columns]
                self.csv_writer.writerow(header)
                self.status.showMessage(f"Logging to {path}")
                self.btn_savecsv.setText("Stop CSV Log")
            except Exception as e:
                QtWidgets.QMessageBox.critical(self, "CSV error", str(e))
                self.csv_writer = None
                if self.csv_file:
                    self.csv_file.close()
                    self.csv_file = None
        else:
            try:
                self.csv_file.close()
            except Exception:
                pass
            self.csv_writer = None
            self.csv_file = None
            self.status.showMessage(f"Saved CSV: {self.csv_path}")
            self.btn_savecsv.setText("Start CSV Log…")

    def _on_sample(self, sample: Sample):
        if not self.running or self.pause:
            return
        if not self.column_labels or len(self.column_labels) < len(sample.values):
            if not self.column_labels:
                self.column_labels = [f"ch{i+1}" for i in range(len(sample.values))]
                self._populate_available_cols()
        if not self.selected_columns:
            self.selected_columns = list(range(len(sample.values)))
            self.canvas.reset(nseries=len(self.selected_columns))
            self._rebuild_series_table_default()
        self.canvas.update_sample(sample.t, sample.values, self.selected_columns, self.autoscale_chk.isChecked())
        if self.csv_writer is not None:
            row = [f"{sample.t:.6f}"] + [self._fmt(sample.values[i]) for i in self.selected_columns if i < len(sample.values)]
            self.csv_writer.writerow(row)
        self._samples += 1

    def _rebuild_series_table_default(self):
        self.series_table.setRowCount(len(self.selected_columns))
        styles = ["-", "--", ":", "-."]
        for r, col_idx in enumerate(self.selected_columns):
            lab = QtWidgets.QTableWidgetItem(self.column_labels[col_idx] if col_idx < len(self.column_labels) else f"col{col_idx}")
            lab.setFlags(lab.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.series_table.setItem(r, 0, lab)

            spin = QtWidgets.QDoubleSpinBox(); spin.setRange(0.5, 10.0); spin.setSingleStep(0.5); spin.setValue(1.5)
            spin.valueChanged.connect(lambda val, rr=r: self.canvas.set_line_width(rr, val))
            self.series_table.setCellWidget(r, 1, spin)

            style = QtWidgets.QComboBox(); style.addItems(styles)
            style.currentTextChanged.connect(lambda s, rr=r: self.canvas.set_style(rr, s))
            self.series_table.setCellWidget(r, 2, style)

            col_edit = QtWidgets.QLineEdit(""); col_edit.setPlaceholderText("auto")
            col_edit.textChanged.connect(lambda txt, rr=r: self.canvas.set_color(rr, txt) if txt.strip() else None)
            self.series_table.setCellWidget(r, 3, col_edit)

    def _fmt(self, v: float) -> str:
        try:
            return f"{float(v):.6f}"
        except Exception:
            return ""

    def _update_tp(self):
        now = time.time()
        dt = now - self._last_tp
        if dt <= 0:
            return
        sps = self._samples / dt
        self._throughput_label.setText(f"{sps:,.0f} samples/s" if self.running else "Idle")
        self._samples = 0
        self._last_tp = now

    # -------- Demo --------
    def _start_demo(self):
        self.demo_signal = DemoSignal()
        self.demo_timer.start(20)
        self.running = True
        self.btn_start.setText("Stop")
        self._initialize_after_connect(["sine","cos","noise"])
        self.selected_columns = [0,1,2]
        self.canvas.reset(nseries=3)
        self._rebuild_series_table_default()

    def _stop_demo(self):
        self.demo_timer.stop()

    def _demo_tick(self):
        if not self.running or self.pause:
            return
        t, values = self.demo_signal.values()
        self.canvas.update_sample(t, values, self.selected_columns or [0,1,2], self.autoscale_chk.isChecked())
