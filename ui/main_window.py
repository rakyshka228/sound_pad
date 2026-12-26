import shutil
import uuid
from pathlib import Path

import keyboard
from PySide6.QtCore import Qt, Signal, QObject
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QFileDialog, QMessageBox,
    QComboBox, QSlider, QDialog, QDialogButtonBox, QLineEdit, QFormLayout,
    QInputDialog
)

from audio_engine import AudioEngine
from key_manager import KeyManager
from profile_manager import ProfileManager, SOUND_DIR

THEMES = {
    "Dark": {"bg": "#202020", "panel": "#292929", "control": "#333333", "text": "#f3f3f3", "muted": "#aaaaaa", "accent": "#1769c2", "border": "#484848"},
    "Light": {"bg": "#f3f3f3", "panel": "#ffffff", "control": "#e7e7e7", "text": "#202020", "muted": "#666666", "accent": "#1769c2", "border": "#c9c9c9"},
    "Midnight Purple": {"bg": "#171923", "panel": "#222638", "control": "#30364d", "text": "#f2f1ff", "muted": "#aaa9c2", "accent": "#8b7cff", "border": "#414763"},
    "Forest": {"bg": "#10251d", "panel": "#193528", "control": "#244635", "text": "#effaf2", "muted": "#a9c5b2", "accent": "#42b883", "border": "#365b47"},
}


class CaptureSignals(QObject):
    captured = Signal(str)


class KeyCaptureDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Назначение клавиши")
        self.setModal(True)
        self.setMinimumWidth(340)
        self.signals = CaptureSignals()
        self.signals.captured.connect(self.accept)
        self.captured_key = ""
        self.hook = None
        layout = QVBoxLayout(self)
        label = QLabel("Нажмите нужную клавишу на клавиатуре.\nEsc — отмена.")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(label)
        self.value_label = QLabel("Ожидание нажатия…")
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.value_label)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.hook = keyboard.on_press(self._on_key)

    def _on_key(self, event):
        if event.event_type != "down":
            return
        name = event.name
        if name in ("left ctrl", "right ctrl", "left shift", "right shift", "left alt", "right alt", "windows"):
            return
        if name == "esc":
            self.signals.captured.emit("")
            return
        self.captured_key = name
        self.signals.captured.emit(name)

    def key(self):
        return self.captured_key

    def closeEvent(self, event):
        self._remove_hook()
        super().closeEvent(event)

    def reject(self):
        self._remove_hook()
        super().reject()

    def accept(self):
        self._remove_hook()
        super().accept()

    def _remove_hook(self):
        if self.hook is not None:
            try:
                keyboard.unhook(self.hook)
            except Exception:
                pass
            self.hook = None


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Soundpad")
        self.setMinimumSize(850, 570)
        self.resize(1050, 700)

        self.profiles = ProfileManager()
        self.settings = self.profiles.load_settings()
        self.active_profile = "default"
        self.sounds = self.profiles.load(self.active_profile)
        self.audio = AudioEngine()
        self.audio_cache = {}
        self.key_manager = KeyManager(self.play_sound, self.stop_all)

        self._build_ui()
        self._load_output_devices()
        self._apply_theme(self.settings.get("theme", "Dark"))
        self.master_slider.setValue(round(float(self.settings.get("master_volume", 1.0)) * 100))
        self.audio.set_master_volume(self.master_slider.value() / 100)
        self.stop_key_edit.setText(self.settings.get("stop_key", "F10"))
        self._refresh_table()
        self._start_audio()
        self._apply_hotkeys(show_error=True)

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(12)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Soundpad")
        title.setObjectName("title")
        subtitle = QLabel("Звуковая панель с воспроизведением через виртуальный микрофон")
        subtitle.setObjectName("muted")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()
        self.profile_combo = QComboBox()
        self.profile_combo.addItems(self.profiles.list_profiles())
        self.profile_combo.currentTextChanged.connect(self._change_profile)
        header.addWidget(QLabel("Профиль:"))
        header.addWidget(self.profile_combo)
        save_profile = QPushButton("Сохранить профиль")
        save_profile.clicked.connect(self._save_profile)
        header.addWidget(save_profile)
        new_profile = QPushButton("＋ Новый профиль")
        new_profile.clicked.connect(self._save_profile_as)
        header.addWidget(new_profile)
        root.addLayout(header)

        audio_panel = QWidget()
        audio_layout = QHBoxLayout(audio_panel)
        audio_layout.setContentsMargins(12, 8, 12, 8)
        audio_layout.addWidget(QLabel("Устройство вывода:"))
        self.device_combo = QComboBox()
        self.device_combo.setMinimumWidth(300)
        self.device_combo.currentIndexChanged.connect(self._device_changed)
        audio_layout.addWidget(self.device_combo, 1)
        audio_layout.addWidget(QLabel("Общая громкость:"))
        self.master_slider = QSlider(Qt.Orientation.Horizontal)
        self.master_slider.setRange(0, 100)
        self.master_slider.setFixedWidth(130)
        self.master_slider.valueChanged.connect(self._master_volume_changed)
        audio_layout.addWidget(self.master_slider)
        self.master_value = QLabel("100%")
        self.master_value.setMinimumWidth(42)
        audio_layout.addWidget(self.master_value)
        root.addWidget(audio_panel)

        toolbar = QHBoxLayout()
        add_button = QPushButton("＋ Добавить звуки")
        add_button.setObjectName("primary")
        add_button.clicked.connect(self._add_sounds)
        toolbar.addWidget(add_button)
        remove_button = QPushButton("Удалить выбранный")
        remove_button.clicked.connect(self._remove_selected)
        toolbar.addWidget(remove_button)
        toolbar.addStretch()
        self.status_label = QLabel("Загрузите аудиофайлы и назначьте им клавиши.")
        self.status_label.setObjectName("muted")
        toolbar.addWidget(self.status_label)
        root.addLayout(toolbar)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Звук", "Клавиша", "Громкость", "", ""])
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        root.addWidget(self.table, 1)

        footer = QHBoxLayout()
        stop_label = QLabel("Клавиша остановки всех звуков:")
        footer.addWidget(stop_label)
        self.stop_key_edit = QLineEdit()
        self.stop_key_edit.setReadOnly(True)
        self.stop_key_edit.setFixedWidth(110)
        footer.addWidget(self.stop_key_edit)
        record_stop = QPushButton("Назначить")
        record_stop.clicked.connect(self._capture_stop_key)
        footer.addWidget(record_stop)
        apply_keys = QPushButton("Применить клавиши")
        apply_keys.clicked.connect(lambda: self._apply_hotkeys(show_error=True))
        footer.addWidget(apply_keys)
        footer.addStretch()
        stop_all = QPushButton("■ Остановить всё")
        stop_all.clicked.connect(self.stop_all)
        footer.addWidget(stop_all)
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(THEMES.keys())
        self.theme_combo.setCurrentText(self.settings.get("theme", "Dark"))
        self.theme_combo.currentTextChanged.connect(self._apply_theme)
        footer.addWidget(QLabel("Тема:"))
        footer.addWidget(self.theme_combo)
        root.addLayout(footer)

        note = QLabel("Для Discord и игр выберите «CABLE Input» здесь, а «CABLE Output» — в качестве микрофона в нужном приложении.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        root.addWidget(note)

    def _load_output_devices(self):
        self.device_combo.blockSignals(True)
        self.device_combo.clear()
        try:
            devices = self.audio.output_devices()
        except Exception as exc:
            QMessageBox.critical(self, "Аудиоустройства", f"Не удалось получить список устройств:\n{exc}")
            devices = []
        for index, name in devices:
            self.device_combo.addItem(name, index)
        preferred = self.settings.get("output_device")
        if preferred is None:
            preferred = self.audio.recommended_device()
        selected = self.device_combo.findData(preferred)
        if selected < 0 and self.device_combo.count():
            selected = 0
        if selected >= 0:
            self.device_combo.setCurrentIndex(selected)
        self.device_combo.blockSignals(False)

    def _start_audio(self):
        device = self.device_combo.currentData()
        try:
            self.audio.start(device)
            self.status_label.setText("Аудиовывод активен.")
        except Exception as exc:
            self.status_label.setText("Не удалось открыть устройство вывода.")
            QMessageBox.warning(self, "Ошибка аудио", f"Не удалось запустить аудиовывод:\n{exc}\n\nПроверьте выбранное устройство.")

    def _device_changed(self):
        self.stop_all()
        self._start_audio()
        self._save_settings()

    def _add_sounds(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Добавить аудиофайлы", "",
            "Аудиофайлы (*.wav *.mp3 *.flac *.ogg *.aiff *.aif);;Все файлы (*.*)"
        )
        if not paths:
            return
        added = 0
        for source in paths:
            try:
                # Декодируем до копирования: неподдерживаемые/повреждённые файлы не попадут в список.
                audio = self.audio.load_audio(source)
                original = Path(source)
                destination = SOUND_DIR / f"{uuid.uuid4().hex[:10]}_{original.name}"
                shutil.copy2(source, destination)
                self.sounds.append({
                    "id": uuid.uuid4().hex,
                    "name": original.stem,
                    "path": str(destination.relative_to(Path(__file__).resolve().parents[1])),
                    "hotkey": "",
                    "volume": 1.0,
                })
                self.audio_cache[self.sounds[-1]["id"]] = audio
                added += 1
            except Exception as exc:
                QMessageBox.warning(self, "Не удалось добавить файл", f"{Path(source).name}\n{exc}")
        self._refresh_table()
        self._save_profile(silent=True)
        self.status_label.setText(f"Добавлено файлов: {added}")

    def _absolute_path(self, sound):
        return Path(__file__).resolve().parents[1] / sound["path"]

    def _refresh_table(self):
        self.table.setRowCount(0)
        for sound in self.sounds:
            row = self.table.rowCount()
            self.table.insertRow(row)
            name_item = QTableWidgetItem(sound.get("name", "Без названия"))
            name_item.setData(Qt.ItemDataRole.UserRole, sound.get("id"))
            self.table.setItem(row, 0, name_item)
            key_button = QPushButton(sound.get("hotkey") or "Назначить клавишу")
            key_button.clicked.connect(lambda _=False, sid=sound["id"]: self._capture_sound_key(sid))
            self.table.setCellWidget(row, 1, key_button)
            volume_widget = QWidget()
            volume_layout = QHBoxLayout(volume_widget)
            volume_layout.setContentsMargins(5, 0, 5, 0)
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(0, 100)
            slider.setValue(round(float(sound.get("volume", 1.0)) * 100))
            value_label = QLabel(f"{slider.value()}%")
            value_label.setMinimumWidth(40)
            slider.valueChanged.connect(lambda value, sid=sound["id"], label=value_label: self._sound_volume_changed(sid, value, label))
            volume_layout.addWidget(slider, 1)
            volume_layout.addWidget(value_label)
            self.table.setCellWidget(row, 2, volume_widget)
            play_button = QPushButton("▶")
            play_button.setToolTip("Прослушать / воспроизвести")
            play_button.clicked.connect(lambda _=False, sid=sound["id"]: self.play_sound(sid))
            self.table.setCellWidget(row, 3, play_button)
            delete_button = QPushButton("✕")
            delete_button.setToolTip("Удалить звук")
            delete_button.clicked.connect(lambda _=False, sid=sound["id"]: self._remove_sound(sid))
            self.table.setCellWidget(row, 4, delete_button)
            self.table.setRowHeight(row, 48)

    def _capture_sound_key(self, sound_id):
        dialog = KeyCaptureDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.key():
            sound = self._find_sound(sound_id)
            if sound:
                sound["hotkey"] = dialog.key()
                self._refresh_table()
                self._save_profile(silent=True)
                self._apply_hotkeys(show_error=True)

    def _capture_stop_key(self):
        dialog = KeyCaptureDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.key():
            self.stop_key_edit.setText(dialog.key())
            self._apply_hotkeys(show_error=True)
            self._save_settings()

    def _find_sound(self, sound_id):
        return next((sound for sound in self.sounds if sound.get("id") == sound_id), None)

    def _sound_volume_changed(self, sound_id, value, label):
        label.setText(f"{value}%")
        sound = self._find_sound(sound_id)
        if sound:
            sound["volume"] = value / 100
            self._save_profile(silent=True)

    def _master_volume_changed(self, value):
        self.master_value.setText(f"{value}%")
        self.audio.set_master_volume(value / 100)
        self._save_settings()

    def play_sound(self, sound_id):
        sound = self._find_sound(sound_id)
        if not sound:
            return
        try:
            audio = self.audio_cache.get(sound_id)
            if audio is None:
                audio = self.audio.load_audio(str(self._absolute_path(sound)))
                self.audio_cache[sound_id] = audio
            self.audio.play(audio, sound.get("volume", 1.0))
        except Exception as exc:
            self.status_label.setText(f"Ошибка воспроизведения: {exc}")

    def stop_all(self):
        self.audio.stop_all()
        self.status_label.setText("Все звуки остановлены.")

    def _remove_selected(self):
        row = self.table.currentRow()
        if row >= 0:
            item = self.table.item(row, 0)
            if item:
                self._remove_sound(item.data(Qt.ItemDataRole.UserRole))

    def _remove_sound(self, sound_id):
        sound = self._find_sound(sound_id)
        if not sound:
            return
        self.sounds = [item for item in self.sounds if item.get("id") != sound_id]
        self.audio_cache.pop(sound_id, None)
        try:
            self._absolute_path(sound).unlink(missing_ok=True)
        except Exception:
            pass
        self._refresh_table()
        self._save_profile(silent=True)
        self._apply_hotkeys(show_error=True)

    def _apply_hotkeys(self, show_error=False):
        try:
            self.key_manager.apply(self.sounds, self.stop_key_edit.text().strip())
            self.status_label.setText("Горячие клавиши применены.")
            return True
        except Exception as exc:
            if show_error:
                QMessageBox.warning(self, "Ошибка назначения клавиш", str(exc))
            self.status_label.setText("Не удалось применить горячие клавиши.")
            return False

    def _change_profile(self, name):
        if not name or name == self.active_profile:
            return
        self._save_profile(silent=True)
        try:
            self.sounds = self.profiles.load(name)
            self.active_profile = name
            self.audio_cache.clear()
            self._refresh_table()
            self._apply_hotkeys(show_error=True)
        except Exception as exc:
            QMessageBox.warning(self, "Профиль", str(exc))

    def _save_profile(self, silent=False):
        try:
            self.profiles.save(self.sounds, self.active_profile)
            if not silent:
                self.status_label.setText(f"Профиль «{self.active_profile}» сохранён.")
        except Exception as exc:
            QMessageBox.warning(self, "Сохранение профиля", str(exc))

    def _save_profile_as(self):
        name, ok = QInputDialog.getText(self, "Новый профиль", "Название профиля:")
        if not ok or not name.strip():
            return
        try:
            self.profiles.save(self.sounds, name.strip())
            self.active_profile = name.strip()
            self.profile_combo.blockSignals(True)
            if self.profile_combo.findText(self.active_profile) < 0:
                self.profile_combo.addItem(self.active_profile)
            self.profile_combo.setCurrentText(self.active_profile)
            self.profile_combo.blockSignals(False)
            self.status_label.setText(f"Создан профиль «{self.active_profile}».")
        except Exception as exc:
            QMessageBox.warning(self, "Профиль", str(exc))

    def _save_settings(self):
        self.settings.update({
            "output_device": self.device_combo.currentData(),
            "stop_key": self.stop_key_edit.text().strip(),
            "master_volume": self.master_slider.value() / 100,
            "theme": self.theme_combo.currentText(),
        })
        self.profiles.save_settings(self.settings)

    def _apply_theme(self, name):
        colors = THEMES.get(name, THEMES["Dark"])
        self.setStyleSheet(f"""
            QMainWindow, QWidget {{ background: {colors['bg']}; color: {colors['text']}; font-family: Segoe UI; font-size: 10pt; }}
            QLabel#title {{ font-size: 23pt; font-weight: 600; }}
            QLabel#muted {{ color: {colors['muted']}; }}
            QPushButton, QComboBox, QLineEdit {{ background: {colors['control']}; border: 1px solid {colors['border']}; border-radius: 7px; padding: 7px 11px; color: {colors['text']}; }}
            QPushButton:hover {{ border-color: {colors['accent']}; }}
            QPushButton#primary {{ background: {colors['accent']}; color: white; border-color: {colors['accent']}; }}
            QTableWidget {{ background: {colors['panel']}; alternate-background-color: {colors['control']}; border: 1px solid {colors['border']}; border-radius: 8px; gridline-color: {colors['border']}; }}
            QHeaderView::section {{ background: {colors['control']}; color: {colors['text']}; padding: 8px; border: none; }}
            QTableWidget::item {{ padding: 7px; }}
            QSlider::groove:horizontal {{ background: {colors['border']}; height: 5px; border-radius: 2px; }}
            QSlider::handle:horizontal {{ background: {colors['accent']}; width: 13px; margin: -5px 0; border-radius: 6px; }}
        """)
        self.settings["theme"] = name

    def closeEvent(self, event):
        self._save_profile(silent=True)
        self._save_settings()
        self.key_manager.close()
        self.audio.close()
        super().closeEvent(event)
