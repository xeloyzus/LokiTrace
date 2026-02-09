from __future__ import annotations
import numpy as np
import cv2 as cv
from typing import Optional, Tuple

class DepthVO:
    """Tiny VO: detect features in prev, track with LK, back-project prev depth to 3D, solve PnP to get T_curr_prev."""
    def __init__(self, K: np.ndarray):
        self.K = K
        self.prev_gray: Optional[np.ndarray] = None
        self.prev_depth: Optional[np.ndarray] = None
        self.prev_pts: Optional[np.ndarray] = None
        self.Rcw = np.eye(3, dtype=float)
        self.tcw = np.zeros((3,), dtype=float)

    def _detect(self, gray):
        feat = cv.GFTTDetector_create(maxCorners=1000, qualityLevel=0.01, minDistance=7, blockSize=7)
        kps = feat.detect(gray)
        if not kps:
            return None
        pts = np.array([k.pt for k in kps], dtype=np.float32)
        return pts

    def step(self, gray: np.ndarray, depth_m: Optional[np.ndarray]) -> Tuple[np.ndarray, np.ndarray]:
        if self.prev_gray is None:
            self.prev_gray = gray.copy()
            self.prev_depth = depth_m.copy() if depth_m is not None else None
            self.prev_pts = self._detect(gray)
            return self.Rcw, self.tcw

        # Track
        pts1 = self.prev_pts
        if pts1 is None or len(pts1) < 20:
            pts1 = self._detect(self.prev_gray)
        if pts1 is None or len(pts1) < 20:
            self.prev_gray = gray.copy()
            self.prev_depth = depth_m.copy() if depth_m is not None else None
            self.prev_pts = self._detect(gray)
            return self.Rcw, self.tcw

        pts2, st, err = cv.calcOpticalFlowPyrLK(self.prev_gray, gray, pts1, None, winSize=(21,21), maxLevel=3)
        ok = (st.flatten() == 1)
        p1 = pts1[ok]; p2 = pts2[ok]

        # Build 3D-2D pairs from previous depth
        xyz = []
        uv2 = []
        if self.prev_depth is not None:
            Kinv = np.linalg.inv(self.K)
            for (u1,v1),(u2,v2) in zip(p1, p2):
                z = float(self.prev_depth[int(v1), int(u1)]) if 0 <= int(v1) < self.prev_depth.shape[0] and 0 <= int(u1) < self.prev_depth.shape[1] else np.nan
                if not np.isfinite(z) or z <= 0.2 or z > 5.0:
                    continue
                ray = Kinv @ np.array([u1, v1, 1.0])
                Xc = ray * z
                xyz.append(Xc)
                uv2.append([u2, v2])

        xyz = np.array(xyz, dtype=np.float32)
        uv2 = np.array(uv2, dtype=np.float32)

        if len(xyz) >= 30:
            ok, rvec, tvec, inl = cv.solvePnPRansac(xyz, uv2, self.K, None, iterationsCount=100, reprojectionError=3.0, confidence=0.99)
            if ok:
                R, _ = cv.Rodrigues(rvec)
                # Compose: current pose in world (accumulate)
                self.Rcw = self.Rcw @ R
                self.tcw = self.tcw + (self.Rcw @ tvec.reshape(3))
        # Update prev
        self.prev_gray = gray.copy()
        self.prev_depth = depth_m.copy() if depth_m is not None else self.prev_depth
        self.prev_pts = self._detect(gray)
        return self.Rcw, self.tcw
