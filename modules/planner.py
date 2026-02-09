
from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Tuple, Optional
import math

@dataclass
class PathSegs:
    segments: List[Tuple[Tuple[float,float], Tuple[float,float]]]

def _dist(a: Tuple[float,float], b: Tuple[float,float]) -> float:
    return math.hypot(a[0]-b[0], a[1]-b[1])

def preflight_clean(by_layer: Dict[str, List[PathSegs]], merge_tol: float = 1e-9) -> Dict[str, List[PathSegs]]:
    out: Dict[str, List[PathSegs]] = {}
    for lname, paths in (by_layer or {}).items():
        new_paths: List[PathSegs] = []
        for p in paths:
            segs = []
            for (a,b) in getattr(p, "segments", []):
                a = (float(a[0]), float(a[1])); b = (float(b[0]), float(b[1]))
                if a == b: continue
                segs.append((a,b))
            if segs:
                new_paths.append(PathSegs(segs))
        if new_paths:
            out[lname] = new_paths
    return out

@dataclass
class PlannedRoute:
    draw: List[Tuple[Tuple[float,float], Tuple[float,float], str]]  # (a,b,layer) pen-down
    move: List[Tuple[Tuple[float,float], Tuple[float,float], str]]  # (a,b,layer) pen-up

def _path_endpoints(segs: List[Tuple[Tuple[float,float], Tuple[float,float]]]) -> Tuple[Tuple[float,float], Tuple[float,float]]:
    return segs[0][0], segs[-1][1]

def _reverse(segs): return [(b,a) for (a,b) in segs][::-1]

def plan_penup_minimized(by_layer: Dict[str, List[PathSegs]], layer_priority: List[str]) -> PlannedRoute:
    draw: List[Tuple[Tuple[float,float], Tuple[float,float], str]] = []
    move: List[Tuple[Tuple[float,float], Tuple[float,float], str]] = []
    cur_pos: Optional[Tuple[float,float]] = None
    for lname in layer_priority:
        work = []
        for p in by_layer.get(lname, []):
            segs = list(p.segments)
            if not segs: continue
            s,e = _path_endpoints(segs)
            work.append([segs, s, e])
        while work:
            best_i = 0; best_cost = float('inf'); best_start=(0,0); best_end=(0,0); best_use=None
            for i,(segs,s,e) in enumerate(work):
                if cur_pos is None:
                    c1 = c2 = 0.0
                else:
                    c1 = _dist(cur_pos, s); c2 = _dist(cur_pos, e)
                if c1 <= c2:
                    cost = c1; start=s; end=e; use=segs
                else:
                    cost = c2; start=e; end=s; use=_reverse(segs)
                if cost < best_cost:
                    best_cost = cost; best_i = i; best_start=start; best_end=end; best_use=use
            if cur_pos is not None and cur_pos != best_start:
                move.append((cur_pos, best_start, lname))
            if best_use is not None:
                for (a,b) in best_use:
                    draw.append((a,b,lname))
                cur_pos = best_end
            work.pop(best_i)
    return PlannedRoute(draw=draw, move=move)
