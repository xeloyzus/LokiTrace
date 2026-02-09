# modules/dxf_loader.py
from __future__ import annotations
from typing import Dict, List, Tuple
import math

from .planner import PathSegs

def _try_oda_convert(dwg_path: str) -> str | None:
    """Optional: convert DWG → DXF using ODA File Converter if present."""
    import subprocess, tempfile, os
    candidates = [
        "ODAFileConverter",
        "/Applications/ODAFileConverter.app/Contents/MacOS/ODAFileConverter",
        "ODAFileConverter.exe",
    ]
    for exe in candidates:
        try:
            outdir = tempfile.mkdtemp(prefix="dwg2dxf_")
            # ODAFileConverter <in_dir> <out_dir> <in_ver> <out_ver> <audit> <recurse>
            subprocess.run([exe, os.path.dirname(dwg_path) or ".", outdir, "ACAD2018", "ACAD2018", "1", "0"], check=True)
            for root, _, files in os.walk(outdir):
                for f in files:
                    if f.lower().endswith(".dxf"):
                        return os.path.join(root, f)
        except Exception:
            continue
    return None


def _approx_arc(cx: float, cy: float, r: float, start: float, end: float, max_seg_len: float) -> List[Tuple[Tuple[float,float], Tuple[float,float]]]:
    """Approximate an arc (angles in radians) with line segments of ~max_seg_len chord length."""
    # Normalize direction to CCW if end < start by adding 2π
    two_pi = 2.0 * math.pi
    a0 = start % two_pi
    a1 = end % two_pi
    sweep = a1 - a0
    if sweep <= 0:
        sweep += two_pi
    # number of segments based on arc length and max chord
    arc_len = abs(sweep) * r
    n = max(4, int(math.ceil(arc_len / max(1e-6, max_seg_len))))
    da = sweep / n
    pts = [(cx + r * math.cos(a0 + i * da), cy + r * math.sin(a0 + i * da)) for i in range(n + 1)]
    return list(zip(pts[:-1], pts[1:]))


def _bulge_to_arc_segs(p0, p1, bulge, max_seg_len) -> List[Tuple[Tuple[float,float], Tuple[float,float]]]:
    """Convert a bulge segment (LWPOLYLINE) into arc segments."""
    try:
        import ezdxf
        from ezdxf.math import bulge_to_arc
        arc = bulge_to_arc(p0, p1, bulge)  # returns (center, start_angle, end_angle, radius, ccw)
        center = arc.center
        r = arc.radius
        start = arc.start_angle
        end = arc.end_angle
        if not arc.ccw:
            # swap to enforce CCW sweep for _approx_arc (we normalized above)
            start, end = end, start
        return _approx_arc(center.x, center.y, r, start, end, max_seg_len)
    except Exception:
        # Fallback: just return straight segment if math fails
        return [(p0, p1)]


def load_dxf_paths(path: str, arc_tol: float = 1.0) -> Tuple[Dict[str, List[PathSegs]], float, List[str]]:
    """
    Load a DXF (or DWG via ODA) into layer→PathSegs. Curves are flattened with ~arc_tol max segment length.
    Returns: (by_layer, scale, layer_order)
    """
    try:
        import ezdxf
    except Exception:
        # ezdxf not installed
        return {}, 1.0, []

    import os
    if path.lower().endswith(".dwg"):
        conv = _try_oda_convert(path)
        if conv is None:
            return {}, 1.0, []
        path = conv

    try:
        doc = ezdxf.readfile(path)
    except Exception:
        return {}, 1.0, []

    # Try to infer unit scale (optional: you can map this back to mm if your app expects)
    # $INSUNITS: 1=Inch, 2=Foot, 4=MM, 5=CM, 6=M, 8=Microinch, 9=Mil, 10=Yard, 14=Angstrom, 15=Nanometer, 16=Micron, 17=Decimeter, 18=Decameter, 19=Hectometer, 20=Kilometer
    units = int(doc.header.get("$INSUNITS", 0) or 0)
    scale = 1.0  # Keep native; your viewer can "Fit" anyway.

    msp = doc.modelspace()
    by_layer: Dict[str, List[PathSegs]] = {}
    order: List[str] = []

    def add(layer: str, segs: List[Tuple[Tuple[float,float], Tuple[float,float]]]):
        if not segs:
            return
        if layer not in by_layer:
            by_layer[layer] = []
            order.append(layer)
        by_layer[layer].append(PathSegs(segs))

    # Helper: safe float pair
    def _pt(v) -> Tuple[float, float]:
        return (float(v.x), float(v.y))

    for e in msp:
        try:
            dxftype = e.dxftype()
            layer = e.dxf.layer if hasattr(e, "dxf") and hasattr(e.dxf, "layer") else "0"

            if dxftype == "LINE":
                a = _pt(e.dxf.start); b = _pt(e.dxf.end)
                add(layer, [(a, b)])

            elif dxftype in ("LWPOLYLINE", "POLYLINE"):
                # LWPOLYLINE supports bulge arcs between vertices.
                if dxftype == "LWPOLYLINE":
                    pts = e.get_points("xyb")  # [(x,y,bulge), ...]
                    if not pts:
                        continue
                    segs: List[Tuple[Tuple[float,float], Tuple[float,float]]] = []
                    for i in range(len(pts) - 1 + int(e.closed)):
                        x0, y0, b0 = pts[i % len(pts)]
                        x1, y1, _ = pts[(i + 1) % len(pts)]
                        p0 = (float(x0), float(y0))
                        p1 = (float(x1), float(y1))
                        if abs(b0) > 1e-12:
                            segs.extend(_bulge_to_arc_segs(p0, p1, b0, arc_tol))
                        else:
                            segs.append((p0, p1))
                    add(layer, segs)
                else:  # old POLYLINE with VERTEXes
                    verts = [v for v in e.vertices()]  # type: ignore[attr-defined]
                    if len(verts) >= 2:
                        pts = [_pt(v.dxf.location) for v in verts]
                        closed = bool(getattr(e, "is_closed", False))
                        segs = []
                        for i in range(len(pts) - 1):
                            segs.append((pts[i], pts[i+1]))
                        if closed:
                            segs.append((pts[-1], pts[0]))
                        add(layer, segs)

            elif dxftype == "ARC":
                # center, radius, start_angle, end_angle are degrees in DXF
                cx = float(e.dxf.center.x); cy = float(e.dxf.center.y)
                r = float(e.dxf.radius)
                a0 = math.radians(float(e.dxf.start_angle))
                a1 = math.radians(float(e.dxf.end_angle))
                add(layer, _approx_arc(cx, cy, r, a0, a1, arc_tol))

            elif dxftype == "CIRCLE":
                cx = float(e.dxf.center.x); cy = float(e.dxf.center.y)
                r = float(e.dxf.radius)
                add(layer, _approx_arc(cx, cy, r, 0.0, 2.0 * math.pi, arc_tol))

            elif dxftype == "ELLIPSE":
                # Use ezdxf's construction tool for a good approximation
                try:
                    tool = e.construction_tool()
                    pts = tool.approximate(segments=max(32, int(tool.param_span() * 48)))
                    segs = list(zip(pts[:-1], pts[1:]))
                    add(layer, segs)
                except Exception:
                    pass

            elif dxftype == "SPLINE":
                try:
                    tool = e.construction_tool()
                    pts = tool.approximate(segments=100)
                    segs = list(zip(pts[:-1], pts[1:]))
                    add(layer, segs)
                except Exception:
                    pass

            # (Optional) LW/2D solids, hatches → skip or outline if needed
            # elif dxftype in ("HATCH", "SOLID"): ...

        except Exception:
            # Robustness: ignore broken entities instead of failing the whole file
            continue

    return by_layer, scale, order
