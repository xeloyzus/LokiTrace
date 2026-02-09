
from __future__ import annotations
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QDockWidget, QWidget, QVBoxLayout, QListWidget, QListWidgetItem, QColorDialog, QPushButton, QHBoxLayout, QLabel

class LayerManagerDock(QDockWidget):
    layerToggled = pyqtSignal(str, bool)
    layerColorChanged = pyqtSignal(str, QColor)
    orderChanged = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__("Layer Manager", parent)
        w = QWidget(self); self.setWidget(w)
        v = QVBoxLayout(w); v.setContentsMargins(8,8,8,8); v.setSpacing(8)

        self.list = QListWidget(w)
        self.list.setSelectionMode(self.list.SelectionMode.SingleSelection)
        self.list.setDragDropMode(self.list.DragDropMode.InternalMove)
        self.list.model().rowsMoved.connect(self._on_rows_moved)
        v.addWidget(self.list)

        btns = QHBoxLayout()
        self.btn_color = QPushButton("Set Color")
        btns.addWidget(self.btn_color); btns.addStretch()
        v.addLayout(btns)

        self.btn_color.clicked.connect(self._pick_color)

    def populate(self, layers: list[str], colors: dict[str, QColor], visible: dict[str, bool]):
        self.list.clear()
        for name in layers:
            item = QListWidgetItem(name)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsDragEnabled | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            item.setCheckState(Qt.CheckState.Checked if visible.get(name, True) else Qt.CheckState.Unchecked)
            item.setForeground(colors.get(name, QColor(220,220,220)))
            self.list.addItem(item)
        self.list.itemChanged.connect(self._on_item_changed)

    def layers(self) -> list[str]:
        return [self.list.item(i).text() for i in range(self.list.count())]

    def _on_rows_moved(self, *args):
        self.orderChanged.emit(self.layers())

    def _on_item_changed(self, item: QListWidgetItem):
        self.layerToggled.emit(item.text(), item.checkState() == Qt.CheckState.Checked)

    def _pick_color(self):
        it = self.list.currentItem()
        if not it: return
        col = QColorDialog.getColor(parent=self)
        if not col.isValid(): return
        it.setForeground(col)
        self.layerColorChanged.emit(it.text(), col)
