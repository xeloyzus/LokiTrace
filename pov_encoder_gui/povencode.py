"""
POV / Hologram Fan Encoder (Library)
------------------------------------
Converts standard videos into polar-mapped column data for spinning LED displays.

Dependencies:
    pip install opencv-python numpy
"""
from __future__ import annotations
import os, struct, math
from dataclasses import dataclass
from typing import Optional, Tuple, Callable
import cv2, numpy as np

MAGIC = b'POV2'
HEADER_STRUCT = "<4sBBBBHHHI"
VERSION = 2
FLAG_RGB   = 1 << 0
FLAG_DITHER= 1 << 1

@dataclass
class EncodeConfig:
    input_path: str
    output_path: str
    radial_leds: int = 48
    bins_per_rev: int = 1024
    target_fps: int = 30
    square_size: int = 400
    rgb: bool = True
    gamma: float = 2.2
    led_gain_map: Optional[np.ndarray] = None
    outer_equalization: float = 1.0
    clamp: Tuple[int,int] = (0, 255)
    temporal_dither: bool = False
    pad_mode: str = "black"

class POVEncoder:
    def __init__(self, cfg: EncodeConfig):
        self.cfg = cfg

    def encode(self, progress_cb: Optional[Callable[[int, int], None]] = None) -> None:
        cfg = self.cfg
        assert cfg.radial_leds > 0 and cfg.bins_per_rev > 0
        assert cfg.square_size >= cfg.radial_leds * 4, "Increase square_size for good sampling."

        cap = cv2.VideoCapture(cfg.input_path)
        if not cap.isOpened():
            raise FileNotFoundError(f"Cannot open video: {cfg.input_path}")

        src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        src_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

        step = max(1, round(src_fps / cfg.target_fps)) if cfg.target_fps > 0 else 1
        indices = list(range(0, src_frames, step))

        os.makedirs(os.path.dirname(cfg.output_path) or ".", exist_ok=True)
        out = open(cfg.output_path, "wb")
        flags = (FLAG_RGB if cfg.rgb else 0) | (FLAG_DITHER if cfg.temporal_dither else 0)
        header = struct.pack(HEADER_STRUCT, MAGIC, VERSION, flags, 3 if cfg.rgb else 1, 0,
                             cfg.bins_per_rev, cfg.radial_leds, int(cfg.target_fps), len(indices))
        out.write(header)

        rng = np.random.default_rng(1234)

        for i, frame_idx in enumerate(indices):
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            ok, frame_bgr = cap.read()
            if not ok:
                break
            square = self._to_square(frame_bgr, cfg.square_size, cfg.pad_mode)
            frame = cv2.cvtColor(square, cv2.COLOR_BGR2RGB)

            lin = self._srgb_to_linear(frame.astype(np.float32) / 255.0)
            polar = self._cart_to_polar(lin, cfg.radial_leds, cfg.bins_per_rev)

            if cfg.outer_equalization > 0.0:
                polar = self._apply_arc_equalization(polar, cfg.outer_equalization)

            if cfg.led_gain_map is not None:
                polar = self._apply_gain(polar, cfg.led_gain_map)

            if cfg.temporal_dither:
                noise = (rng.random(polar.shape) - 0.5) / 255.0
                polar = np.clip(polar + noise, 0.0, 1.0)

            out_u8 = self._linear_to_srgb_u8(polar)
            out_u8 = np.clip(out_u8, cfg.clamp[0], cfg.clamp[1]).astype(np.uint8)
            out.write(out_u8.tobytes(order="C"))

            if progress_cb:
                progress_cb(i + 1, len(indices))

        out.close()
        cap.release()

    # Helpers
    @staticmethod
    def _to_square(frame_bgr, size, pad_mode="black"):
        import numpy as np, cv2
        h, w = frame_bgr.shape[:2]
        S = size
        if w == h:
            return cv2.resize(frame_bgr, (S, S), interpolation=cv2.INTER_AREA)
        if w > h:
            if pad_mode == "black":
                canvas = np.zeros((w, w, 3), dtype=frame_bgr.dtype)
                pad = (w - h) // 2
                canvas[pad:pad+h, :, :] = cv2.copyMakeBorder(frame_bgr, 0, 0, 0, w-h, cv2.BORDER_CONSTANT, value=(0,0,0))
                return cv2.resize(canvas, (S, S), interpolation=cv2.INTER_AREA)
            else:
                x0 = (w - h) // 2
                return cv2.resize(frame_bgr[:, x0:x0+h], (S, S), interpolation=cv2.INTER_AREA)
        else:
            if pad_mode == "black":
                canvas = np.zeros((h, h, 3), dtype=frame_bgr.dtype)
                pad = (h - w) // 2
                canvas[:, pad:pad+w, :] = cv2.copyMakeBorder(frame_bgr, 0, h-w, 0, 0, cv2.BORDER_CONSTANT, value=(0,0,0))
                return cv2.resize(canvas, (S, S), interpolation=cv2.INTER_AREA)
            else:
                y0 = (h - w) // 2
                return cv2.resize(frame_bgr[y0:y0+w, :], (S, S), interpolation=cv2.INTER_AREA)

    @staticmethod
    def _srgb_to_linear(srgb):
        a = 0.055
        return np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + a) / (1 + a)) ** 2.4)

    @staticmethod
    def _linear_to_srgb_u8(linear):
        a = 0.055
        srgb = np.where(linear <= 0.0031308, linear * 12.92, (1 + a) * np.power(linear, 1/2.4) - a)
        srgb = np.clip(srgb * 255.0 + 0.5, 0, 255)
        return srgb.astype(np.uint8)

    @staticmethod
    def _cart_to_polar(img_lin, rows, bins):
        import cv2, numpy as np
        S = img_lin.shape[0]
        C = img_lin.shape[2]
        theta = np.linspace(0, 2*np.pi, bins, endpoint=False, dtype=np.float32)
        radius_idx = np.linspace(0.0, 1.0, rows, endpoint=True, dtype=np.float32)
        r_max = 0.95 * (S * 0.5)
        r_vals = radius_idx * r_max

        rr = np.repeat(r_vals[:, None], bins, axis=1)
        tt = np.repeat(theta[None, :], rows, axis=0)

        cx = cy = (S - 1) * 0.5
        xx = cx + rr * np.cos(tt)
        yy = cy + rr * np.sin(tt)

        map_x = xx.astype(np.float32)
        map_y = yy.astype(np.float32)

        if C == 3:
            channels = []
            for ch in range(3):
                ch_img = cv2.remap(img_lin[:, :, ch], map_x, map_y, interpolation=cv2.INTER_LINEAR,
                                   borderMode=cv2.BORDER_CONSTANT, borderValue=0.0)
                channels.append(ch_img[:, :, None])
            polar = np.concatenate(channels, axis=2)
        else:
            mono = cv2.remap(img_lin[:, :, 0], map_x, map_y, interpolation=cv2.INTER_LINEAR,
                             borderMode=cv2.BORDER_CONSTANT, borderValue=0.0)
            polar = mono[:, :, None]

        polar = np.transpose(polar, (1, 0, 2))
        return np.clip(polar, 0.0, 1.0)

    @staticmethod
    def _apply_arc_equalization(polar, amount: float):
        import numpy as np
        _, rows, C = polar.shape
        r = np.linspace(0.0, 1.0, rows, dtype=np.float32)
        gain = 1.0 + (r - np.mean(r)) * amount
        gain = np.clip(gain, 0.6, 1.6).astype(np.float32)
        gain = gain[None, :, None]
        return np.clip(polar * gain, 0.0, 1.0)

    @staticmethod
    def _apply_gain(polar, gain_map):
        rows = polar.shape[1]
        gm = gain_map.reshape(rows, -1).astype(np.float32)
        gm = gm[None, :, :]
        return np.clip(polar * gm, 0.0, 1.0)
