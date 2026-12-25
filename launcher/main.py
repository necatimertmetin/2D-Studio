"""Independent Studio control center (initial compatibility release)."""
import os
import socket
import sys
import subprocess
import webbrowser
import json
import time
from urllib.request import Request, urlopen
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psutil
from PySide6.QtCore import QTimer, QLockFile, Qt, QPointF
from PySide6.QtGui import QIcon, QPixmap, QPainter, QPen, QColor, QFont, QLinearGradient
from PySide6.QtCore import QRectF
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QComboBox, QPlainTextEdit, QTabWidget, QSystemTrayIcon,
    QMenu, QMessageBox, QStyle, QProgressBar, QSizePolicy, QSizeGrip, QFileDialog, QGridLayout, QFrame)

ROOT = Path(sys.executable).resolve().parent.parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from studio_processes import start_backend, start_comfy, start_watchdog
from studio_paths import comfy_root
from studio_config import check_setup, comfy_python
from studio_transport import studio_url
from config_dialog import ConfigDialog
from setup_wizard import SetupWizard
from host_hardware import hardware_snapshot
from watchdog_logs import watchdog_view

ASSETS = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "assets"

def studio_icon():
    for name in (("icon.ico", "icon.png", "icon.svg") if sys.platform == "win32" else ("icon.png", "icon.svg", "icon.ico")):
        icon = QIcon(str(ASSETS / name))
        if not icon.isNull():
            return icon
    return QApplication.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)

COMFY = comfy_root(ROOT)
LOG = COMFY / "user" / "crashlog"
TRAINING_ROOT = Path(os.environ.get("STUDIO_LORA_TRAIN_ROOT") or Path.home() / "lora_egitim").expanduser().resolve()
WINDOWS = sys.platform == "win32"
PYTHON = comfy_python(COMFY)
SERVICES = {"Backend": ("studio_server.py", "zincir-web-console.log"),
            "ComfyUI": ("main.py", "comfyui-console.log"),
            "Bekçi": ("watchdog.ps1", "watchdog-console.log"),
            "LLM": ("llama-server", "llama-server.log")}

def processes(service):
    found = []
    for p in psutil.process_iter(["pid", "cmdline", "cwd", "name"]):
        try:
            args = p.info["cmdline"] or []
            cwd = p.info["cwd"] or ""
            if service == "Backend":
                backend_scripts = {ROOT / "backend" / name for name in ("studio_server.py", "zincir_web.py")}
                match = any(Path(arg).resolve() in backend_scripts for arg in args)
            elif service == "ComfyUI":
                match = Path(cwd).resolve() == COMFY and any(Path(a).name == "main.py" for a in args)
            elif service == "Bekçi":
                match = any(Path(a).name == "watchdog.ps1" and Path(a).resolve() == LOG / "watchdog.ps1" for a in args)
            else:
                match = "llama-server" in (p.info["name"] or "").lower() and str(COMFY).lower() in " ".join(args).lower()
            if match and p.pid != os.getpid():
                found.append(p)
        except (psutil.Error, OSError, ValueError):
            continue
    return found

def service_health():
    result = {}
    for service, url in (("Backend", studio_url("api/durum")),
                         ("ComfyUI", "http://127.0.0.1:8188/system_stats")):
        try:
            with urlopen(url, timeout=1.5) as response:
                result[service] = response.status == 200
                if service == "Backend" and result[service]:
                    result["hardware"] = json.load(response).get("hardware") or {}
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            result[service] = False
    try:
        with urlopen(studio_url("api/lora_egitim/durum"), timeout=2.5) as response:
            training = json.load(response)
            if isinstance(training, dict) and "durum" in training:
                result["training"] = training
                result["training_received_at"] = time.time()
    except (OSError, ValueError):
        pass
    hardware = result.get("hardware", {})
    if not result.get("Backend") or "vram_source" not in hardware:
        result["hardware"] = {**hardware, **hardware_snapshot()}
    result["temperatures"] = result.get("hardware", {}).get("temperatures", {})
    return result


def backend_gpu_session():
    try:
        with urlopen(studio_url("api/durum"), timeout=2) as response:
            return (json.load(response).get("qwen") or {}).get("durum")
    except (OSError, ValueError):
        return None


def release_gpu_session():
    request = Request(studio_url("api/v1/assistant/sessions"), data=b'{"islem":"bitir"}',
                      headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(request, timeout=3) as response:
        return response.status == 200


class Gauge(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumWidth(130)
        self.setFixedHeight(145)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.history = []
        self._value = 0
        self._format = ''
        self.temperature = None
        self.setFixedHeight(145)

    def setValue(self, value):
        self._value = max(0, min(100, value))
        if "—" not in self._format:
            self.history = (self.history + [self._value])[-40:]
        else:
            self.history.clear()
        self.update()

    def setRange(self, minimum, maximum):
        pass

    def setFormat(self, value):
        self._format = value
        self.update()

    def format(self):
        return self._format

    def value(self):
        return self._value

    def paintEvent(self, event):
        import math
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        surface = QLinearGradient(0, 0, 0, h)
        surface.setColorAt(0, QColor("#20191a"))
        surface.setColorAt(1, QColor("#0d0b0d"))
        p.setBrush(surface)
        p.setPen(QPen(QColor("#987548"), 1))
        p.drawRoundedRect(QRectF(1, 1, w-2, h-2), 8, 8)
        # Fine brass corner engravings.
        p.setPen(QPen(QColor("#b99a65"), 1))
        for x, y, sx, sy in ((5,5,1,1),(w-5,5,-1,1),(5,h-5,1,-1),(w-5,h-5,-1,-1)):
            p.drawLine(QPointF(x,y+sy*9), QPointF(x+sx*9,y))
            p.drawPoint(QPointF(x+sx*4,y+sy*4))
        name = self._format.split()[0] if self._format else ""
        p.setFont(QFont("Georgia", 11, QFont.Weight.DemiBold))
        p.setPen(QColor("#dfc394"))
        p.drawText(QRectF(14, 7, w-28, 22), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)
        if self.temperature is not None:
            p.drawText(QRectF(10, 7, w-24, 22), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{self.temperature:.0f}°C")
        diameter = min(h-40, w*.52)
        cx, cy = 12+diameter/2, 32+diameter/2
        arc = QRectF(cx-diameter/2, cy-diameter/2, diameter, diameter)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor("#705738"), 1))
        p.drawEllipse(arc)
        p.setPen(QPen(QColor("#30252a"), 5))
        inner = arc.adjusted(6,6,-6,-6)
        p.drawArc(inner, 225*16, -270*16)
        known = "—" not in self._format
        if known:
            p.setPen(QPen(QColor("#e42c39"), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(inner, 225*16, -round(270*16*self._value/100))
        radius = diameter/2
        for tick in range(41):
            angle = math.radians(225 - 270*tick/40)
            outer = radius-1
            inner_r = outer-(5 if tick % 5 == 0 else 2)
            p.setPen(QPen(QColor("#c6a36a" if tick % 5 == 0 else "#705738"), 1))
            p.drawLine(QPointF(cx+inner_r*math.cos(angle), cy-inner_r*math.sin(angle)),
                       QPointF(cx+outer*math.cos(angle), cy-outer*math.sin(angle)))
        p.setFont(QFont("Georgia", 17, QFont.Weight.DemiBold))
        p.setPen(QColor("#f1dfc4"))
        p.drawText(arc, Qt.AlignmentFlag.AlignCenter, f"{self._value}%" if known else "—")
        left, right = 24+diameter, w-12
        if right-left > 15:
            p.setPen(QPen(QColor("#493a31"), 1))
            p.drawLine(QPointF(left-5, 39), QPointF(left-5, h-16))
            if len(self.history)>1 and known:
                p.setPen(QPen(QColor("#e33643"), 1.3))
                for i in range(1, len(self.history)):
                    x1 = left+(right-left)*(i-1)/max(1,len(self.history)-1)
                    x2 = left+(right-left)*i/max(1,len(self.history)-1)
                    y1 = h*.69-self.history[i-1]*.22
                    y2 = h*.69-self.history[i]*.22
                    p.drawLine(QPointF(x1,y1), QPointF(x2,y2))
            if name == "VRAM" and "/" in self._format:
                p.setFont(QFont("Georgia", 8))
                p.setPen(QColor("#d4b887"))
                p.drawText(QRectF(left, h-31, right-left, 19), Qt.AlignmentFlag.AlignCenter, self._format.replace("VRAM", "").strip())
        p.end()

class Portrait(QLabel):
    def __init__(self):
        super().__init__()
        self.art = QPixmap()
        self._scaled = QPixmap()
        self._scaled_size = None
        self.setFixedWidth(195)
        self.setMinimumHeight(155)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.art.isNull():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        size = (max(1, self.width()-12), max(1, self.height()-12))
        if self._scaled_size != size:
            self._scaled = self.art.scaled(*size, Qt.AspectRatioMode.KeepAspectRatio,
                                           Qt.TransformationMode.SmoothTransformation)
            self._scaled_size = size
        p.drawPixmap((self.width()-self._scaled.width())//2, (self.height()-self._scaled.height())//2, self._scaled)
        p.end()


class ChamberTitle(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.host = window
        self.setFixedHeight(34)
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 0, 0, 0)
        label = QLabel("◆   SYSTEM CHAMBER")
        label.setStyleSheet("color:#c8aa78; font-size:11px; letter-spacing:2px;")
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(label, 1)
        for glyph, tip, action in [
            ("−", "Küçült", window.showMinimized),
            ("□", "Büyüt / geri yükle", self.toggle_maximized),
            ("×", "Sistem tepsisine gizle", window.close),
        ]:
            button = QPushButton(glyph)
            button.setFixedSize(34, 28)
            button.setToolTip(tip)
            button.clicked.connect(action)
            row.addWidget(button)

    def toggle_maximized(self):
        if self.host.isMaximized():
            self.host.showNormal()
        else:
            self.host.showMaximized()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self.host.windowHandle()
            if handle:
                handle.startSystemMove()
            event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_maximized()
            event.accept()


class Center(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("2D Studio / System Chamber")
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.resize(900, 740)
        self.setStyleSheet("QTabWidget::pane { border:1px solid #49382c; } QTabBar::tab { background:#100c0e; padding:8px 14px; color:#bda17d; } QTabBar::tab:selected { border-bottom:2px solid #ff0000; color:#f0e4d4; } QPushButton:pressed { background:#47080c; } QToolTip { color:#f0e4d4; background:#171012; border:1px solid #765c50; } QWidget { background:#080607; color:#eee3d4; font-size:13px; } QPushButton,QComboBox { background:#151112; border:1px solid #765c50; padding:8px; } QPushButton:hover { background:#351014; } QPlainTextEdit { background:#050405; font-family:monospace; } QProgressBar { border:1px solid #765c50; border-radius:5px; background:#100e12; text-align:center; min-height:20px; } QProgressBar::chunk { background:#532237; border-radius:4px; }")
        self.setStyleSheet(self.styleSheet() + """
            QWidget { background:#100e10; color:#eadbc4; }
            QLabel { background:transparent; }
            QFrame#serviceCard { background:#191416; border:1px solid #95754d; border-radius:7px; }
            QPushButton,QComboBox { background:#1b1517; color:#e9d6b7; border:1px solid #8d704d; border-radius:4px; padding:6px; }
            QPushButton:hover { background:#382025; border-color:#d8ad72; }
            QPushButton:pressed { background:#541b24; }
            QTabWidget::pane { background:#0b090b; border:1px solid #896b47; border-radius:5px; }
            QTabBar::tab { background:#20181b; color:#cbb18c; padding:8px 14px; border:1px solid #594334; }
            QTabBar::tab:selected { background:#3d1a20; color:#f2dfc0; border-bottom:2px solid #db3945; }
            QPlainTextEdit { background:#0b090b; color:#e2d9cb; border:1px solid #594334; font-family:Consolas,monospace; font-size:12px; }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(12)
        layout.addWidget(ChamberTitle(self))
        self.setMinimumSize(760, 680)
        title = QLabel("2D STUDIO  /  SYSTEM CHAMBER")
        title.setStyleSheet("font-family:Georgia; font-size:22px; font-weight:bold; color:#dfc394;")
        header = QHBoxLayout()
        logo = QLabel()
        pixmap = QPixmap(str(ASSETS / "logo.png"))
        if pixmap.isNull():
            pixmap = studio_icon().pixmap(64, 64)
        logo.setPixmap(pixmap.scaled(220, 64, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        header.addWidget(logo)
        header.addWidget(title, 1)
        layout.addLayout(header)
        telemetry = QHBoxLayout()
        self.meters = {}
        for name in ('CPU', 'RAM', 'GPU', 'VRAM'):
            meter = Gauge()
            meter.setRange(0, 100)
            meter.setFormat(name + '  %p%')
            if name in ('GPU', 'VRAM'):
                meter.setFormat(name + '  —')
            telemetry.addWidget(meter)
            self.meters[name] = meter
        layout.addLayout(telemetry)
        psutil.cpu_percent(interval=None)
        self.mode = QComboBox()
        self.mode.addItems(["local", "lan", "public"])
        modefile = COMFY / "user/zincir_erisim.txt"
        if modefile.exists() and modefile.read_text().strip() in ("lan", "public"):
            self.mode.setCurrentText(modefile.read_text().strip())
        self.mode.setFixedWidth(110)
        header.addWidget(self.mode)
        lan_button = QPushButton("LAN QR")
        lan_button.clicked.connect(self.show_lan_address)
        header.addWidget(lan_button)
        body = QHBoxLayout()
        registry = QVBoxLayout()
        registry.setSpacing(6)
        registry.setContentsMargins(2, 4, 2, 2)
        registry_header = QHBoxLayout()
        registry_title = QLabel("◆   SERVICE REGISTRY   ◆")
        registry_title.setStyleSheet("font-family:Georgia; font-size:14px; color:#dfc394; letter-spacing:1px;")
        registry_header.addWidget(registry_title, 1)
        self.start_all_button = QPushButton("Tümünü başlat")
        self.start_all_button.clicked.connect(self.start_all)
        registry_header.addWidget(self.start_all_button)
        self.stop_all_button = QPushButton("Tümünü durdur")
        self.stop_all_button.clicked.connect(self.stop_all)
        registry_header.addWidget(self.stop_all_button)
        registry.addLayout(registry_header)
        service_grid = QGridLayout()
        service_grid.setHorizontalSpacing(10)
        registry.addLayout(service_grid)
        portrait = Portrait()
        portrait.setAlignment(Qt.AlignmentFlag.AlignCenter)
        art = QPixmap(str(ROOT / "frontend/public/images/2d-dock.webp"))
        if not art.isNull():
            portrait.art = art
        else:
            portrait.setText("2D")
        character = QVBoxLayout()
        self.portrait = portrait
        self.portrait_phase = 0
        character.addWidget(portrait)
        self.portrait_timer = QTimer(self)
        self.portrait_timer.timeout.connect(self.animate_portrait)
        self.portrait_timer.start(80)
        body.addLayout(character, 1)
        character.setContentsMargins(0, 0, 0, 0)
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.pending = None
        self.restart_requested = False
        self.allow_close = False
        self.open_deadline = None
        self.scenario_pending = None
        self.scenario_process = None
        self.log_cache = {}
        self.health_executor = ThreadPoolExecutor(max_workers=1)
        self.health_future = None
        self.health = {}
        self.training_status = {}
        self.training_received_at = None
        self.training_status_delayed = False
        self.labels = {}
        self.tabs = QTabWidget()
        self.logs = {}
        for index, service in enumerate(SERVICES):
            card = QFrame()
            card.setObjectName("serviceCard")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(10, 8, 10, 8)
            card_layout.setSpacing(6)
            label = QLabel(service)
            self.labels[service] = label
            card_layout.addWidget(label)
            row = QHBoxLayout()
            row.setSpacing(4)
            row.addStretch(1)
            if service in ("Backend", "ComfyUI"):
                b = QPushButton("▶")
                b.setToolTip("Başlat")
                b.setFixedWidth(32)
                b.clicked.connect(lambda checked=False, s=service: self.start(s))
                row.addWidget(b)
            if service in ("Backend", "ComfyUI"):
                b = QPushButton("↻")
                b.setToolTip("Yeniden başlat")
                b.setFixedWidth(32)
                b.clicked.connect(lambda checked=False, s=service: self.restart(s))
                row.addWidget(b)
            b = QPushButton("■")
            b.setToolTip("Durdur")
            b.setFixedWidth(32)
            b.clicked.connect(lambda checked=False, s=service: self.stop([s]))
            row.addWidget(b)
            card_layout.addLayout(row)
            service_grid.addWidget(card, 0, index)
            service_grid.setColumnStretch(index, 1)
            log = QPlainTextEdit()
            log.setReadOnly(True)
            log.document().setMaximumBlockCount(1000)
            self.logs[service] = log
            if service == "Bekçi":
                page = QWidget()
                page_layout = QVBoxLayout(page)
                page_layout.setContentsMargins(0, 0, 0, 0)
                self.watchdog_status = QLabel()
                self.watchdog_status.setWordWrap(True)
                self.watchdog_status.setTextFormat(Qt.TextFormat.PlainText)
                page_layout.addWidget(self.watchdog_status)
                page_layout.addWidget(log, 1)
                self.tabs.addTab(page, service)
            else:
                self.tabs.addTab(log, service)
        scenario_log = QPlainTextEdit()
        scenario_log.setReadOnly(True)
        scenario_log.document().setMaximumBlockCount(1000)
        self.logs["Scenario"] = scenario_log
        self.tabs.addTab(scenario_log, "Scenario")
        self.tabs.setMinimumHeight(150)
        self.tabs.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        body.insertWidget(0, self.tabs, 3)
        layout.addLayout(body, 1)
        layout.addLayout(registry)
        row = QHBoxLayout()
        for name, fn in [("Studio'yu aç", self.open_studio), ("Senaryo çalıştır", self.run_scenario)]:
            b = QPushButton(name)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        settings_button = QPushButton("Ayarlar")
        settings_button.clicked.connect(lambda: self.open_config())
        row.addWidget(settings_button)
        maintenance = QPushButton("Bakım ▾")
        maintenance_menu = QMenu(maintenance)
        maintenance_menu.addAction("Kurulumu denetle", self.check_setup)
        maintenance_menu.addAction("Launcher'ı yeniden başlat", self.restart_launcher)
        maintenance.setMenu(maintenance_menu)
        row.addWidget(maintenance)
        shutdown_button = QPushButton("Projeyi tamamen kapat")
        shutdown_button.setToolTip("Tüm servisleri ve System Chamber'ı kapatır.")
        shutdown_button.setStyleSheet("QPushButton { color:#ffb0a6; border:1px solid #a44238; } QPushButton:hover { background:#471612; }")
        shutdown_button.clicked.connect(self.exit_app)
        row.addWidget(shutdown_button)
        grip = QSizeGrip(self)
        grip.setToolTip("Pencereyi yeniden boyutlandır")
        row.addWidget(grip, 0, Qt.AlignmentFlag.AlignBottom)
        layout.addLayout(row)
        self.tray = QSystemTrayIcon(studio_icon(), self)
        menu = QMenu(self)
        menu.addAction("Kontrol merkezi", self.showNormal)
        menu.addAction("Launcher yeniden başlat", self.restart_launcher)
        menu.addAction("Yalnızca launcher\u0027ı kapat", self.exit_launcher)
        menu.addAction("Studio'yu aç", self.open_studio)
        menu.addAction("Tümünü durdur", self.stop_all)
        menu.addAction("Tümünü başlat", self.start_all)
        menu.addAction("Studio’yu tamamen kapat", self.exit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self.showNormal() if reason == QSystemTrayIcon.ActivationReason.DoubleClick else None)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(2500)
        self.mode.currentTextChanged.connect(self.change_mode)
        self.refresh()

    def open_config(self, first_run=False):
        try:
            dialog = SetupWizard(ROOT, self) if first_run else ConfigDialog(ROOT, self)
            if dialog.exec():
                QMessageBox.information(self, "Studio", "Ayarlar kaydedildi. Uygulamak için launcher ve ilgili servisleri uygun zamanda yeniden başlatın.")
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Studio ayarları", str(exc))

    def check_setup(self):
        try:
            checks = check_setup(ROOT)
            report = "\n".join(f"{'✓' if item['ok'] else '—'} {item['name']}"
                               f"{' (zorunlu)' if item['required'] else ''}" for item in checks)
            QMessageBox.information(self, "Kurulum denetimi", report)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Kurulum denetimi", str(exc))

    def animate_portrait(self):
        if not self.isVisible() or self.isMinimized():
            return
        import math
        gpu = self.health.get("hardware", {}).get("gpu_pct")
        load = max(0, min(100, gpu)) if isinstance(gpu, (int, float)) else 0
        self.portrait_phase = (self.portrait_phase + 0.08 + load * 0.004) % (2 * math.pi)
        strength = int((0.5 + 0.5 * math.sin(self.portrait_phase)) * (25 + load * 1.4))
        self.portrait.setStyleSheet(
            f"border:1px solid rgba(190,145,84,{130 + strength // 2});"
            "background:#100b0d; border-radius:8px;"
        )

    def open_studio(self):
        if self.health.get("Backend"):
            webbrowser.open(studio_url(host="localhost"))
            return
        if self.start("Backend"):
            self.open_deadline = time.monotonic() + 120

    def run_scenario(self):
        if self.pending is not None or self.scenario_pending or (self.scenario_process and self.scenario_process.poll() is None):
            return
        filename, _ = QFileDialog.getOpenFileName(self, "Senaryo seç", str(ROOT), "Text (*.txt);;All files (*)")
        if not filename:
            return
        if not processes("ComfyUI"):
            self.start("ComfyUI")
        self.scenario_pending = (filename, time.monotonic() + 300)
        self.tabs.setCurrentWidget(self.logs["Scenario"])

    def advance_startup(self):
        now = time.monotonic()
        if self.open_deadline is not None:
            if self.health.get("Backend"):
                self.open_deadline = None
                webbrowser.open(studio_url(host="localhost"))
            elif now >= self.open_deadline:
                self.open_deadline = None
                QMessageBox.warning(self, "Studio", "Backend 120 saniye içinde hazır olmadı.")
        if self.scenario_process is not None and self.scenario_process.poll() is not None:
            code = self.scenario_process.returncode
            self.scenario_process = None
            with (LOG / "scenario-console.log").open("ab") as out:
                out.write(f"\\n[Scenario] Exit code: {code}\\n".encode())
        if self.scenario_pending:
            filename, deadline = self.scenario_pending
            if self.health.get("ComfyUI"):
                self.scenario_pending = None
                try:
                    LOG.mkdir(parents=True, exist_ok=True)
                    with (LOG / "scenario-console.log").open("ab") as out:
                        self.scenario_process = subprocess.Popen(
                            [str(PYTHON), "-u", str(ROOT / "backend/studio_cli.py"), filename],
                            cwd=COMFY, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                            **({"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {"start_new_session": True}))
                except OSError as exc:
                    QMessageBox.critical(self, "Senaryo", str(exc))
            elif now >= deadline:
                self.scenario_pending = None
                QMessageBox.warning(self, "Senaryo", "ComfyUI 5 dakika içinde hazır olmadı.")

    def show_lan_address(self):
        import ipaddress
        try:
            import qrcode
        except ImportError:
            QMessageBox.warning(self, "LAN", "QR desteği için launcher/requirements.txt bağımlılıklarını güncelleyin.")
            return
        from io import BytesIO

        addresses = []
        for interface, entries in psutil.net_if_addrs().items():
            status = psutil.net_if_stats().get(interface)
            if not status or not status.isup:
                continue
            for entry in entries:
                if entry.family == socket.AF_INET:
                    ip = ipaddress.ip_address(entry.address)
                    if any(ip in ipaddress.ip_network(network) for network in (
                        "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
                    )):
                        addresses.append(entry.address)
        if not addresses:
            QMessageBox.warning(self, "LAN", "Yerel IPv4 adresi bulunamadı.")
            return
        from PySide6.QtWidgets import QInputDialog
        address, accepted = QInputDialog.getItem(self, "LAN", "IP adresi:", addresses, 0, False)
        if not accepted:
            return
        url = studio_url(host=address)
        buffer = BytesIO()
        qrcode.make(url).save(buffer, format="PNG")
        pixmap = QPixmap()
        pixmap.loadFromData(buffer.getvalue())
        dialog = QMessageBox(self)
        dialog.setWindowTitle("LAN access")
        dialog.setText(url)
        dialog.setInformativeText("LAN modunu etkinleştirin ve QR kodu telefonunuzla okutun.")
        dialog.setIconPixmap(pixmap)
        copy_button = dialog.addButton("Adresi kopyala", QMessageBox.ButtonRole.ActionRole)
        dialog.addButton(QMessageBox.StandardButton.Close)
        copy_button.clicked.connect(lambda: QApplication.clipboard().setText(url))
        dialog.exec()

    def change_mode(self, mode):
        if self.pending is not None or not processes("Backend"):
            return
        if mode == "public" and QMessageBox.question(
            self, "Public erişim", "Studio ağ üzerinden erişilebilir olacak. Devam edilsin mi?"
        ) != QMessageBox.StandardButton.Yes:
            self.restore_mode()
            return
        self.stop(["Backend"], restart="Backend", confirm=False, mode_change=True)

    def restore_mode(self):
        modefile = COMFY / "user/zincir_erisim.txt"
        mode = modefile.read_text().strip() if modefile.exists() else "local"
        self.mode.blockSignals(True)
        self.mode.setCurrentText(mode if mode in ("local", "lan", "public") else "local")
        self.mode.blockSignals(False)

    def start(self, service, *, confirm_public=True):
        if self.pending is not None:
            return False
        if processes(service):
            return True
        url = studio_url("api/durum") if service == "Backend" else "http://127.0.0.1:8188/system_stats"
        try:
            with urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return True
        except OSError:
            pass
        if service == "Backend" and self.mode.currentText() == "public" and confirm_public:
            if QMessageBox.question(self, "Public erişim", "Studio ağ üzerinden erişilebilir olacak. Devam edilsin mi?") != QMessageBox.StandardButton.Yes:
                return False
        try:
            if service == "Backend":
                start_backend(COMFY, ROOT, self.mode.currentText())
            else:
                session = backend_gpu_session()
                if session in ("aciliyor", "acik", "kapaniyor"):
                    if session != "kapaniyor":
                        release_gpu_session()
                    return True
                if processes("LLM"):
                    raise RuntimeError("LLM GPU oturumu aktif; once oturumu kapat.")
                start_watchdog(COMFY)
                start_comfy(COMFY)
            self.refresh()
            return True
        except (OSError, ValueError, RuntimeError) as exc:
            QMessageBox.critical(self, "Başlatma hatası", str(exc))
            return False

    def start_all(self):
        self.start("Backend")
        self.start("ComfyUI")
        self.refresh()

    @staticmethod
    def terminate_services(services):
        # Stop supervisors first and wait before touching their workers.
        order = ("Backend", "Bekçi", "LLM", "ComfyUI")
        for service in order:
            if service not in services:
                continue
            Center.terminate_group(service)

    @staticmethod
    def terminate_group(service):
        targets = {}
        independent = set()
        if service == "Backend":
            for name in ("ComfyUI", "Bekçi"):
                for p in processes(name):
                    try:
                        independent.update(child.pid for child in p.children(recursive=True))
                        independent.add(p.pid)
                    except psutil.NoSuchProcess:
                        continue
        for p in processes(service):
            try:
                for child in p.children(recursive=True):
                    if child.pid not in independent:
                        targets[child.pid] = child
                targets[p.pid] = p
            except psutil.NoSuchProcess:
                continue
        for p in targets.values():
            try:
                p.terminate()
            except psutil.NoSuchProcess:
                pass
        _, alive = psutil.wait_procs(list(targets.values()), timeout=5)
        for p in alive:
            try:
                p.kill()
            except psutil.NoSuchProcess:
                pass
        _, alive = psutil.wait_procs(alive, timeout=3)
        if alive:
            raise RuntimeError("Bazı süreçler kapatılamadı: " + ", ".join(str(p.pid) for p in alive))

    def restart(self, service):
        self.stop([service] if service != "ComfyUI" else ["Bekçi", "ComfyUI"], restart=service)

    def stop(self, services, restart=None, exiting=False, *, confirm=True, mode_change=False):
        if self.pending is not None:
            return
        if "ComfyUI" in services and "Bekçi" not in services:
            services = ["Bekçi", *services]
        message = ("Tüm servisler ve System Chamber kapanacak. Aktif işler kesilebilir. Devam edilsin mi?"
                   if exiting else "Aktif işler kesilebilir. Devam edilsin mi?")
        if confirm and QMessageBox.question(self, "Projeyi kapat" if exiting else "Durdur", message) != QMessageBox.StandardButton.Yes:
            return
        if services == ["LLM"] and backend_gpu_session() in ("sirada", "aciliyor", "acik", "kapaniyor"):
            try:
                release_gpu_session()
            except OSError as exc:
                QMessageBox.critical(self, "Kapatma hatasi", str(exc))
            return
        if "Backend" in services:
            self.open_deadline = None
        if "ComfyUI" in services:
            self.scenario_pending = None
        self.pending = self.executor.submit(self.terminate_project if exiting else self.terminate_services, services)
        self.after_stop = (restart, exiting, mode_change)
        self.setEnabled(False)

    def terminate_project(self, services):
        scenario = self.scenario_process
        if scenario is not None and scenario.poll() is None:
            try:
                parent = psutil.Process(scenario.pid)
                targets = [*parent.children(recursive=True), parent]
                for process in targets:
                    try:
                        process.terminate()
                    except psutil.NoSuchProcess:
                        pass
                _, alive = psutil.wait_procs(targets, timeout=5)
                for process in alive:
                    try:
                        process.kill()
                    except psutil.NoSuchProcess:
                        pass
                _, alive = psutil.wait_procs(alive, timeout=3)
                if alive:
                    raise RuntimeError("Senaryo süreci kapatılamadı.")
            except psutil.NoSuchProcess:
                pass
        self.terminate_services(services)

    def stop_all(self):
        self.stop(["Backend", "Bekçi", "LLM", "ComfyUI"])

    def refresh(self):
        self.meters['CPU'].setValue(round(psutil.cpu_percent(interval=None)))
        self.meters['RAM'].setValue(round(psutil.virtual_memory().percent))
        if self.pending is not None and self.pending.done():
            future, self.pending = self.pending, None
            self.setEnabled(True)
            restart, exiting, mode_change = self.after_stop
            try:
                future.result()
            except Exception as exc:
                if mode_change:
                    self.restore_mode()
                QMessageBox.critical(self, "Kapatma hatası", str(exc))
            else:
                if restart:
                    self.start(restart, confirm_public=not mode_change)
                if exiting:
                    self.exit_launcher()
                    return
        if self.health_future is not None and self.health_future.done():
            try:
                self.health = self.health_future.result()
            except Exception:
                self.health = {}
            if "training" in self.health:
                self.training_status = self.health["training"]
                self.training_received_at = self.health["training_received_at"]
            self.training_status_delayed = "training" not in self.health
            self.health_future = None
        self.advance_startup()
        if self.health_future is None:
            self.health_future = self.health_executor.submit(service_health)
        for name, meter in self.meters.items():
            temperatures = self.health.get('temperatures', {})
            meter.temperature = temperatures.get(name)
            hotspot = temperatures.get('GPU_HOTSPOT') if name == 'GPU' else None
            meter.setToolTip(f'GPU hotspot: {hotspot:.0f}°C' if hotspot is not None else '')
            meter.update()
        gpu = self.health.get('hardware', {}).get('gpu_pct')
        self.meters['GPU'].setFormat('GPU  %p%' if isinstance(gpu, (int, float)) else 'GPU  —')
        self.meters['GPU'].setValue(round(gpu) if isinstance(gpu, (int, float)) else 0)
        hardware = self.health.get("hardware", {})
        used = hardware.get("vram_used_gb")
        total = hardware.get("vram_total_gb")
        meter = self.meters['VRAM']
        if used is not None and total:
            meter.setValue(round(100 * used / total))
            meter.setFormat(f'VRAM  {used:.1f}/{total:.1f} GB')
        else:
            meter.setFormat(f'VRAM  -  {used:.1f} GB used' if used is not None else 'VRAM  -')
            meter.setValue(0)
        watchdog_running = False
        for service, label in self.labels.items():
            running = bool(processes(service))
            if service == "Bekçi":
                watchdog_running = running
            if not running:
                state = "○ Kapalı"
            elif service in ("Backend", "ComfyUI"):
                state = "● Hazır" if self.health.get(service) else "◐ API bekleniyor"
            else:
                state = "● Çalışıyor"
            label.setText(f"{service}  {state}")
            color = "#c8aa78" if running and (service not in ("Backend", "ComfyUI") or self.health.get(service)) else "#d98b59" if running else "#817477"
            label.setStyleSheet(f"font-family:Georgia; font-size:13px; color:{color};")
        service = self.tabs.tabText(self.tabs.currentIndex())
        if service == "Bekçi":
            status, value = watchdog_view(LOG, TRAINING_ROOT, self.training_status,
                                          hardware, watchdog_running, received_at=self.training_received_at)
            if self.training_status_delayed and self.training_status.get("ad"):
                status += " · Eğitim durumu gecikiyor, son alınan bilgi gösteriliyor"
            self.watchdog_status.setText(status)
        else:
            path = LOG / ("scenario-console.log" if service == "Scenario" else SERVICES[service][1])
            try:
                with path.open("rb") as f:
                    f.seek(max(0, path.stat().st_size - 65536))
                    value = f.read().decode("utf-8", errors="replace")
            except OSError:
                value = ""
        if self.log_cache.get(service) != value:
            self.log_cache[service] = value
            widget = self.logs[service]
            scroll = widget.verticalScrollBar()
            position = scroll.value()
            follow = position == scroll.maximum()
            widget.setPlainText(value or "Henüz log kaydı yok.")
            scroll.setValue(scroll.maximum() if follow else position)

    def closeEvent(self, event):
        if self.allow_close:
            event.accept()
            return
        if self.pending is not None:
            event.ignore()
            return
        if self.tray.isVisible():
            self.hide()
            event.ignore()
        else:
            event.ignore()
            self.exit_app()

    def restart_launcher(self):
        if self.pending is not None or self.scenario_pending or (self.scenario_process and self.scenario_process.poll() is None):
            QMessageBox.information(self, "Launcher", "Devam eden launcher işleminin tamamlanmasını bekle.")
            return
        self.restart_requested = True
        self.exit_launcher()

    def exit_launcher(self):
        if self.pending is not None:
            return
        self.allow_close = True
        self.timer.stop()
        self.tray.hide()
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.health_executor.shutdown(wait=False, cancel_futures=True)
        self.close()
        QApplication.quit()

    def exit_app(self):
        self.stop(["Backend", "Bekçi", "LLM", "ComfyUI"], exiting=True)

if __name__ == "__main__":
    if WINDOWS:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Studio.2D.ControlCenter")
    app = QApplication(sys.argv)
    app.setWindowIcon(studio_icon())
    lock = QLockFile(str(ROOT / ".launcher.lock"))
    if not lock.tryLock(0):
        sys.exit(0)
    center = Center()
    app.setQuitOnLastWindowClosed(not center.tray.isVisible())
    center.show()
    if not (COMFY / "main.py").is_file() or not PYTHON.is_file():
        QTimer.singleShot(0, lambda: center.open_config(first_run=True))
    code = app.exec()
    lock.unlock()
    if center.restart_requested:
        args = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, str(Path(__file__).resolve())]
        subprocess.Popen(args, cwd=ROOT, **({"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {"start_new_session": True}))
    sys.exit(code)
