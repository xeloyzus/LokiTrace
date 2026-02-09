from __future__ import annotations
from dataclasses import dataclass
from typing import List, Dict, Any, Optional
import json

@dataclass
class Bin:
    bin_id: str
    bay: int
    shelf: int
    x0: float
    x1: float
    sku: str

@dataclass
class Planogram:
    aisle_id: str
    bay_width_m: float
    shelf_levels_m: List[float]
    bins: List[Bin]

    @staticmethod
    def load(path: str) -> "Planogram":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        bins = [Bin(**b) for b in data["bins"]]
        return Planogram(
            aisle_id=data["aisle_id"],
            bay_width_m=float(data["bay_width_m"]),
            shelf_levels_m=[float(x) for x in data["shelf_levels_m"]],
            bins=bins,
        )

    def bins_for_shelf(self, shelf: int) -> List[Bin]:
        return [b for b in self.bins if b.shelf == shelf]


class BinAggregator:
    def __init__(self, planogram: Planogram):
        self.planogram = planogram
        self.obs: Dict[str, List[str]] = {}

    def assign_u_to_bin(self, u_m: float, shelf: int) -> Optional[Bin]:
        for b in self.planogram.bins_for_shelf(shelf):
            if b.x0 <= u_m < b.x1:
                return b
        return None

    def add_observation(self, u_m: float, shelf: int, sku: str):
        b = self.assign_u_to_bin(u_m, shelf)
        if not b:
            return
        self.obs.setdefault(b.bin_id, []).append(sku)

    def report(self) -> List[Dict[str, Any]]:
        rows = []
        for b in self.planogram.bins:
            obs = self.obs.get(b.bin_id, [])
            status = "OK" if b.sku in obs else ("MISSING" if len(obs) == 0 else "FOREIGN")
            rows.append({
                "bin_id": b.bin_id,
                "expected": b.sku,
                "observed": obs,
                "status": status,
            })
        return rows
