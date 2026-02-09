from __future__ import annotations
import numpy as np

def fit_plane_ransac(pts: np.ndarray, iters: int = 800, thresh: float = 0.01):
    pts = pts.reshape(-1, 3)
    best_inl = -1
    best = (np.array([0.0, 0.0, 1.0]), -1.0)
    npts = len(pts)
    if npts < 50:
        return best
    for _ in range(iters):
        idx = np.random.choice(npts, 3, replace=False)
        p0, p1, p2 = pts[idx]
        n = np.cross(p1 - p0, p2 - p0)
        n_norm = np.linalg.norm(n) + 1e-9
        if n_norm < 1e-6:
            continue
        n = n / n_norm
        d = -np.dot(n, p0)
        dist = np.abs(pts @ n + d)
        inl = (dist < thresh).sum()
        if inl > best_inl:
            best_inl = inl
            best = (n, d)
    return best

def build_shelf_frame(n: np.ndarray) -> np.ndarray:
    w = n / (np.linalg.norm(n) + 1e-9)
    cx = np.array([1.0, 0.0, 0.0])
    u = cx - w * (cx @ w)
    if np.linalg.norm(u) < 1e-6:
        cx = np.array([0.0, 1.0, 0.0])
        u = cx - w * (cx @ w)
    u = u / (np.linalg.norm(u) + 1e-9)
    v = np.cross(w, u)
    v = v / (np.linalg.norm(v) + 1e-9)
    R = np.stack([u, v, w], axis=0)
    return R

def ray_plane_intersection(K: np.ndarray, px: float, py: float, n: np.ndarray, d: float) -> np.ndarray:
    Kinv = np.linalg.inv(K)
    ray = Kinv @ np.array([px, py, 1.0])
    ray = ray / (np.linalg.norm(ray) + 1e-9)
    denom = float(n @ ray)
    if abs(denom) < 1e-6:
        return np.array([np.nan, np.nan, np.nan])
    t = -d / denom
    return ray * t

def cam_to_shelf(R_sc: np.ndarray, Xc: np.ndarray) -> np.ndarray:
    return (R_sc @ Xc.reshape(3, 1)).ravel()
