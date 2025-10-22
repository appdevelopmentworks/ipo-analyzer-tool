"""Shared Qt style helpers for the IPO Analyzer UI mockup."""

from PySide6 import QtGui


PRIMARY_COLOR = "#1f5f8b"
ACCENT_COLOR = "#f2a541"
BACKGROUND_COLOR = "#0f0f0f"
SURFACE_COLOR = "#1b1b1d"
SURFACE_ALT_COLOR = "#232327"
TEXT_COLOR = "#f5f5f5"
MUTED_TEXT_COLOR = "#9fa4b4"
BORDER_RADIUS = 12


def apply_global_palette(app: QtGui.QGuiApplication) -> None:
    """Apply a dark, modern palette to the QApplication."""
    palette = QtGui.QPalette()
    palette.setColor(QtGui.QPalette.Window, QtGui.QColor(BACKGROUND_COLOR))
    palette.setColor(QtGui.QPalette.WindowText, QtGui.QColor(TEXT_COLOR))
    palette.setColor(QtGui.QPalette.Base, QtGui.QColor(SURFACE_COLOR))
    palette.setColor(QtGui.QPalette.AlternateBase, QtGui.QColor(SURFACE_ALT_COLOR))
    palette.setColor(QtGui.QPalette.Text, QtGui.QColor(TEXT_COLOR))
    palette.setColor(QtGui.QPalette.Button, QtGui.QColor(SURFACE_COLOR))
    palette.setColor(QtGui.QPalette.ButtonText, QtGui.QColor(TEXT_COLOR))
    palette.setColor(QtGui.QPalette.Highlight, QtGui.QColor(PRIMARY_COLOR))
    palette.setColor(QtGui.QPalette.HighlightedText, QtGui.QColor("#ffffff"))
    app.setPalette(palette)


GLOBAL_QSS = f"""
QWidget {{
    color: {TEXT_COLOR};
    background-color: {BACKGROUND_COLOR};
    font-family: "Segoe UI", "Yu Gothic UI", Meiryo, sans-serif;
}}

QFrame#Card {{
    background-color: {SURFACE_COLOR};
    border-radius: {BORDER_RADIUS}px;
    border: 1px solid #2e2e33;
    padding: 16px;
}}

QLabel#Heading {{
    font-size: 22px;
    font-weight: 600;
}}

QLabel#Subheading {{
    font-size: 16px;
    color: {MUTED_TEXT_COLOR};
}}

QPushButton {{
    background-color: {PRIMARY_COLOR};
    border: none;
    border-radius: 18px;
    padding: 10px 18px;
    color: #ffffff;
    font-weight: 600;
}}

QPushButton:hover {{
    background-color: #2976ab;
}}

QPushButton:pressed {{
    background-color: #14415d;
}}

QTabWidget::pane {{
    border: none;
    background: transparent;
}}

QTabBar::tab {{
    background-color: transparent;
    color: {MUTED_TEXT_COLOR};
    padding: 12px 18px;
    margin-right: 8px;
}}

QTabBar::tab:selected {{
    color: #ffffff;
    border-bottom: 2px solid {ACCENT_COLOR};
}}

QHeaderView::section {{
    background-color: {SURFACE_ALT_COLOR};
    padding: 8px;
    border: none;
    border-bottom: 1px solid #2e2e33;
}}

QTableView {{
    background-color: {SURFACE_COLOR};
    gridline-color: #2e2e33;
    selection-background-color: rgba(31, 95, 139, 0.4);
    border: 1px solid #2e2e33;
    border-radius: {BORDER_RADIUS}px;
}}
"""
