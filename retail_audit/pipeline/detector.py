from __future__ import annotations
from typing import List, Tuple, Dict
import numpy as np
import cv2 as cv
from ultralytics import YOLO

class Detector:
    def __init__(self, weights: str, conf: float = 0.4, classes: List[int] | None = None):
        self.model = YOLO(weights)
        self.conf = conf
        self.classes = classes
        self.names: Dict[int, str] = self.model.model.names if hasattr(self.model, "model") else {}

    def infer(self, frame_bgr: np.ndarray) -> Tuple[np.ndarray, Dict[int, str]]:
        frame_rgb = cv.cvtColor(frame_bgr, cv.COLOR_BGR2RGB)
        results = self.model.predict(frame_rgb, verbose=False, conf=self.conf, classes=self.classes, imgsz=640)
        boxes_out: List[Tuple[float, float, float, float, float, int]] = []
        if not results:
            return np.array(boxes_out), self.names
        r = results[0]
        if r.boxes is None:
            return np.array(boxes_out), self.names
        for b in r.boxes:
            x1, y1, x2, y2 = b.xyxy[0].tolist()
            conf = float(b.conf[0]) if b.conf is not None else 0.0
            cls_id = int(b.cls[0]) if b.cls is not None else -1
            boxes_out.append((x1, y1, x2, y2, conf, cls_id))
        return np.array(boxes_out, dtype=float), self.names
