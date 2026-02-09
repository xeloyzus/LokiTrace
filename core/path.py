import math
from typing import List, Tuple
from dataclasses import dataclass
Point = Tuple[float,float]
Segment = Tuple[Point,Point]

@dataclass
class Path:
    segments: List[Segment]
    layer: str = "0"
    color: Tuple[int,int,int] | None = None
    priority: int = 0

    @property
    def total_length(self)->float:
        return sum(math.hypot(b[0]-a[0], b[1]-a[1]) for a,b in self.segments)

    def start_point(self)->Point: return self.segments[0][0] if self.segments else (0.0,0.0)
    def end_point(self)->Point: return self.segments[-1][1] if self.segments else (0.0,0.0)

    def _locate(self, s: float):
        rem=s
        for idx,(a,b) in enumerate(self.segments):
            L=math.hypot(b[0]-a[0], b[1]-a[1])
            if L<=1e-12: continue
            if rem<=L: return idx, rem/L
            rem-=L
        if self.segments: return len(self.segments)-1, 1.0
        return -1,0.0

    def sample_along(self, s: float)->Point:
        idx,t=self._locate(s)
        if idx<0: return (0.0,0.0)
        a,b=self.segments[idx]; return (a[0]+t*(b[0]-a[0]), a[1]+t*(b[1]-a[1]))

    def transformed(self, sx: float, sy: float, theta_deg: float, tx: float, ty: float) -> "Path":
        th=math.radians(theta_deg); c,s=math.cos(th), math.sin(th)
        def T(p):
            x,y=p; x*=sx; y*=sy
            xr=x*c - y*s; yr=x*s + y*c
            return (xr+tx, yr+ty)
        return Path([(T(a),T(b)) for a,b in self.segments], layer=self.layer, color=self.color, priority=self.priority)
