import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

import psutil
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QVBoxLayout, QWidget, QWizard, QWizardPage)

from host_hardware import hardware_snapshot
from studio_config import import_legacy_settings, load_config, save_config, validate_config


class SetupWizard(QWizard):
    def __init__(self, project, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Studio ilk kurulum")
        self.resize(680, 380)
        self.config = import_legacy_settings(project, load_config())
        self.fields = {}
        self.required = QWizardPage()
        self.required.setTitle("ComfyUI")
        self.required.setSubTitle("ComfyUI kurulumunu ve Python çalıştırılabilir dosyasını seçin.")
        self.required_layout = QFormLayout(self.required)
        self.add_path(self.required_layout, "comfyui", "root", "ComfyUI klasörü", True)
        self.add_path(self.required_layout, "comfyui", "python", "Python", False)
        self.fields["comfyui", "root"].editingFinished.connect(self.detect_python)
        self.addPage(self.required)

        optional = QWizardPage()
        optional.setTitle("İsteğe bağlı yollar")
        optional.setSubTitle("Boş bırakılan alanlar varsayılanları kullanır. LLM olmadan da devam edebilirsiniz.")
        layout = QFormLayout(optional)
        self.add_path(layout, "storage", "output_directory", "Çıktı klasörü", True)
        self.add_path(layout, "llm", "server_executable", "LLM sunucusu", False)
        self.add_path(layout, "llm", "models_directory", "GGUF klasörü", True)
        self.fields["comfyui", "model_files"] = QLineEdit(
            json.dumps(self.config["comfyui"]["model_files"], ensure_ascii=False)
            if self.config["comfyui"].get("model_files") else "")
        layout.addRow("Model eşlemeleri (JSON)", self.fields["comfyui", "model_files"])
        self.addPage(optional)

        review = QWizardPage()
        review.setTitle("Donanım ve bağlantı")
        review.setSubTitle("Bağlantı denetimi yalnızca çalışan ComfyUI'yi kontrol eder.")
        layout = QVBoxLayout(review)
        self.hardware = QLabel("Donanım bilgisi bekleniyor…")
        layout.addWidget(self.hardware)
        self.connection = QLabel("Bağlantı henüz kontrol edilmedi.")
        layout.addWidget(self.connection)
        check = QPushButton("ComfyUI bağlantısını denetle")
        check.clicked.connect(self.check_connection)
        layout.addWidget(check)
        layout.addStretch()
        self.addPage(review)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_hardware)
        self.timer.start(1500)
        self.update_hardware()

    def add_path(self, layout, section, key, label, directory):
        row = QWidget()
        box = QHBoxLayout(row)
        box.setContentsMargins(0, 0, 0, 0)
        edit = QLineEdit(self.config[section].get(key, ""))
        self.fields[section, key] = edit
        box.addWidget(edit, 1)
        browse = QPushButton("Seç")
        browse.clicked.connect(lambda: self.browse(edit, directory))
        box.addWidget(browse)
        layout.addRow(label, row)

    def browse(self, edit, directory):
        if directory:
            path = QFileDialog.getExistingDirectory(self, "Klasör seç", edit.text())
        else:
            path, _ = QFileDialog.getOpenFileName(self, "Dosya seç", edit.text())
        if path:
            edit.setText(path)
            self.detect_python()

    def detect_python(self):
        root = self.fields["comfyui", "root"].text().strip()
        edit = self.fields["comfyui", "python"]
        if root and not edit.text().strip():
            python = Path(root) / "venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
            if python.is_file():
                edit.setText(str(python.resolve()))

    def update_hardware(self):
        data = hardware_snapshot()
        parts = []
        if data.get("gpu_name"):
            parts.append(data["gpu_name"])
        parts.append(f"RAM {psutil.virtual_memory().total / 2**30:.1f} GiB")
        if "vram_total_gb" in data:
            parts.append(f"VRAM {data['vram_total_gb']} GiB")
        for key, label in (("ram_free_gb", "Boş RAM"), ("gpu_pct", "GPU kullanımı %"),
                           ("vram_used_gb", "Kullanılan VRAM")):
            if key in data:
                parts.append(f"{label} {data[key]}" + (" GiB" if key != "gpu_pct" else ""))
        if parts:
            self.hardware.setText(" · ".join(parts))
        else:
            self.hardware.setText("Donanım bilgisi şu anda alınamıyor.")

    def check_connection(self):
        try:
            with urllib.request.urlopen("http://127.0.0.1:8188/system_stats", timeout=0.8) as response:
                stats = json.load(response)
            if "system" not in stats or "devices" not in stats:
                raise ValueError("Geçersiz ComfyUI yanıtı")
            devices = ", ".join(device.get("name", "GPU") for device in stats["devices"] if isinstance(device, dict))
            self.connection.setText("ComfyUI bağlantısı açık (8188)." + (f"\n{devices}" if devices else ""))
        except (OSError, ValueError, urllib.error.URLError):
            self.connection.setText("ComfyUI bağlantısı kapalı. Kurulumu yine de tamamlayabilirsiniz.")

    def validateCurrentPage(self):
        if self.currentPage() == self.required:
            self.detect_python()
            root = self.fields["comfyui", "root"].text().strip()
            python = self.fields["comfyui", "python"].text().strip()
            if not root or not Path(root).is_absolute() or not (Path(root) / "main.py").is_file():
                QMessageBox.warning(self, "ComfyUI", "main.py içeren mutlak klasör yolunu seçin.")
                return False
            if not python or not Path(python).is_absolute() or not Path(python).is_file():
                QMessageBox.warning(self, "Python", "Geçerli Python dosyasını seçin.")
                return False
        return super().validateCurrentPage()

    def accept(self):
        data = {section: dict(values) for section, values in self.config.items() if section != "schema_version"}
        for (section, key), edit in self.fields.items():
            value = edit.text().strip()
            if value:
                try:
                    data[section][key] = json.loads(value) if key == "model_files" else value
                except ValueError as exc:
                    QMessageBox.warning(self, "Ayarlar kaydedilemedi", str(exc))
                    return
            else:
                data[section].pop(key, None)
        try:
            validate_config(data)
            root, python = data["comfyui"].get("root"), data["comfyui"].get("python")
            if not root or not (Path(root) / "main.py").is_file() or not python or not Path(python).is_file():
                raise ValueError("ComfyUI ve Python yollarını kontrol edin.")
            save_config(data)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Ayarlar kaydedilemedi", str(exc))
            return
        super().accept()
