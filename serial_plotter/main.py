from PyQt6 import QtWidgets
import sys
from serial_plotter.ui.main_window import MainWindow

def main():
    app = QtWidgets.QApplication(sys.argv)
    # Qt6 manages HiDPI automatically; old Qt5 attributes removed.
    win = MainWindow()
    win.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
