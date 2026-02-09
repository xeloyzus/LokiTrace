from __future__ import annotations
from dataclasses import dataclass
from typing import Optional, Tuple
import numpy as np
import cv2 as cv
import json

try:
    import depthai as dai
    _HAS_DAI = True
except Exception:
    _HAS_DAI = False


@dataclass
class CameraModel:
    K: np.ndarray
    baseline_m: float
    img_size: Tuple[int, int]

    @staticmethod
    def from_json(path: str) -> "CameraModel":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        K = np.array(data["K"], dtype=float)
        return CameraModel(K=K, baseline_m=float(data["baseline_m"]), img_size=(int(data["img_width"]), int(data["img_height"])))


class StereoDepth:
    def __init__(self, camera: CameraModel):
        self.camera = camera
        self.stereo = cv.StereoSGBM_create(
            minDisparity=0, numDisparities=128, blockSize=5,
            P1=8*3*5**2, P2=32*3*5**2, mode=cv.STEREO_SGBM_MODE_SGBM_3WAY
        )
        fx = camera.K[0, 0]; cx = camera.K[0, 2]; cy = camera.K[1, 2]
        B = camera.baseline_m
        self.Q = np.array([[1, 0, 0, -cx],
                           [0, 1, 0, -cy],
                           [0, 0, 0, fx],
                           [0, 0, -1.0/B, 0]], dtype=float)

    def disparity(self, left_gray: np.ndarray, right_gray: np.ndarray) -> np.ndarray:
        disp = self.stereo.compute(left_gray, right_gray).astype(np.float32) / 16.0
        disp[disp <= 0.5] = np.nan
        return disp

    def reproject(self, disp: np.ndarray) -> np.ndarray:
        pts = cv.reprojectImageTo3D(disp, self.Q)
        return pts


class OakDDepth:
    def __init__(self):
        if not _HAS_DAI:
            raise RuntimeError("DepthAI not available.")
        import depthai as dai
        self.pipeline = dai.Pipeline()
        monoL = self.pipeline.create(dai.node.MonoCamera)
        monoR = self.pipeline.create(dai.node.MonoCamera)
        stereo = self.pipeline.create(dai.node.StereoDepth)

        monoL.setResolution(dai.MonoCameraProperties.SensorResolution.THE_720_P)
        monoR.setResolution(dai.MonoCameraProperties.SensorResolution.THE_720_P)
        monoL.setBoardSocket(dai.CameraBoardSocket.LEFT)
        monoR.setBoardSocket(dai.CameraBoardSocket.RIGHT)

        stereo.initialConfig.setConfidenceThreshold(200)
        stereo.setLeftRightCheck(True)
        stereo.setSubpixel(True)

        monoL.out.link(stereo.left)
        monoR.out.link(stereo.right)

        xout_left = self.pipeline.create(dai.node.XLinkOut); xout_left.setStreamName("left")
        xout_right = self.pipeline.create(dai.node.XLinkOut); xout_right.setStreamName("right")
        xout_depth = self.pipeline.create(dai.node.XLinkOut); xout_depth.setStreamName("depth")

        stereo.rectifiedLeft.link(xout_left.input)
        stereo.rectifiedRight.link(xout_right.input)
        stereo.depth.link(xout_depth.input)

        self.device = dai.Device(self.pipeline)
        self.q_left = self.device.getOutputQueue("left", 4, False)
        self.q_right = self.device.getOutputQueue("right", 4, False)
        self.q_depth = self.device.getOutputQueue("depth", 4, False)

        calib = self.device.readCalibration()
        K = np.array(calib.getCameraIntrinsics(dai.CameraBoardSocket.LEFT, 1280, 720), dtype=float)
        B = calib.getBaselineDistance() / 1000.0
        self.camera = CameraModel(K=K, baseline_m=B, img_size=(1280, 720))

    def get_frames(self):
        left = self.q_left.get().getCvFrame()
        right = self.q_right.get().getCvFrame()
        depth = self.q_depth.get().getFrame().astype(np.float32) / 1000.0
        return left, right, depth
