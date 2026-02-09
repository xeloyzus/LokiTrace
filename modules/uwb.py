
from __future__ import annotations
from typing import Optional, Tuple
import socket, json

def start_udp_listener(host: str = "127.0.0.1", port: int = 9000):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setblocking(False)
    s.bind((host, port))
    return s

def poll_udp_pose(sock) -> Optional[Tuple[float,float]]:
    try:
        data, _ = sock.recvfrom(4096)
    except BlockingIOError:
        return None
    except Exception:
        return None
    try:
        msg = json.loads(data.decode("utf-8", errors="ignore"))
        if isinstance(msg, dict) and "x" in msg and "y" in msg:
            return float(msg["x"]), float(msg["y"])
    except Exception:
        return None
    return None
