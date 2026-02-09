
from __future__ import annotations
from typing import List, Tuple
import json

def export_waypoints_json(path: str, draw_segments: List[Tuple[Tuple[float,float], Tuple[float,float], str]], move_segments: List[Tuple[Tuple[float,float], Tuple[float,float], str]]):
    data = {
        "draw": [{"a": a, "b": b, "layer": layer} for (a,b,layer) in draw_segments],
        "move": [{"a": a, "b": b, "layer": layer} for (a,b,layer) in move_segments],
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

def export_gcode(path: str, draw_segments: List[Tuple[Tuple[float,float], Tuple[float,float], str]], move_segments: List[Tuple[Tuple[float,float], Tuple[float,float], str]], feed_draw: int = 1200, feed_move: int = 3000):
    lines = ["G21", "G90"]  # mm, absolute
    for (a,b,_) in move_segments:
        lines.append(f"G0 X{b[0]:.3f} Y{b[1]:.3f} F{feed_move}")
    for (a,b,_) in draw_segments:
        lines.append(f"G1 X{a[0]:.3f} Y{a[1]:.3f} F{feed_draw}")
        lines.append(f"G1 X{b[0]:.3f} Y{b[1]:.3f} F{feed_draw}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
