from __future__ import annotations
import os, json
import numpy as np
import cv2 as cv
from dataclasses import dataclass, field
from typing import List

def to_transform_matrix(R: np.ndarray, t: np.ndarray) -> List[List[float]]:
    T = np.eye(4, dtype=float)
    T[:3, :3] = R
    T[:3, 3] = t.reshape(3)
    return T.tolist()

@dataclass
class PoseExporter:
    export_dir: str
    K: np.ndarray
    frames: list = field(default_factory=list)
    img_idx: int = 0

    def __post_init__(self):
        os.makedirs(self.export_dir, exist_ok=True)
        os.makedirs(os.path.join(self.export_dir, "images"), exist_ok=True)

    def add_frame(self, bgr: np.ndarray, Rcw: np.ndarray, tcw: np.ndarray):
        """Store frame image and camera->world pose."""
        fname = f"images/frame_{self.img_idx:06d}.png"
        cv.imwrite(os.path.join(self.export_dir, fname), bgr)
        T = to_transform_matrix(Rcw, tcw)
        self.frames.append({"file_path": fname, "transform_matrix": T})
        self.img_idx += 1

    def write_transforms(self):
        h, w = (720, 1280)  # default; try reading first image
        try:
            img0 = cv.imread(os.path.join(self.export_dir, self.frames[0]["file_path"]))
            if img0 is not None:
                h, w = img0.shape[:2]
        except Exception:
            pass
        fx = float(self.K[0,0]); fy = float(self.K[1,1])
        cx = float(self.K[0,2]); cy = float(self.K[1,2])
        meta = {
            "w": w, "h": h,
            "fl_x": fx, "fl_y": fy,
            "cx": cx, "cy": cy,
            "camera_model": "OPENCV",
            "frames": self.frames
        }
        with open(os.path.join(self.export_dir, "transforms.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2)

    def write_report(self, report_rows):
        with open(os.path.join(self.export_dir, "report.json"), "w", encoding="utf-8") as f:
            json.dump(report_rows, f, indent=2)
