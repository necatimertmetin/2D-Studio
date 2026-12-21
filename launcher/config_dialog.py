import json
from pathlib import Path

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QWidget)

from studio_config import config_path, import_legacy_settings, load_config, restore_config_backup, save_config, validate_config


class ConfigDialog(QDialog):
    def __init__(self, project, parent=None):
        super().__init__(parent)
        self.project = project
        self.setWindowTitle("Studio yapılandırması")
        self.resize(720, 380)
        self.config = load_config()
        self.fields = {}
        layout = QFormLayout(self)
        layout.addRow(QLabel(f"Ayar dosyası · {config_path()}"))
        for section, key, label, kind in (
            ("comfyui", "root", "ComfyUI klasörü", "dir"),
            ("comfyui", "python", "Python çalıştırılabilir dosyası", "file"),
            ("comfyui", "profile", "Donanım profili (auto / amd / nvidia / cpu)", None),
            ("storage", "output_directory", "Çıktı klasörü", "dir"),
            ("llm", "server_executable", "LLM sunucusu", "file"),
            ("llm", "models_directory", "LLM model klasörü", "dir"),
            ("llm", "mmproj", "Görsel mmproj", "file"),
            ("llm", "omni_mmproj", "Ses mmproj", "file"),
            ("llm", "model_paths", "Model yolları (JSON nesnesi)", None),
            ("llm", "projection_paths", "Projection yolları (JSON nesnesi)", None),
            ("llm", "gpu_device", "LLM GPU aygıtı", None),
            ("comfyui", "launch_args", "ComfyUI argümanları (JSON listesi)", None),
            ("comfyui", "model_files", "ComfyUI model eşlemeleri (JSON nesnesi)", None),
        ):
            value = self.config[section].get(key)
            edit = QLineEdit(json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value or "")
            self.fields[section, key] = edit
            if kind:
                row = QWidget()
                box = QHBoxLayout(row)
                box.setContentsMargins(0, 0, 0, 0)
                box.addWidget(edit, 1)
                browse = QPushButton("Seç")
                browse.clicked.connect(lambda _checked=False, e=edit, k=kind: self.browse(e, k))
                box.addWidget(browse)
                layout.addRow(label, row)
            else:
                layout.addRow(label, edit)
        layout.addRow(QLabel("Boş alanlar varsayılanı kullanır. Değişiklikler yeniden başlatılınca uygulanır."))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        migrate = buttons.addButton("Mevcut ayarları al", QDialogButtonBox.ButtonRole.ActionRole)
        migrate.clicked.connect(self.import_settings)
        restore = buttons.addButton("Yedeği geri yükle", QDialogButtonBox.ButtonRole.ActionRole)
        restore.setEnabled(config_path().with_suffix(config_path().suffix + ".bak").is_file())
        restore.clicked.connect(self.restore_settings)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def browse(self, edit, kind):
        if kind == "dir":
            path = QFileDialog.getExistingDirectory(self, "Klasör seç", edit.text())
        else:
            path, _ = QFileDialog.getOpenFileName(self, "Dosya seç", edit.text())
        if path:
            edit.setText(path)

    def import_settings(self):
        try:
            config = import_legacy_settings(self.project, self.config)
            for (section, key), edit in self.fields.items():
                if not edit.text().strip() and key in config[section]:
                    value = config[section][key]
                    edit.setText(json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value)
        except ValueError as exc:
            QMessageBox.warning(self, "Ayarlar alınamadı", str(exc))

    def restore_settings(self):
        if QMessageBox.question(self, "Yedeği geri yükle", "Kayıtlı ayarlar önceki yedekle değiştirilsin mi?",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        try:
            config = restore_config_backup()
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Yedek yüklenemedi", str(exc))
            return
        for (section, key), edit in self.fields.items():
            value = config[section].get(key, "")
            edit.setText(json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value)
        self.config = config

    def save(self):
        data = {"schema_version": 1, "comfyui": {}, "llm": {}, "storage": {}}
        try:
            for (section, key), edit in self.fields.items():
                value = edit.text().strip()
                if value:
                    data[section][key] = json.loads(value) if key in {"launch_args", "model_files", "model_paths", "projection_paths"} else value
            validate_config(data)
            root = data["comfyui"].get("root")
            python = data["comfyui"].get("python")
            if root and not (Path(root) / "main.py").is_file():
                raise ValueError("ComfyUI klasöründe main.py bulunamadı.")
            if python and not Path(python).is_file():
                raise ValueError("Python dosyası bulunamadı.")
            save_config(data)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Ayarlar kaydedilemedi", str(exc))
            return
        self.accept()
