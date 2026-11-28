"""Couleurs de la charte Konvergo et feuille de style Qt."""

NAVY = "#0F1B2D"
ORANGE = "#F25C1F"
CREAM = "#F6F4EF"
GREY = "#8A94A6"
LIGHT = "#E4E1D8"

STYLESHEET = f"""
QMainWindow, QWidget {{ background: {CREAM}; color: {NAVY}; font-size: 10pt; }}
QToolBar {{ background: {NAVY}; border: none; spacing: 6px; padding: 4px; }}
QToolBar QToolButton {{ background: transparent; color: white; border: none; padding: 4px 10px; border-radius: 4px; }}
QToolBar QToolButton:hover {{ background: #22324A; }}
QToolBar QLabel {{ background: transparent; }}
QGroupBox {{ border: 1px solid {LIGHT}; border-radius: 6px; margin-top: 14px; padding-top: 6px; font-weight: 600; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 8px; padding: 0 4px; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextBrowser, QTableWidget {{
    background: white; border: 1px solid {LIGHT}; border-radius: 4px; padding: 2px 4px; }}
QHeaderView::section {{ background: {LIGHT}; border: none; padding: 4px; font-weight: 600; }}
QPushButton {{ background: white; border: 1px solid {GREY}; border-radius: 4px; padding: 4px 10px; }}
QPushButton:hover {{ border-color: {NAVY}; }}
QPushButton#primary {{ background: {ORANGE}; color: white; border: none; font-weight: 600; padding: 6px 14px; }}
QPushButton#primary:hover {{ background: #D94E15; }}
QTabWidget::pane {{ border: 1px solid {LIGHT}; background: white; }}
QTabBar::tab {{ background: {LIGHT}; padding: 6px 12px; border-top-left-radius: 4px; border-top-right-radius: 4px; }}
QTabBar::tab:selected {{ background: white; color: {NAVY}; font-weight: 600; }}
QStatusBar {{ background: {NAVY}; color: white; }}
"""
