
from __future__ import annotations
from typing import Tuple, List
import numpy as np

def detect_corners_lines(gray: np.ndarray) -> Tuple[np.ndarray, List[Tuple[int,int,int,int]]]:
    import cv2
    corners = cv2.goodFeaturesToTrack(gray, maxCorners=200, qualityLevel=0.01, minDistance=8) or []
    corners = np.int0(corners).reshape(-1,2) if len(corners)>0 else np.zeros((0,2), dtype=int)
    edges = cv2.Canny(gray, 80, 160)
    lines = cv2.HoughLinesP(edges, 1, np.pi/180.0, threshold=50, minLineLength=40, maxLineGap=8)
    segs = []
    if lines is not None:
        for ln in lines[:,0,:]:
            segs.append(tuple(map(int, ln)))  # (x1,y1,x2,y2)
    return corners, segs
