"""Everything the floating card looks like, in one paintable function.

The background draws it into its real window and the Control Center draws the same function into a
preview, so what the learner configures is provably what they will get.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen

from .model import AppSettings

CORNER_RADIUS = 9
CONTENT_MARGIN_X = 9
CONTENT_MARGIN_Y = 6
ARROW_RADIUS = 7
ARROW_INSET = 15
ARROW_ZONE = 24

BASE_ENGLISH_PT = 11.0
MIN_ENGLISH_PT = 7.0
BASE_GLOSS_RATIO = 0.82
MIN_GLOSS_PT = 6.0


def text_width(rect) -> int:
    return max(20, rect.width() - 2 * CONTENT_MARGIN_X - ARROW_ZONE)


def fit_font(text: str, width: int, height: float, start: float, floor: float, bold: bool) -> QFont:
    """Shrinks the type instead of the window, so the card is the same size for every word."""
    size = start
    while size > floor:
        font = _font(size, bold)
        metrics = QFontMetrics(font)
        if metrics.horizontalAdvance(text) <= width and metrics.height() <= height + 0.01:
            return font
        size -= 0.5
    return _font(floor, bold)


def _font(size: float, bold: bool) -> QFont:
    font = QFont("Segoe UI")
    font.setPointSizeF(size)
    font.setBold(bold)
    font.setHintingPreference(QFont.PreferNoHinting)
    return font


def fit_text(text: str, font: QFont, width: int) -> str:
    """Drops whole synonyms from the gloss before it would ever cut a word in half."""
    metrics = QFontMetrics(font)
    if metrics.horizontalAdvance(text) <= width:
        return text
    parts = [part.strip() for part in text.split(",") if part.strip()]
    while len(parts) > 1:
        parts.pop()
        if metrics.horizontalAdvance(", ".join(parts)) <= width:
            return ", ".join(parts)
    return metrics.elidedText(text, Qt.ElideRight, width)


def paint_card(painter: QPainter, rect, settings: AppSettings, snapshot) -> None:
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(settings.background_color))
    painter.drawRoundedRect(rect.adjusted(0, 0, -1, -1), CORNER_RADIUS, CORNER_RADIUS)
    if snapshot is None:
        return

    width = text_width(rect)
    height = rect.height() - 2 * CONTENT_MARGIN_Y
    english_font = fit_font(snapshot.english, width, height * 0.55,
                            BASE_ENGLISH_PT * settings.font_scale, MIN_ENGLISH_PT, True)
    gloss_font = fit_font(snapshot.vietnamese, width, height * 0.45,
                          BASE_ENGLISH_PT * settings.font_scale * BASE_GLOSS_RATIO, MIN_GLOSS_PT, False)

    english = fit_text(snapshot.english, english_font, width)
    gloss = fit_text(snapshot.vietnamese, gloss_font, width)

    top = CONTENT_MARGIN_Y
    painter.setFont(english_font)
    painter.setPen(QColor(settings.foreground))
    english_height = QFontMetrics(english_font).height()
    painter.drawText(CONTENT_MARGIN_X, top, width, english_height,
                     Qt.AlignLeft | Qt.AlignVCenter, english)

    painter.setFont(gloss_font)
    painter.setPen(QColor(settings.accent_color))
    painter.drawText(CONTENT_MARGIN_X, top + english_height + 1, width,
                     height - english_height - 1, Qt.AlignLeft | Qt.AlignTop, gloss)

    paint_arrow(painter, rect, settings)


def paint_arrow(painter: QPainter, rect, settings: AppSettings) -> None:
    """A small filled circle with a chevron: the only clickable thing on the card."""
    center = QPoint(rect.width() - ARROW_INSET, int(rect.height() / 2))
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(settings.accent_color))
    painter.drawEllipse(center, ARROW_RADIUS, ARROW_RADIUS)
    pen = QPen(QColor(settings.background_color))
    pen.setWidthF(1.4)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)
    path = QPainterPath()
    path.moveTo(center.x() - 2, center.y() - 3)
    path.lineTo(center.x() + 2, center.y())
    path.lineTo(center.x() - 2, center.y() + 3)
    painter.drawPath(path)


def over_arrow(card_width: int, x: int) -> bool:
    return x >= card_width - ARROW_ZONE
