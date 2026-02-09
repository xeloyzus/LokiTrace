
from __future__ import annotations
from typing import Dict, List, Tuple, Optional
from pathlib import Path
import json

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QPen, QColor, QPixmap, QImage, QAction
from PyQt6.QtWidgets import (
    QMainWindow, QFileDialog, QMessageBox, QToolBar, QStatusBar
)

import numpy as np

from .ui.panels import build_four_panel
from .ui.layer_manager import LayerManagerDock
from .planner import preflight_clean, plan_penup_minimized, PathSegs, PlannedRoute
from .ekf import PoseEKF, EKFConfig
from .slam_backends import ORBSLAM2Backend, RTABMapBackend
from .exporters import export_waypoints_json, export_gcode
from .cad_loader import load_paths
from .vision_fiducials import detect_aruco, estimate_pose_from_markers
from .feature_detect import detect_corners_lines
from . import uwb

# ---- Color palette ----
ROUTE_DRAW = QColor(76, 175, 80)       # green
ROUTE_MOVE = QColor(255, 171, 64)      # orange
TRAIL      = QColor(0, 230, 200)       # teal
MARKER     = QColor(255, 235, 59)      # yellow
DRIFT      = QColor(240, 98, 146)      # pink
POSE       = QColor(180, 220, 255)     # sky

class Dashboard(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("LokiTrace")
        self.resize(1500, 950)
        # Theme (light text, dark bg, no platform fonts)
        self.setStyleSheet("""
            * { font-size: 12pt; color: #e8eaed; }
            QMainWindow, QWidget { background: #0e0f12; }
            QMenuBar, QMenu, QStatusBar { background: #0e0f12; color: #e8eaed; }
            QGraphicsView { background: #0b0c0f; border: 1px solid #2a2e39; border-radius: 12px; }
            QPushButton { background: #141822; border: 1px solid #2a2e39; border-radius: 10px; padding: 6px 10px; }
            QPushButton:hover { background: #1b2030; } QPushButton:pressed { background: #0f1320; }
            QLabel#panelTitle { font-weight: 700; color: #e8eaed; padding: 2px 4px; }
            QSlider::groove:horizontal { height: 6px; background: #2a2e39; border-radius: 3px; }
            QSlider::handle:horizontal { width: 16px; background: #8ab4f8; border-radius: 8px; margin: -6px 0; }
        """)

        self.base_dir = Path(__file__).resolve().parent.parent
        central, scenes, views = build_four_panel(self)
        self.setCentralWidget(central)
        self.cad_scene   = scenes["cad"];    self.cad_view   = views["cad"]
        self.plan_scene  = scenes["routes"]; self.plan_view  = views["routes"]
        self.pose_scene  = scenes["pose"];   self.pose_view  = views["pose"]
        self.vision_scene= scenes["vision"]; self.vision_view= views["vision"]

        # Layer manager dock
        self.layerDock = LayerManagerDock(self); self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.layerDock)

        # State
        self.by_layer: Dict[str, List[PathSegs]] = {}
        self.layer_order: List[str] = []
        self.layer_visible: Dict[str, bool] = {}
        self.layer_color: Dict[str, QColor] = {}

        self._route_draw: List[Tuple[Tuple[float,float], Tuple[float,float], str]] = []
        self._route_move: List[Tuple[Tuple[float,float], Tuple[float,float], str]] = []
        self.progress_index: int = 0
        self.sim_timer = QTimer(self); self.sim_timer.timeout.connect(self._tick_sim)
        self.sim_speed = 50  # segments per tick

        self.ekf = PoseEKF(EKFConfig())
        self.pose_history: List[Tuple[float,float]] = []
        self._drift_enabled = True
        self._features_overlay = False

        self._cap = None
        self._cam_timer = QTimer(self); self._cam_timer.timeout.connect(self._cam_tick)
        self.camera_index = 0

        self.logging_enabled = True
        self.log_rows: List[str] = []

        self.uwb_sock = None
        self._uwb_timer: Optional[QTimer] = None

        # Menus & toolbar
        self._build_menu()
        self._build_toolbar()

        self.status = QStatusBar(self); self.setStatusBar(self.status)
        self.status.showMessage("Ready.", 2000)

        # Wire Layer Manager callbacks
        self.layerDock.layerToggled.connect(self._on_layer_toggled)
        self.layerDock.layerColorChanged.connect(self._on_layer_color_changed)
        self.layerDock.orderChanged.connect(self._on_layer_order_changed)

        # Load samples on first launch
        sample = self.base_dir.parent / "samples" / "test_square.svg"
        if sample.exists():
            self._load_cad(str(sample))

    # ---- UI ----
    def _build_menu(self):
        mbar = self.menuBar()
        fileM = mbar.addMenu("&File")
        viewM = mbar.addMenu("&View")
        toolsM= mbar.addMenu("&Tools")
        helpM = mbar.addMenu("&Help")

        act_open = QAction("Open CAD…", self)
        act_export_wp = QAction("Export Waypoints…", self)
        act_export_g  = QAction("Export G-code…", self)
        act_export_csv= QAction("Export CSV Log…", self)
        act_quit = QAction("Quit", self)

        fileM.addActions([act_open, act_export_wp, act_export_g, act_export_csv, act_quit])
        act_open.triggered.connect(self.open_cad)
        act_export_wp.triggered.connect(self._export_wp)
        act_export_g.triggered.connect(self._export_gcode)
        act_export_csv.triggered.connect(self._export_csv)
        act_quit.triggered.connect(self.close)

        act_fit = QAction("Fit All Views", self)
        act_reset_layout = QAction("Reset Layout", self)
        viewM.addActions([act_fit, act_reset_layout])
        act_fit.triggered.connect(self.fit_all)
        act_reset_layout.triggered.connect(self.fit_all)

        act_play = QAction("Play", self)
        act_pause= QAction("Pause", self)
        act_reset= QAction("Reset", self)
        toolsM.addActions([act_play, act_pause, act_reset])
        act_play.triggered.connect(self.start_sim)
        act_pause.triggered.connect(self.stop_sim)
        act_reset.triggered.connect(self.reset_sim)

        act_cam = QAction("Toggle Camera", self)
        act_cam_next = QAction("Next Camera Index", self)
        act_cam_prev = QAction("Prev Camera Index", self)
        act_uwb_start= QAction("Start UWB (UDP:9000)", self)
        act_uwb_stop = QAction("Stop UWB", self)
        act_log = QAction("Toggle Logging", self)
        act_feat = QAction("Toggle Feature Overlay", self)

        toolsM.addActions([act_cam, act_cam_prev, act_cam_next, act_uwb_start, act_uwb_stop, act_log, act_feat])
        act_cam.triggered.connect(self.toggle_camera)
        act_cam_next.triggered.connect(lambda: self._switch_cam(+1))
        act_cam_prev.triggered.connect(lambda: self._switch_cam(-1))
        act_uwb_start.triggered.connect(self._start_uwb)
        act_uwb_stop.triggered.connect(self._stop_uwb)
        act_log.triggered.connect(self._toggle_logging)
        act_feat.triggered.connect(self._toggle_features)

        act_about = QAction("About", self); helpM.addAction(act_about)
        act_about.triggered.connect(lambda: QMessageBox.information(self, "About", "LokiTrace — Planner/Sim/Vision demo"))

    def _build_toolbar(self):
        tb = QToolBar("Main", self); self.addToolBar(tb)
        tb.addAction("Open", self.open_cad)
        tb.addAction("Play", self.start_sim)
        tb.addAction("Pause", self.stop_sim)
        tb.addAction("Reset", self.reset_sim)
        tb.addSeparator()
        tb.addAction("Camera", self.toggle_camera)
        tb.addSeparator()
        tb.addAction("Fit", self.fit_all)

    def _toggle_logging(self):
        # flip the flag safely even if it wasn't set yet
        self.logging_enabled = not getattr(self, "logging_enabled", True)
        # optional: tell the user in the status bar if it exists
        if getattr(self, "status", None) is not None:
            self.status.showMessage(
                f"Logging {'enabled' if self.logging_enabled else 'disabled'}",
                1500
            )

    # ---- File ops ----
    def open_cad(self):
        fn, _ = QFileDialog.getOpenFileName(self, "Open CAD", str(self.base_dir.parent / "samples"), "CAD (*.svg *.dxf *.dwg)")
        if not fn: return
        self._load_cad(fn)

    def _load_cad(self, fn: str):
        try:
            by_layer, scale, order = load_paths(fn)
        except Exception as e:
            QMessageBox.critical(self, "Open", f"Failed to load: {e}"); return
        self.by_layer = preflight_clean(by_layer)
        self.layer_order = [l for l in order if l in self.by_layer] + [l for l in self.by_layer if l not in order]
        self.layer_visible = {l: True for l in self.layer_order}
        # default colors
        palette = [QColor(255, 99, 132), QColor(54, 162, 235), QColor(255, 206, 86), QColor(75, 192, 192), QColor(153, 102, 255), QColor(255, 159, 64)]
        self.layer_color = {l: palette[i % len(palette)] for i,l in enumerate(self.layer_order)}

        # Layer manager
        self.layerDock.populate(self.layer_order, self.layer_color, self.layer_visible)

        # plan
        prio = [l for l in self.layer_order if self.layer_visible.get(l, True)]
        planned = plan_penup_minimized(self.by_layer, prio)
        self._route_draw = planned.draw
        self._route_move = planned.move
        self.progress_index = 0
        self._redraw_views()
        self.fit_all()
        self.status.showMessage(f"Loaded {Path(fn).name}", 3000)

    # ---- Layer manager callbacks ----
    def _on_layer_toggled(self, name: str, vis: bool):
        self.layer_visible[name] = vis
        self._redraw_views()

    def _on_layer_color_changed(self, name: str, col: QColor):
        self.layer_color[name] = col
        self._redraw_views()

    def _on_layer_order_changed(self, order: list[str]):
        self.layer_order = order
        # re-plan according to new priority
        prio = [l for l in self.layer_order if self.layer_visible.get(l, True)]
        planned = plan_penup_minimized(self.by_layer, prio)
        self._route_draw = planned.draw; self._route_move = planned.move
        self._redraw_views()

    # ---- Camera ----
    def toggle_camera(self):
        if self._cap is None:
            self._cam_start()
        else:
            self._cam_stop()

    def _switch_cam(self, delta: int):
        self.camera_index = max(0, self.camera_index + delta)
        if self._cap is not None:
            self._cam_stop(); self._cam_start()

    def _cam_start(self):
        try:
            import cv2
        except Exception:
            QMessageBox.critical(self, "Camera", "OpenCV not installed (opencv-python/opencv-contrib-python)."); return
        self._cap = cv2.VideoCapture(int(self.camera_index))
        if not self._cap.isOpened():
            try: self._cap.release()
            except Exception: pass
            self._cap=None; self.status.showMessage("Camera failed to open", 3000); return
        self._cam_timer.start(50)
        self.status.showMessage(f"Camera started (index {self.camera_index})", 2000)

    def _cam_stop(self):
        try:
            if self._cam_timer.isActive(): self._cam_timer.stop()
            if self._cap is not None:
                try: self._cap.release()
                except Exception: pass
                self._cap=None
            self.status.showMessage("Camera stopped", 2000)
        except Exception:
            pass

    def _toggle_features(self):
        self._features_overlay = not self._features_overlay
        self.status.showMessage(f"Features overlay {'ON' if self._features_overlay else 'OFF'}", 1500)

    def _cam_tick(self):
        import cv2
        ok, frame = self._cap.read() if self._cap is not None else (False, None)
        if not ok or frame is None: return
        # ArUco detection + pose
        try:
            corners, ids = detect_aruco(frame)
            if ids is not None and corners is not None and len(ids) > 0:
                # Load markers map (simple default) - you can add a loader UI if needed
                markers_map = {1:(0.0,0.0),2:(1.0,0.0),3:(1.0,1.0),4:(0.0,1.0)}
                pose = estimate_pose_from_markers(ids, corners, markers_map)
                if pose is not None:
                    x,y,theta = pose
                    try: self.ekf.update_vision(x,y,theta)
                    except Exception: pass
                # Draw markers
                cv2.aruco.drawDetectedMarkers(frame, corners, ids)
        except Exception:
            pass

        # Optional features overlay
        if self._features_overlay:
            try:
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                corners, lines = detect_corners_lines(gray)
                for (x,y) in corners:
                    cv2.circle(frame, (int(x),int(y)), 3, (0,255,255), -1)
                for (x1,y1,x2,y2) in lines:
                    cv2.line(frame, (x1,y1), (x2,y2), (255,0,255), 1)
            except Exception:
                pass

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h,w = rgb.shape[:2]
        qimg = QImage(rgb.data, w, h, 3*w, QImage.Format.Format_RGB888)
        self.vision_scene.clear(); self.vision_scene.addPixmap(QPixmap.fromImage(qimg))

        # Pose history & redraw
        try:
            px,py,th = self.ekf.pose()
            self.pose_history.append((px,py))
            if self.logging_enabled:
                self.log_rows.append(f"{len(self.log_rows)},{px:.3f},{py:.3f},{th:.3f},vision\n")
            self._draw_pose_map()
        except Exception:
            pass

    # ---- Sim ----
    def start_sim(self):
        if not self._route_draw: return
        if not self.sim_timer.isActive():
            self.sim_timer.start(80)

    def stop_sim(self):
        if self.sim_timer.isActive(): self.sim_timer.stop()

    def reset_sim(self):
        self.progress_index = 0
        self._redraw_views()

    def _tick_sim(self):
        step = self.sim_speed
        self.progress_index = min(len(self._route_draw), self.progress_index + step)
        # EKF predict: simple motion
        try: self.ekf.predict(odo_dx=0.1*step, odo_dy=0.0, dtheta=0.0)
        except Exception: pass
        self._update_progress_heatmap()
        # ETA & battery
        n = len(self._route_draw) or 1
        remain = n - self.progress_index
        if hasattr(self, "time_lbl"): self.time_lbl.setText(f"ETA: ~{int(remain / max(1, step))}s")
        if hasattr(self, "battery_lbl"): self.battery_lbl.setText(f"Battery: {max(0, 100 - int(100 * self.progress_index / n))}%")
        if self.progress_index >= n:
            self.stop_sim()

        # Pose logging
        try:
            px,py,th = self.ekf.pose()
            self.pose_history.append((px,py))
            if self.logging_enabled:
                self.log_rows.append(f"{len(self.log_rows)},{px:.3f},{py:.3f},{th:.3f},sim\n")
            self._draw_pose_map()
        except Exception:
            pass

    # ---- Drawing ----
    def _redraw_views(self):
        self.cad_scene.clear(); self.plan_scene.clear()
        # CAD layers
        for layer, paths in self.by_layer.items():
            if not self.layer_visible.get(layer, True): continue
            pen_layer = QPen(self.layer_color.get(layer, QColor(180,180,180))); pen_layer.setCosmetic(True); pen_layer.setWidth(1)
            for p in paths:
                for (a,b) in p.segments:
                    self.cad_scene.addLine(a[0],a[1],b[0],b[1], pen_layer)

        # Planned routes
        pen_up = QPen(ROUTE_MOVE); pen_up.setCosmetic(True); pen_up.setStyle(Qt.PenStyle.DashLine); pen_up.setWidth(1)
        for (a,b,_) in self._route_move:
            self.plan_scene.addLine(a[0],a[1],b[0],b[1], pen_up)
        pen_draw = QPen(ROUTE_DRAW); pen_draw.setCosmetic(True); pen_draw.setWidth(2)
        for (a,b,_) in self._route_draw:
            self.plan_scene.addLine(a[0],a[1],b[0],b[1], pen_draw)

        # Drift overlay: EKF offset
        try:
            if self._drift_enabled and self._route_draw:
                px,py,th = self.ekf.pose()
                pen_d = QPen(DRIFT); pen_d.setCosmetic(True); pen_d.setStyle(Qt.PenStyle.DotLine); pen_d.setWidth(1)
                for (a,b,_) in self._route_draw:
                    self.cad_scene.addLine(a[0]+px, a[1]+py, b[0]+px, b[1]+py, pen_d)
        except Exception:
            pass

        self._update_progress_heatmap()
        self._draw_pose_map()

    def _update_progress_heatmap(self):
        # Drawn vs undrawn on CAD
        n = len(self._route_draw)
        for i, (a,b,_) in enumerate(self._route_draw):
            if i < self.progress_index:
                pen = QPen(ROUTE_DRAW); pen.setCosmetic(True); pen.setWidth(3)
            else:
                pen = QPen(QColor(120,130,140)); pen.setCosmetic(True); pen.setWidth(1)
            self.cad_scene.addLine(a[0],a[1],b[0],b[1], pen)

        # Marker at current head
        if 0 < self.progress_index <= n:
            ax,ay,_ = self._route_draw[min(self.progress_index-1, n-1)]
            x,y = (ax[0], ax[1])
            ell = self.cad_scene.addEllipse(x-3,y-3,6,6)
            ell.setBrush(MARKER)
            ell.setPen(QPen(Qt.PenStyle.NoPen))

    def _draw_pose_map(self):
        self.pose_scene.clear()
        if len(self.pose_history) < 2: return
        pen = QPen(POSE); pen.setCosmetic(True); pen.setWidth(2)
        for i in range(1,len(self.pose_history)):
            ax,ay = self.pose_history[i-1]; bx,by = self.pose_history[i]
            self.pose_scene.addLine(ax,ay,bx,by, pen)

    def fit_all(self):
        for view in (self.cad_view, self.plan_view, self.pose_view, self.vision_view):
            if view.scene() and view.scene().items():
                view.fitInView(view.scene().itemsBoundingRect(), Qt.AspectRatioMode.KeepAspectRatio)

    # ---- UWB ----
    def _start_uwb(self):
        try:
            if self.uwb_sock is None:
                self.uwb_sock = uwb.start_udp_listener(port=9000)
            if self._uwb_timer is None:
                self._uwb_timer = QTimer(self); self._uwb_timer.timeout.connect(self._poll_uwb)
            self._uwb_timer.start(50)
            self.status.showMessage("UWB listening on UDP :9000", 3000)
        except Exception as e:
            QMessageBox.critical(self, "UWB", str(e))

    def _stop_uwb(self):
        try:
            if self._uwb_timer is not None:
                self._uwb_timer.stop(); self._uwb_timer=None
            if self.uwb_sock is not None:
                try: self.uwb_sock.close()
                except Exception: pass
                self.uwb_sock = None
            self.status.showMessage("UWB stopped", 2000)
        except Exception as e:
            QMessageBox.critical(self, "UWB", str(e))

    def _poll_uwb(self):
        if self.uwb_sock is None: return
        pos = uwb.poll_udp_pose(self.uwb_sock)
        if not pos: return
        x,y = pos
        try: self.ekf.update_uwb(x,y)
        except Exception: pass
        # log & draw
        try:
            self.pose_history.append((x,y))
            if self.logging_enabled:
                self.log_rows.append(f"{len(self.log_rows)},{x:.3f},{y:.3f},0.0,uwb\n")
            self._draw_pose_map()
        except Exception:
            pass

    # ---- Exports ----
    def _export_wp(self):
        fn,_ = QFileDialog.getSaveFileName(self, "Waypoints JSON", "", "JSON (*.json)")
        if not fn: return
        try:
            export_waypoints_json(fn, self._route_draw, self._route_move)
            self.status.showMessage(f"Saved: {fn}", 3000)
        except Exception as e:
            QMessageBox.critical(self, "Export", str(e))

    def _export_gcode(self):
        fn,_ = QFileDialog.getSaveFileName(self, "G-code", "", "G-code (*.gcode *.nc);;All (*)")
        if not fn: return
        try:
            export_gcode(fn, self._route_draw, self._route_move)
            self.status.showMessage(f"Saved: {fn}", 3000)
        except Exception as e:
            QMessageBox.critical(self, "Export", str(e))

    def _export_csv(self):
        fn,_ = QFileDialog.getSaveFileName(self, "CSV Log", "", "CSV (*.csv)")
        if not fn: return
        try:
            with open(fn, "w", encoding="utf-8") as f:
                f.write("t,pose_x,pose_y,theta,event\n")
                for row in self.log_rows:
                    f.write(row)
            self.status.showMessage(f"CSV saved: {fn}", 3000)
        except Exception as e:
            QMessageBox.critical(self, "Export CSV", str(e))
