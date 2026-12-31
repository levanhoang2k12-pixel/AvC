"""Pure placement maths for the floating card, kept away from Qt so it can be tested directly."""

from __future__ import annotations

from dataclasses import dataclass

EDGE_MARGIN = 12.0
MIN_VISIBLE = 24.0


@dataclass(frozen=True)
class ScreenArea:
    left: float
    top: float
    width: float
    height: float

    @property
    def right(self) -> float:
        return self.left + self.width

    @property
    def bottom(self) -> float:
        return self.top + self.height


FALLBACK = ScreenArea(0, 0, 1280, 720)


def default_top_right(screen: ScreenArea, width: float, height: float) -> tuple[float, float]:
    return screen.right - width - EDGE_MARGIN, screen.top + EDGE_MARGIN


def resolve(screen: ScreenArea, width: float, height: float, stored_x, stored_y) -> tuple[float, float]:
    if stored_x is None or stored_y is None:
        return default_top_right(screen, width, height)
    return clamp(screen, width, height, float(stored_x), float(stored_y))


def clamp(screen: ScreenArea, width: float, height: float, x: float, y: float) -> tuple[float, float]:
    """The closest position that keeps at least a corner of the card reachable."""
    min_x = screen.left + MIN_VISIBLE - width
    max_x = screen.right - MIN_VISIBLE
    min_y = screen.top + MIN_VISIBLE - height
    max_y = screen.bottom - MIN_VISIBLE

    clamped_x = min(max(x, min(min_x, max_x)), max(min_x, max_x))
    clamped_y = min(max(y, min(min_y, max_y)), max(min_y, max_y))

    if clamped_x + width < screen.left + MIN_VISIBLE:
        clamped_x = screen.left
    if clamped_y + height < screen.top + MIN_VISIBLE:
        clamped_y = screen.top

    return round(clamped_x, 1), round(clamped_y, 1)


def is_on_screen(screen: ScreenArea, width: float, height: float, x: float, y: float) -> bool:
    return (x + width > screen.left + MIN_VISIBLE and x < screen.right - MIN_VISIBLE
            and y + height > screen.top + MIN_VISIBLE and y < screen.bottom - MIN_VISIBLE)
