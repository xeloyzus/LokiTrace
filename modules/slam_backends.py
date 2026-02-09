
from __future__ import annotations
from typing import Optional, Tuple
class SLAMBackend:
    def start(self): ...
    def stop(self): ...
    def get_pose(self) -> Optional[Tuple[float,float,float]]: ...
class ORBSLAM2Backend(SLAMBackend):
    def __init__(self): self._ok=False
    def start(self): pass
    def stop(self): pass
    def get_pose(self): return None
class RTABMapBackend(SLAMBackend):
    def __init__(self): self._ok=False
    def start(self): pass
    def stop(self): pass
    def get_pose(self): return None
