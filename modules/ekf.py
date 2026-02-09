
from __future__ import annotations
from dataclasses import dataclass
import numpy as np

@dataclass
class EKFConfig:
    q_pos: float = 0.05
    q_theta: float = 0.01
    r_vision_pos: float = 0.02
    r_vision_theta: float = 0.02
    r_uwb_pos: float = 0.10

class PoseEKF:
    def __init__(self, cfg: EKFConfig | None = None):
        self.cfg = cfg or EKFConfig()
        self.x = np.zeros((3,1), dtype=float)  # [x,y,theta]
        self.P = np.eye(3)*1e-3

    def predict(self, odo_dx: float, odo_dy: float, dtheta: float):
        Fx = np.eye(3); Bu = np.eye(3)
        u = np.array([[odo_dx],[odo_dy],[dtheta]], dtype=float)
        self.x = Fx @ self.x + Bu @ u
        Q = np.diag([self.cfg.q_pos, self.cfg.q_pos, self.cfg.q_theta])
        self.P = Fx @ self.P @ Fx.T + Q

    def update_vision(self, meas_x: float, meas_y: float, meas_theta: float):
        H = np.eye(3)
        z = np.array([[meas_x],[meas_y],[meas_theta]], dtype=float)
        R = np.diag([self.cfg.r_vision_pos, self.cfg.r_vision_pos, self.cfg.r_vision_theta])
        y = z - H @ self.x
        S = H @ self.P @ H.T + R
        K = self.P @ H.T @ np.linalg.inv(S)
        self.x = self.x + K @ y
        self.P = (np.eye(3) - K @ H) @ self.P

    def update_uwb(self, meas_x: float, meas_y: float):
        H = np.array([[1,0,0],[0,1,0]], dtype=float)
        z = np.array([[meas_x],[meas_y]], dtype=float)
        R = np.diag([self.cfg.r_uwb_pos, self.cfg.r_uwb_pos])
        y = z - H @ self.x
        S = H @ self.P @ H.T + R
        K = self.P @ H.T @ np.linalg.inv(S)
        self.x = self.x + K @ y
        self.P = (np.eye(3) - K @ H) @ self.P

    def pose(self):
        return float(self.x[0,0]), float(self.x[1,0]), float(self.x[2,0])
