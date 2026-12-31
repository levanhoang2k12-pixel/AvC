"""AvC's Control Center palette, kept in one stylesheet so every page matches."""

from __future__ import annotations

CREAM = "#FBF6EA"
PANEL = "#FFFDF6"
BRAND_GREEN = "#5B8C5A"
LEAF = "#7FA65B"
DEEP = "#23402B"
MUTED = "#6B7A66"
LINE = "#E7DFC9"
DANGER = "#A8503C"

FONT = "Segoe UI"

STYLESHEET = f"""
QWidget {{
    font-family: "{FONT}";
    font-size: 13px;
    color: {DEEP};
}}
QMainWindow, #Shell {{
    background: {CREAM};
}}
#Sidebar {{
    background: {PANEL};
    border-right: 1px solid {LINE};
}}
#Sidebar QListWidget {{
    background: transparent;
    border: none;
    outline: none;
}}
#Sidebar QListWidget::item {{
    padding: 11px 16px;
    margin: 3px 10px;
    border-radius: 11px;
    color: {MUTED};
}}
#Sidebar QListWidget::item:selected {{
    background: {LEAF};
    color: #FFFFFF;
    font-weight: 600;
}}
#Sidebar QListWidget::item:hover {{
    background: #EEF3E2;
    color: {DEEP};
}}
#BrandTitle {{
    font-size: 21px;
    font-weight: 700;
    color: {DEEP};
}}
#BrandSub {{
    font-size: 12px;
    color: {MUTED};
}}
#PageTitle {{
    font-size: 19px;
    font-weight: 700;
}}
#PageHint {{
    font-size: 12px;
    color: {MUTED};
}}
#Card {{
    background: {PANEL};
    border: 1px solid {LINE};
    border-radius: 16px;
}}
#MetricValue {{
    font-size: 25px;
    font-weight: 700;
    color: {BRAND_GREEN};
}}
#MetricLabel {{
    font-size: 12px;
    color: {MUTED};
}}
#StatusPill {{
    background: #E9F2DE;
    border: 1px solid {LINE};
    border-radius: 15px;
    padding: 6px 14px;
    font-weight: 600;
    color: {BRAND_GREEN};
}}
#StatusPillOff {{
    background: #F3EFE3;
    border: 1px solid {LINE};
    border-radius: 15px;
    padding: 6px 14px;
    font-weight: 600;
    color: {MUTED};
}}
QPushButton {{
    background: {LEAF};
    border: none;
    border-radius: 12px;
    padding: 10px 18px;
    color: #FFFFFF;
    font-weight: 600;
}}
QPushButton:hover {{
    background: {BRAND_GREEN};
}}
QPushButton:disabled {{
    background: #DFD8C4;
    color: #8F8A75;
}}
QPushButton#Ghost {{
    background: transparent;
    border: 1px solid {LINE};
    color: {DEEP};
    font-weight: 500;
}}
QPushButton#Danger {{
    background: {DANGER};
}}
QCheckBox {{
    spacing: 9px;
}}
QCheckBox::indicator {{
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 1px solid {LINE};
    background: #FFFFFF;
}}
QCheckBox::indicator:checked {{
    background: {BRAND_GREEN};
    border: 1px solid {BRAND_GREEN};
    image: none;
}}
QSlider::groove:horizontal {{
    height: 5px;
    background: {LINE};
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: {LEAF};
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    width: 15px;
    height: 15px;
    margin: -6px 0;
    border-radius: 8px;
    background: {BRAND_GREEN};
}}
QScrollArea {{
    background: transparent;
    border: none;
}}
"""
