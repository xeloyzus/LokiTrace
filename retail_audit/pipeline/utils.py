from __future__ import annotations
import time
import numpy as np
import cv2 as cv

class FPS:
    def __init__(self):
        self.t0 = time.perf_counter()
        self.fps = 0.0
        self._acc = []

    def tick(self) -> float:
        t1 = time.perf_counter()
        dt = t1 - self.t0
        self.t0 = t1
        if dt > 0:
            self._acc.append(1.0 / dt)
            if len(self._acc) > 30:
                self._acc.pop(0)
            self.fps = sum(self._acc) / len(self._acc)
        return self.fps


def cv_to_qimage(frame_bgr: np.ndarray):
    from PyQt6 import QtGui
    h, w, ch = frame_bgr.shape
    assert ch == 3, "Expected 3-channel BGR image"
    frame_rgb = cv.cvtColor(frame_bgr, cv.COLOR_BGR2RGB)
    bytes_per_line = frame_rgb.strides[0]
    return QtGui.QImage(frame_rgb.data, w, h, bytes_per_line, QtGui.QImage.Format.Format_RGB888)


def draw_boxes(img: np.ndarray, boxes, names) -> np.ndarray:
    out = img.copy()
    for (x1, y1, x2, y2, conf, cls_id) in boxes:
        cv.rectangle(out, (int(x1), int(y1)), (int(x2), int(y2)), (0, 255, 0), 2)
        label = f"{names.get(int(cls_id), str(int(cls_id)))} {conf:.2f}"
        cv.putText(out, label, (int(x1), max(0, int(y1) - 6)),
                   cv.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1, cv.LINE_AA)
    return out
