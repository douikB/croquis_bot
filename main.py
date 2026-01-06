import json
import random
import time
import sys
from pathlib import Path
from collections import deque

from PIL import Image
from PIL.ImageQt import ImageQt

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QPixmap, QShortcut, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QLabel, QPushButton, QFileDialog,
    QVBoxLayout, QHBoxLayout, QWidget, QMessageBox,
    QListWidget, QListWidgetItem, QSplitter,
    QDialog, QFormLayout, QComboBox, QCheckBox, QDialogButtonBox,
    QSizePolicy, QSlider
)
from PySide6.QtMultimedia import QSoundEffect


# ----------------- helpers -----------------
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".gif"}

THEMES = {
    "midnight": {"bg": "#0f1115", "panel": "#141821", "text": "#e6e6e6", "muted": "#a7a7a7"},
    "graphite": {"bg": "#121212", "panel": "#1a1a1a", "text": "#eaeaea", "muted": "#b0b0b0"},
    "slate": {"bg": "#0f172a", "panel": "#111c33", "text": "#e8eefc", "muted": "#a7b3d6"},
}
ACCENTS = {
    "mint": "#2dd4bf",
    "blue": "#60a5fa",
    "pink": "#fb7185",
    "purple": "#a78bfa",
    "amber": "#fbbf24",
}

def resource_path(relative: str) -> str:
    """PyInstaller onefile/onedir 리소스경로"""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS)
    else:
        base = Path(__file__).parent
    return str(base / relative)

def get_config_path() -> Path:
    # exe랑 같은 폴더에 저장
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent / "config.json"
    return Path(__file__).with_name("config.json")

CONFIG_PATH = get_config_path()

def is_image_file(p: Path) -> bool:
    return p.is_file() and p.suffix.lower() in IMAGE_EXTS

def collect_images_from_folder(folder: Path) -> list[Path]:
    out: list[Path] = []
    for p in folder.rglob("*"):
        if is_image_file(p):
            out.append(p)
    return out

def _safe_hex(c: str, fallback: str) -> str:
    if isinstance(c, str) and c.startswith("#") and len(c) in (4, 7, 9):
        return c
    return fallback

def build_stylesheet(
    theme_key: str,
    accent_key: str,
    use_custom: bool,
    custom_bg: str,
    custom_panel: str,
    custom_accent: str,
) -> str:
    base = THEMES.get(theme_key, THEMES["midnight"])
    accent = ACCENTS.get(accent_key, ACCENTS["mint"])

    bg = base["bg"]
    panel = base["panel"]
    text = base["text"]
    muted = base["muted"]

    if use_custom:
        bg = _safe_hex(custom_bg, bg)
        panel = _safe_hex(custom_panel, panel)
        accent = _safe_hex(custom_accent, accent)

    return f"""
    QWidget {{
        background: {bg};
        color: {text};
        font-size: 12px;
    }}

    QListWidget, QDialog, QComboBox {{
        background: {panel};
        border: 1px solid rgba(255,255,255,0.08);
        border-radius: 10px;
    }}

    QLabel#muted {{
        color: {muted};
    }}

    QPushButton {{
        background: rgba(255,255,255,0.06);
        border: 1px solid rgba(255,255,255,0.10);
        border-radius: 10px;
        padding: 7px 10px;
    }}
    QPushButton:hover {{
        border: 1px solid {accent};
        background: rgba(255,255,255,0.10);
    }}
    QPushButton:pressed {{
        background: rgba(255,255,255,0.14);
    }}
    QPushButton:disabled {{
        color: rgba(255,255,255,0.25);
        border: 1px solid rgba(255,255,255,0.05);
        background: rgba(255,255,255,0.03);
    }}

    QComboBox {{
        padding: 6px 8px;
    }}

    QListWidget::item {{
        padding: 8px 10px;
        border-radius: 8px;
    }}
    QListWidget::item:selected {{
        background: rgba(255,255,255,0.10);
        border: 1px solid {accent};
    }}

    QSplitter::handle {{
        background: rgba(255,255,255,0.06);
    }}

    QSlider::groove:horizontal {{
        height: 6px;
        border-radius: 3px;
        background: rgba(255,255,255,0.08);
    }}
    QSlider::handle:horizontal {{
        width: 14px;
        margin: -6px 0;
        border-radius: 7px;
        background: rgba(255,255,255,0.35);
        border: 1px solid rgba(255,255,255,0.15);
    }}
    QSlider::handle:horizontal:hover {{
        border: 1px solid {accent};
        background: rgba(255,255,255,0.55);
    }}
    """


# ----------------- Settings Dialog -----------------
class SettingsDialog(QDialog):
    def __init__(
        self, parent=None, *,
        draw_s: int, break_s: int,
        random_mode: str, break_theme: str,
        autostart: bool,
        theme_key: str, accent_key: str,
        use_custom: bool, custom_bg: str, custom_panel: str, custom_accent: str,
        break_custom_enabled: bool, break_custom_bg: str,

        sound_enabled: bool,
        draw_sound_path: str,
        break_sound_path: str,
        draw_volume: float,
        break_volume: float,
    ):
        super().__init__(parent)
        self.setWindowTitle("Settings")

        # --- basic ---
        self.combo_draw = QComboBox()
        for v in [5, 10, 15, 20, 30, 45, 60, 90, 120, 180, 300, 600]:
            self.combo_draw.addItem(f"{v} s", v)
        self._set_combo_value(self.combo_draw, draw_s)

        self.combo_break = QComboBox()
        for v in [0, 3, 5, 10, 15, 20, 30, 60]:
            self.combo_break.addItem(f"{v} s", v)
        self._set_combo_value(self.combo_break, break_s)

        self.combo_random = QComboBox()
        self.combo_random.addItem("Shuffle (중복 최소)", "shuffle")
        self.combo_random.addItem("Pure Random (완전 랜덤)", "pure")
        self.combo_random.setCurrentIndex(0 if random_mode == "shuffle" else 1)

        self.combo_break_theme = QComboBox()
        self.combo_break_theme.addItem("Black", "black")
        self.combo_break_theme.addItem("Gray", "gray")
        self.combo_break_theme.setCurrentIndex(0 if break_theme == "black" else 1)

        self.chk_autostart = QCheckBox("앱 실행 후 자동 Start")
        self.chk_autostart.setChecked(autostart)

        # --- theme preset ---
        self.combo_theme = QComboBox()
        for k in THEMES.keys():
            self.combo_theme.addItem(k, k)
        self._set_combo_value(self.combo_theme, theme_key, allow_add=False)

        self.combo_accent = QComboBox()
        for k in ACCENTS.keys():
            self.combo_accent.addItem(k, k)
        self._set_combo_value(self.combo_accent, accent_key, allow_add=False)

        # --- custom colors ---
        self.chk_use_custom = QCheckBox("Use custom colors")
        self.chk_use_custom.setChecked(use_custom)

        self.custom_bg = custom_bg
        self.custom_panel = custom_panel
        self.custom_accent = custom_accent

        self.btn_bg = QPushButton(f"Background: {self.custom_bg}")
        self.btn_panel = QPushButton(f"Panel: {self.custom_panel}")
        self.btn_accent = QPushButton(f"Accent: {self.custom_accent}")
        self.btn_reset_colors = QPushButton("Reset to preset")

        self.btn_bg.clicked.connect(lambda: self._pick_color("bg"))
        self.btn_panel.clicked.connect(lambda: self._pick_color("panel"))
        self.btn_accent.clicked.connect(lambda: self._pick_color("accent"))
        self.btn_reset_colors.clicked.connect(self._reset_to_preset)

        # --- break custom ---
        self.chk_break_custom = QCheckBox("Use custom break background")
        self.chk_break_custom.setChecked(bool(break_custom_enabled))
        self.break_custom_bg = break_custom_bg or "#000000"
        self.btn_break_bg = QPushButton(f"Break BG: {self.break_custom_bg}")
        self.btn_break_bg.clicked.connect(lambda: self._pick_color("break"))

        # --- sound ---
        self.chk_sound = QCheckBox("Enable sound")
        self.chk_sound.setChecked(sound_enabled)

        self.draw_sound_path = draw_sound_path
        self.break_sound_path = break_sound_path

        self.btn_draw_sound = QPushButton(f"Draw: {Path(self.draw_sound_path).name}")
        self.btn_break_sound = QPushButton(f"Break: {Path(self.break_sound_path).name}")

        self.btn_draw_sound.clicked.connect(lambda: self._pick_sound("draw"))
        self.btn_break_sound.clicked.connect(lambda: self._pick_sound("break"))

        self.slider_draw_vol = QSlider(Qt.Horizontal)
        self.slider_draw_vol.setRange(0, 100)
        self.slider_draw_vol.setValue(int(draw_volume * 100))

        self.slider_break_vol = QSlider(Qt.Horizontal)
        self.slider_break_vol.setRange(0, 100)
        self.slider_break_vol.setValue(int(break_volume * 100))

        # enable/disable
        self.chk_use_custom.toggled.connect(self._sync_custom_enabled)
        self.chk_break_custom.toggled.connect(self._sync_break_custom_enabled)
        self.chk_sound.toggled.connect(self._sync_sound_enabled)

        form = QFormLayout()
        form.addRow("Draw seconds", self.combo_draw)
        form.addRow("Break seconds", self.combo_break)
        form.addRow("Random mode", self.combo_random)
        form.addRow("Break theme", self.combo_break_theme)

        form.addRow("Theme preset", self.combo_theme)
        form.addRow("Accent preset", self.combo_accent)
        form.addRow("", self.chk_use_custom)
        form.addRow("", self.btn_bg)
        form.addRow("", self.btn_panel)
        form.addRow("", self.btn_accent)
        form.addRow("", self.btn_reset_colors)

        form.addRow("", self.chk_break_custom)
        form.addRow("", self.btn_break_bg)

        form.addRow("Sound", self.chk_sound)
        form.addRow("Draw sound file", self.btn_draw_sound)
        form.addRow("Draw volume", self.slider_draw_vol)
        form.addRow("Break sound file", self.btn_break_sound)
        form.addRow("Break volume", self.slider_break_vol)

        form.addRow("", self.chk_autostart)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout()
        layout.addLayout(form)
        layout.addWidget(buttons)
        self.setLayout(layout)

        self._sync_custom_enabled(self.chk_use_custom.isChecked())
        self._sync_break_custom_enabled(self.chk_break_custom.isChecked())
        self._sync_sound_enabled(self.chk_sound.isChecked())

    def _set_combo_value(self, combo: QComboBox, value, allow_add=True):
        for i in range(combo.count()):
            if combo.itemData(i) == value:
                combo.setCurrentIndex(i)
                return
        if allow_add:
            combo.addItem(str(value), value)
            combo.setCurrentIndex(combo.count() - 1)

    def _sync_custom_enabled(self, enabled: bool):
        self.btn_bg.setEnabled(enabled)
        self.btn_panel.setEnabled(enabled)
        self.btn_accent.setEnabled(enabled)
        self.btn_reset_colors.setEnabled(enabled)

    def _sync_break_custom_enabled(self, enabled: bool):
        self.btn_break_bg.setEnabled(enabled)

    def _sync_sound_enabled(self, enabled: bool):
        self.btn_draw_sound.setEnabled(enabled)
        self.btn_break_sound.setEnabled(enabled)
        self.slider_draw_vol.setEnabled(enabled)
        self.slider_break_vol.setEnabled(enabled)

    def _reset_to_preset(self):
        preset = THEMES.get(self.combo_theme.currentData(), THEMES["midnight"])
        accent = ACCENTS.get(self.combo_accent.currentData(), ACCENTS["mint"])
        self.custom_bg = preset["bg"]
        self.custom_panel = preset["panel"]
        self.custom_accent = accent
        self.btn_bg.setText(f"Background: {self.custom_bg}")
        self.btn_panel.setText(f"Panel: {self.custom_panel}")
        self.btn_accent.setText(f"Accent: {self.custom_accent}")

    def _pick_color(self, which: str):
        from PySide6.QtWidgets import QColorDialog
        from PySide6.QtGui import QColor

        current = {
            "bg": self.custom_bg,
            "panel": self.custom_panel,
            "accent": self.custom_accent,
            "break": self.break_custom_bg,
        }[which]

        picked = QColorDialog.getColor(QColor(current), self, f"Pick {which} color")
        if not picked.isValid():
            return
        hexv = picked.name()

        if which == "bg":
            self.custom_bg = hexv
            self.btn_bg.setText(f"Background: {self.custom_bg}")
        elif which == "panel":
            self.custom_panel = hexv
            self.btn_panel.setText(f"Panel: {self.custom_panel}")
        elif which == "accent":
            self.custom_accent = hexv
            self.btn_accent.setText(f"Accent: {self.custom_accent}")
        else:
            self.break_custom_bg = hexv
            self.btn_break_bg.setText(f"Break BG: {self.break_custom_bg}")

    def _pick_sound(self, which: str):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select sound file", "", "Audio files (*.wav *.mp3)"
        )
        if not path:
            return
        if which == "draw":
            self.draw_sound_path = path
            self.btn_draw_sound.setText(f"Draw: {Path(path).name}")
        else:
            self.break_sound_path = path
            self.btn_break_sound.setText(f"Break: {Path(path).name}")

    def get_values(self) -> dict:
        return {
            "draw_seconds": int(self.combo_draw.currentData()),
            "break_seconds": int(self.combo_break.currentData()),
            "random_mode": self.combo_random.currentData(),
            "break_theme": self.combo_break_theme.currentData(),
            "autostart": self.chk_autostart.isChecked(),

            "theme_key": self.combo_theme.currentData(),
            "accent_key": self.combo_accent.currentData(),
            "use_custom_colors": self.chk_use_custom.isChecked(),
            "custom_bg": self.custom_bg,
            "custom_panel": self.custom_panel,
            "custom_accent": self.custom_accent,

            "break_custom_enabled": self.chk_break_custom.isChecked(),
            "break_custom_bg": self.break_custom_bg,

            "sound_enabled": self.chk_sound.isChecked(),
            "draw_sound_path": self.draw_sound_path,
            "break_sound_path": self.break_sound_path,
            "draw_volume": self.slider_draw_vol.value() / 100.0,
            "break_volume": self.slider_break_vol.value() / 100.0,
        }


# ----------------- Main Window -----------------
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Croquis Timer (Dark Minimal)")
        self.resize(1050, 720)

        # ---- sources ----
        self.source_folders: list[Path] = []
        self.source_files: list[Path] = []

        # ---- settings ----
        self.draw_seconds = 30
        self.break_seconds = 5
        self.random_mode = "shuffle"
        self.break_theme = "black"
        self.autostart = False

        self.theme_key = "midnight"
        self.accent_key = "mint"
        self.use_custom_colors = False
        self.custom_bg = "#0f1115"
        self.custom_panel = "#141821"
        self.custom_accent = "#2dd4bf"

        self.break_custom_enabled = False
        self.break_custom_bg = "#000000"

        # ---- sound settings ----
        self.sound_enabled = True
        self.draw_sound_path = resource_path("sounds/draw.wav")
        self.break_sound_path = resource_path("sounds/break.wav")
        self.draw_volume = 0.6
        self.break_volume = 0.4

        # ---- sounds ----
        self.snd_draw = QSoundEffect(self)
        self.snd_draw.setLoopCount(1)
        self.snd_break = QSoundEffect(self)
        self.snd_break.setLoopCount(1)

        # ---- image state ----
        self.images: list[Path] = []
        self.deck: deque[Path] = deque()
        self.history: list[Path] = []
        self.current_path: Path | None = None
        self.current_pixmap: QPixmap | None = None

        # ---- playback state ----
        self.is_running = False
        self.is_paused = False
        self.in_break = False
        self.is_focus = False

        # ---- timers ----
        self.phase_end_ts: float | None = None
        self.countdown_timer = QTimer(self)
        self.countdown_timer.timeout.connect(self.update_countdown)
        self.countdown_timer.start(200)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.on_phase_end)

        # ---- UI right (image) ----
        self.image_label = QLabel("왼쪽 패널에서 폴더/파일을 추가하세요")
        self.image_label.setAlignment(Qt.AlignCenter)
        self.image_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.image_label.setMinimumSize(1, 1)

        self.status_label = QLabel("")
        self.status_label.setAlignment(Qt.AlignRight)
        self.status_label.setObjectName("muted")

        # ---- UI left ----
        self.sources_list = QListWidget()
        self.sources_list.setSelectionMode(QListWidget.ExtendedSelection)

        btn_add_folder = QPushButton("폴더 추가")
        btn_add_files = QPushButton("파일 추가")
        btn_remove = QPushButton("선택 삭제")
        btn_clear = QPushButton("전체 삭제")

        btn_add_folder.clicked.connect(self.add_folder)
        btn_add_files.clicked.connect(self.add_files)
        btn_remove.clicked.connect(self.remove_selected_sources)
        btn_clear.clicked.connect(self.clear_sources)

        row1 = QHBoxLayout()
        row1.addWidget(btn_add_folder)
        row1.addWidget(btn_add_files)

        row2 = QHBoxLayout()
        row2.addWidget(btn_remove)
        row2.addWidget(btn_clear)

        self.btn_focus = QPushButton("Focus")
        self.btn_settings = QPushButton("⚙ Settings")
        self.btn_start = QPushButton("Start")
        self.btn_pause = QPushButton("Pause")
        self.btn_next = QPushButton("Next →")
        self.btn_prev = QPushButton("← Prev")

        self.btn_focus.clicked.connect(self.toggle_focus)
        self.btn_settings.clicked.connect(self.open_settings)
        self.btn_start.clicked.connect(self.on_start)
        self.btn_pause.clicked.connect(self.on_pause_toggle)
        self.btn_next.clicked.connect(self.next_image)
        self.btn_prev.clicked.connect(self.prev_image)

        topbar = QHBoxLayout()
        topbar.addWidget(self.btn_focus)
        topbar.addWidget(self.btn_settings)
        topbar.addStretch(1)

        playbar = QHBoxLayout()
        playbar.addWidget(self.btn_prev)
        playbar.addWidget(self.btn_pause)
        playbar.addWidget(self.btn_next)
        playbar.addStretch(1)
        playbar.addWidget(self.btn_start)

        hint = QLabel("단축키: Space(일시정지)  ←/→(이전/다음)  Tab(패널 토글)")
        hint.setObjectName("muted")
        hint.setWordWrap(True)

        left_layout = QVBoxLayout()
        left_layout.addLayout(topbar)
        left_layout.addLayout(playbar)
        left_layout.addWidget(QLabel("소스(폴더/파일)"))
        left_layout.addWidget(self.sources_list, 1)
        left_layout.addLayout(row1)
        left_layout.addLayout(row2)
        left_layout.addWidget(hint)

        self.left_panel = QWidget()
        self.left_panel.setLayout(left_layout)
        self.left_panel.setMinimumWidth(260)
        self.left_panel.setMaximumWidth(520)

        right_layout = QVBoxLayout()
        right_layout.addWidget(self.image_label, 1)
        right_layout.addWidget(self.status_label)
        self.right_panel = QWidget()
        self.right_panel.setLayout(right_layout)
        self.right_panel.setMinimumWidth(200)

        self.splitter = QSplitter()
        self.splitter.addWidget(self.left_panel)
        self.splitter.addWidget(self.right_panel)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([380, 670])

        root = QWidget()
        root_layout = QVBoxLayout()
        root_layout.setContentsMargins(10, 10, 10, 10)
        root_layout.setSpacing(10)
        root_layout.addWidget(self.splitter)
        root.setLayout(root_layout)
        self.setCentralWidget(root)

        # --- overlay open button ---
        self.btn_peek = QPushButton(">>", self.right_panel)
        self.btn_peek.setFixedSize(34, 34)
        self.btn_peek.clicked.connect(self.toggle_focus)
        self.btn_peek.setVisible(False)
        self.btn_peek.setToolTip("패널 열기")

        # --- shortcuts (global) ---
        self.sc_tab = QShortcut(QKeySequence(Qt.Key_Tab), self)
        self.sc_tab.setContext(Qt.ApplicationShortcut)
        self.sc_tab.activated.connect(self.toggle_focus)

        self.sc_space = QShortcut(QKeySequence(Qt.Key_Space), self)
        self.sc_space.setContext(Qt.ApplicationShortcut)
        self.sc_space.activated.connect(self.on_pause_toggle)

        self.sc_right = QShortcut(QKeySequence(Qt.Key_Right), self)
        self.sc_right.setContext(Qt.ApplicationShortcut)
        self.sc_right.activated.connect(self.next_image)

        self.sc_left = QShortcut(QKeySequence(Qt.Key_Left), self)
        self.sc_left.setContext(Qt.ApplicationShortcut)
        self.sc_left.activated.connect(self.prev_image)

        # load config then apply
        self.load_config()
        self.apply_theme()
        self.reload_sounds()

        self.refresh_sources_ui()
        self.rebuild_images_from_sources()
        self.update_buttons()

        if self.autostart and self.images:
            self.on_start()

    # -------- theme --------
    def apply_theme(self):
        self.setStyleSheet(build_stylesheet(
            self.theme_key, self.accent_key,
            self.use_custom_colors, self.custom_bg, self.custom_panel, self.custom_accent
        ))
        accent = self.custom_accent if self.use_custom_colors else ACCENTS.get(self.accent_key, "#2dd4bf")
        self.btn_peek.setStyleSheet(f"""
        QPushButton {{
            border: 1px solid rgba(255,255,255,0.25);
            border-radius: 10px;
            background: rgba(255,255,255,0.08);
            font-weight: bold;
        }}
        QPushButton:hover {{
            border: 1px solid {accent};
            background: rgba(255,255,255,0.14);
        }}
        """)

    def position_peek_button(self):
        self.btn_peek.move(12, 12)

    # -------- sound --------
    def reload_sounds(self):
        self.snd_draw.setSource(QUrl.fromLocalFile(self.draw_sound_path))
        self.snd_break.setSource(QUrl.fromLocalFile(self.break_sound_path))
        self.apply_sound_volume()

    def apply_sound_volume(self):
        if self.sound_enabled:
            self.snd_draw.setVolume(self.draw_volume)
            self.snd_break.setVolume(self.break_volume)
        else:
            self.snd_draw.setVolume(0.0)
            self.snd_break.setVolume(0.0)

    def play_draw_sound(self):
        if self.sound_enabled:
            self.snd_draw.play()

    def play_break_sound(self):
        if self.sound_enabled:
            self.snd_break.play()

    # -------- config --------
    def load_config(self):
        if not CONFIG_PATH.exists():
            return
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            return

        self.source_folders = [Path(p) for p in data.get("folders", []) if Path(p).exists()]
        self.source_files = [Path(p) for p in data.get("files", []) if Path(p).exists()]

        self.draw_seconds = int(data.get("draw_seconds", self.draw_seconds))
        self.break_seconds = int(data.get("break_seconds", self.break_seconds))
        self.random_mode = data.get("random_mode", self.random_mode)
        self.break_theme = data.get("break_theme", self.break_theme)
        self.autostart = bool(data.get("autostart", self.autostart))

        self.theme_key = data.get("theme_key", self.theme_key)
        self.accent_key = data.get("accent_key", self.accent_key)
        self.use_custom_colors = bool(data.get("use_custom_colors", self.use_custom_colors))
        self.custom_bg = data.get("custom_bg", self.custom_bg)
        self.custom_panel = data.get("custom_panel", self.custom_panel)
        self.custom_accent = data.get("custom_accent", self.custom_accent)

        self.break_custom_enabled = bool(data.get("break_custom_enabled", self.break_custom_enabled))
        self.break_custom_bg = data.get("break_custom_bg", self.break_custom_bg)

        self.sound_enabled = bool(data.get("sound_enabled", self.sound_enabled))
        self.draw_sound_path = data.get("draw_sound_path", self.draw_sound_path)
        self.break_sound_path = data.get("break_sound_path", self.break_sound_path)
        self.draw_volume = float(data.get("draw_volume", self.draw_volume))
        self.break_volume = float(data.get("break_volume", self.break_volume))

        w = data.get("window_w")
        h = data.get("window_h")
        if isinstance(w, int) and isinstance(h, int) and w > 0 and h > 0:
            self.resize(w, h)

    def save_config(self):
        data = {
            "folders": [str(p) for p in self.source_folders],
            "files": [str(p) for p in self.source_files],

            "draw_seconds": self.draw_seconds,
            "break_seconds": self.break_seconds,
            "random_mode": self.random_mode,
            "break_theme": self.break_theme,
            "autostart": self.autostart,

            "theme_key": self.theme_key,
            "accent_key": self.accent_key,
            "use_custom_colors": self.use_custom_colors,
            "custom_bg": self.custom_bg,
            "custom_panel": self.custom_panel,
            "custom_accent": self.custom_accent,

            "break_custom_enabled": self.break_custom_enabled,
            "break_custom_bg": self.break_custom_bg,

            "sound_enabled": self.sound_enabled,
            "draw_sound_path": self.draw_sound_path,
            "break_sound_path": self.break_sound_path,
            "draw_volume": self.draw_volume,
            "break_volume": self.break_volume,

            "window_w": self.width(),
            "window_h": self.height(),
        }
        try:
            CONFIG_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    # -------- settings --------
    def open_settings(self):
        dlg = SettingsDialog(
            self,
            draw_s=self.draw_seconds,
            break_s=self.break_seconds,
            random_mode=self.random_mode,
            break_theme=self.break_theme,
            autostart=self.autostart,

            theme_key=self.theme_key,
            accent_key=self.accent_key,
            use_custom=self.use_custom_colors,
            custom_bg=self.custom_bg,
            custom_panel=self.custom_panel,
            custom_accent=self.custom_accent,

            break_custom_enabled=self.break_custom_enabled,
            break_custom_bg=self.break_custom_bg,

            sound_enabled=self.sound_enabled,
            draw_sound_path=self.draw_sound_path,
            break_sound_path=self.break_sound_path,
            draw_volume=self.draw_volume,
            break_volume=self.break_volume,
        )
        if dlg.exec() == QDialog.Accepted:
            vals = dlg.get_values()

            self.draw_seconds = vals["draw_seconds"]
            self.break_seconds = vals["break_seconds"]
            self.random_mode = vals["random_mode"]
            self.break_theme = vals["break_theme"]
            self.autostart = vals["autostart"]

            self.theme_key = vals["theme_key"]
            self.accent_key = vals["accent_key"]
            self.use_custom_colors = vals["use_custom_colors"]
            self.custom_bg = vals["custom_bg"]
            self.custom_panel = vals["custom_panel"]
            self.custom_accent = vals["custom_accent"]

            self.break_custom_enabled = vals["break_custom_enabled"]
            self.break_custom_bg = vals["break_custom_bg"]

            self.sound_enabled = vals["sound_enabled"]
            self.draw_sound_path = vals["draw_sound_path"]
            self.break_sound_path = vals["break_sound_path"]
            self.draw_volume = vals["draw_volume"]
            self.break_volume = vals["break_volume"]

            self.apply_theme()
            self.reload_sounds()

            if self.random_mode == "shuffle":
                self.rebuild_deck()

            if self.in_break:
                self.apply_break_theme_now()

            self.save_config()

    # -------- focus --------
    def toggle_focus(self):
        PANEL_W = 380
        total_w = max(1, self.splitter.width())

        if not self.is_focus:
            self.splitter.setSizes([0, total_w])
            self.is_focus = True
        else:
            left = min(PANEL_W, max(260, total_w - 260))
            right = total_w - left
            self.splitter.setSizes([left, right])
            self.is_focus = False

        self.btn_peek.setVisible(self.is_focus)
        self.position_peek_button()
        self.rescale_current_image()

    # -------- sources --------
    def refresh_sources_ui(self):
        self.sources_list.clear()
        for folder in self.source_folders:
            item = QListWidgetItem(f"[Folder] {folder}")
            item.setData(Qt.UserRole, ("folder", str(folder)))
            self.sources_list.addItem(item)
        for f in self.source_files:
            item = QListWidgetItem(f"[File]   {f}")
            item.setData(Qt.UserRole, ("file", str(f)))
            self.sources_list.addItem(item)

    def add_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "이미지 폴더 추가")
        if not folder:
            return
        p = Path(folder)
        if p in self.source_folders:
            return
        self.source_folders.append(p)
        self.refresh_sources_ui()
        self.rebuild_images_from_sources()
        self.save_config()

    def add_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "이미지 파일 추가", "",
            "Images (*.jpg *.jpeg *.png *.bmp *.webp *.gif)"
        )
        if not files:
            return
        for fp in files:
            p = Path(fp)
            if p.exists() and is_image_file(p) and (p not in self.source_files):
                self.source_files.append(p)
        self.refresh_sources_ui()
        self.rebuild_images_from_sources()
        self.save_config()

    def remove_selected_sources(self):
        items = self.sources_list.selectedItems()
        if not items:
            return
        for it in items:
            kind, path_str = it.data(Qt.UserRole)
            p = Path(path_str)
            if kind == "folder":
                self.source_folders = [x for x in self.source_folders if x != p]
            else:
                self.source_files = [x for x in self.source_files if x != p]
        self.refresh_sources_ui()
        self.rebuild_images_from_sources()
        self.save_config()

    def clear_sources(self):
        self.source_folders.clear()
        self.source_files.clear()
        self.refresh_sources_ui()
        self.rebuild_images_from_sources()
        self.save_config()

    # -------- images --------
    def rebuild_images_from_sources(self):
        found: dict[str, Path] = {}
        for folder in self.source_folders:
            if folder.exists() and folder.is_dir():
                for img in collect_images_from_folder(folder):
                    found[str(img.resolve())] = img
        for f in self.source_files:
            if f.exists() and is_image_file(f):
                found[str(f.resolve())] = f

        self.images = list(found.values())
        self.history.clear()
        self.rebuild_deck()

        if not self.images:
            self.stop_playback()
            self.image_label.setText("왼쪽 패널에서 폴더/파일을 추가하세요")
            self.status_label.setText("")
        else:
            if not self.current_path or (self.current_path not in self.images):
                self.next_image()

        self.update_buttons()

    def rebuild_deck(self):
        self.deck.clear()
        if not self.images:
            return
        pool = self.images[:]
        random.shuffle(pool)
        self.deck.extend(pool)

    def pick_next_path(self) -> Path | None:
        if not self.images:
            return None
        if self.random_mode == "pure":
            return random.choice(self.images)
        if not self.deck:
            self.rebuild_deck()
        if not self.deck:
            return None
        return self.deck.popleft()

    # -------- rendering --------
    def set_image(self, path: Path):
        self.current_path = path
        img = Image.open(path).convert("RGBA")
        qimg = ImageQt(img)
        self.current_pixmap = QPixmap.fromImage(qimg)
        self.image_label.setStyleSheet("")  # break style reset
        self.rescale_current_image()

    def rescale_current_image(self):
        if not self.current_pixmap:
            return
        scaled = self.current_pixmap.scaled(
            self.image_label.size(),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation
        )
        self.image_label.setText("")
        self.image_label.setPixmap(scaled)

    def apply_break_theme_now(self):
        if self.break_custom_enabled:
            bg = self.break_custom_bg
        else:
            bg = "#000000" if self.break_theme == "black" else "#2a2a2a"
        self.image_label.setStyleSheet(f"background: {bg}; color: white; font-size: 34px;")
        self.image_label.setPixmap(QPixmap())
        self.image_label.setText("Break…")

    # -------- playback --------
    def on_start(self):
        if not self.images:
            QMessageBox.information(self, "알림", "왼쪽 패널에서 폴더/파일을 먼저 추가하세요.")
            return
        self.is_running = True
        self.is_paused = False
        self.in_break = False
        self.start_draw_phase()
        self.update_buttons()

    def stop_playback(self):
        self.timer.stop()
        self.is_running = False
        self.is_paused = False
        self.in_break = False
        self.phase_end_ts = None
        self.btn_pause.setText("Pause")
        self.update_buttons()

    def on_pause_toggle(self):
        if not self.is_running:
            return
        self.is_paused = not self.is_paused
        if self.is_paused:
            self.timer.stop()
            self.btn_pause.setText("Resume")
        else:
            if self.in_break:
                self.start_break_phase()
            else:
                self.start_draw_phase()
            self.btn_pause.setText("Pause")
        self.update_buttons()

    def start_draw_phase(self):
        self.in_break = False
        secs = self.draw_seconds
        self.phase_end_ts = time.time() + secs
        self.play_draw_sound()
        self.timer.start(secs * 1000)

    def start_break_phase(self):
        secs = self.break_seconds
        if secs <= 0:
            self.in_break = False
            self.next_image()
            self.start_draw_phase()
            return
        self.in_break = True
        self.phase_end_ts = time.time() + secs
        self.play_break_sound()
        self.timer.start(secs * 1000)
        self.apply_break_theme_now()

    def on_phase_end(self):
        if not self.is_running or self.is_paused:
            return
        if self.in_break:
            self.in_break = False
            self.next_image()
            self.start_draw_phase()
        else:
            self.start_break_phase()

    def next_image(self):
        if not self.images:
            return
        nxt = self.pick_next_path()
        if not nxt:
            return
        if self.current_path:
            self.history.append(self.current_path)
        self.set_image(nxt)
        if self.is_running and not self.is_paused:
            self.start_draw_phase()

    def prev_image(self):
        if not self.history:
            return
        prev = self.history.pop()
        if self.random_mode == "shuffle" and self.current_path:
            self.deck.appendleft(self.current_path)
        self.set_image(prev)
        if self.is_running and not self.is_paused:
            self.start_draw_phase()

    # -------- countdown label --------
    def update_countdown(self):
        if not self.is_running:
            return
        if self.is_paused:
            self.status_label.setText("Paused (Space)")
            return
        if self.phase_end_ts is None:
            return

        remain = int(self.phase_end_ts - time.time())
        if remain < 0:
            remain = 0

        if self.in_break:
            self.status_label.setText(f"Break  •  {remain}s")
        else:
            name = self.current_path.name if self.current_path else ""
            self.status_label.setText(f"{name}  •  {remain}s")

    def update_buttons(self):
        has = bool(self.images)
        self.btn_start.setEnabled(has)
        self.btn_pause.setEnabled(self.is_running and has)
        self.btn_prev.setEnabled(bool(self.history))
        self.btn_next.setEnabled(has)

    # -------- events --------
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.rescale_current_image()
        self.position_peek_button()
        self.save_config()

    def closeEvent(self, event):
        self.save_config()
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication([])
    w = MainWindow()
    w.show()
    app.exec()
