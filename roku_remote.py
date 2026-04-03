"""
Roku Remote — A polished remote control for Roku streaming devices.

Features:
- Automatic Roku device discovery with multi-device support
- Auto-reconnect to last used device
- Six visual themes (Dark, Light, Neon, High-Contrast, Ocean, Sunset)
- Animated D-pad with press feedback
- Button repeat on hold
- Volume control with configurable step increments
- Text input for search
- Installed app browser
- Screenshot capture and viewer
- Macro system for command sequences
- Customizable key bindings
- Compact floating mode
- Keyboard shortcut overlay

License: MIT
"""

import sys
import time
import json
from pathlib import Path
from typing import Optional, Dict, List, Any
from datetime import datetime
from functools import partial

try:
    import requests
    from requests.auth import HTTPDigestAuth, HTTPBasicAuth
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QLabel, QLineEdit, QFrame, QGroupBox, QMenuBar, QMenu, QAction,
    QSizePolicy, QMessageBox, QListWidget, QListWidgetItem,
    QDialog, QDialogButtonBox, QMenu as QContextMenu, QTableWidget,
    QTableWidgetItem, QHeaderView, QTextEdit, QTextBrowser, QComboBox, QFormLayout,
    QSpinBox, QGraphicsOpacityEffect
)
from PyQt5.QtCore import (
    Qt, pyqtSignal, QThread, QObject, QTimer, QPropertyAnimation, QEasingCurve
)
from PyQt5.QtGui import (
    QFont, QImage, QPainter, QPixmap
)

# Local imports
from config import Config
from themes import ThemeManager, THEMES

# Roku library
ROKU_AVAILABLE = False
Roku = None
discover = None

try:
    from roku import Roku
    from roku.discovery import discover
    ROKU_AVAILABLE = True
except ImportError as e:
    ROKU_AVAILABLE = False
    print("Warning: python-roku library not installed. Install with: pip install python-roku")


def is_valid_roku_instance(roku_obj: Any) -> bool:
    """Quick sanity check — does this look like a usable Roku object?

    We avoid making any ECP calls here; we just verify the object has the
    attributes we need so downstream code can call methods without extra
    guards.
    """
    return (
        roku_obj is not None
        and not isinstance(roku_obj, str)
        and callable(getattr(roku_obj, 'launch', None))
        and isinstance(getattr(roku_obj, 'host', None), str)
        and hasattr(roku_obj, 'port')
    )


def format_exception_message(error: Exception, fallback: str) -> str:
    """Turn cryptic exception payloads (like raw bytes) into readable error text.

    The Roku library occasionally returns bytes objects (b'') as error messages.
    This helper unwraps those and falls back gracefully when nothing useful is found.
    """
    if isinstance(error, bytes):
        try:
            decoded = error.decode('utf-8', errors='ignore').strip()
            if decoded:
                return decoded
        except Exception:
            pass
        return fallback

    raw_message = str(error).strip()
    if raw_message and raw_message not in {"b''", 'b""'}:
        return raw_message

    args = getattr(error, 'args', ())
    for arg in args:
        if isinstance(arg, bytes):
            decoded = arg.decode('utf-8', errors='ignore').strip()
            if decoded:
                return decoded
        elif arg:
            text = str(arg).strip()
            if text and text not in {"b''", 'b""'}:
                return text

    return fallback


# =============================================================================
# BACKGROUND WORKERS (run off the main thread so the UI stays responsive)
# =============================================================================

class DiscoveryWorker(QObject):
    """Scans the local network for Roku devices via SSDP discovery."""

    finished = pyqtSignal(list)
    error = pyqtSignal(str)

    def run(self):
        """Discover Roku devices on the local network and emit them via the finished signal."""
        if not ROKU_AVAILABLE or discover is None:
            self.error.emit("python-roku library not installed. Please run: pip install python-roku")
            return

        try:
            from urllib.parse import urlparse

            devices = []
            found = list(discover(timeout=5))

            for response in found:
                if response and hasattr(response, 'location'):
                    parsed = urlparse(response.location)
                    host = parsed.hostname
                    port = parsed.port or 8060
                    usn = getattr(response, 'usn', '')

                    try:
                        roku_device = Roku(host, port)
                        device_info = roku_device.device_info
                        friendly_name = device_info.userdevicename or f'Roku at {host}'
                        serial_number = device_info.sernum or (usn.split(':')[-1] if ':' in usn else 'Unknown')
                        model_name = device_info.modelname or 'Unknown'
                    except Exception:
                        friendly_name = f'Roku at {host}'
                        serial_number = usn.split(':')[-1] if ':' in usn else 'Unknown'
                        model_name = 'Unknown'

                    devices.append({
                        'host': host,
                        'port': port,
                        'manufacturer': 'Roku',
                        'model_name': model_name,
                        'friendly_name': friendly_name,
                        'serial_number': serial_number,
                        'usn': usn
                    })
            self.finished.emit(devices)
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.error.emit(str(e))


# =============================================================================
# APP LIST WORKER
# =============================================================================

class AppListWorker(QObject):
    """Fetches the list of installed apps from a Roku device."""

    finished = pyqtSignal(list)
    error = pyqtSignal(str)

    def __init__(self, roku: Roku):
        super().__init__()
        self.roku = roku

    def run(self):
        """Pull installed apps from the Roku and sort them alphabetically."""
        try:
            apps = []
            for app in self.roku.apps:
                apps.append({
                    'id': app.id,
                    'name': app.name,
                    'version': getattr(app, 'version', 'Unknown'),
                    'icon_url': f"http://{self.roku.host}:{self.roku.port}/query/icon/{app.id}"
                })
            # Sort by name
            apps.sort(key=lambda x: x['name'].lower())
            self.finished.emit(apps)
        except Exception as e:
            self.error.emit(str(e))


# =============================================================================
# SCREENSHOT WORKER
# =============================================================================

class ScreenshotWorker(QObject):
    """Captures a screenshot from the Roku's developer web interface.

    Requires the user's developer password because the screenshot endpoint
    uses HTTP digest authentication.
    """

    finished = pyqtSignal(object)  # Sends QImage
    error = pyqtSignal(str)

    def __init__(self, roku: Roku, password: str = ""):
        super().__init__()
        self.roku = roku
        self.password = password

    def run(self):
        """Capture screenshot from Roku using the developer web interface."""
        if not REQUESTS_AVAILABLE:
            self.error.emit("requests library not installed. Run: pip install requests")
            return

        if not self.password:
            self.error.emit("Roku developer password not set. Go to Settings → Set Developer Password")
            return

        try:
            host = self.roku.host

            # Create a session for authenticated requests
            session = requests.Session()
            session.auth = HTTPDigestAuth('rokudev', self.password)

            # First, hit the plugin_inspect page to complete the auth handshake.
            # Some Roku models won't serve the screenshot endpoint until you've
            # authenticated against the web interface at least once.
            try:
                # First access the main inspect page
                inspect_url = f"http://{host}/plugin_inspect"
                response = session.get(inspect_url, timeout=10)
                
                # If digest auth fails, try basic auth
                if response.status_code == 401:
                    session.auth = HTTPBasicAuth('rokudev', self.password)
                    response = session.get(inspect_url, timeout=10)
                
                if response.status_code == 401:
                    self.error.emit("Authentication failed. Check your developer password.")
                    return
                    
                if response.status_code not in [200, 302]:
                    self.error.emit(
                        f"Failed to access Roku web interface (HTTP {response.status_code}).\n\n"
                        "Make sure Developer Mode is enabled on your Roku:\n"
                        "1. Press: Home×3, Up×2, Right, Left, Right, Left, Right\n"
                        "2. Select 'Enable installer and restart'\n"
                        "3. Set a password when prompted"
                    )
                    return

                # Now grab the actual screenshot image
                screenshot_url = f"http://{host}/query/screenshot"
                screenshot_response = session.get(screenshot_url, timeout=10)

                if screenshot_response.status_code == 200:
                    image = QImage()
                    if image.loadFromData(screenshot_response.content):
                        self.finished.emit(image)
                    else:
                        self.error.emit("Failed to process screenshot image data")
                elif screenshot_response.status_code == 404:
                    self.error.emit(
                        "Screenshot endpoint not available.\n"
                        "This Roku model may not support screenshots.\n\n"
                        "Try accessing the web interface directly:\n"
                        f"http://{host}/plugin_inspect"
                    )
                else:
                    self.error.emit(f"Screenshot request failed (HTTP {screenshot_response.status_code})")

            except requests.exceptions.ConnectionError as e:
                self.error.emit(
                    f"Cannot connect to Roku at {host}.\n"
                    "Make sure it's powered on and on the same network."
                )
            except requests.exceptions.Timeout:
                self.error.emit("Connection timed out. Try again.")
            except requests.exceptions.InvalidURL as e:
                self.error.emit(f"Invalid URL: {e}")
                
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.error.emit(f"Screenshot error: {str(e)}")


# =============================================================================
# MACRO EXECUTOR WORKER
# =============================================================================

class MacroExecutorWorker(QObject):
    """Runs a macro — a sequence of Roku commands executed one after another."""

    step_complete = pyqtSignal(int, str)  # step_index, command
    finished = pyqtSignal(bool, str)  # success, message
    error = pyqtSignal(str)

    def __init__(self, roku: Roku, macro: Dict[str, Any]):
        super().__init__()
        self.roku = roku
        self.macro = macro

    def run(self):
        """Execute macro commands sequentially, respecting per-step delays."""
        try:
            commands = self.macro.get('commands', [])
            for i, step in enumerate(commands):
                command = step.get('command', '')
                delay = step.get('delay', 0)

                if command == 'launch_app':
                    app_id = str(step.get('app_id', '')).strip()
                    app_name = step.get('app_name', app_id) or app_id
                    if not app_id:
                        raise ValueError("Macro app launch step is missing an app ID")

                    launch_error = None
                    for retry_index in range(3):
                        try:
                            self.roku[app_id].launch()
                            launch_error = None
                            break
                        except Exception as e:
                            launch_error = e
                            # Roku can briefly reject a channel launch if the
                            # previous one is still initializing. A short retry
                            # usually clears this up.
                            time.sleep(0.75 * (retry_index + 1))

                    if launch_error is not None:
                        readable_error = format_exception_message(
                            launch_error,
                            f"Couldn't open '{app_name}'. Try increasing the delay between app launches."
                        )
                        raise RuntimeError(readable_error)

                    self.step_complete.emit(i, f"launch_app:{app_name}")
                elif hasattr(self.roku, command):
                    getattr(self.roku, command)()
                    self.step_complete.emit(i, command)
                
                # Wait if specified
                if delay > 0:
                    time.sleep(delay / 1000.0)  # Convert ms to seconds
            
            self.finished.emit(True, f"Macro '{self.macro.get('name', 'Unknown')}' completed")
        except Exception as e:
            message = format_exception_message(e, "Macro failed.")
            self.error.emit(message)
            self.finished.emit(False, message)


# =============================================================================
# ANIMATED D-PAD BUTTON
# =============================================================================

class AnimatedButton(QPushButton):
    """A QPushButton that fades opacity on press/release for tactile visual feedback."""

    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.opacity_effect = QGraphicsOpacityEffect(self)
        self.opacity_effect.setOpacity(1.0)
        self.setGraphicsEffect(self.opacity_effect)

        self.animation = QPropertyAnimation(self.opacity_effect, b"opacity")
        self.animation.setDuration(150)
        self.animation.setStartValue(1.0)
        self.animation.setEndValue(0.7)
        self.animation.setEasingCurve(QEasingCurve.InOutQuad)

    def mousePressEvent(self, event):
        """Fade out slightly on press."""
        self.animation.setDirection(QPropertyAnimation.Forward)
        self.animation.start()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        """Fade back in on release."""
        self.animation.setDirection(QPropertyAnimation.Backward)
        self.animation.start()
        super().mouseReleaseEvent(event)


# =============================================================================
# D-PAD WIDGET WITH ANIMATION
# =============================================================================

class DPadWidget(QWidget):
    """Directional pad laid out in a cross pattern with a centered OK button."""

    command_sent = pyqtSignal(str)
    
    DPAD_SIZE = 70
    OK_SIZE = 80
    SPACING = 8

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()
    
    def _setup_ui(self):
        """Build the D-pad grid: up/left/OK/right/down with a title label above."""
        self.frame = QFrame()
        self.frame.setStyleSheet("""
            QFrame {
                background-color: #16213e;
                border: 2px solid #0f3460;
                border-radius: 10px;
            }
        """)
        
        title_label = QLabel("🎮 Navigation")
        title_label.setStyleSheet("""
            color: #e94560;
            font-weight: bold;
            font-size: 14px;
            padding: 5px;
        """)
        title_label.setAlignment(Qt.AlignCenter)
        
        grid = QGridLayout()
        grid.setSpacing(self.SPACING)
        grid.setContentsMargins(15, 10, 15, 15)
        
        self.up_btn = self._create_dpad_button("▲", 'up')
        self.down_btn = self._create_dpad_button("▼", 'down')
        self.left_btn = self._create_dpad_button("◀", 'left')
        self.right_btn = self._create_dpad_button("▶", 'right')
        self.ok_btn = self._create_ok_button()
        
        grid.addWidget(self.up_btn, 0, 1, Qt.AlignCenter)
        grid.addWidget(self.left_btn, 1, 0, Qt.AlignCenter)
        grid.addWidget(self.ok_btn, 1, 1, Qt.AlignCenter)
        grid.addWidget(self.right_btn, 1, 2, Qt.AlignCenter)
        grid.addWidget(self.down_btn, 2, 1, Qt.AlignCenter)
        
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(2, 1)
        grid.setRowStretch(0, 1)
        grid.setRowStretch(2, 1)
        
        container = QVBoxLayout(self)
        container.setContentsMargins(0, 0, 0, 0)
        container.setSpacing(0)
        container.addWidget(title_label)
        container.addWidget(self.frame)
        self.frame.setLayout(grid)
        
        min_height = (self.DPAD_SIZE * 2) + self.OK_SIZE + (self.SPACING * 4) + 40
        min_width = (self.DPAD_SIZE * 2) + self.OK_SIZE + (self.SPACING * 4) + 30
        self.setMinimumSize(min_width, min_height)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    
    def _create_dpad_button(self, text: str, command: str) -> AnimatedButton:
        """Create one of the four directional arrow buttons."""
        btn = AnimatedButton(text)
        btn.setStyleSheet("""
            QPushButton {
                background-color: #2d2d44;
                color: #ffffff;
                border: none;
                border-radius: 35px;
                font-size: 18px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #3d3d5c;
            }
            QPushButton:pressed {
                background-color: #e94560;
            }
        """)
        btn.setFixedSize(self.DPAD_SIZE, self.DPAD_SIZE)
        btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        btn.clicked.connect(lambda checked, c=command: self._on_button_click(c))
        return btn
    
    def _create_ok_button(self) -> AnimatedButton:
        """Create the centered OK button (bigger, accent-colored)."""
        btn = AnimatedButton("OK")
        btn.setStyleSheet("""
            QPushButton {
                background-color: #e94560;
                color: #ffffff;
                border: none;
                border-radius: 40px;
                font-size: 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #ff6b6b;
            }
            QPushButton:pressed {
                background-color: #c73e54;
            }
        """)
        btn.setFixedSize(self.OK_SIZE, self.OK_SIZE)
        btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        btn.clicked.connect(lambda: self._on_button_click('select'))
        return btn
    
    def _on_button_click(self, command: str):
        """Emit the command string so the main window can forward it to the Roku."""
        self.command_sent.emit(command)


# =============================================================================
# DEVICE SELECTION DIALOG
# =============================================================================

class DeviceSelectionDialog(QDialog):
    """Lets the user pick a Roku from the discovered list or type in an IP manually."""

    device_selected = pyqtSignal(dict)

    def __init__(self, parent=None, device_history: List[Dict] = None):
        super().__init__(parent)
        self.device_history = device_history or []
        self.setWindowTitle("Select Roku Device")
        self.setMinimumSize(500, 400)
        self.setup_ui()
        self.start_discovery()

    def setup_ui(self):
        """Build the dialog: device list, manual IP input, and a refresh button."""
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        title = QLabel("📺 Select Your Roku Device")
        title.setFont(QFont("Segoe UI", 18, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        self.device_list = QListWidget()
        self.device_list.itemDoubleClicked.connect(self.on_device_selected)
        layout.addWidget(self.device_list)

        self.loading_label = QLabel("🔍 Discovering devices on your network...")
        self.loading_label.setAlignment(Qt.AlignCenter)
        self.loading_label.setStyleSheet("color: #a0a0a0; font-style: italic;")
        layout.addWidget(self.loading_label)

        # Manual IP section
        manual_frame = QFrame()
        manual_frame.setStyleSheet("background-color: #16213e; border-radius: 10px;")
        manual_layout = QHBoxLayout(manual_frame)
        manual_layout.setContentsMargins(15, 15, 15, 15)

        manual_label = QLabel("Or enter IP manually:")
        manual_label.setStyleSheet("font-weight: bold;")
        manual_layout.addWidget(manual_label)

        self.ip_input = QLineEdit()
        self.ip_input.setPlaceholderText("e.g., 192.168.1.100")
        self.ip_input.returnPressed.connect(self.on_manual_ip_entered)
        manual_layout.addWidget(self.ip_input)

        add_btn = QPushButton("Add")
        add_btn.setStyleSheet("""
            QPushButton {
                background-color: #2d2d44;
                color: #ffffff;
                border: none;
                border-radius: 8px;
                padding: 12px 20px;
                font-size: 14px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #3d3d5c;
            }
        """)
        add_btn.clicked.connect(self.on_manual_ip_entered)
        manual_layout.addWidget(add_btn)

        layout.addWidget(manual_frame)

        # Buttons - use accept/reject roles properly
        button_box = QDialogButtonBox()
        self.refresh_btn = button_box.addButton("🔄 Refresh", QDialogButtonBox.ActionRole)
        self.refresh_btn.clicked.connect(self.start_discovery)
        layout.addWidget(button_box)

    def _stop_discovery(self):
        """Shut down the discovery thread cleanly so the dialog can close."""
        if hasattr(self, 'thread') and self.thread.isRunning():
            self.thread.quit()
            self.thread.wait()

    def reject(self):
        """Override close to make sure discovery is stopped before the dialog goes away."""
        self._stop_discovery()
        super().reject()

    def start_discovery(self):
        """Kick off device discovery on a background thread."""
        self.device_list.clear()
        self.loading_label.show()
        self.loading_label.setText("🔍 Discovering devices on your network...")

        self.worker = DiscoveryWorker()
        self.worker.finished.connect(self.on_discovery_finished)
        self.worker.error.connect(self.on_discovery_error)

        self.thread = QThread()
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.finished.connect(self.thread.quit)
        self.worker.error.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.worker.error.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.start()

    def on_discovery_finished(self, devices: List[dict]):
        """Populate the device list once discovery completes."""
        self.loading_label.hide()

        if not devices:
            self.loading_label.show()
            self.loading_label.setText("⚠️ No devices found. Try manual IP entry.")
            return

        for device in devices:
            name = device['friendly_name']
            ip = device['host']
            model = device.get('model_name', 'Unknown')
            item_text = f"📺 {name}\n   📍 {ip}:{device['port']}  •  {model}"
            item = QListWidgetItem(item_text)
            item.setData(Qt.UserRole, device)
            self.device_list.addItem(item)

    def on_discovery_error(self, error: str):
        """Show the error message in the loading label."""
        self.loading_label.setText(f"⚠️ Error: {error}")

    def on_device_selected(self, item: QListWidgetItem):
        """Emit the selected device and close the dialog."""
        device = item.data(Qt.UserRole)
        if device:
            self.device_selected.emit(device)
            self.accept()

    def on_manual_ip_entered(self):
        """Wrap the typed IP into a device dict and emit it."""
        ip = self.ip_input.text().strip()
        if ip:
            device = {
                'host': ip,
                'port': 8060,
                'manufacturer': 'Unknown',
                'model_name': 'Unknown',
                'friendly_name': f'Roku at {ip}',
                'serial_number': 'Unknown'
            }
            self.device_selected.emit(device)
            self.accept()


# =============================================================================
# APP BROWSER DIALOG
# =============================================================================

class AppBrowserDialog(QDialog):
    """Shows all installed channels and lets the user launch them."""

    app_launched = pyqtSignal(str)  # Sends app ID

    def __init__(self, parent=None, roku: Roku = None):
        super().__init__(parent)
        self.roku = roku if is_valid_roku_instance(roku) else None
        self.setWindowTitle("Installed Apps")
        self.setMinimumSize(600, 500)
        self.setup_ui()

    def debug_log(self, message: str):
        """Print to stdout and the main window's status bar for troubleshooting."""
        debug_message = f"[AppBrowser] {message}"
        print(debug_message)

        parent = self.parent()
        status_bar = getattr(parent, 'statusBar', None)
        if callable(status_bar):
            try:
                parent.statusBar().showMessage(debug_message, 5000)
            except Exception:
                pass

    def resolve_roku(self) -> Optional[Roku]:
        """Walk up the parent chain to find a usable Roku instance.

        Falls back to reconstructing one from the current_device dict if needed.
        """
        if is_valid_roku_instance(self.roku):
            return self.roku

        parent = self.parent()
        parent_roku = getattr(parent, 'roku', None)
        if is_valid_roku_instance(parent_roku):
            self.roku = parent_roku
            return self.roku

        current_device = getattr(parent, 'current_device', None)
        if isinstance(current_device, dict) and ROKU_AVAILABLE:
            host = current_device.get('host')
            port = current_device.get('port', 8060)
            if host:
                try:
                    candidate = Roku(host, port)
                    if is_valid_roku_instance(candidate):
                        self.roku = candidate
                        return self.roku
                except Exception:
                    pass

        self.roku = None
        return None

    def setup_ui(self):
        """Build the app browser: a table with Open buttons, plus a Load control."""
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        title = QLabel("📱 Installed Apps")
        title.setFont(QFont("Segoe UI", 18, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        # App table
        self.app_table = QTableWidget()
        self.app_table.setColumnCount(3)
        self.app_table.setHorizontalHeaderLabels(["App Name", "Version", "Open App"])
        self.app_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.app_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.app_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.app_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.app_table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self.app_table)

        # Load button
        self.load_btn = QPushButton("🔄 Load Apps")
        self.load_btn.setStyleSheet("""
            QPushButton {
                background-color: #e94560;
                color: #ffffff;
                border: none;
                border-radius: 8px;
                padding: 12px 20px;
                font-size: 14px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #ff6b6b;
            }
        """)
        self.load_btn.clicked.connect(self.load_apps)
        layout.addWidget(self.load_btn)

        # Loading label
        self.loading_label = QLabel("Loading apps...")
        self.loading_label.setAlignment(Qt.AlignCenter)
        self.loading_label.setStyleSheet("color: #a0a0a0; font-style: italic;")
        layout.addWidget(self.loading_label)
        self.loading_label.hide()

        # Close button
        close_btn = QPushButton("Close")
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #2d2d44;
                color: #ffffff;
                border: none;
                border-radius: 8px;
                padding: 12px 20px;
                font-size: 14px;
                font-weight: bold;
            }
        """)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)

    def load_apps(self):
        """Fetch installed apps on a background thread."""
        roku_device = self.resolve_roku()
        if not roku_device:
            QMessageBox.warning(self, "Not Connected", "Please connect to a Roku device first.")
            return

        self.loading_label.show()
        self.load_btn.setEnabled(False)

        self.worker = AppListWorker(roku_device)
        self.worker.finished.connect(self.on_apps_loaded)
        self.worker.error.connect(self.on_apps_error)

        self.thread = QThread()
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.start()

    def on_apps_loaded(self, apps: List[dict]):
        """Fill the table with installed apps and their Open buttons."""
        self.loading_label.hide()
        self.load_btn.setEnabled(True)
        self.app_table.setRowCount(0)

        for app in apps:
            row = self.app_table.rowCount()
            self.app_table.insertRow(row)

            # App name
            name_item = QTableWidgetItem(app['name'])
            name_item.setData(Qt.UserRole, app['id'])
            self.app_table.setItem(row, 0, name_item)

            # Version
            self.app_table.setItem(row, 1, QTableWidgetItem(app.get('version', 'Unknown')))

            # Launch button - use functools.partial for reliable closure
            launch_btn = QPushButton("Open App")
            launch_btn.setStyleSheet("""
                QPushButton {
                    background-color: #4ecca3;
                    color: #10231d;
                    border: 1px solid #67ddb6;
                    border-radius: 6px;
                    padding: 6px 12px;
                    font-weight: bold;
                    font-size: 11px;
                }
                QPushButton:hover {
                    background-color: #67ddb6;
                }
                QPushButton:pressed {
                    background-color: #3fb58e;
                }
            """)
            # Use lambda to discard the 'checked' bool from clicked signal
            launch_btn.clicked.connect(lambda checked, aid=app['id']: self.launch_app(aid))
            self.app_table.setCellWidget(row, 2, launch_btn)

    def launch_app(self, app_id: str):
        """Send a launch command for the given channel ID to the Roku."""
        roku_device = self.resolve_roku()
        self.debug_log(
            f"launch requested app_id={app_id!r} type={type(app_id).__name__} "
            f"roku_type={type(roku_device).__name__ if roku_device else 'None'}"
        )
        if not roku_device:
            QMessageBox.warning(self, "Not Connected", "No Roku device connected.")
            return

        app_id = str(app_id).strip()
        if not app_id:
            QMessageBox.warning(self, "Error", "Invalid app ID.")
            return

        try:
            app = roku_device[app_id]
            self.debug_log(
                f"resolved app object type={type(app).__name__} "
                f"id={getattr(app, 'id', None)!r} name={getattr(app, 'name', None)!r}"
            )
            app.launch()
            self.app_launched.emit(app_id)
        except AttributeError as e:
            self.debug_log(f"attribute error while launching app_id={app_id!r}: {e}")
            QMessageBox.warning(
                self, "Error",
                f"Failed to launch app - invalid Roku object:\n{e}"
            )
        except KeyError as e:
            self.debug_log(f"app lookup failed for app_id={app_id!r}: {e}")
            QMessageBox.warning(self, "Error", f"App not found on device:\n{app_id}")
        except Exception as e:
            self.debug_log(f"launch failed for app_id={app_id!r}: {type(e).__name__}: {e}")
            QMessageBox.warning(self, "Error", f"Failed to launch app:\n{e}")

    def on_apps_error(self, error: str):
        """Hide the spinner and show the error to the user."""
        self.loading_label.hide()
        self.load_btn.setEnabled(True)
        QMessageBox.warning(self, "Error", f"Failed to load apps:\n{error}")


# =============================================================================
# SCREENSHOT VIEWER DIALOG
# =============================================================================

class ScreenshotViewerDialog(QDialog):
    """Captures, displays, and saves Roku screenshots."""

    def __init__(self, parent=None, roku: Roku = None, screenshot_dir: Path = None, config=None):
        super().__init__(parent)
        self.roku = roku
        self.screenshot_dir = screenshot_dir or Path.home() / "Pictures" / "Roku Screenshots"
        self.config = config
        self.current_image: Optional[QImage] = None
        self.setWindowTitle("Screenshot Viewer")
        self.setMinimumSize(700, 650)
        self.setup_ui()

    def setup_ui(self):
        """Lay out the password prompt, image preview, and capture/save buttons."""
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        title = QLabel("📸 Screenshot Viewer")
        title.setFont(QFont("Segoe UI", 18, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        # Password setup info
        password_frame = QFrame()
        password_frame.setStyleSheet("""
            QFrame {
                background-color: #16213e;
                border: 1px solid #0f3460;
                border-radius: 8px;
                padding: 10px;
            }
        """)
        password_layout = QVBoxLayout(password_frame)
        
        password_title = QLabel("🔐 Roku Developer Password")
        password_title.setStyleSheet("color: #e94560; font-weight: bold; font-size: 14px;")
        password_layout.addWidget(password_title)
        
        password_info = QLabel(
            "To capture screenshots, you need to enable Developer Mode on your Roku:\n"
            "1. Press: Home×3, Up×2, Right, Left, Right, Left, Right\n"
            "2. Select 'Enable installer and restart'\n"
            "3. Set a password when prompted\n"
            "4. Enter that password below:\n\n"
            "⚠️ Note: Not all Roku devices support screenshots."
        )
        password_info.setStyleSheet("color: #a0a0a0; font-size: 12px;")
        password_info.setWordWrap(True)
        password_layout.addWidget(password_info)
        
        password_input_layout = QHBoxLayout()
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Enter Roku developer password")
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setText(self.config.get_roku_dev_password() if self.config else "")
        password_input_layout.addWidget(self.password_input)
        
        self.save_password_btn = QPushButton("💾 Save Password")
        self.save_password_btn.setStyleSheet("""
            QPushButton {
                background-color: #0f3460;
                color: #ffffff;
                border: none;
                border-radius: 6px;
                padding: 8px 15px;
            }
            QPushButton:hover {
                background-color: #3d3d5c;
            }
        """)
        self.save_password_btn.clicked.connect(self.save_password)
        password_input_layout.addWidget(self.save_password_btn)
        
        password_layout.addLayout(password_input_layout)
        layout.addWidget(password_frame)

        # Image display
        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignCenter)
        self.image_label.setStyleSheet("""
            QLabel {
                background-color: #16213e;
                border: 2px solid #0f3460;
                border-radius: 10px;
                min-height: 300px;
            }
        """)
        self.image_label.setMinimumSize(480, 270)
        layout.addWidget(self.image_label)

        # Status label
        self.status_label = QLabel("Click 'Capture' to take a screenshot")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setStyleSheet("color: #a0a0a0;")
        layout.addWidget(self.status_label)

        # Buttons
        button_layout = QHBoxLayout()
        button_layout.addStretch()

        self.capture_btn = QPushButton("📷 Capture")
        self.capture_btn.setStyleSheet("""
            QPushButton {
                background-color: #4ecca3;
                color: #1a1a2e;
                border: none;
                border-radius: 8px;
                padding: 12px 20px;
                font-size: 14px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #6ee7b7;
            }
        """)
        self.capture_btn.clicked.connect(self.capture_screenshot)
        button_layout.addWidget(self.capture_btn)

        self.save_btn = QPushButton("💾 Save")
        self.save_btn.setStyleSheet("""
            QPushButton {
                background-color: #2d2d44;
                color: #ffffff;
                border: none;
                border-radius: 8px;
                padding: 12px 20px;
                font-size: 14px;
                font-weight: bold;
            }
            QPushButton:disabled {
                background-color: #3a3a3a;
                color: #666666;
            }
        """)
        self.save_btn.setEnabled(False)
        self.save_btn.clicked.connect(self.save_screenshot)
        button_layout.addWidget(self.save_btn)

        close_btn = QPushButton("Close")
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #0f3460;
                color: #ffffff;
                border: none;
                border-radius: 8px;
                padding: 12px 20px;
                font-size: 14px;
                font-weight: bold;
            }
        """)
        close_btn.clicked.connect(self.accept)
        button_layout.addWidget(close_btn)

        button_layout.addStretch()
        layout.addLayout(button_layout)

    def save_password(self):
        """Persist the developer password via the config object."""
        password = self.password_input.text().strip()
        if not password:
            QMessageBox.warning(self, "Error", "Please enter a password")
            return
        if self.config:
            self.config.set_roku_dev_password(password)
            QMessageBox.information(self, "Saved", "Password saved successfully")
        self.status_label.setText("Password saved. Click 'Capture' to take a screenshot.")

    def capture_screenshot(self):
        """Kick off a screenshot capture on a background thread."""
        if not self.roku:
            QMessageBox.warning(self, "Not Connected", "Please connect to a Roku device first.")
            return

        password = self.password_input.text().strip()
        if not password:
            QMessageBox.warning(
                self, "Password Required",
                "Please enter your Roku developer password.\n\n"
                "If you haven't enabled Developer Mode:\n"
                "1. Press: Home×3, Up×2, Right, Left, Right, Left, Right\n"
                "2. Select 'Enable installer and restart'\n"
                "3. Set a password when prompted"
            )
            return

        self.status_label.setText("Capturing screenshot...")
        self.capture_btn.setEnabled(False)

        self.worker = ScreenshotWorker(self.roku, password)
        self.worker.finished.connect(self.on_screenshot_captured)
        self.worker.error.connect(self.on_screenshot_error)

        self.thread = QThread()
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.start()

    def on_screenshot_captured(self, image: QImage):
        """Scale and display the captured image, then enable the Save button."""
        self.current_image = image
        self.capture_btn.setEnabled(True)

        # Scale and display
        scaled = image.scaled(480, 270, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.image_label.setPixmap(QPixmap.fromImage(scaled))
        self.save_btn.setEnabled(True)
        self.status_label.setText(f"Screenshot captured at {datetime.now().strftime('%H:%M:%S')}")

    def on_screenshot_error(self, error: str):
        """Re-enable the capture button and show what went wrong."""
        self.capture_btn.setEnabled(True)
        self.status_label.setText(f"Error: {error}")
        QMessageBox.warning(self, "Screenshot Error", error)

    def save_screenshot(self):
        """Write the current screenshot image to a timestamped PNG file."""
        if not self.current_image:
            return

        # Ensure directory exists
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)

        # Generate filename with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"roku_screenshot_{timestamp}.png"
        filepath = self.screenshot_dir / filename

        # Save
        if self.current_image.save(str(filepath)):
            QMessageBox.information(self, "Saved", f"Screenshot saved to:\n{filepath}")
        else:
            QMessageBox.warning(self, "Error", "Failed to save screenshot")


# =============================================================================
# MACRO EDITOR DIALOG
# =============================================================================

class MacroEditorDialog(QDialog):
    """Build a sequence of Roku commands that can be replayed as one action.

    Can also launch installed channels as part of a macro step.
    """

    macro_saved = pyqtSignal(dict)

    def __init__(self, parent=None, macro: Dict = None):
        super().__init__(parent)
        self.macro = macro or {'name': '', 'commands': []}
        self.app_thread: Optional[QThread] = None
        self.app_worker: Optional[AppListWorker] = None
        self.setWindowTitle("Macro Editor")
        self.setMinimumSize(600, 560)
        self.setup_ui()
        self.load_available_apps()

    def setup_ui(self):
        """Build the macro editor form: name, command buttons, app dropdown, delay."""
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        title = QLabel("Macro Editor")
        title.setFont(QFont("Segoe UI", 18, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        name_layout = QFormLayout()
        self.name_input = QLineEdit(self.macro.get('name', ''))
        self.name_input.setPlaceholderText("Enter macro name")
        name_layout.addRow("Macro Name:", self.name_input)
        layout.addLayout(name_layout)

        self.commands_list = QListWidget()
        layout.addWidget(QLabel("Commands:"))
        layout.addWidget(self.commands_list)

        cmd_layout = QHBoxLayout()
        cmd_layout.setSpacing(5)
        commands = [
            ("Home", "home"), ("Back", "back"), ("Up", "up"),
            ("Down", "down"), ("Left", "left"), ("Right", "right"),
            ("OK", "select"), ("Play", "play"), ("RW", "reverse"),
            ("FF", "forward"), ("Vol +", "volume_up"),
            ("Vol -", "volume_down"), ("Mute", "mute")
        ]

        for label, cmd in commands:
            btn = QPushButton(label)
            btn.setFixedSize(75, 40)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #2d2d44;
                    color: #ffffff;
                    border: none;
                    border-radius: 6px;
                    font-size: 11px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #3d3d5c;
                }
            """)
            btn.clicked.connect(lambda checked, c=cmd: self.add_command(c))
            cmd_layout.addWidget(btn)

        layout.addLayout(cmd_layout)
        layout.addWidget(QLabel("Open installed app:"))

        app_layout = QHBoxLayout()
        app_layout.setSpacing(10)

        self.app_combo = QComboBox()
        self.app_combo.setMinimumHeight(40)
        self.app_combo.addItem("Loading installed apps...")
        app_layout.addWidget(self.app_combo, 1)

        self.add_app_btn = QPushButton("Open App")
        self.add_app_btn.setFixedSize(110, 40)
        self.add_app_btn.setEnabled(False)
        self.add_app_btn.setStyleSheet("""
            QPushButton {
                background-color: #4ecca3;
                color: #10231d;
                border: none;
                border-radius: 6px;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #67ddb6;
            }
            QPushButton:disabled {
                background-color: #2d2d44;
                color: #7c7c93;
            }
        """)
        self.add_app_btn.clicked.connect(self.add_selected_app)
        app_layout.addWidget(self.add_app_btn)

        layout.addLayout(app_layout)

        delay_layout = QFormLayout()
        self.delay_spin = QSpinBox()
        self.delay_spin.setRange(0, 5000)
        self.delay_spin.setValue(500)
        self.delay_spin.setSuffix(" ms")
        delay_layout.addRow("Wait before next command:", self.delay_spin)
        layout.addLayout(delay_layout)

        remove_btn = QPushButton("Remove Selected")
        remove_btn.setStyleSheet("""
            QPushButton {
                background-color: #e94560;
                color: #ffffff;
                border: none;
                border-radius: 8px;
                padding: 10px;
            }
        """)
        remove_btn.clicked.connect(self.remove_selected_command)
        layout.addWidget(remove_btn)

        button_box = QDialogButtonBox()
        save_btn = button_box.addButton("Save Macro", QDialogButtonBox.AcceptRole)
        save_btn.setStyleSheet("""
            QPushButton {
                background-color: #4ecca3;
                color: #1a1a2e;
            }
        """)
        button_box.accepted.connect(self.save_macro)
        button_box.addButton("Cancel", QDialogButtonBox.RejectRole)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

        self.load_commands()

    def resolve_roku(self) -> Optional[Roku]:
        """Grab the active Roku from the parent window's helper method."""
        parent = self.parent()
        if parent and hasattr(parent, 'get_connected_roku'):
            try:
                return parent.get_connected_roku()
            except Exception:
                return None
        return None

    def load_available_apps(self):
        """Fetch installed apps in the background to populate the app-launch dropdown."""
        roku_device = self.resolve_roku()
        self.app_combo.clear()

        if not roku_device:
            self.app_combo.addItem("Connect to a Roku device to load apps")
            self.add_app_btn.setEnabled(False)
            return

        self.app_combo.addItem("Loading installed apps...")
        self.add_app_btn.setEnabled(False)

        self.app_worker = AppListWorker(roku_device)
        self.app_thread = QThread()
        self.app_worker.moveToThread(self.app_thread)
        self.app_thread.started.connect(self.app_worker.run)
        self.app_worker.finished.connect(self.on_apps_loaded)
        self.app_worker.error.connect(self.on_apps_error)
        self.app_worker.finished.connect(self.app_thread.quit)
        self.app_worker.error.connect(self.app_thread.quit)
        self.app_worker.finished.connect(self.app_worker.deleteLater)
        self.app_worker.error.connect(self.app_worker.deleteLater)
        self.app_thread.finished.connect(self.app_thread.deleteLater)
        self.app_thread.start()

    def on_apps_loaded(self, apps: List[dict]):
        """Fill the dropdown with the installed app list."""
        self.app_combo.clear()

        if not apps:
            self.app_combo.addItem("No installed apps found")
            self.add_app_btn.setEnabled(False)
            return

        self.app_combo.addItem("Choose an app to open...", None)
        for app in apps:
            self.app_combo.addItem(f"{app['name']} ({app['id']})", app)

        self.add_app_btn.setEnabled(True)

    def on_apps_error(self, error: str):
        """Show an error item in the dropdown when apps can't be loaded."""
        self.app_combo.clear()
        self.app_combo.addItem(f"Couldn't load apps: {error}")
        self.add_app_btn.setEnabled(False)

    def load_commands(self):
        """Render the current macro steps into the list widget."""
        self.commands_list.clear()
        for step in self.macro.get('commands', []):
            cmd = step.get('command', '')
            delay = step.get('delay', 0)
            if cmd == 'launch_app':
                app_name = step.get('app_name') or step.get('app_id', 'Unknown app')
                app_id = step.get('app_id', '')
                text = f"Open App: {app_name}"
                if app_id:
                    text += f" ({app_id})"
            else:
                text = f"{cmd}"
            if delay > 0:
                text += f" -> wait {delay}ms"
            self.commands_list.addItem(text)

    def add_command(self, command: str):
        """Append a remote-control command to the macro."""
        delay = self.delay_spin.value()
        self.macro.setdefault('commands', []).append({
            'command': command,
            'delay': delay
        })
        self.load_commands()

    def add_selected_app(self):
        """Append an 'open app' step to the macro from the dropdown selection."""
        app_data = self.app_combo.currentData()
        if not isinstance(app_data, dict):
            QMessageBox.warning(self, "Error", "Please choose an installed app first.")
            return

        delay = self.delay_spin.value()
        self.macro.setdefault('commands', []).append({
            'command': 'launch_app',
            'app_id': str(app_data.get('id', '')).strip(),
            'app_name': app_data.get('name', 'Unknown App'),
            'delay': delay
        })
        self.load_commands()

    def remove_selected_command(self):
        """Delete the highlighted step from the macro."""
        row = self.commands_list.currentRow()
        if row >= 0:
            self.macro['commands'].pop(row)
            self.load_commands()

    def save_macro(self):
        """Validate and emit the macro before closing the dialog."""
        name = self.name_input.text().strip()
        if not name:
            QMessageBox.warning(self, "Error", "Please enter a macro name")
            return
        if not self.macro.get('commands'):
            QMessageBox.warning(self, "Error", "Please add at least one command")
            return

        self.macro['name'] = name
        self.macro_saved.emit(self.macro)
        self.accept()


class MacroManagerDialog(QDialog):
    """List saved macros so the user can edit or delete them."""

    def __init__(self, parent=None, macros: List[Dict[str, Any]] = None):
        super().__init__(parent)
        self.macros = macros or []
        self.setWindowTitle("Manage Macros")
        self.setMinimumSize(520, 420)
        self.setup_ui()
        self.load_macros()

    def setup_ui(self):
        """Set up the macro manager UI."""
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        title = QLabel("Manage Macros")
        title.setFont(QFont("Segoe UI", 18, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        self.macro_list = QListWidget()
        self.macro_list.itemSelectionChanged.connect(self.update_button_state)
        self.macro_list.itemDoubleClicked.connect(self.edit_selected_macro)
        layout.addWidget(self.macro_list)

        button_row = QHBoxLayout()
        button_row.setSpacing(10)

        self.edit_btn = QPushButton("Edit")
        self.edit_btn.setEnabled(False)
        self.edit_btn.setStyleSheet("""
            QPushButton {
                background-color: #4ecca3;
                color: #10231d;
                border: none;
                border-radius: 8px;
                padding: 10px 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #67ddb6;
            }
            QPushButton:disabled {
                background-color: #2d2d44;
                color: #7c7c93;
            }
        """)
        self.edit_btn.clicked.connect(self.edit_selected_macro)
        button_row.addWidget(self.edit_btn)

        self.delete_btn = QPushButton("Delete")
        self.delete_btn.setEnabled(False)
        self.delete_btn.setStyleSheet("""
            QPushButton {
                background-color: #e94560;
                color: #ffffff;
                border: none;
                border-radius: 8px;
                padding: 10px 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #ff6b6b;
            }
            QPushButton:disabled {
                background-color: #2d2d44;
                color: #7c7c93;
            }
        """)
        self.delete_btn.clicked.connect(self.delete_selected_macro)
        button_row.addWidget(self.delete_btn)

        close_btn = QPushButton("Close")
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #2d2d44;
                color: #ffffff;
                border: none;
                border-radius: 8px;
                padding: 10px 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #3d3d5c;
            }
        """)
        close_btn.clicked.connect(self.accept)
        button_row.addWidget(close_btn)

        layout.addLayout(button_row)

    def load_macros(self):
        """Populate the list of macros."""
        self.macro_list.clear()
        for macro in self.macros:
            name = macro.get('name', 'Unnamed Macro')
            step_count = len(macro.get('commands', []))
            item = QListWidgetItem(f"{name} ({step_count} steps)")
            item.setData(Qt.UserRole, macro)
            self.macro_list.addItem(item)
        self.update_button_state()

    def update_button_state(self):
        """Enable actions only when a macro is selected."""
        has_selection = self.macro_list.currentRow() >= 0
        self.edit_btn.setEnabled(has_selection)
        self.delete_btn.setEnabled(has_selection)

    def selected_macro(self) -> Optional[Dict[str, Any]]:
        """Return the currently selected macro."""
        item = self.macro_list.currentItem()
        if item:
            return item.data(Qt.UserRole)
        return None

    def edit_selected_macro(self):
        """Open the selected macro in the editor."""
        macro = self.selected_macro()
        if not macro:
            return

        macro_copy = json.loads(json.dumps(macro))
        parent = self.parent()
        if parent and hasattr(parent, 'edit_macro'):
            parent.edit_macro(macro_copy)
            self.macros = parent.config.get_macros()
            self.load_macros()

    def delete_selected_macro(self):
        """Delete the selected macro after confirmation."""
        macro = self.selected_macro()
        if not macro:
            return

        name = macro.get('name', 'Unnamed Macro')
        result = QMessageBox.question(
            self,
            "Delete Macro",
            f"Delete macro '{name}'?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if result != QMessageBox.Yes:
            return

        parent = self.parent()
        if parent and hasattr(parent, 'delete_macro_named'):
            parent.delete_macro_named(name)
            self.macros = parent.config.get_macros()
            self.load_macros()


class ShortcutsOverlayDialog(QDialog):
    """Shows the current keyboard bindings in a read-only table."""

    def __init__(self, parent=None, key_bindings: Dict = None):
        super().__init__(parent)
        self.key_bindings = key_bindings or {}
        self.setWindowTitle("Keyboard Shortcuts")
        self.setMinimumSize(500, 600)
        self.setWindowModality(Qt.NonModal)
        self.setup_ui()

    def setup_ui(self):
        """Set up the dialog UI."""
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        title = QLabel("⌨️ Keyboard Shortcuts")
        title.setFont(QFont("Segoe UI", 18, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        # Shortcuts table
        shortcuts = [
            ("Navigation Up", self.key_bindings.get('up', ['Up'])),
            ("Navigation Down", self.key_bindings.get('down', ['Down'])),
            ("Navigation Left", self.key_bindings.get('left', ['Left'])),
            ("Navigation Right", self.key_bindings.get('right', ['Right'])),
            ("Select / OK", self.key_bindings.get('select', ['Return', 'Space'])),
            ("Home", self.key_bindings.get('home', ['Home'])),
            ("Back", self.key_bindings.get('back', ['Backspace'])),
            ("Play/Pause", self.key_bindings.get('play', ['P'])),
            ("Rewind", self.key_bindings.get('reverse', ['R'])),
            ("Fast Forward", self.key_bindings.get('forward', ['F'])),
            ("Volume Up", self.key_bindings.get('volume_up', ['Plus'])),
            ("Volume Down", self.key_bindings.get('volume_down', ['Minus'])),
            ("Mute", self.key_bindings.get('mute', ['M'])),
        ]

        table = QTableWidget()
        table.setColumnCount(2)
        table.setHorizontalHeaderLabels(["Action", "Keys"])
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        table.setRowCount(len(shortcuts))

        for i, (action, keys) in enumerate(shortcuts):
            table.setItem(i, 0, QTableWidgetItem(action))
            table.setItem(i, 1, QTableWidgetItem(" + ".join(keys) if isinstance(keys, list) else keys))

        layout.addWidget(table)

        # Close button
        close_btn = QPushButton("Close")
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #2d2d44;
                color: #ffffff;
                border: none;
                border-radius: 8px;
                padding: 12px 20px;
            }
        """)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)


# =============================================================================
# COMPACT MODE WINDOW
# =============================================================================

class CompactModeWindow(QMainWindow):
    """A small floating window version of the remote for minimal use."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.main_window = parent
        self.setWindowTitle("Roku Remote - Compact")
        self.setMinimumSize(320, 480)
        self.resize(340, 500)
        self.setWindowFlags(Qt.Window | Qt.WindowStaysOnTopHint)
        self.setup_ui()

    def setup_ui(self):
        """Build a slimmed-down remote: D-pad, Home/Back, volume, and close."""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        layout.setSpacing(12)
        layout.setContentsMargins(15, 15, 15, 15)

        # Title
        title = QLabel("📺 Roku Remote")
        title.setFont(QFont("Segoe UI", 14, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("color: #e94560;")
        layout.addWidget(title)

        # D-pad (smaller)
        dpad_widget = QWidget()
        dpad_layout = QGridLayout(dpad_widget)
        dpad_layout.setSpacing(6)

        btn_size = 55
        btn_style = """
            QPushButton {
                background-color: #2d2d44;
                color: #ffffff;
                border: none;
                border-radius: 27px;
                font-size: 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #3d3d5c;
            }
            QPushButton:pressed {
                background-color: #e94560;
            }
        """

        up_btn = QPushButton("▲")
        up_btn.setFixedSize(btn_size, btn_size)
        up_btn.setStyleSheet(btn_style)
        up_btn.clicked.connect(lambda: self.send_command('up'))
        dpad_layout.addWidget(up_btn, 0, 1, Qt.AlignCenter)

        left_btn = QPushButton("◀")
        left_btn.setFixedSize(btn_size, btn_size)
        left_btn.setStyleSheet(btn_style)
        left_btn.clicked.connect(lambda: self.send_command('left'))
        dpad_layout.addWidget(left_btn, 1, 0, Qt.AlignCenter)

        ok_btn = QPushButton("OK")
        ok_btn.setFixedSize(65, 65)
        ok_btn.setStyleSheet("""
            QPushButton {
                background-color: #e94560;
                color: #ffffff;
                border: none;
                border-radius: 32px;
                font-size: 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #ff6b6b;
            }
            QPushButton:pressed {
                background-color: #c73e54;
            }
        """)
        ok_btn.clicked.connect(lambda: self.send_command('select'))
        dpad_layout.addWidget(ok_btn, 1, 1, Qt.AlignCenter)

        right_btn = QPushButton("▶")
        right_btn.setFixedSize(btn_size, btn_size)
        right_btn.setStyleSheet(btn_style)
        right_btn.clicked.connect(lambda: self.send_command('right'))
        dpad_layout.addWidget(right_btn, 1, 2, Qt.AlignCenter)

        down_btn = QPushButton("▼")
        down_btn.setFixedSize(btn_size, btn_size)
        down_btn.setStyleSheet(btn_style)
        down_btn.clicked.connect(lambda: self.send_command('down'))
        dpad_layout.addWidget(down_btn, 2, 1, Qt.AlignCenter)

        layout.addWidget(dpad_widget)

        # Home, Back
        hb_layout = QHBoxLayout()
        for label, cmd in [("🏠 Home", "home"), ("↩ Back", "back")]:
            btn = QPushButton(label)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #0f3460;
                    color: #ffffff;
                    border: none;
                    border-radius: 6px;
                    padding: 10px 15px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #3d3d5c;
                }
                QPushButton:pressed {
                    background-color: #e94560;
                }
            """)
            btn.clicked.connect(lambda checked, c=cmd: self.send_command(c))
            hb_layout.addWidget(btn)
        layout.addLayout(hb_layout)

        # Volume - matching theme colors
        vol_layout = QHBoxLayout()
        vol_btn_style = """
            QPushButton {
                background-color: #0f3460;
                color: #ffffff;
                border: none;
                border-radius: 6px;
                padding: 10px 12px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #3d3d5c;
            }
            QPushButton:pressed {
                background-color: #4ecca3;
            }
        """
        for label, cmd in [("🔉 -", "volume_down"), ("🔇 Mute", "mute"), ("🔊 +", "volume_up")]:
            btn = QPushButton(label)
            btn.setStyleSheet(vol_btn_style)
            btn.clicked.connect(lambda checked, c=cmd: self.send_command(c))
            vol_layout.addWidget(btn)
        layout.addLayout(vol_layout)

        # Close button
        close_btn = QPushButton("✕ Close")
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #e94560;
                color: #ffffff;
                border: none;
                border-radius: 6px;
                padding: 10px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #ff6b6b;
            }
        """)
        close_btn.clicked.connect(self.close)
        layout.addWidget(close_btn)

    def send_command(self, command: str):
        """Forward a button press from the compact window back to the main window."""
        if self.main_window:
            self.main_window.send_command(command)


# =============================================================================
# MAIN ROKU REMOTE WINDOW
# =============================================================================

class RokuRemoteWindow(QMainWindow):
    """The main application window — builds the UI, sends commands, manages state."""

    def __init__(self):
        super().__init__()
        self.roku: Optional[Roku] = None
        self.current_device: Optional[dict] = None
        self.config = Config()
        self.theme_manager = ThemeManager(self.config)
        self.volume_step = self.config.get_volume_step()
        self.compact_window: Optional[CompactModeWindow] = None
        self.key_repeat_timer: Optional[QTimer] = None
        self.key_repeat_command: Optional[str] = None
        self.connection_status = "No device connected"

        self.setup_ui()

        # Try to reconnect to the last-used device if the setting is on
        if self.config.get_auto_reconnect():
            last_device = self.config.get_last_device()
            if last_device:
                QTimer.singleShot(500, lambda: self.connect_to_device(last_device))

    def setup_ui(self):
        """Assemble the main window: menu, header, search, D-pad, media controls, volume."""
        self.setWindowTitle("📺 Roku Remote")
        self.setMinimumSize(520, 920)
        self.resize(550, 980)
        
        # Set focus policy to prevent widgets from stealing keyboard focus
        self.setFocusPolicy(Qt.StrongFocus)

        # Apply theme
        self.setStyleSheet(self.theme_manager.get_full_stylesheet())

        # Menu bar
        self._create_menu_bar()

        # Central widget
        central_widget = QWidget()
        central_widget.setFocusPolicy(Qt.NoFocus)
        self.setCentralWidget(central_widget)

        # Main layout
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(15)
        main_layout.setContentsMargins(20, 20, 20, 20)

        # Header
        header = self._create_header()
        main_layout.addWidget(header)

        # Text input for search
        search_section = self._create_search_section()
        main_layout.addWidget(search_section)

        # D-pad section
        self.dpad_widget = DPadWidget(self)
        self.dpad_widget.command_sent.connect(self.send_command)
        main_layout.addWidget(self.dpad_widget)

        # Action buttons section
        action_section = self._create_action_section()
        main_layout.addWidget(action_section)

        # Media controls section
        media_section = self._create_media_section()
        main_layout.addWidget(media_section)

        # Volume section
        volume_section = self._create_volume_section()
        main_layout.addWidget(volume_section)

        # Keep a small breathing room at the bottom without a large empty gap
        main_layout.addSpacing(8)

        # Footer
        footer = self._create_footer()
        main_layout.addWidget(footer)

        # Status bar with permanent connection status label
        self.status_label = QLabel("No device connected")
        self.status_label.setStyleSheet("color: #a0a0a0;")
        self.statusBar().addPermanentWidget(self.status_label)
        self.statusBar().showMessage("Ready")

    def _create_menu_bar(self):
        """Build the menu bar: File, View, Tools, Settings, Help, Donate."""
        menubar = self.menuBar()

        # File Menu
        file_menu = menubar.addMenu("&File")

        select_device_action = QAction("📺 Select Device", self)
        select_device_action.setShortcut("Ctrl+D")
        select_device_action.triggered.connect(self.show_device_selection)
        file_menu.addAction(select_device_action)

        self.recent_devices_menu = file_menu.addMenu("📋 Recent Devices")
        self._populate_recent_devices_menu(self.recent_devices_menu)

        file_menu.addSeparator()

        exit_action = QAction("E&xit", self)
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        # View Menu
        view_menu = menubar.addMenu("&View")
        
        compact_action = QAction("📱 Compact Mode", self)
        compact_action.setShortcut("Ctrl+M")
        compact_action.triggered.connect(self.toggle_compact_mode)
        view_menu.addAction(compact_action)

        shortcuts_action = QAction("⌨️ Keyboard Shortcuts", self)
        shortcuts_action.setShortcut("F1")
        shortcuts_action.triggered.connect(self.show_shortcuts_overlay)
        view_menu.addAction(shortcuts_action)

        view_menu.addSeparator()

        # Theme submenu
        theme_menu = view_menu.addMenu("🎨 Theme")
        for theme_name in self.theme_manager.get_theme_names():
            action = QAction(theme_name.capitalize(), self)
            action.triggered.connect(lambda checked, t=theme_name: self.change_theme(t))
            theme_menu.addAction(action)

        # Tools Menu
        tools_menu = menubar.addMenu("&Tools")
        
        apps_action = QAction("📱 Installed Apps Browser", self)
        apps_action.setShortcut("Ctrl+A")
        apps_action.triggered.connect(self.show_app_browser)
        tools_menu.addAction(apps_action)

        screenshot_action = QAction("📸 Screenshot Viewer", self)
        screenshot_action.setShortcut("Ctrl+S")
        screenshot_action.triggered.connect(self.show_screenshot_viewer)
        tools_menu.addAction(screenshot_action)

        tools_menu.addSeparator()

        macros_menu = tools_menu.addMenu("🎬 Macros")

        new_macro_action = QAction("➕ Create New Macro", self)
        new_macro_action.triggered.connect(self.create_macro)
        macros_menu.addAction(new_macro_action)

        manage_macros_action = QAction("✏️ Manage Macros", self)
        manage_macros_action.triggered.connect(self.manage_macros)
        macros_menu.addAction(manage_macros_action)

        macros_menu.addSeparator()

        self.run_macro_menu = macros_menu.addMenu("▶️ Run Macro")
        self._populate_macros_menu(self.run_macro_menu)

        # Settings Menu
        settings_menu = menubar.addMenu("&Settings")

        dev_password_action = QAction("🔐 Set Developer Password", self)
        dev_password_action.triggered.connect(self.show_dev_password_settings)
        settings_menu.addAction(dev_password_action)

        key_bindings_action = QAction("⌨️ Key Bindings", self)
        key_bindings_action.triggered.connect(self.show_key_bindings_settings)
        settings_menu.addAction(key_bindings_action)

        auto_reconnect_action = QAction("🔄 Auto-Reconnect", self)
        auto_reconnect_action.setCheckable(True)
        auto_reconnect_action.setChecked(self.config.get_auto_reconnect())
        auto_reconnect_action.triggered.connect(
            lambda: self.config.set_auto_reconnect(not self.config.get_auto_reconnect())
        )
        settings_menu.addAction(auto_reconnect_action)

        volume_step_action = QAction("🔊 Volume Step", self)
        volume_step_action.triggered.connect(self.show_volume_step_settings)
        settings_menu.addAction(volume_step_action)

        # Help Menu
        help_menu = menubar.addMenu("&Help")
        
        about_action = QAction("📖 About", self)
        about_action.triggered.connect(self.show_about)
        help_menu.addAction(about_action)

        help_action = QAction("❓ Help", self)
        help_action.setShortcut("F1")
        help_action.triggered.connect(self.show_shortcuts_overlay)
        help_menu.addAction(help_action)

        donate_menu = menubar.addMenu("&Donate")
        donate_action = QAction("Support the Project", self)
        donate_action.triggered.connect(self.show_donate_dialog)
        donate_menu.addAction(donate_action)

    def _refresh_recent_devices_menu(self):
        """Rebuild the Recent Devices submenu from the current history."""
        self.recent_devices_menu.clear()
        self._populate_recent_devices_menu(self.recent_devices_menu)

    def _populate_recent_devices_menu(self, menu: QMenu):
        """Add each recently used device as a clickable menu entry."""
        history = self.config.get_device_history()
        if not history:
            no_history = QAction("No recent devices", self)
            no_history.setEnabled(False)
            menu.addAction(no_history)
            return

        for device in history:
            name = device.get('friendly_name', 'Unknown')
            host = device.get('host', '')
            action = QAction(f"{name} ({host})", self)
            action.triggered.connect(lambda checked, d=device: self.connect_to_device(d))
            menu.addAction(action)

    def _refresh_macros_menu(self):
        """Rebuild the Run Macro submenu from the saved macro list."""
        self.run_macro_menu.clear()
        self._populate_macros_menu(self.run_macro_menu)

    def _populate_macros_menu(self, menu: QMenu):
        """Add each saved macro as a clickable menu entry."""
        macros = self.config.get_macros()
        if not macros:
            no_macros = QAction("No macros defined", self)
            no_macros.setEnabled(False)
            menu.addAction(no_macros)
            return

        for macro in macros:
            action = QAction(macro.get('name', 'Unnamed'), self)
            action.triggered.connect(lambda checked, m=macro: self.run_macro(m))
            menu.addAction(action)

    def _create_header(self) -> QWidget:
        """Title label + Change Device button at the top of the window."""
        header = QWidget()
        layout = QHBoxLayout(header)
        layout.setContentsMargins(0, 0, 0, 10)

        title = QLabel("📺 Roku Remote")
        title.setFont(QFont("Segoe UI", 20, QFont.Bold))
        title.setStyleSheet("color: #e94560;")
        layout.addWidget(title)

        layout.addStretch()

        self.change_device_btn = QPushButton("🔄 Change Device")
        self.change_device_btn.setStyleSheet("""
            QPushButton {
                background-color: #2d2d44;
                color: #ffffff;
                border: none;
                border-radius: 8px;
                padding: 12px 20px;
                font-size: 14px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #3d3d5c;
            }
        """)
        self.change_device_btn.setFixedHeight(40)
        self.change_device_btn.clicked.connect(self.show_device_selection)
        layout.addWidget(self.change_device_btn)

        return header

    def _create_search_section(self) -> QGroupBox:
        """Text input box for sending literal keystrokes to the Roku."""
        section = QGroupBox("⌨️ Text Input")
        layout = QVBoxLayout(section)
        layout.setSpacing(10)

        self.text_input = QLineEdit()
        self.text_input.setPlaceholderText("Type here for Roku search...")
        self.text_input.returnPressed.connect(self.send_text)
        layout.addWidget(self.text_input)

        send_layout = QHBoxLayout()
        send_layout.addStretch()
        self.send_btn = QPushButton("📤 Send Text")
        self.send_btn.setStyleSheet("""
            QPushButton {
                background-color: #2d2d44;
                color: #ffffff;
                border: none;
                border-radius: 8px;
                padding: 12px 20px;
                font-size: 14px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #3d3d5c;
            }
        """)
        self.send_btn.setFixedHeight(40)
        self.send_btn.clicked.connect(self.send_text)
        send_layout.addWidget(self.send_btn)
        send_layout.addStretch()
        layout.addLayout(send_layout)

        return section

    def _create_action_section(self) -> QGroupBox:
        """Home, Back, and Options buttons."""
        section = QGroupBox("🎬 Actions")
        layout = QHBoxLayout(section)
        layout.setSpacing(10)

        for label, cmd in [("🏠 Home", "home"), ("↩ Back", "back"), ("⋮ Options", "play")]:
            btn = QPushButton(label)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #0f3460;
                    color: #ffffff;
                    border: none;
                    border-radius: 10px;
                    padding: 15px 25px;
                    font-size: 13px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #3d3d5c;
                }
                QPushButton:pressed {
                    background-color: #e94560;
                }
            """)
            btn.setMinimumHeight(50)
            btn.clicked.connect(lambda checked, c=cmd: self.send_command(c))
            layout.addWidget(btn)

        return section

    def _create_media_section(self) -> QGroupBox:
        """Rewind, Play/Pause, and Fast Forward controls."""
        section = QGroupBox("▶️ Media Controls")
        layout = QHBoxLayout(section)
        layout.setSpacing(10)

        for label, cmd in [("⏪", "reverse"), ("⏯", "play"), ("⏩", "forward")]:
            btn = QPushButton(label)
            btn.setToolTip(label)
            btn.setStyleSheet("""
                QPushButton {
                    background-color: #0f3460;
                    color: #ffffff;
                    border: none;
                    border-radius: 10px;
                    padding: 15px 25px;
                    font-size: 13px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #3d3d5c;
                }
                QPushButton:pressed {
                    background-color: #e94560;
                }
            """)
            btn.setMinimumHeight(50)
            btn.clicked.connect(lambda checked, c=cmd: self.send_command(c))
            layout.addWidget(btn)

        return section

    def _create_volume_section(self) -> QGroupBox:
        """Volume up/down and mute, with right-click menus for step size."""
        section = QGroupBox("🔊 Volume")
        layout = QHBoxLayout(section)
        layout.setSpacing(10)

        vol_down_btn = QPushButton("🔉 -")
        vol_down_btn.setToolTip("Volume Down (right-click for options)")
        vol_down_btn.setStyleSheet("""
            QPushButton {
                background-color: #0f3460;
                color: #ffffff;
                border: none;
                border-radius: 8px;
                padding: 12px 18px;
                font-size: 14px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #3d3d5c;
            }
            QPushButton:pressed {
                background-color: #4ecca3;
            }
        """)
        vol_down_btn.setMinimumHeight(50)
        vol_down_btn.setContextMenuPolicy(Qt.CustomContextMenu)
        vol_down_btn.customContextMenuRequested.connect(
            lambda pos: self._show_volume_menu('down', pos)
        )
        vol_down_btn.clicked.connect(lambda: self._change_volume('down'))
        layout.addWidget(vol_down_btn)

        mute_btn = QPushButton("🔇 Mute")
        mute_btn.setToolTip("Mute")
        mute_btn.setStyleSheet("""
            QPushButton {
                background-color: #0f3460;
                color: #ffffff;
                border: none;
                border-radius: 8px;
                padding: 12px 18px;
                font-size: 14px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #3d3d5c;
            }
            QPushButton:pressed {
                background-color: #e94560;
            }
        """)
        mute_btn.setMinimumHeight(50)
        mute_btn.clicked.connect(lambda: self.send_command('mute'))
        layout.addWidget(mute_btn)

        vol_up_btn = QPushButton("🔊 +")
        vol_up_btn.setToolTip("Volume Up (right-click for options)")
        vol_up_btn.setStyleSheet("""
            QPushButton {
                background-color: #0f3460;
                color: #ffffff;
                border: none;
                border-radius: 8px;
                padding: 12px 18px;
                font-size: 14px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #3d3d5c;
            }
            QPushButton:pressed {
                background-color: #4ecca3;
            }
        """)
        vol_up_btn.setMinimumHeight(50)
        vol_up_btn.setContextMenuPolicy(Qt.CustomContextMenu)
        vol_up_btn.customContextMenuRequested.connect(
            lambda pos: self._show_volume_menu('up', pos)
        )
        vol_up_btn.clicked.connect(lambda: self._change_volume('up'))
        layout.addWidget(vol_up_btn)

        return section

    def _create_footer(self) -> QWidget:
        """Keeps layout spacing — the status bar handles connection info now."""
        footer = QWidget()
        footer.setFixedHeight(0)
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(0, 0, 0, 0)

        # Footer is now empty - status shown in status bar
        return footer

    # ==================== Menu Actions ====================

    def show_device_selection(self):
        """Show the device selection dialog."""
        dialog = DeviceSelectionDialog(
            self,
            device_history=self.config.get_device_history()
        )
        dialog.device_selected.connect(self.connect_to_device)
        dialog.exec_()

    def get_connected_roku(self) -> Optional[Roku]:
        """Return the active Roku, or reconstruct one from the stored device dict."""
        if is_valid_roku_instance(self.roku):
            return self.roku

        if not isinstance(self.current_device, dict) or not ROKU_AVAILABLE:
            self.roku = None
            return None

        host = self.current_device.get('host')
        port = self.current_device.get('port', 8060)
        if not host:
            self.roku = None
            return None

        try:
            candidate = Roku(host, port)
        except Exception:
            self.roku = None
            return None

        self.roku = candidate if is_valid_roku_instance(candidate) else None
        return self.roku

    def connect_to_device(self, device: dict):
        """Instantiate a Roku object, update the status bar, and enable controls."""
        if not ROKU_AVAILABLE:
            QMessageBox.critical(
                self, "Error",
                "python-roku library is not installed.\n\n"
                "Please install it with: pip install python-roku"
            )
            return

        try:
            new_roku = Roku(device['host'], device['port'])
            if not is_valid_roku_instance(new_roku):
                raise ValueError("Roku constructor did not return a valid Roku device")

            self.roku = new_roku
            self.current_device = device
            self.config.add_device_to_history(device)

            # Update the status bar and turn on the remote buttons
            self.connection_status = f"Connected to: {device['friendly_name']} ({device['host']})"
            self.status_label.setText(self.connection_status)
            self.status_label.setStyleSheet("color: #4ecca3;")

            self.set_buttons_enabled(True)
            self._refresh_recent_devices_menu()

        except Exception as e:
            QMessageBox.critical(
                self, "Connection Error",
                f"Failed to connect to device:\n{str(e)}"
            )
            self.current_device = None
            self.roku = None

    def toggle_compact_mode(self):
        """Open or close the small floating remote window."""
        if self.compact_window and self.compact_window.isVisible():
            self.compact_window.close()
            self.compact_window = None
        else:
            self.compact_window = CompactModeWindow(self)
            self.compact_window.show()

    def show_shortcuts_overlay(self):
        """Pop up the keyboard shortcuts reference (non-blocking)."""
        dialog = ShortcutsOverlayDialog(self, self.config.get_key_bindings())
        dialog.setWindowModality(Qt.NonModal)
        dialog.show()

    def change_theme(self, theme_name: str):
        """Swap the stylesheet to the requested theme."""
        self.theme_manager.set_theme(theme_name)
        self.setStyleSheet(self.theme_manager.get_full_stylesheet())
        self.statusBar().showMessage(f"Theme changed to {theme_name.capitalize()}")

    def show_app_browser(self):
        """Open the installed-channels browser dialog."""
        roku_device = self.get_connected_roku()
        if not roku_device:
            QMessageBox.warning(self, "Not Connected", "Please connect to a Roku device first.")
            return
        
        dialog = AppBrowserDialog(self, roku_device)
        dialog.exec_()

    def show_screenshot_viewer(self):
        """Open the screenshot capture and viewer dialog."""
        if not self.roku:
            QMessageBox.warning(self, "Not Connected", "Please connect to a Roku device first.")
            return

        dialog = ScreenshotViewerDialog(
            self,
            self.roku,
            self.config.get_screenshot_directory(),
            self.config
        )
        dialog.exec_()

    def create_macro(self):
        """Open a blank macro editor for a new macro."""
        dialog = MacroEditorDialog(self)
        dialog.macro_saved.connect(self.config.save_macro)
        dialog.macro_saved.connect(lambda m: self._refresh_macros_menu())
        dialog.exec_()

    def manage_macros(self):
        """Open the macro manager to edit or delete existing macros."""
        dialog = MacroManagerDialog(self, self.config.get_macros())
        dialog.exec_()

    def edit_macro(self, macro: Dict[str, Any]):
        """Open the editor pre-filled with an existing macro's data."""
        original_name = macro.get('name', '')
        dialog = MacroEditorDialog(self, macro)

        def save_updated_macro(updated_macro: Dict[str, Any]):
            if original_name and original_name != updated_macro.get('name'):
                self.config.delete_macro(original_name)
            self.config.save_macro(updated_macro)
            self._refresh_macros_menu()

        dialog.macro_saved.connect(save_updated_macro)
        dialog.exec_()

    def delete_macro_named(self, name: str):
        """Remove a saved macro by name and refresh the menu."""
        self.config.delete_macro(name)
        self._refresh_macros_menu()

    def run_macro(self, macro: Dict[str, Any]):
        """Execute a macro on a background thread, reporting each step to the status bar."""
        if not self.roku:
            QMessageBox.warning(self, "Not Connected", "Please connect to a Roku device first.")
            return

        self.statusBar().showMessage(f"Running macro: {macro.get('name')}")
        
        self.macro_worker = MacroExecutorWorker(self.roku, macro)
        self.macro_worker.step_complete.connect(
            lambda i, cmd: self.statusBar().showMessage(f"Step {i+1}: {cmd}")
        )
        self.macro_worker.finished.connect(
            lambda success, msg: self.statusBar().showMessage(msg)
        )
        self.macro_worker.error.connect(
            lambda err: QMessageBox.warning(self, "Macro Error", err)
        )

        self.macro_thread = QThread()
        self.macro_worker.moveToThread(self.macro_thread)
        self.macro_thread.started.connect(self.macro_worker.run)
        self.macro_worker.finished.connect(self.macro_thread.quit)
        self.macro_worker.finished.connect(self.macro_worker.deleteLater)
        self.macro_thread.finished.connect(self.macro_thread.deleteLater)
        self.macro_thread.start()

    def show_key_bindings_settings(self):
        """Show key bindings settings."""
        QMessageBox.information(
            self, "Key Bindings",
            "Key bindings can be customized by editing the configuration file:\n\n"
            "roku_remote_config.json\n\n"
            "The 'key_bindings' section contains all customizable shortcuts.\n\n"
            "To view the current key bindings, open the Help menu and select "
            "'Keyboard Shortcuts' (or press F1)."
        )

    def show_volume_step_settings(self):
        """Let the user pick how many volume increments each button press sends."""
        dialog = QDialog(self)
        dialog.setWindowTitle("Volume Step")
        layout = QVBoxLayout(dialog)

        layout.addWidget(QLabel("Select volume increment:"))

        step_combo = QComboBox()
        for step in [1, 5, 10, 15, 20]:
            step_combo.addItem(f"{step}")
        step_combo.setCurrentText(str(self.volume_step))
        layout.addWidget(step_combo)

        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        if dialog.exec_() == QDialog.Accepted:
            self.volume_step = int(step_combo.currentText())
            self.config.set_volume_step(self.volume_step)
            self.statusBar().showMessage(f"Volume step set to {self.volume_step}")

    def show_dev_password_settings(self):
        """Dialog for entering the Roku developer password (required for screenshots)."""
        dialog = QDialog(self)
        dialog.setWindowTitle("Roku Developer Password")
        dialog.setMinimumSize(500, 300)
        layout = QVBoxLayout(dialog)
        layout.setSpacing(15)

        title = QLabel("🔐 Roku Developer Password")
        title.setFont(QFont("Segoe UI", 14, QFont.Bold))
        title.setStyleSheet("color: #e94560;")
        layout.addWidget(title)

        info = QLabel(
            "To enable screenshot functionality, you need to:\n\n"
            "1. Enable Developer Mode on your Roku:\n"
            "   - Press: Home×3, Up×2, Right, Left, Right, Left, Right\n"
            "   - Select 'Enable installer and restart'\n"
            "   - Accept the license agreement\n\n"
            "2. Set a password when prompted\n\n"
            "3. Enter that password below:\n\n"
            "⚠️ Note: Not all Roku devices support screenshots. "
            "This feature requires Developer Mode and may not work on older Roku models."
        )
        info.setWordWrap(True)
        info.setStyleSheet("color: #a0a0a0;")
        layout.addWidget(info)

        password_input = QLineEdit()
        password_input.setPlaceholderText("Enter Roku developer password")
        password_input.setEchoMode(QLineEdit.Password)
        password_input.setText(self.config.get_roku_dev_password())
        layout.addWidget(password_input)

        buttons = QDialogButtonBox(
            QDialogButtonBox.Save | QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        if dialog.exec_() == QDialog.Accepted:
            password = password_input.text().strip()
            if password:
                self.config.set_roku_dev_password(password)
                self.statusBar().showMessage("Developer password saved")
                QMessageBox.information(
                    self, "Saved",
                    "Developer password saved successfully!\n\n"
                    "You can now use the Screenshot Viewer feature."
                )
            else:
                self.statusBar().showMessage("Developer password cleared")

    def show_about(self):
        """Brief app description, feature list, and version info."""
        QMessageBox.about(
            self, "About Roku Remote",
            "<h2>📺 Roku Remote</h2>"
            "<p>A feature-rich remote control application for Roku streaming devices.</p>"
            "<p><b>Features:</b></p>"
            "<ul>"
            "<li>Auto-discovery of Roku devices</li>"
            "<li>Multiple visual themes</li>"
            "<li>Macro system for automation</li>"
            "<li>Screenshot capture</li>"
            "<li>App browser</li>"
            "<li>Compact mode</li>"
            "<li>Custom key bindings</li>"
            "</ul>"
            "<p><b>Version:</b> 2.0.0</p>"
            "<p><b>License:</b> MIT</p>"
        )

    def show_donate_dialog(self):
        """Show credits and links to support the project."""
        dialog = QDialog(self)
        dialog.setWindowTitle("Donate")
        dialog.setMinimumSize(620, 560)

        layout = QVBoxLayout(dialog)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)

        title = QLabel("Support the Project")
        title.setFont(QFont("Segoe UI", 18, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setReadOnly(True)
        browser.setHtml(
            """
            <h2>Credits</h2>
            <p><b>Developed by Desmond</b><br>
            This project was built with a passion for clean UI, practical tools, and the open-source spirit.<br>
            Special thanks to the contributors of the python-roku library for enabling seamless Roku integration.</p>

            <h2>Support the Project</h2>
            <p>If this project has been useful to you, consider supporting its development.<br>
            Your contributions help fund updates, new features, and ongoing maintenance.</p>

            <h3>Ways to Donate</h3>
            <p><b>PayPal</b> - One-time or recurring support<br>
            <a href="https://paypal.me/dhughes428">https://paypal.me/dhughes428</a></p>

            <p><b>Buy Me a Coffee</b> - Quick, friendly micro-donations<br>
            <a href="https://buymeacoffee.com/dhughes428">https://buymeacoffee.com/dhughes428</a></p>

            <p><b>Ko-fi</b> - One-time tips or monthly memberships<br>
            <a href="https://ko-fi.com/dhughes428">https://ko-fi.com/dhughes428</a></p>

            <p><b>GitHub Sponsors</b> - Support directly through GitHub<br>
            <a href="https://github.com/sponsors/CodeByDes">https://github.com/sponsors/CodeByDes</a></p>

            <p>Thank you for helping keep open-source software thriving.</p>
            """
        )
        layout.addWidget(browser)

        close_btn = QPushButton("Close")
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #2d2d44;
                color: #ffffff;
                border: none;
                border-radius: 8px;
                padding: 12px 20px;
                font-size: 14px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #3d3d5c;
            }
        """)
        close_btn.clicked.connect(dialog.accept)
        layout.addWidget(close_btn)

        dialog.exec_()

    # ==================== Sending Commands ====================

    def set_buttons_enabled(self, enabled: bool):
        """Enable or disable every remote button except Change Device."""
        buttons = self.findChildren(QPushButton)
        for btn in buttons:
            if btn != self.change_device_btn:
                btn.setEnabled(enabled)

    def send_command(self, command: str):
        """Dispatch a single remote command to the Roku."""
        if not self.roku:
            QMessageBox.warning(self, "Not Connected", "Please select a Roku device first.")
            return

        try:
            command_map = {
                'up': lambda: self.roku.up(),
                'down': lambda: self.roku.down(),
                'left': lambda: self.roku.left(),
                'right': lambda: self.roku.right(),
                'select': lambda: self.roku.select(),
                'home': lambda: self.roku.home(),
                'back': lambda: self.roku.back(),
                'play': lambda: self.roku.play(),
                'reverse': lambda: self.roku.reverse(),
                'forward': lambda: self.roku.forward(),
                'volume_up': lambda: self.roku.volume_up(),
                'volume_down': lambda: self.roku.volume_down(),
                'mute': lambda: self.roku.volume_mute(),
            }

            if command in command_map:
                command_map[command]()
                # Update status bar with last command
                self.statusBar().showMessage(command.capitalize())

        except Exception as e:
            QMessageBox.warning(
                self, "Command Error",
                f"Failed to send command '{command}':\n{str(e)}"
            )

    def _change_volume(self, direction: str):
        """Send volume_up or volume_down repeatedly based on the step setting."""
        if not self.roku:
            QMessageBox.warning(self, "Not Connected", "Please select a Roku device first.")
            return
        
        command = 'volume_up' if direction == 'up' else 'volume_down'
        for _ in range(self.volume_step):
            self.send_command(command)

    def _show_volume_menu(self, direction: str, pos):
        """Right-click menu: pick how many steps each volume press sends."""
        menu = QContextMenu(self)
        menu.setStyleSheet(self.theme_manager.get_full_stylesheet())
        
        steps = [1, 5, 10, 15, 20]
        for step in steps:
            action = menu.addAction(f"Increase/Decrease by {step}")
            if step == self.volume_step:
                action.setText(f"✓ {step} (current)")
            action.triggered.connect(lambda checked, s=step: self._set_volume_step(s))
        
        menu.exec_(self.sender().mapToGlobal(pos))

    def _set_volume_step(self, step: int):
        """Update and persist the volume increment."""
        self.volume_step = step
        self.config.set_volume_step(step)
        self.statusBar().showMessage(f"Volume step: {step}")

    def send_text(self):
        """Send each character of the text input as a literal keystroke to the Roku."""
        if not self.roku:
            QMessageBox.warning(self, "Not Connected", "Please select a Roku device first.")
            return

        text = self.text_input.text()
        if not text:
            return

        try:
            for char in text:
                self.roku.literal(char)

            self.text_input.clear()
            # Restore connection status message
            self.statusBar().showMessage(self.connection_status)

        except Exception as e:
            QMessageBox.warning(
                self, "Text Send Error",
                f"Failed to send text:\n{str(e)}"
            )

    def keyPressEvent(self, event):
        """Map physical key presses to Roku commands, with hold-repeat support."""
        key = event.key()
        key_text = event.text()
        
        bindings = self.config.get_key_bindings()
        
        # Check all bindings
        for action, keys in bindings.items():
            for k in keys:
                # Handle special keys
                if k == "Return" and key == Qt.Key_Return:
                    self._start_key_repeat('select')
                    return
                elif k == "Space" and key == Qt.Key_Space:
                    self._start_key_repeat('select')
                    return
                elif k == "Up" and key == Qt.Key_Up:
                    self._start_key_repeat('up')
                    return
                elif k == "Down" and key == Qt.Key_Down:
                    self._start_key_repeat('down')
                    return
                elif k == "Left" and key == Qt.Key_Left:
                    self._start_key_repeat('left')
                    return
                elif k == "Right" and key == Qt.Key_Right:
                    self._start_key_repeat('right')
                    return
                elif k == "Home" and key == Qt.Key_Home:
                    self.send_command('home')
                    return
                elif k == "Backspace" and key == Qt.Key_Backspace:
                    self._start_key_repeat('back')
                    return
                elif k == "Plus" and key == Qt.Key_Plus:
                    self._start_key_repeat('volume_up')
                    return
                elif k == "Minus" and key == Qt.Key_Minus:
                    self._start_key_repeat('volume_down')
                    return
                elif key_text.upper() == k.upper():
                    self.send_command(action)
                    return
        
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        """Cancel key repeat when the user releases the key."""
        self._stop_key_repeat()
        super().keyReleaseEvent(event)

    def _start_key_repeat(self, command: str):
        """Send the command once, then start a timer to keep sending it."""
        self._stop_key_repeat()
        self.send_command(command)

        self.key_repeat_command = command
        self.key_repeat_timer = QTimer()
        self.key_repeat_timer.timeout.connect(lambda: self.send_command(command))
        self.key_repeat_timer.start(self.config.get_button_repeat_interval())

    def _stop_key_repeat(self):
        """Kill the repeat timer and clear state."""
        if self.key_repeat_timer:
            self.key_repeat_timer.stop()
            self.key_repeat_timer.deleteLater()
            self.key_repeat_timer = None
        self.key_repeat_command = None

    def closeEvent(self, event):
        """Close the compact window too, then let the app exit."""
        if self.compact_window:
            self.compact_window.close()
        event.accept()


# =============================================================================
# ENTRY POINT
# =============================================================================

def main():
    """Boot up PyQt and show the main window."""
    app = QApplication(sys.argv)
    app.setApplicationName("Roku Remote")
    app.setOrganizationName("RokuRemote")

    font = QFont("Segoe UI", 10)
    app.setFont(font)

    window = RokuRemoteWindow()
    window.show()

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
