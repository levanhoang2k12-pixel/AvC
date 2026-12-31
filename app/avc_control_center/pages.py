"""The five pages of the Control Center. Each one only ever talks through the Bridge."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
    QSlider, QVBoxLayout, QWidget,
)

from avc_core import card_painter, paths
from avc_core.engine import WordSnapshot
from avc_core.model import (
    LEVEL_LABELS, LEVELS, PRESET_ACCENTS, PRESET_BACKGROUNDS, PRESET_FOREGROUNDS, AppSettings,
)

from . import theme
from .bridge import Bridge

SAMPLE = WordSnapshot(word_id=0, english="example", vietnamese="Ví dụ, mẫu, thí dụ", level="A1",
                      appearance=1, times_confirmed=0, is_review=False, review_no=0, cycle=0)


class PreviewCard(QWidget):
    """The card, drawn by the very function the background uses, so the preview cannot lie."""

    def __init__(self, settings: AppSettings, snapshot: WordSnapshot | None = SAMPLE, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.snapshot = snapshot
        self.setFixedSize(int(settings.width) + 24, int(settings.height) + 24)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def show_word(self, snapshot: WordSnapshot | None) -> None:
        self.snapshot = snapshot
        self.update()

    def show_settings(self, settings: AppSettings) -> None:
        self.settings = settings
        self.setFixedSize(int(settings.width) + 24, int(settings.height) + 24)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        if self.settings.opacity < 1.0:
            painter.setOpacity(self.settings.opacity)
        card_painter.paint_card(painter, self.rect().adjusted(12, 12, -12, -12),
                                self.settings, self.snapshot or SAMPLE)


def metric(value: str, label: str) -> QFrame:
    box = QFrame()
    box.setObjectName("Card")
    layout = QVBoxLayout(box)
    layout.setContentsMargins(16, 13, 16, 13)
    layout.setSpacing(2)
    top = QLabel(value)
    top.setObjectName("MetricValue")
    bottom = QLabel(label)
    bottom.setObjectName("MetricLabel")
    layout.addWidget(top)
    layout.addWidget(bottom)
    return box


def title(text: str, hint: str = "") -> QVBoxLayout:
    holder = QVBoxLayout()
    heading = QLabel(text)
    heading.setObjectName("PageTitle")
    holder.addWidget(heading)
    if hint:
        sub = QLabel(hint)
        sub.setObjectName("PageHint")
        sub.setWordWrap(True)
        holder.addWidget(sub)
    return holder


class Page(QWidget):
    def __init__(self, bridge: Bridge, parent=None):
        super().__init__(parent)
        self.bridge = bridge
        self.settings = AppSettings.defaults()
        self.status: dict = {}

    def receive(self, status: dict, summary: dict) -> None:
        self.status = status
        self.render(status, summary)

    def render(self, status: dict, summary: dict) -> None:
        """Overridden by pages that show live data."""


# --------------------------------------------------------------------------- Home


class HomePage(Page):
    def __init__(self, bridge: Bridge, parent=None):
        super().__init__(bridge, parent)
        root = QVBoxLayout(self)
        root.setSpacing(14)
        root.addLayout(title("Trang nhất", "Đóng cửa sổ này AvC vẫn tiếp tục học. Chỉ mục "
                                          "“Thoát hoàn toàn” mới dừng phần nền."))

        self.pill = QLabel("Đang kiểm tra…")
        self.pill.setObjectName("StatusPillOff")
        self.pill.setAlignment(Qt.AlignCenter)
        root.addWidget(self.pill, 0, Qt.AlignLeft)

        self.toggle = QPushButton("BẬT AvC")
        self.toggle.setMinimumHeight(46)
        self.toggle.clicked.connect(self._toggled)
        root.addWidget(self.toggle)

        self.preview = PreviewCard(self.settings)
        root.addWidget(self.preview)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.turn_tile = metric("0", "Lượt đã học")
        self.learned_tile = metric("0", "Từ đã thuộc")
        self.review_tile = metric("0", "Đang chờ ôn")
        for tile in (self.turn_tile, self.learned_tile, self.review_tile):
            row.addWidget(tile)
        root.addLayout(row)

        self.word_line = QLabel("Chưa có từ nào trên màn hình.")
        self.word_line.setObjectName("PageHint")
        root.addWidget(self.word_line)
        root.addStretch(1)

        self.on = False

    def _toggled(self) -> None:
        if not self.bridge.running:
            self.bridge.start_background()
        self.bridge.set_mini_visible(not self.on)

    def render(self, status: dict, summary: dict) -> None:
        self.settings = AppSettings.from_dict(status.get("settings"))
        self.preview.show_settings(self.settings)
        word = status.get("word")
        self.preview.show_word(snapshot_from(word))
        self.on = bool(status.get("miniVisible")) and bool(status.get("running"))
        self.pill.setText("AvC đang BẬT" if self.on else "AvC đang TẮT")
        self.pill.setObjectName("StatusPill" if self.on else "StatusPillOff")
        self.toggle.setText("TẮT AvC" if self.on else "BẬT AvC")
        self.word_line.setText(f"Từ đang hiện: {word['en']} · {word['vi']}" if word
                               else "Chưa có từ nào trên màn hình.")
        stats = status.get("stats") or {}
        self.turn_tile.findChild(QLabel, "MetricValue").setText(str(stats.get("turn", 0)))
        self.turn_tile.findChild(QLabel, "MetricLabel").setText("Lượt đã học")
        self.learned_tile.findChild(QLabel, "MetricValue").setText(str(stats.get("learned", 0)))
        self.learned_tile.findChild(QLabel, "MetricLabel").setText("Từ đã thuộc")
        self.review_tile.findChild(QLabel, "MetricValue").setText(str(stats.get("pendingReviews", 0)))
        self.review_tile.findChild(QLabel, "MetricLabel").setText("Đang chờ ôn")


def snapshot_from(word: dict | None) -> WordSnapshot | None:
    if not word:
        return None
    return WordSnapshot(word_id=word.get("wordId", 0), english=word.get("en", ""),
                        vietnamese=word.get("vi", ""), level=word.get("level", "A1"),
                        appearance=word.get("appearance", 1), times_confirmed=0,
                        is_review=word.get("isReview", False), review_no=0, cycle=0)


# ------------------------------------------------------------------------ Levels


class LevelsPage(Page):
    def __init__(self, bridge: Bridge, parent=None):
        super().__init__(bridge, parent)
        root = QVBoxLayout(self)
        root.setSpacing(12)
        root.addLayout(title("Trình độ", "Chọn một hay nhiều trình độ CEFR. AvC chỉ lấy từ ngẫu nhiên "
                                         "trong các trình độ bạn đã chọn."))
        self.boxes: dict[str, QCheckBox] = {}
        self.count_labels: dict[str, QLabel] = {}
        panel = QFrame()
        panel.setObjectName("Card")
        grid = QGridLayout(panel)
        grid.setContentsMargins(18, 14, 18, 14)
        grid.setVerticalSpacing(11)
        for index, level in enumerate(LEVELS):
            box = QCheckBox(LEVEL_LABELS[level])
            box.toggled.connect(lambda checked, key=level: self._changed(key, checked))
            count = QLabel("…")
            count.setObjectName("MetricLabel")
            count.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            grid.addWidget(box, index, 0)
            grid.addWidget(count, index, 1)
            self.boxes[level] = box
            self.count_labels[level] = count
        root.addWidget(panel)

        self.note = QLabel("")
        self.note.setObjectName("PageHint")
        root.addWidget(self.note)
        root.addStretch(1)
        self._loading = False

    def _changed(self, level: str, checked: bool) -> None:
        if self._loading:
            return
        chosen = [key for key, box in self.boxes.items() if box.isChecked()]
        if not chosen:
            self._loading = True
            self.boxes[level].setChecked(True)
            self._loading = False
            self.note.setText("Cần ít nhất một trình độ đang bật.")
            return
        self.note.setText("Đã lưu: " + ", ".join(chosen))
        self.bridge.save_levels(chosen)

    def render(self, status: dict, summary: dict) -> None:
        self.settings = AppSettings.from_dict(status.get("settings"))
        chosen = set(self.settings.levels)
        self._loading = True
        for level, box in self.boxes.items():
            box.setChecked(level in chosen)
        self._loading = False
        per_level = (summary or {}).get("perLevel") or {}
        for level, label in self.count_labels.items():
            label.setText(f"{per_level.get(level, 0):,} từ".replace(",", "."))


# -------------------------------------------------------------------------- Mini


class MiniPage(Page):
    changed = Signal(dict)

    def __init__(self, bridge: Bridge, parent=None):
        super().__init__(bridge, parent)
        root = QVBoxLayout(self)
        root.setSpacing(11)
        root.addLayout(title("Thẻ từ", "Thay đổi được áp dụng ngay và hiện ra trên thẻ thật."))
        row = QHBoxLayout()
        row.setSpacing(16)
        column = QVBoxLayout()
        column.setSpacing(9)

        self.visible = QCheckBox("Hiện thẻ từ")
        self.topmost = QCheckBox("Luôn nằm trên mọi cửa sổ")
        self.on_startup = QCheckBox("Hiện thẻ khi AvC khởi động")
        for box in (self.visible, self.topmost, self.on_startup):
            box.toggled.connect(self._flag_changed)
            column.addWidget(box)

        column.addSpacing(4)
        self.opacity = self._slider(column, "Độ mờ", 40, 100, "%", 1.0)
        self.font_scale = self._slider(column, "Cỡ chữ", 80, 140, "%", 1.0)
        self.width = self._slider(column, "Ngang", 105, 155, " px", 1.0)
        self.height = self._slider(column, "Dọc", 35, 55, " px", 1.0)

        self.swatches: dict[str, tuple[QButtonGroup, list[str]]] = {}
        for key, label, palette in (
            ("foreground", "Màu chữ", list(PRESET_FOREGROUNDS)),
            ("background_color", "Màu nền thẻ", list(PRESET_BACKGROUNDS)),
            ("accent_color", "Màu nhấn", list(PRESET_ACCENTS)),
        ):
            line = QHBoxLayout()
            caption = QLabel(label)
            caption.setObjectName("MetricLabel")
            caption.setMinimumWidth(96)
            line.addWidget(caption)
            group = QButtonGroup(self)
            group.setExclusive(True)
            for colour in palette:
                button = QPushButton()
                button.setCheckable(True)
                button.setFixedSize(26, 22)
                button.setStyleSheet(f"background:{colour}; border:1px solid {theme.LINE}; border-radius:6px;")
                group.addButton(button)
                group.setId(button, palette.index(colour))
                line.addWidget(button)
            line.addStretch(1)
            column.addLayout(line)
            group.buttonClicked.connect(lambda _button, key=key, pal=palette, grp=group:
                                        self._colour_changed(key, pal[grp.checkedId()]))
            self.swatches[key] = (group, palette)

        self.reset = QPushButton("Đặt lại vị trí thẻ")
        self.reset.setObjectName("Ghost")
        self.reset.clicked.connect(self.bridge.reset_position)
        column.addWidget(self.reset)
        column.addStretch(1)
        row.addLayout(column, 3)

        self.preview = PreviewCard(self.settings)
        row.addWidget(self.preview, 0, Qt.AlignTop)
        root.addLayout(row)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.timeout.connect(self._flush)
        self._pending: dict = {}
        self._loading = False

    def _slider(self, parent_layout, label: str, low: int, high: int, unit: str, _ignored) -> QSlider:
        line = QHBoxLayout()
        caption = QLabel(label)
        caption.setObjectName("MetricLabel")
        caption.setMinimumWidth(96)
        value = QLabel("")
        value.setObjectName("MetricLabel")
        value.setMinimumWidth(52)
        value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        slider = QSlider(Qt.Horizontal)
        slider.setRange(low, high)
        slider.valueChanged.connect(lambda _v, s=slider, cap=value: self._slider_changed(s, cap, unit))
        line.addWidget(caption)
        line.addWidget(slider, 1)
        line.addWidget(value)
        parent_layout.addLayout(line)
        slider._label = value  # type: ignore[attr-defined]
        slider._unit = unit  # type: ignore[attr-defined]
        return slider

    def _slider_changed(self, slider: QSlider, label: QLabel, unit: str) -> None:
        label.setText(f"{slider.value()}{unit}")
        if self._loading:
            return
        for key, scale in (("opacity", 100.0), ("font_scale", 100.0), ("width", 1.0), ("height", 1.0)):
            if getattr(self, key) is slider:
                self._queue({key: slider.value() / scale})
                break

    def _flag_changed(self) -> None:
        if self._loading:
            return
        self._queue({"mini_enabled": self.visible.isChecked(),
                     "always_on_top": self.topmost.isChecked(),
                     "show_mini_on_startup": self.on_startup.isChecked()})

    def _colour_changed(self, key: str, colour: str) -> None:
        if not self._loading:
            self._queue({key: colour})

    def _queue(self, changes: dict) -> None:
        self._pending.update(changes)
        self.preview.show_settings(AppSettings.from_dict({**self.settings.to_dict(), **self._pending}))
        self._debounce.start(260)

    def _flush(self) -> None:
        if self._pending:
            self.bridge.save_settings(self._pending)
            self._pending = {}

    def render(self, status: dict, summary: dict) -> None:
        settings = AppSettings.from_dict(status.get("settings"))
        self.settings = settings
        self._loading = True
        self.visible.setChecked(bool(status.get("miniVisible")))
        self.topmost.setChecked(settings.always_on_top)
        self.on_startup.setChecked(settings.show_mini_on_startup)
        self.opacity.setValue(int(settings.opacity * 100))
        self.font_scale.setValue(int(settings.font_scale * 100))
        self.width.setValue(int(settings.width))
        self.height.setValue(int(settings.height))
        for key, (group, palette) in self.swatches.items():
            colour = getattr(settings, key)
            if colour in palette:
                group.button(palette.index(colour)).setChecked(True)
        self._loading = False
        self.preview.show_settings(settings)
        self.preview.show_word(snapshot_from(status.get("word")))


# ----------------------------------------------------------------------- Stats


class StatsPage(Page):
    def __init__(self, bridge: Bridge, parent=None):
        super().__init__(bridge, parent)
        root = QVBoxLayout(self)
        root.setSpacing(12)
        root.addLayout(title("Thống kê", "Số liệu thật từ tiến trình học, tính từ lần cài đặt AvC."))

        grid = QGridLayout()
        grid.setSpacing(10)
        self.tiles: dict[str, QFrame] = {}
        for index, (key, label) in enumerate((
            ("turn", "Lượt học"), ("learned", "Từ đã thuộc"), ("pendingReviews", "Đang chờ ôn"),
            ("completed", "Đã học xong"), ("available", "Còn trong hàng"), ("library", "Tổng thư viện"),
        )):
            tile = metric("0", label)
            tile.setProperty("key", key)
            grid.addWidget(tile, index // 3, index % 3)
            self.tiles[key] = tile
        root.addLayout(grid)

        panel = QFrame()
        panel.setObjectName("Card")
        rows = QGridLayout(panel)
        rows.setContentsMargins(18, 14, 18, 14)
        rows.setVerticalSpacing(9)
        header = QLabel("Từ theo trình độ")
        header.setObjectName("PageTitle")
        rows.addWidget(header, 0, 0, 1, 2)
        self.level_labels: dict[str, QLabel] = {}
        for offset, level in enumerate(LEVELS, start=1):
            name = QLabel(LEVEL_LABELS[level])
            count = QLabel("0")
            count.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            rows.addWidget(name, offset, 0)
            rows.addWidget(count, offset, 1)
            self.level_labels[level] = count
        root.addWidget(panel)

        self.pool_note = QLabel("")
        self.pool_note.setObjectName("PageHint")
        root.addWidget(self.pool_note)
        root.addStretch(1)

    def render(self, status: dict, summary: dict) -> None:
        stats = status.get("stats") or {}
        for key, tile in self.tiles.items():
            value = stats.get(key, 0)
            tile.findChild(QLabel, "MetricValue").setText(f"{value:,}".replace(",", "."))
        per_level = (summary or {}).get("perLevel") or {}
        for level, label in self.level_labels.items():
            label.setText(f"{per_level.get(level, 0):,}".replace(",", "."))
        self.pool_note.setText("Kho trình độ đang chọn đã học hết - AvC đang lặp lại vòng ôn."
                               if stats.get("poolEmpty") else "")


# --------------------------------------------------------------------- Settings


class SettingsPage(Page):
    def __init__(self, bridge: Bridge, parent=None):
        super().__init__(bridge, parent)
        root = QVBoxLayout(self)
        root.setSpacing(12)
        root.addLayout(title("Cài đặt", "AvC không mở cổng mạng, không cần quyền quản trị và chỉ ghi "
                                        "vào tài khoản của bạn."))

        panel = QFrame()
        panel.setObjectName("Card")
        box = QVBoxLayout(panel)
        box.setContentsMargins(18, 14, 18, 14)
        box.setSpacing(10)

        self.autostart = QCheckBox("Khởi động AvC cùng Windows")
        self.autostart.toggled.connect(self._autostart_changed)
        box.addWidget(self.autostart)

        self.auto_sync = QCheckBox("Tự tải từ vựng mới khi có mạng")
        self.auto_sync.toggled.connect(lambda checked: self.bridge.save_settings({"auto_sync": checked}))
        box.addWidget(self.auto_sync)

        line = QHBoxLayout()
        self.sync_now = QPushButton("Đồng bộ từ vựng ngay")
        self.sync_now.setObjectName("Ghost")
        self.sync_now.clicked.connect(self.bridge.sync_now)
        line.addWidget(self.sync_now)
        self.sync_label = QLabel("")
        self.sync_label.setObjectName("MetricLabel")
        line.addWidget(self.sync_label, 1)
        box.addLayout(line)

        self.version_label = QLabel("")
        self.version_label.setObjectName("MetricLabel")
        box.addWidget(self.version_label)
        self.data_label = QLabel("")
        self.data_label.setObjectName("MetricLabel")
        self.data_label.setWordWrap(True)
        box.addWidget(self.data_label)
        root.addWidget(panel)

        danger = QFrame()
        danger.setObjectName("Card")
        dbox = QVBoxLayout(danger)
        dbox.setContentsMargins(18, 14, 18, 14)
        dbox.setSpacing(8)
        heading = QLabel("Thoát")
        heading.setObjectName("PageTitle")
        dbox.addWidget(heading)
        note = QLabel("Tắt hẳn phần nền AvC. Thẻ từ biến mất và việc học dừng cho tới khi bạn mở lại AvC.")
        note.setObjectName("MetricLabel")
        note.setWordWrap(True)
        dbox.addWidget(note)
        self.quit = QPushButton("Thoát hoàn toàn")
        self.quit.setObjectName("Danger")
        self.quit.clicked.connect(self._quit)
        dbox.addWidget(self.quit, 0, Qt.AlignLeft)
        root.addWidget(danger)
        root.addStretch(1)
        self._loading = False

    def _autostart_changed(self, checked: bool) -> None:
        if self._loading:
            return
        from avc_core import startup
        ok = startup.set_enabled(checked, self.bridge_command())
        self.autostart.setChecked(startup.is_enabled(self.bridge_command()))
        if not ok:
            self.autostart.setToolTip("Windows từ chối ghi khoá khởi động")

    @staticmethod
    def bridge_command() -> str:
        from avc_core import launch
        return launch.background_command()

    def _quit(self) -> None:
        from PySide6.QtWidgets import QMessageBox
        answer = QMessageBox.question(
            self, "Thoát hoàn toàn",
            "AvC sẽ dừng học ngay bây giờ. Bạn có chắc không?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer == QMessageBox.Yes:
            self.bridge.quit_background()

    def render(self, status: dict, summary: dict) -> None:
        settings = AppSettings.from_dict(status.get("settings"))
        self.settings = settings
        self._loading = True
        self.auto_sync.setChecked(settings.auto_sync)
        self.autostart.setChecked(SettingsPage.bridge_command() and _autostart_on())
        self._loading = False
        self.version_label.setText(f"AvC {paths.VERSION} · từ vựng {summary.get('packVersion', '')}")
        self.data_label.setText(f"Dữ liệu học: {status.get('dataDir', '')}")
        self.sync_label.setText(f"Đồng bộ: {status.get('syncState', 'offline')}")


def _autostart_on() -> bool:
    from avc_core import launch, startup
    return startup.is_enabled(launch.background_command())
