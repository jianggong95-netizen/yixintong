"""关注公众号：展示公众号二维码，方便用户扫码关注。"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

GZH_NAME = "姜工的AI小助手"
GZH_TIP = "微信扫一扫二维码，关注我的公众号"
GZH_FILENAME = "gzh_qrcode.png"


def _asset_candidates() -> list[Path]:
    candidates: list[Path] = []
    base = getattr(sys, "_MEIPASS", "")
    if base:
        candidates.append(Path(base) / "assets" / GZH_FILENAME)
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidates.append(exe_dir / "assets" / GZH_FILENAME)
        candidates.append(exe_dir / "_internal" / "assets" / GZH_FILENAME)
    project_root = Path(__file__).resolve().parents[2]
    candidates.append(project_root / "assets" / GZH_FILENAME)
    return candidates


def gzh_qrcode_path() -> Path | None:
    for path in _asset_candidates():
        if path.exists() and path.stat().st_size > 0:
            return path
    return None


class GzhDialog(QDialog):
    """公众号二维码弹窗。"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(f"关注公众号 - {GZH_NAME}")
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)

        name_label = QLabel(GZH_NAME)
        name_label.setObjectName("DetailTitle")
        name_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(name_label)

        frame = QFrame()
        frame.setObjectName("Card")
        frame_layout = QVBoxLayout(frame)
        frame_layout.setContentsMargins(18, 18, 18, 18)
        frame_layout.setSpacing(10)

        image_path = gzh_qrcode_path()
        if image_path is not None:
            pixmap = QPixmap(str(image_path))
            if not pixmap.isNull():
                scaled = pixmap.scaled(
                    360,
                    360,
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation,
                )
                image_label = QLabel()
                image_label.setPixmap(scaled)
                image_label.setAlignment(Qt.AlignCenter)
                frame_layout.addWidget(image_label)
            else:
                frame_layout.addWidget(self._missing_label())
        else:
            frame_layout.addWidget(self._missing_label())
        layout.addWidget(frame)

        tip_label = QLabel(GZH_TIP)
        tip_label.setObjectName("Muted")
        tip_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(tip_label)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        buttons.addWidget(close_btn)
        layout.addLayout(buttons)

    @staticmethod
    def _missing_label() -> QLabel:
        label = QLabel(f"未找到公众号二维码图片（assets/{GZH_FILENAME}）")
        label.setObjectName("Muted")
        label.setAlignment(Qt.AlignCenter)
        label.setWordWrap(True)
        return label


__all__ = ["GZH_FILENAME", "GZH_NAME", "GZH_TIP", "GzhDialog", "gzh_qrcode_path"]
