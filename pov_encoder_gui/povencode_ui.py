"""
PyQt6 UI for POV Encoder (Dark Theme) — with Presets & Device Push
------------------------------------------------------------------
- Save/Load presets (JSON)
- "Send to device": POST the .povbin to a user-provided URL (e.g., http://device/upload)
"""
import os, sys, json, requests
from typing import Optional
from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtWidgets import (QApplication, QMainWindow, QFileDialog, QMessageBox, QWidget,
    QLabel, QPushButton, QLineEdit, QSpinBox, QDoubleSpinBox, QCheckBox, QProgressBar,
    QTextEdit, QGridLayout, QHBoxLayout, QVBoxLayout, QFrame)
from PyQt6.QtGui import QPixmap, QImage
import numpy as np, cv2
from povencode import POVEncoder, EncodeConfig
APP_TITLE = "POV Hologram Encoder"

def apply_dark_theme(app: QApplication):
    app.setStyle("Fusion")
    dark = QtGui.QPalette()
    c_bg = QtGui.QColor(30,30,30); c_panel=QtGui.QColor(45,45,45); c_text=QtGui.QColor(220,220,220)
    dark.setColor(QtGui.QPalette.ColorRole.Window, c_bg)
    dark.setColor(QtGui.QPalette.ColorRole.WindowText, c_text)
    dark.setColor(QtGui.QPalette.ColorRole.Base, QtGui.QColor(24,24,24))
    dark.setColor(QtGui.QPalette.ColorRole.AlternateBase, c_panel)
    dark.setColor(QtGui.QPalette.ColorRole.ToolTipBase, c_text)
    dark.setColor(QtGui.QPalette.ColorRole.ToolTipText, c_text)
    dark.setColor(QtGui.QPalette.ColorRole.Text, c_text)
    dark.setColor(QtGui.QPalette.ColorRole.Button, c_panel)
    dark.setColor(QtGui.QPalette.ColorRole.ButtonText, c_text)
    dark.setColor(QtGui.QPalette.ColorRole.Highlight, QtGui.QColor(64,128,255))
    dark.setColor(QtGui.QPalette.ColorRole.HighlightedText, QtGui.QColor(0,0,0))
    app.setPalette(dark)
    app.setStyleSheet("""
        QWidget { font-size: 13px; }
        QFrame#Card { background-color: #2b2b2b; border-radius: 12px; padding: 12px; }
        QPushButton { background-color: #3a3f44; padding: 8px 14px; border: 1px solid #4b4f55; border-radius: 8px; }
        QPushButton:hover { background-color: #4a5056; }
        QLineEdit, QSpinBox, QDoubleSpinBox, QTextEdit {
            background-color: #1f1f1f; border: 1px solid #3a3a3a; padding: 6px; border-radius: 6px; color: #eee;
        }
        QLabel#Title { font-size: 18px; font-weight: 600; }
        QProgressBar { border: 1px solid #3a3a3a; border-radius: 6px; text-align: center; }
        QProgressBar::chunk { background-color: #4080ff; }
    """)

class EncodeWorker(QtCore.QObject):
    progress = QtCore.pyqtSignal(int, int)
    finished = QtCore.pyqtSignal(str)
    error = QtCore.pyqtSignal(str)
    def __init__(self, cfg: EncodeConfig):
        super().__init__()
        self.cfg = cfg
    @QtCore.pyqtSlot()
    def run(self):
        try:
            enc = POVEncoder(self.cfg)
            enc.encode(progress_cb=lambda c,t: self.progress.emit(c,t))
            self.finished.emit(self.cfg.output_path)
        except Exception as e:
            self.error.emit(str(e))

def create_polar_preview(video_path: str, rows=48, bins=512, size=320):
    cap = cv2.VideoCapture(video_path)
    ok, frame = cap.read(); cap.release()
    if not ok: return None
    frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    h,w = frame.shape[:2]
    if w > h: x0=(w-h)//2; square = frame[:, x0:x0+h]
    else: y0=(h-w)//2; square = frame[y0:y0+w, :]
    square = cv2.resize(square, (size,size), interpolation=cv2.INTER_AREA)
    theta = np.linspace(0, 2*np.pi, bins, endpoint=False, dtype=np.float32)
    r_max = 0.95*(size*0.5); r_vals = np.linspace(0.0, r_max, rows, dtype=np.float32)
    rr = np.repeat(r_vals[:,None], bins, axis=1); tt = np.repeat(theta[None,:], rows, axis=0)
    cx=cy=(size-1)*0.5; xx = cx + rr*np.cos(tt); yy = cy + rr*np.sin(tt)
    map_x = xx.astype(np.float32); map_y = yy.astype(np.float32)
    channels=[]; 
    for ch in range(3):
        ch_img = cv2.remap(square[:,:,ch], map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        channels.append(ch_img[:,:,None])
    polar = np.concatenate(channels, axis=2) # rows x bins x 3
    view = np.transpose(polar.astype(np.uint8), (1,0,2))
    view = cv2.resize(view, (min(600, bins), rows*4), interpolation=cv2.INTER_NEAREST)
    return view

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE); self.setMinimumSize(1080, 680)
        root = QWidget(); layout = QGridLayout(root); layout.setContentsMargins(16,16,16,16)
        # Left controls
        left = QFrame(objectName="Card"); form = QGridLayout(left); r=0
        title = QLabel("POV Hologram Encoder", objectName="Title"); form.addWidget(title, r,0,1,3); r+=1
        # IO
        self.inputEdit = QLineEdit(); bIn = QPushButton("Browse…"); bIn.clicked.connect(self.browse_input)
        form.addWidget(QLabel("Video input:"), r,0); form.addWidget(self.inputEdit, r,1); form.addWidget(bIn, r,2); r+=1
        self.outputEdit = QLineEdit(); bOut = QPushButton("Save as…"); bOut.clicked.connect(self.browse_output)
        form.addWidget(QLabel("Output file (.povbin):"), r,0); form.addWidget(self.outputEdit, r,1); form.addWidget(bOut, r,2); r+=1
        # Params
        self.spinRows=QSpinBox(); self.spinRows.setRange(8,256); self.spinRows.setValue(48)
        self.spinBins=QSpinBox(); self.spinBins.setRange(64,4096); self.spinBins.setSingleStep(64); self.spinBins.setValue(1024)
        self.spinFPS=QSpinBox(); self.spinFPS.setRange(1,120); self.spinFPS.setValue(30)
        self.spinSize=QSpinBox(); self.spinSize.setRange(128,2048); self.spinSize.setSingleStep(64); self.spinSize.setValue(400)
        self.dsbEq=QDoubleSpinBox(); self.dsbEq.setRange(0.0,2.0); self.dsbEq.setSingleStep(0.1); self.dsbEq.setValue(1.0)
        self.chkRGB=QCheckBox("RGB (uncheck for Mono)"); self.chkRGB.setChecked(True)
        self.chkDither=QCheckBox("Temporal Dither"); self.chkDither.setChecked(False)
        form.addWidget(QLabel("Radial LEDs (rows):"), r,0); form.addWidget(self.spinRows, r,1); r+=1
        form.addWidget(QLabel("Angle bins / rev:"), r,0); form.addWidget(self.spinBins, r,1); r+=1
        form.addWidget(QLabel("Output FPS:"), r,0); form.addWidget(self.spinFPS, r,1); r+=1
        form.addWidget(QLabel("Working size (px):"), r,0); form.addWidget(self.spinSize, r,1); r+=1
        form.addWidget(QLabel("Outer equalization:"), r,0); form.addWidget(self.dsbEq, r,1); r+=1
        form.addWidget(self.chkRGB, r,0,1,2); r+=1
        form.addWidget(self.chkDither, r,0,1,2); r+=1
        # Presets
        bSave = QPushButton("Save Preset"); bSave.clicked.connect(self.save_preset)
        bLoad = QPushButton("Load Preset"); bLoad.clicked.connect(self.load_preset)
        form.addWidget(bSave, r,0); form.addWidget(bLoad, r,1); r+=1
        # Actions
        self.btnPrev = QPushButton("Preview Polar"); self.btnPrev.clicked.connect(self.on_preview)
        self.btnEnc = QPushButton("Start Encode"); self.btnEnc.clicked.connect(self.on_encode)
        hbox = QHBoxLayout(); hbox.addWidget(self.btnPrev); hbox.addWidget(self.btnEnc); form.addLayout(hbox, r,0,1,3); r+=1
        self.progress = QProgressBar(); self.progress.setValue(0); form.addWidget(self.progress, r,0,1,3); r+=1
        self.log = QTextEdit(); self.log.setReadOnly(True); self.log.setMinimumHeight(120); form.addWidget(self.log, r,0,1,3); r+=1
        # Device push
        form.addWidget(QLabel("Device Upload URL (e.g., http://device.local/upload):"), r,0,1,3); r+=1
        self.deviceUrl = QLineEdit("http://device.local/upload"); form.addWidget(self.deviceUrl, r,0,1,3); r+=1
        self.btnSend = QPushButton("Send last output to device"); self.btnSend.clicked.connect(self.send_to_device)
        form.addWidget(self.btnSend, r,0,1,3); r+=1
        # Right panel: preview
        right = QFrame(objectName="Card"); rlay = QVBoxLayout(right)
        self.previewLabel = QLabel("Polar Preview"); self.previewLabel.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter); self.previewLabel.setMinimumSize(440,340)
        rlay.addWidget(self.previewLabel)
        layout.addWidget(left, 0,0,1,2); layout.addWidget(right, 0,2,1,1)
        self.setCentralWidget(root)
        # State
        self.setAcceptDrops(True)
        self.worker_thread: Optional[QtCore.QThread] = None
        self.worker: Optional[EncodeWorker] = None
        self.last_output: Optional[str] = None

    # Drag & drop
    def dragEnterEvent(self, e: QtGui.QDragEnterEvent):
        if e.mimeData().hasUrls(): e.acceptProposedAction()
    def dropEvent(self, e: QtGui.QDropEvent):
        urls = e.mimeData().urls()
        if urls:
            path = urls[0].toLocalFile()
            if os.path.isfile(path):
                self.inputEdit.setText(path)
                self.log.append(f"Dropped: {path}")

    # File pickers
    def browse_input(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select video", "", "Video Files (*.mp4 *.mov *.avi *.mkv);;All Files (*)")
        if path: self.inputEdit.setText(path)
    def browse_output(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save as", "output.povbin", "POV Binary (*.povbin)")
        if path:
            if not path.endswith(".povbin"): path += ".povbin"
            self.outputEdit.setText(path)

    # Presets
    def _collect_preset(self):
        return dict(
            rows=self.spinRows.value(),
            bins=self.spinBins.value(),
            fps=self.spinFPS.value(),
            size=self.spinSize.value(),
            eq=float(self.dsbEq.value()),
            rgb=bool(self.chkRGB.isChecked()),
            dither=bool(self.chkDither.isChecked())
        )
    def _apply_preset(self, p):
        self.spinRows.setValue(int(p.get("rows",48)))
        self.spinBins.setValue(int(p.get("bins",1024)))
        self.spinFPS.setValue(int(p.get("fps",30)))
        self.spinSize.setValue(int(p.get("size",400)))
        self.dsbEq.setValue(float(p.get("eq",1.0)))
        self.chkRGB.setChecked(bool(p.get("rgb",True)))
        self.chkDither.setChecked(bool(p.get("dither",False)))
    def save_preset(self):
        p = self._collect_preset()
        path, _ = QFileDialog.getSaveFileName(self, "Save preset", "preset.json", "JSON (*.json)")
        if not path: return
        with open(path, "w", encoding="utf-8") as f: json.dump(p, f, indent=2)
        self.log.append(f"Preset saved: {path}")
    def load_preset(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load preset", "", "JSON (*.json)")
        if not path: return
        with open(path, "r", encoding="utf-8") as f: p = json.load(f)
        self._apply_preset(p); self.log.append(f"Preset loaded: {path}")

    # Preview
    def on_preview(self):
        vid = self.inputEdit.text().strip()
        if not vid or not os.path.exists(vid):
            QMessageBox.warning(self, "No input", "Please choose a valid input video."); return
        rows = self.spinRows.value(); bins = min(512, self.spinBins.value())
        img = create_polar_preview(vid, rows=rows, bins=bins, size=320)
        if img is None:
            QMessageBox.critical(self, "Preview error", "Could not read the first frame."); return
        h,w,ch = img.shape
        qimg = QImage(img.data, w, h, w*ch, QImage.Format.Format_RGB888)
        self.previewLabel.setPixmap(QPixmap.fromImage(qimg).scaled(self.previewLabel.size(), QtCore.Qt.AspectRatioMode.KeepAspectRatio, QtCore.Qt.TransformationMode.SmoothTransformation))

    # Encode
    def on_encode(self):
        vid = self.inputEdit.text().strip(); out = self.outputEdit.text().strip()
        if not vid or not os.path.exists(vid):
            QMessageBox.warning(self, "No input", "Please choose a valid input video."); return
        if not out:
            QMessageBox.warning(self, "No output", "Please choose an output file (.povbin)"); return
        cfg = EncodeConfig(
            input_path=vid, output_path=out,
            radial_leds=self.spinRows.value(), bins_per_rev=self.spinBins.value(),
            target_fps=self.spinFPS.value(), square_size=self.spinSize.value(),
            rgb=self.chkRGB.isChecked(), outer_equalization=self.dsbEq.value(),
            temporal_dither=self.chkDither.isChecked()
        )
        self.progress.setValue(0); self.log.append("Starting encode…")
        self.worker = EncodeWorker(cfg); self.thread = QtCore.QThread()
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.on_progress)
        self.worker.finished.connect(self.on_finished)
        self.worker.error.connect(self.on_error)
        self.worker.finished.connect(self.thread.quit)
        self.worker.error.connect(self.thread.quit)
        self.thread.start()
    @QtCore.pyqtSlot(int,int)
    def on_progress(self, cur, tot):
        if tot>0:
            self.progress.setValue(int(cur*100/tot))
            if cur==1 or cur%10==0 or cur==tot:
                self.log.append(f"Encoded frame {cur}/{tot}")
    @QtCore.pyqtSlot(str)
    def on_finished(self, path):
        self.last_output = path
        self.progress.setValue(100); self.log.append(f"Done. Saved to: {path}")
        QMessageBox.information(self, "Finished", f"Encoding complete!\nSaved: {path}")
    @QtCore.pyqtSlot(str)
    def on_error(self, msg):
        self.log.append(f"<span style='color:#ff6666'>Error: {msg}</span>")
        QMessageBox.critical(self, "Error", msg)

    # Send to device
    def send_to_device(self):
        if not self.last_output or not os.path.exists(self.last_output):
            QMessageBox.warning(self, "No file", "Encode something first (no output to send)."); return
        url = self.deviceUrl.text().strip()
        if not url:
            QMessageBox.warning(self, "No URL", "Enter a device upload URL."); return
        try:
            with open(self.last_output, "rb") as f:
                files = {"file": (os.path.basename(self.last_output), f, "application/octet-stream")}
                r = requests.post(url, files=files, timeout=30)
            if r.status_code in (200,201,204):
                QMessageBox.information(self, "Upload OK", f"Sent to device:\n{url}")
            else:
                QMessageBox.warning(self, "Upload failed", f"Device responded with {r.status_code}:\n{r.text[:200]}")
        except Exception as e:
            QMessageBox.critical(self, "Upload error", str(e))

def main():
    app = QApplication(sys.argv); apply_dark_theme(app)
    w = MainWindow(); w.show(); sys.exit(app.exec())

if __name__ == "__main__":
    main()
