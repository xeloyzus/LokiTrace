from __future__ import annotations
import math, random, time

class DemoSignal:
    def __init__(self):
        self.t0 = time.perf_counter()

    def values(self):
        t = time.perf_counter() - self.t0
        v1 = math.sin(2*math.pi*0.5*t)*100
        v2 = math.cos(2*math.pi*0.3*t)*50 + 50
        v3 = (math.sin(2*math.pi*3*t)+math.sin(2*math.pi*7*t))*10 + random.uniform(-5,5)
        return t, [v1, v2, v3]
