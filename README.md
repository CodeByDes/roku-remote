# 📺 Roku Remote

A polished, feature-rich remote control application for Roku streaming devices — built with Python and PyQt5.

![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)
![PyQt5](https://img.shields.io/badge/PyQt5-5.15+-green.svg)
![License](https://img.shields.io/badge/License-MIT-yellow.svg)

---

## ✨ Features

### Core Remote Control
- **D-Pad Navigation** — Directional controls with smooth animated feedback
- **Media Controls** — Play/Pause, Rewind, Fast Forward
- **Volume Control** — Up, Down, Mute with configurable step increments (right-click for options)
- **Text Input** — Type directly into Roku search fields

### Device Management
- **Auto-Discovery** — Finds Roku devices on your local network automatically
- **Multi-Device Support** — Switch between multiple Roku devices instantly
- **Auto-Reconnect** — Reconnects to your last-used device on startup
- **Device History** — Quick access to your 5 most recently used devices

### 🎨 Visual Themes
| Theme | Description |
|-------|-------------|
| **Dark** | Deep navy — the default, easy on the eyes |
| **Light** | Clean and bright |
| **Neon** | Futuristic green-on-black |
| **High Contrast** | Yellow-on-black for maximum visibility |
| **Ocean** | Calm blue tones |
| **Sunset** | Warm pink and purple hues |

### Advanced Tools
- **🎬 Macro System** — Record and replay command sequences (e.g., *Home → Wait → Down → Down → OK* to launch your favorite app in one click)
- **📱 App Browser** — View every installed channel and launch directly
- **📸 Screenshot Viewer** — Capture, preview, and save screenshots from your Roku (requires Developer Mode)
- **📱 Compact Mode** — Floating mini remote that stays on top of other windows

### Quality of Life
- **Button Repeat** — Hold arrow or volume keys for continuous repeated commands
- **Animated Buttons** — Subtle opacity fade on press for tactile feedback
- **Full Keyboard Control** — WASD or arrow keys, plus customizable key bindings
- **Live Status Bar** — See every command confirmation in real time

---

## 📸 Screenshots

| Dark Theme | Compact Mode |
|------------|-------------|
| [<img src="https://i.imgur.com/yYLeFpM.png" width="300">](https://i.imgur.com/yYLeFpM.png) | [<img src="https://i.imgur.com/qQObj03.png" width="300">](https://i.imgur.com/qQObj03.png) |

| App Browser | Macro Editor |
|-------------|-------------|
| [<img src="https://i.imgur.com/lh2IwFY.png" width="300">](https://i.imgur.com/lh2IwFY.png) | [<img src="https://i.imgur.com/yNL3ndk.png" width="300">](https://i.imgur.com/yNL3ndk.png) |

---

## 🚀 Quick Start

### Prerequisites

- **Python 3.8** or higher
- **Windows 10/11**, **macOS**, or **Linux**
- A **Roku device** on the same network as your computer

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

Or install individually:

```bash
pip install python-roku PyQt5 requests
```

### 2. Run

```bash
python roku_remote.py
```

That's it — the app will discover your Roku automatically.

---

## 📖 Usage

### First Launch
The app scans your network for Roku devices automatically. Pick yours from the list and you're ready to go.

### Keyboard Shortcuts

| Action | Keys |
|--------|------|
| **Navigate** | Arrow keys or WASD |
| **Select / OK** | Enter or Space |
| **Home** | Home or H |
| **Back** | Backspace or B |
| **Play/Pause** | P |
| **Rewind** | R |
| **Fast Forward** | F |
| **Volume Up** | + or = |
| **Volume Down** | - |
| **Mute** | M |
| **Compact Mode** | Ctrl+M |
| **Shortcuts Reference** | F1 |
| **Quit** | Ctrl+Q |

> Key bindings are fully customizable — check **Settings → Key Bindings**.

### 📸 Enabling Screenshots

Screenshots require **Developer Mode** on your Roku:

1. On your Roku remote, press: **Home × 3, Up × 2, Right, Left, Right, Left, Right**
2. Select **"Enable installer and restart"** and accept the license
3. Set a password when prompted (remember it!)
4. In this app: **Settings → Set Developer Password** → enter your password
5. Go to **Tools → Screenshot Viewer** and capture

> **Note:** Not all Roku models support screenshots. Older devices may not have this capability.

### 🎬 Creating a Macro

1. **Tools → Macros → Create New Macro**
2. Name your macro (e.g., *"Open Netflix"*)
3. Click buttons to build your command sequence
4. Add delays (in milliseconds) between steps where needed
5. Hit **Save Macro** — it'll appear in the Run menu

**Example — Open Netflix from the Home screen:**
```
1. Home
2. Wait 500ms
3. Down
4. Wait 200ms
5. Down
6. Wait 200ms
7. Select (OK)
```

### 🔊 Volume Step Control

Right-click any **volume button** to change how many steps each press sends (1, 5, 10, 15, or 20). The setting persists across sessions.

---

## 📁 Project Structure

```
roku-remote/
├── roku_remote.py       # Main application — UI, logic, and all dialogs
├── config.py            # Persistent JSON settings (preferences, macros, history)
├── themes.py            # Theme palettes and stylesheet generation
├── requirements.txt     # Python dependencies
├── LICENSE              # MIT License
└── README.md            # You are here
```

**Runtime files** (generated automatically, not tracked in git):
- `roku_remote_config.json` — Your saved preferences
- `__pycache__/` — Python bytecode cache

---

## 🔧 Troubleshooting

### Device Not Found
- Confirm your Roku is powered on and connected to the **same network**
- Try entering the IP manually (find it in Roku **Settings → Network → About**)
- Check your firewall isn't blocking port **8060**

### `python-roku` Import Error
```bash
pip install --upgrade python-roku
```

### PyQt5 Import Error
```bash
pip install --upgrade PyQt5
```

### Screenshots Not Working
1. Verify Developer Mode is active on your Roku
2. Confirm the password in **Settings → Set Developer Password** is correct
3. Some older Roku models simply don't support screenshots

### Commands Not Sending
- Make sure you're connected to a device (check the status bar)
- Try **File → Select Device** and reconnect

---

## ⚠️ Known Issues

- **Screenshot support** varies by Roku model and firmware version
- **Auto-discovery** may not work on networks with complex VLAN configurations — use manual IP entry as a workaround
- On **Linux**, PyQt5 may require additional system packages (`python3-pyqt5`)

---

## 🛠️ Development

### Running from Source

```bash
python roku_remote.py
```

### Architecture

| Module | Responsibility |
|--------|---------------|
| `roku_remote.py` | Main window, all dialogs, background workers, and command dispatch |
| `config.py` | JSON-backed settings persistence with history tracking |
| `themes.py` | Color palettes and Qt stylesheet compilation |

### Key Classes

| Class | Purpose |
|-------|---------|
| `RokuRemoteWindow` | Main application window |
| `DPadWidget` | Animated directional pad |
| `AnimatedButton` | Press-feedback button with opacity animation |
| `DeviceSelectionDialog` | Network discovery and manual IP entry |
| `AppBrowserDialog` | Installed channel list with launch buttons |
| `ScreenshotViewerDialog` | Authenticated screenshot capture |
| `MacroEditorDialog` | Command sequence builder with app-launch support |
| `MacroManagerDialog` | Edit or delete saved macros |
| `CompactModeWindow` | Floating mini remote |
| `ThemeManager` | Theme switching and stylesheet application |

### Adding a Custom Theme

Edit `themes.py`:

```python
THEMES["my_theme"] = Theme("my_theme", {
    "bg_primary": "#1a1a2e",
    "bg_secondary": "#16213e",
    "bg_tertiary": "#0f3460",
    "accent": "#e94560",
    "accent_hover": "#ff6b6b",
    "accent_pressed": "#c73e54",
    "text_primary": "#ffffff",
    "text_secondary": "#a0a0a0",
    "button_bg": "#2d2d44",
    "button_hover": "#3d3d5c",
    "success": "#4ecca3",
    "success_hover": "#6ee7b7",
    "success_pressed": "#3db892",
})
```

---

## 📄 License

This project is licensed under the **MIT License**. See the [LICENSE](LICENSE) file for details.

---

## 🙏 Credits & Acknowledgments

- **[python-roku](https://github.com/jcarbaugh/python-roku)** by Jeremy Carbaugh — the library that makes Roku communication possible
- **PyQt5** — Python bindings for the Qt framework
- **requests** — HTTP library for authenticated screenshot capture

**Special thanks** to the contributors of the python-roku library for enabling seamless Roku integration.

---

## 💜 Support the Project

If this app has been useful to you, consider supporting its continued development. Every contribution helps keep this project alive and growing.

| Platform | Link |
|----------|------|
| **PayPal** | [paypal.me/dhughes428](https://paypal.me/dhughes428) |
| **Buy Me a Coffee** | [buymeacoffee.com/dhughes428](https://buymeacoffee.com/dhughes428) |
| **Ko-fi** | [ko-fi.com/dhughes428](https://ko-fi.com/dhughes428) |
| **GitHub Sponsors** | [github.com/sponsors/CodeByDes](https://github.com/sponsors/CodeByDes) |

Thank you for helping keep open-source software thriving. 💛

---

**Built with ❤️ by [Desmond](https://github.com/CodeByDes)**
