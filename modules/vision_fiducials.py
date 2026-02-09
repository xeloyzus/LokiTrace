
from __future__ import annotations
from typing import Optional, Dict, Tuple
import numpy as np

def detect_aruco(frame):
    try:
        import cv2
        aruco = cv2.aruco
        dict4x4 = aruco.getPredefinedDictionary(aruco.DICT_4X4_50)
        params = aruco.DetectorParameters()
        detector = aruco.ArucoDetector(dict4x4, params)
        corners, ids, rejected = detector.detectMarkers(frame)
        return corners, ids
    except Exception:
        return None, None

def centroids_of_corners(corners):
    if corners is None: return None
    cen=[]
    for cs in corners:
        a = cs.reshape(-1,2).mean(axis=0)
        cen.append(a)
    return np.array(cen)

def estimate_pose_from_markers(ids, corners, markers_map: Dict[int, Tuple[float,float]]) -> Optional[Tuple[float,float,float]]:
    if ids is None or corners is None or len(ids)==0: return None
    img_pts=[]; world_pts=[]
    for i, cs in zip(ids.flatten().tolist(), corners):
        if i in markers_map:
            img_pts.append(cs.reshape(-1,2).mean(axis=0))
            world_pts.append(np.array(markers_map[i], float))
    if len(img_pts) < 2: return None
    I=np.vstack(img_pts); W=np.vstack(world_pts)
    Ic=I-I.mean(axis=0,keepdims=True); Wc=W-W.mean(axis=0,keepdims=True)
    U,S,Vt=np.linalg.svd(Ic.T@Wc); R=U@Vt
    if np.linalg.det(R)<0: Vt[-1,:]*=-1; R=U@Vt
    t=W.mean(axis=0)-(R@I.mean(axis=0))
    th=float(np.arctan2(R[1,0], R[0,0]))
    return float(t[0]), float(t[1]), th

# Placeholder AprilTags stub for future swap
class AprilTagStub:
    def detect(self, frame): return []
