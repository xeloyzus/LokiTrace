
from __future__ import annotations
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel, QGraphicsScene, QGraphicsView, QSplitter, QFrame

class ZoomGraphicsView(QGraphicsView):
    def __init__(self, scene, parent=None):
        super().__init__(scene, parent)
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)

    def wheelEvent(self, event):
        factor = 1.15 if event.angleDelta().y() > 0 else (1/1.15)
        self.scale(factor, factor)

class Panel(QFrame):
    def __init__(self, title: str, key: str, parent=None):
        super().__init__(parent)
        self.key = key
        self.setObjectName(f"panel_{key}")
        v = QVBoxLayout(self); v.setContentsMargins(8,8,8,8); v.setSpacing(8)
        hdr = QLabel(title, self); hdr.setObjectName("panelTitle")
        self.scene = QGraphicsScene(self)
        self.view = ZoomGraphicsView(self.scene, self)
        v.addWidget(hdr); v.addWidget(self.view)

def build_four_panel(parent=None):
    cad = Panel("CAD View", "cad", parent)
    routes = Panel("Planned Routes", "routes", parent)
    pose = Panel("Pose Map", "pose", parent)
    vision = Panel("Vision Preview", "vision", parent)

    left = QSplitter(Qt.Orientation.Vertical, parent)
    left.addWidget(cad); left.addWidget(routes); left.setSizes([300, 300])

    right = QSplitter(Qt.Orientation.Vertical, parent)
    right.addWidget(pose); right.addWidget(vision); right.setSizes([300, 300])

    main = QSplitter(Qt.Orientation.Horizontal, parent)
    main.addWidget(left); main.addWidget(right); main.setSizes([600, 600])

    container = QWidget(parent)
    layout = QVBoxLayout(container); layout.setContentsMargins(12,12,12,12); layout.setSpacing(12)
    layout.addWidget(main)

    scenes = {"cad": cad.scene, "routes": routes.scene, "pose": pose.scene, "vision": vision.scene}
    views  = {"cad": cad.view,  "routes": routes.view,  "pose": pose.view,  "vision": vision.view}
    return container, scenes, views
