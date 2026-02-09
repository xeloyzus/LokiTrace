from __future__ import annotations
from typing import List, Deque
from collections import deque

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

class PlotCanvas(FigureCanvas):
    def __init__(self, parent=None):
        self.fig = Figure(figsize=(6,4), layout='constrained')
        super().__init__(self.fig)
        self.setParent(parent)
        self.ax = self.fig.add_subplot(111)
        self.ax.set_title("Live Serial Plot")
        self.ax.set_xlabel("Time (s)")
        self.ax.set_ylabel("Value")
        self.lines = []  # list[Line2D]
        self.maxlen = 2000
        self.buffers_t: Deque[float] = deque(maxlen=self.maxlen)
        self.buffers_y: List[Deque[float]] = []
        self.grid_enabled = True
        self.ax.grid(True)

    def reset(self, nseries: int):
        self.ax.cla()
        self.ax.grid(self.grid_enabled)
        self.ax.set_title(self.ax.get_title())
        self.ax.set_xlabel(self.ax.get_xlabel())
        self.ax.set_ylabel(self.ax.get_ylabel())
        self.lines.clear()
        self.buffers_t = deque(maxlen=self.maxlen)
        self.buffers_y = [deque(maxlen=self.maxlen) for _ in range(nseries)]
        for _ in range(nseries):
            (line,) = self.ax.plot([], [], linewidth=1.5)
            self.lines.append(line)
        self.draw_idle()

    def set_grid(self, on: bool):
        self.grid_enabled = on
        self.ax.grid(on)
        self.draw_idle()

    def set_labels(self, title: str, xlabel: str, ylabel: str):
        self.ax.set_title(title)
        self.ax.set_xlabel(xlabel)
        self.ax.set_ylabel(ylabel)
        self.draw_idle()

    def set_line_width(self, idx: int, lw: float):
        if 0 <= idx < len(self.lines):
            self.lines[idx].set_linewidth(lw)
            self.draw_idle()

    def set_style(self, idx: int, style: str):
        if 0 <= idx < len(self.lines):
            self.lines[idx].set_linestyle(style)
            self.draw_idle()

    def set_color(self, idx: int, color: str):
        if 0 <= idx < len(self.lines):
            self.lines[idx].set_color(color)
            self.draw_idle()

    def update_sample(self, t: float, values: List[float], selected_indices: List[int], autoscale: bool):
        self.buffers_t.append(t)
        for si in range(len(self.buffers_y)):
            col_idx = selected_indices[si] if si < len(selected_indices) else None
            y = values[col_idx] if (col_idx is not None and col_idx < len(values)) else float("nan")
            self.buffers_y[si].append(y)
        tlist = list(self.buffers_t)
        for i, line in enumerate(self.lines):
            line.set_data(tlist, list(self.buffers_y[i]))
        if autoscale:
            self.ax.relim()
            self.ax.autoscale_view()
        self.draw_idle()

    def export_png(self, path: str):
        self.fig.savefig(path, dpi=150)
