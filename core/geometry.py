import math
from typing import List, Tuple
Point = Tuple[float,float]
Segment = Tuple[Point,Point]
ARC_TOL = 0.5

def seg_len(s: Segment) -> float:
    (x1,y1),(x2,y2)=s
    return math.hypot(x2-x1,y2-y1)

def arc_to_segments(center: Point, radius: float, start_angle_deg: float, end_angle_deg: float, ccw: bool=True, tol: float=ARC_TOL) -> List[Segment]:
    if radius<=0: return []
    a0,a1=math.radians(start_angle_deg), math.radians(end_angle_deg)
    if ccw:
        while a1<=a0: a1+=2*math.pi
    else:
        while a1>=a0: a1-=2*math.pi
    sweep=abs(a1-a0)
    tol=max(1e-6, min(tol, radius*0.5))
    max_dtheta=2.0*math.acos(1.0 - tol/radius)
    steps=max(1,int(math.ceil(sweep/max_dtheta)))
    dth=(sweep/steps)*(1 if ccw else -1)
    pts=[(center[0]+radius*math.cos(a0+i*dth), center[1]+radius*math.sin(a0+i*dth)) for i in range(steps+1)]
    return [(pts[i],pts[i+1]) for i in range(len(pts)-1)]

def line_intersects_polygon(seg: Segment, poly: List[Point]) -> bool:
    (x1,y1),(x2,y2)=seg
    def ccw(a,b,c): return (c[1]-a[1])*(b[0]-a[0]) > (b[1]-a[1])*(c[0]-a[0])
    def inter(p1,p2,p3,p4): return (ccw(p1,p3,p4)!=ccw(p2,p3,p4)) and (ccw(p1,p2,p3)!=ccw(p1,p2,p4))
    n=len(poly)
    for i in range(n):
        if inter((x1,y1),(x2,y2), poly[i], poly[(i+1)%n]): return True
    return False
