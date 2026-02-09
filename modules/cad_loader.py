
from __future__ import annotations
from typing import Dict, List, Tuple
from pathlib import Path
from xml.etree import ElementTree as ET
from .planner import PathSegs
from .dxf_loader import load_dxf_paths

def load_paths(filename: str) -> Tuple[Dict[str, List[PathSegs]], float, List[str]]:
    p = Path(filename)
    if p.suffix.lower() in {".dxf", ".dwg"}:
        return load_dxf_paths(str(p))
    if p.suffix.lower() == ".svg":
        return load_svg_paths(str(p))
    raise RuntimeError(f"Unsupported file: {filename}")

def load_svg_paths(filename: str) -> Tuple[Dict[str, List[PathSegs]], float, List[str]]:
    tree = ET.parse(filename); root = tree.getroot()
    ns = "{" + (root.tag.split("}")[0].strip("{") if "}" in root.tag else "") + "}"
    by_layer: Dict[str, List[PathSegs]] = {}
    order: List[str] = []
    scale = 1.0

    def add(layer: str, segs: List[Tuple[Tuple[float,float], Tuple[float,float]]]):
        nonlocal by_layer, order
        if layer not in by_layer:
            by_layer[layer] = []; order.append(layer)
        by_layer[layer].append(PathSegs(segs))

    def get_layer(el) -> str:
        return el.attrib.get("inkscape:label") or el.attrib.get("id") or "Layer1"

    for el in root.iter():
        tag = el.tag
        if tag.endswith("line"):
            x1=float(el.attrib.get("x1","0")); y1=float(el.attrib.get("y1","0"))
            x2=float(el.attrib.get("x2","0")); y2=float(el.attrib.get("y2","0"))
            add(get_layer(el), [((x1,y1),(x2,y2))])
        elif tag.endswith("polyline"):
            pts = el.attrib.get("points","").strip().split()
            segs=[]; last=None
            for pt in pts:
                if "," not in pt: continue
                x,y = map(float, pt.split(","))
                if last is not None:
                    segs.append((last,(x,y)))
                last=(x,y)
            if segs: add(get_layer(el), segs)
        elif tag.endswith("path"):
            d = el.attrib.get("d","").strip()
            segs=[]; tokens=d.replace(","," ").split()
            i=0; cur=None
            while i < len(tokens):
                t = tokens[i]
                if t.upper()=="M" and i+2<len(tokens):
                    x=float(tokens[i+1]); y=float(tokens[i+2]); cur=(x,y); i+=3
                elif t.upper()=="L" and i+2<len(tokens):
                    x=float(tokens[i+1]); y=float(tokens[i+2]); segs.append((cur,(x,y))); cur=(x,y); i+=3
                else:
                    i+=1
            if segs: add(get_layer(el), segs)
    return by_layer, scale, order
