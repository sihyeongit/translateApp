import queue

from PyQt5.QtWidgets import QWidget, QApplication, QMenu, QAction
from PyQt5.QtCore import Qt, QTimer, QRect, QPoint
from PyQt5.QtGui import QPainter, QColor, QFont, QFontMetrics

from config import (
    SUBTITLE_FONT_FAMILY_KO, SUBTITLE_FONT_FAMILY_EN,
    SUBTITLE_FONT_SIZE_KO, SUBTITLE_FONT_SIZE_EN,
    SUBTITLE_BG_OPACITY, SUBTITLE_MARGIN_BOTTOM,
    SUBTITLE_MAX_WIDTH_RATIO, SUBTITLE_DISPLAY_DURATION,
    SUBTITLE_PADDING_H, SUBTITLE_PADDING_V,
    SUBTITLE_LINE_SPACING, SUBTITLE_CORNER_RADIUS,
    QUEUE_POLL_INTERVAL_MS,
)


class SubtitleOverlay(QWidget):
    def __init__(self, subtitle_queue: queue.Queue):
        super().__init__()
        self.subtitle_queue = subtitle_queue
        self.english_text = ""
        self.korean_text = ""
        self._drag_pos = None

        self._font_en = QFont(SUBTITLE_FONT_FAMILY_EN, SUBTITLE_FONT_SIZE_EN)
        self._font_ko = QFont(SUBTITLE_FONT_FAMILY_KO, SUBTITLE_FONT_SIZE_KO)

        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
        )

        # Poll subtitle queue
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll_queue)
        self._poll_timer.start(QUEUE_POLL_INTERVAL_MS)

        # Auto-hide timer
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

        # Show initial message
        self._show_message("Listening for system audio...")

    def _show_message(self, message: str):
        self.english_text = ""
        self.korean_text = message
        self._update_display()

    def _poll_queue(self):
        latest = None
        try:
            while True:
                latest = self.subtitle_queue.get_nowait()
        except queue.Empty:
            pass
        if latest is not None:
            self.english_text, self.korean_text = latest
            self._update_display()
            self._hide_timer.start(int(SUBTITLE_DISPLAY_DURATION * 1000))

    def _update_display(self):
        screen = QApplication.primaryScreen().geometry()
        max_width = int(screen.width() * SUBTITLE_MAX_WIDTH_RATIO)

        fm_en = QFontMetrics(self._font_en)
        fm_ko = QFontMetrics(self._font_ko)

        text_width = max(
            fm_en.boundingRect(0, 0, max_width, 0, Qt.TextWordWrap, self.english_text).width() if self.english_text else 0,
            fm_ko.boundingRect(0, 0, max_width, 0, Qt.TextWordWrap, self.korean_text).width() if self.korean_text else 0,
        )
        text_width = min(text_width, max_width)

        en_height = fm_en.boundingRect(0, 0, text_width, 0, Qt.TextWordWrap, self.english_text).height() if self.english_text else 0
        ko_height = fm_ko.boundingRect(0, 0, text_width, 0, Qt.TextWordWrap, self.korean_text).height() if self.korean_text else 0

        spacing = SUBTITLE_LINE_SPACING if self.english_text and self.korean_text else 0
        total_w = text_width + SUBTITLE_PADDING_H * 2
        total_h = en_height + spacing + ko_height + SUBTITLE_PADDING_V * 2

        self.resize(total_w, total_h)

        x = screen.x() + (screen.width() - total_w) // 2
        y = screen.y() + screen.height() - SUBTITLE_MARGIN_BOTTOM - total_h
        self.move(x, y)

        self.update()
        self.show()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        # Background
        bg_color = QColor(0, 0, 0, SUBTITLE_BG_OPACITY)
        painter.setBrush(bg_color)
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(self.rect(), SUBTITLE_CORNER_RADIUS, SUBTITLE_CORNER_RADIUS)

        # English text
        y_offset = SUBTITLE_PADDING_V
        text_width = self.width() - SUBTITLE_PADDING_H * 2

        if self.english_text:
            painter.setFont(self._font_en)
            painter.setPen(QColor(255, 255, 255, 180))
            en_rect = QRect(SUBTITLE_PADDING_H, y_offset, text_width, self.height())
            br = painter.drawText(en_rect, Qt.TextWordWrap | Qt.AlignHCenter, self.english_text)
            y_offset = br.bottom() + SUBTITLE_LINE_SPACING

        # Korean text
        if self.korean_text:
            painter.setFont(self._font_ko)
            painter.setPen(QColor(255, 255, 255, 255))
            ko_rect = QRect(SUBTITLE_PADDING_H, y_offset, text_width, self.height())
            painter.drawText(ko_rect, Qt.TextWordWrap | Qt.AlignHCenter, self.korean_text)

        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPos() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPos() - self._drag_pos)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        quit_action = QAction("종료 (Quit)", self)
        quit_action.triggered.connect(QApplication.quit)
        menu.addAction(quit_action)
        menu.exec_(event.globalPos())
