from __future__ import annotations
import sys, argparse, os
from typing import Optional
import numpy as np
import cv2 as cv
from PyQt6 import QtWidgets, QtCore, QtGui

from pipeline.detector import Detector
from pipeline.planogram import Planogram, BinAggregator
from pipeline.utils import FPS, cv_to_qimage, draw_boxes
from pipeline.depth import CameraModel, StereoDepth, OakDDepth
from pipeline.geometry import fit_plane_ransac, build_shelf_frame, ray_plane_intersection, cam_to_shelf
from pipeline.exporter import PoseExporter
from pipeline.vo import DepthVO


class CaptureThread(QtCore.QThread):
    frame_ready = QtCore.pyqtSignal(np.ndarray)                 # BGR preview (left for stereo)
    gray_ready = QtCore.pyqtSignal(np.ndarray)                  # grayscale for VO
    lr_ready = QtCore.pyqtSignal(np.ndarray, np.ndarray)        # left_gray, right_gray
    depth_ready = QtCore.pyqtSignal(np.ndarray)                 # depth meters (optional, OAK-D)

    def __init__(self, source: str | int = 0, depthai: bool = False, parent=None):
        super().__init__(parent)
        self.source = source
        self.depthai = depthai
        self.running = False
        self.cap: Optional[cv.VideoCapture] = None
        self.oak: Optional[OakDDepth] = None

    def run(self):
        self.running = True
        if self.depthai:
            try:
                self.oak = OakDDepth()
            except Exception as e:
                print("DepthAI init failed:", e)
                self.running = False
                return
            while self.running:
                left, right, depth = self.oak.get_frames()
                bgr = cv.cvtColor(left, cv.COLOR_GRAY2BGR)
                self.frame_ready.emit(bgr)
                self.gray_ready.emit(left)
                self.lr_ready.emit(left, right)
                self.depth_ready.emit(depth)
                self.msleep(5)
            return

        # Generic source (side-by-side stereo supported)
        src = self.source
        if isinstance(src, str) and src.isdigit():
            src = int(src)
        self.cap = cv.VideoCapture(src)
        if not self.cap.isOpened():
            self.running = False
            return
        while self.running:
            ok, frame = self.cap.read()
            if not ok:
                break
            h, w = frame.shape[:2]
            if w >= 2*h:
                mid = w // 2
                left_bgr = frame[:, :mid]
                left_gray = cv.cvtColor(left_bgr, cv.COLOR_BGR2GRAY)
                right_gray = cv.cvtColor(frame[:, mid:], cv.COLOR_BGR2GRAY)
                self.gray_ready.emit(left_gray)
                self.lr_ready.emit(left_gray, right_gray)
                self.frame_ready.emit(left_bgr)
            else:
                gray = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
                self.gray_ready.emit(gray)
                self.frame_ready.emit(frame)
            self.msleep(5)

    def stop(self):
        self.running = False
        self.wait(200)
        if self.cap: self.cap.release()


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, args):
        super().__init__()
        self.setWindowTitle("Retail Audit — Depth + Export")
        self.resize(1250, 820)

        self.args = args
        self.detector = Detector(args.model, conf=args.conf)
        self.planogram = Planogram.load(args.planogram)
        self.aggregator = BinAggregator(self.planogram)

        # Camera models
        self.camera_model: Optional[CameraModel] = None
        self.stereo: Optional[StereoDepth] = None
        if not args.depthai:
            self.camera_model = CameraModel.from_json(args.camera)
            self.stereo = StereoDepth(self.camera_model)

        # Exporter
        self.exporter: Optional[PoseExporter] = None
        if args.export_dir:
            os.makedirs(args.export_dir, exist_ok=True)
            K = self.camera_model.K if self.camera_model is not None else None
            if args.depthai:
                # Will fill after OakD init
                pass
            else:
                self.exporter = PoseExporter(args.export_dir, self.camera_model.K)

        # VO
        K_vo = None
        if not args.depthai and self.camera_model is not None:
            K_vo = self.camera_model.K
        self.vo = DepthVO(K_vo if K_vo is not None else np.array([[900,0,640],[0,900,360],[0,0,1]], dtype=float))

        # UI
        self.video = QtWidgets.QLabel(alignment=QtCore.Qt.AlignmentFlag.AlignCenter)
        self.video.setMinimumSize(900, 500)
        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Bin", "Expected", "Observed", "Status"])
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)

        layout = QtWidgets.QSplitter()
        layout.setOrientation(QtCore.Qt.Orientation.Horizontal)
        left = QtWidgets.QWidget(); left_layout = QtWidgets.QVBoxLayout(left)
        left_layout.addWidget(self.video, 1)
        layout.addWidget(left); layout.addWidget(self.table)
        self.setCentralWidget(layout)

        self.fps = FPS()
        self.thread = CaptureThread(args.source, depthai=args.depthai)
        self.thread.frame_ready.connect(self.on_frame)
        self.thread.gray_ready.connect(self.on_gray)
        self.thread.lr_ready.connect(self.on_lr)
        if args.depthai:
            self.thread.depth_ready.connect(self.on_depth)
        self.thread.start()

        # Plane state
        self.plane_n = None; self.plane_d = None; self.R_sc = None
        self.frame_idx = 0
        self.last_depth = None

    def closeEvent(self, e: QtGui.QCloseEvent) -> None:
        # Write exports
        if self.exporter:
            self.exporter.write_transforms()
            self.exporter.write_report(self.aggregator.report())
        return super().closeEvent(e)

    def update_table(self):
        rows = self.aggregator.report()
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            self.table.setItem(r, 0, QtWidgets.QTableWidgetItem(row["bin_id"]))
            self.table.setItem(r, 1, QtWidgets.QTableWidgetItem(row["expected"]))
            self.table.setItem(r, 2, QtWidgets.QTableWidgetItem(", ".join(row["observed"])))
            self.table.setItem(r, 3, QtWidgets.QTableWidgetItem(row["status"]))

    # Signals
    def on_lr(self, left_gray: np.ndarray, right_gray: np.ndarray):
        if self.args.depthai:
            return
        if self.stereo is None:
            return
        disp = self.stereo.disparity(left_gray, right_gray)
        pts = self.stereo.reproject(disp)
        self.last_depth = (disp, pts)
        self._maybe_fit_plane_points(pts)

    def on_depth(self, depth_m: np.ndarray):
        self.last_depth = depth_m  # Save raw depth for VO
        # Plane will be fit from VO-generated points or separately if needed

    def on_gray(self, gray: np.ndarray):
        # Build a depth map for VO if possible (use left disparity if available)
        depth_for_vo = None
        if isinstance(self.last_depth, tuple):  # (disp, pts) from stereo SGBM
            disp = self.last_depth[0]
            # depth z = fx * B / disp ; approximate using fx from camera_model
            if self.camera_model is not None:
                fx = float(self.camera_model.K[0,0]); B = float(self.camera_model.baseline_m)
                depth_for_vo = (fx * B) / np.where(np.isfinite(disp) & (disp>0), disp, np.nan)
        elif isinstance(self.last_depth, np.ndarray):
            depth_for_vo = self.last_depth
        Rcw, tcw = self.vo.step(gray, depth_for_vo)
        # Initialize exporter once we know K (for OAK-D)
        if self.args.depthai and self.exporter is None and self.thread.oak is not None:
            self.exporter = PoseExporter(self.args.export_dir, self.thread.oak.camera.K)

    def _maybe_fit_plane_points(self, pts_cam: np.ndarray):
        # Select closest 20% to fit shelf plane
        d = np.linalg.norm(pts_cam.reshape(-1,3), axis=1)
        finite = np.isfinite(d)
        P = pts_cam.reshape(-1,3)[finite]
        if len(P) < 1000:
            return
        thr = np.percentile(np.linalg.norm(P, axis=1), 20.0)
        front = P[np.linalg.norm(P, axis=1) <= thr]
        n, plane_d = fit_plane_ransac(front, iters=600, thresh=0.01)
        self.plane_n, self.plane_d = n, plane_d
        self.R_sc = build_shelf_frame(n)

    @QtCore.pyqtSlot(np.ndarray)
    def on_frame(self, frame_bgr: np.ndarray):
        boxes, names = self.detector.infer(frame_bgr)

        # Export current frame + pose (if enabled)
        if self.exporter is not None:
            # Convert VO pose (camera->world). Our VO accumulates Rcw, tcw
            Rcw = self.vo.Rcw; tcw = self.vo.tcw
            self.exporter.add_frame(frame_bgr, Rcw, tcw)

        # If plane known, project to shelf and bin
        K = None
        if not self.args.depthai and self.camera_model is not None:
            K = self.camera_model.K
        elif self.args.depthai and self.thread.oak is not None:
            K = self.thread.oak.camera.K

        if boxes.size and self.plane_n is not None and self.R_sc is not None and K is not None:
            for x1,y1,x2,y2,conf,cls_id in boxes:
                cx = 0.5*(x1+x2); cy = 0.5*(y1+y2)
                Xc = ray_plane_intersection(K, cx, cy, self.plane_n, self.plane_d)
                if not np.isfinite(Xc).all(): continue
                Xs = cam_to_shelf(self.R_sc, Xc)
                u_m = max(0.0, min(self.planogram.bay_width_m, float(Xs[0])))
                levels = np.array(self.planogram.shelf_levels_m, dtype=float)
                shelf_idx = int(np.argmin(np.abs(levels - float(Xs[1]))))
                sku = names.get(int(cls_id), f"CLS_{int(cls_id)}")
                self.aggregator.add_observation(u_m, shelf_idx, sku)

        vis = draw_boxes(frame_bgr, boxes, names)
        fps = self.fps.tick()
        cv.putText(vis, f"FPS: {fps:.1f}", (10, 24), cv.FONT_HERSHEY_SIMPLEX, 0.7, (0,255,0), 2, cv.LINE_AA)

        if self.plane_n is not None:
            cv.putText(vis, "Plane OK", (10, 52), cv.FONT_HERSHEY_SIMPLEX, 0.7, (0,255,0), 2, cv.LINE_AA)

        qimg = cv_to_qimage(vis)
        self.video.setPixmap(QtGui.QPixmap.fromImage(qimg).scaled(
            self.video.width(), self.video.height(),
            QtCore.Qt.AspectRatioMode.KeepAspectRatio,
            QtCore.Qt.TransformationMode.SmoothTransformation))

        if int(fps) % 10 == 0:
            self.update_table()


def parse_args():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--source", default=0, help="Camera index or video path (side-by-side stereo supported)")
    p.add_argument("--depthai", type=int, default=0, help="Set 1 to use OAK-D via DepthAI")
    p.add_argument("--camera", default="data/camera.json", help="Camera intrinsics/baseline JSON (stereo path)")
    p.add_argument("--model", default="yolov8n.pt", help="Ultralytics YOLO weights path or name")
    p.add_argument("--conf", type=float, default=0.4)
    p.add_argument("--planogram", default="data/sample_planogram.json")
    p.add_argument("--export_dir", default="export", help="Directory to write frames/poses/report")
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()
    app = QtWidgets.QApplication(sys.argv)
    w = MainWindow(args)
    w.show()
    sys.exit(app.exec())
