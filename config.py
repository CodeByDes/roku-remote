"""
Settings persistence for Roku Remote.

Keeps user preferences, device history, macros, and key bindings in a JSON file
so they survive between launches.
"""

import json
from pathlib import Path
from typing import Dict, List, Any, Optional
from datetime import datetime


class Config:
    """Reads, writes, and caches application settings backed by a JSON file."""

    DEFAULT_CONFIG = {
        "theme": "dark",
        "window_size": {"width": 550, "height": 950},
        "compact_mode_size": {"width": 320, "height": 450},
        "last_device": None,
        "device_history": [],
        "search_history": [],
        "volume_step": 1,
        "roku_dev_password": "",  # Developer mode password for screenshots
        "key_bindings": {
            "up": ["Up", "W"],
            "down": ["Down", "S"],
            "left": ["Left", "A"],
            "right": ["Right", "D"],
            "select": ["Return", "Space", "Enter"],
            "home": ["Home", "H"],
            "back": ["Backspace", "B"],
            "play": ["P"],
            "reverse": ["R"],
            "forward": ["F"],
            "volume_up": ["Plus", "="],
            "volume_down": ["Minus", "-"],
            "mute": ["M"]
        },
        "macros": [],
        "auto_reconnect": True,
        "button_repeat_delay": 300,  # ms before repeat starts
        "button_repeat_interval": 100,  # ms between repeats
        "screenshot_directory": None
    }

    def __init__(self, config_file: str = "roku_remote_config.json"):
        self.config_file = Path(config_file)
        self.config = self.DEFAULT_CONFIG.copy()
        self.load()

    def load(self):
        """Pull saved settings from disk, silently ignoring a missing file."""
        if self.config_file.exists():
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    saved_config = json.load(f)
                    self.config.update(saved_config)
            except (json.JSONDecodeError, IOError) as e:
                print(f"Error loading config: {e}")

    def save(self):
        """Write current settings to the JSON config file."""
        try:
            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(self.config, f, indent=2, default=str)
        except IOError as e:
            print(f"Error saving config: {e}")

    def get(self, key: str, default: Any = None) -> Any:
        """Look up a setting, returning the fallback if it hasn't been set."""
        return self.config.get(key, default)

    def set(self, key: str, value: Any):
        """Update a setting and immediately persist it."""
        self.config[key] = value
        self.save()

    # -- Device History --

    def add_device_to_history(self, device: Dict[str, Any]):
        """Add a device to the recent list, keeping only the 5 most recent."""
        history = self.config.get("device_history", [])
        # Deduplicate — move the device to the front
        history = [d for d in history if d.get("host") != device.get("host")]
        device["last_used"] = datetime.now().isoformat()
        history.insert(0, device)
        self.config["device_history"] = history[:5]
        self.config["last_device"] = device
        self.save()

    def get_last_device(self) -> Optional[Dict[str, Any]]:
        """Return the most recently used device."""
        return self.config.get("last_device")

    def get_device_history(self) -> List[Dict[str, Any]]:
        """Return the full device history list."""
        return self.config.get("device_history", [])

    # -- Search History --

    def add_to_search_history(self, text: str, max_items: int = 20):
        """Pin a search term to the front of the history (deduplicates)."""
        if not text.strip():
            return
        history = self.config.get("search_history", [])
        history = [h for h in history if h != text]
        history.insert(0, text)
        self.config["search_history"] = history[:max_items]
        self.save()

    def get_search_history(self) -> List[str]:
        """Return the search history."""
        return self.config.get("search_history", [])

    def clear_search_history(self):
        """Wipe the search history clean."""
        self.config["search_history"] = []
        self.save()

    # -- Macros --

    def get_macros(self) -> List[Dict[str, Any]]:
        """Return all saved macros."""
        return self.config.get("macros", [])

    def save_macro(self, macro: Dict[str, Any]):
        """Upsert a macro — replaces an existing one with the same name, or appends."""
        macros = self.config.get("macros", [])
        for i, m in enumerate(macros):
            if m.get("name") == macro.get("name"):
                macros[i] = macro
                break
        else:
            macros.append(macro)
        self.config["macros"] = macros
        self.save()

    def delete_macro(self, name: str):
        """Remove a macro by name."""
        macros = self.config.get("macros", [])
        self.config["macros"] = [m for m in macros if m.get("name") != name]
        self.save()

    # -- Key Bindings --

    def get_key_bindings(self) -> Dict[str, List[str]]:
        """Return the full key bindings map."""
        return self.config.get("key_bindings", {})

    def set_key_binding(self, action: str, keys: List[str]):
        """Update the keys that trigger a given action and save."""
        bindings = self.config.get("key_bindings", {})
        bindings[action] = keys
        self.config["key_bindings"] = bindings
        self.save()

    # -- Theme --

    def get_theme(self) -> str:
        """Return the active theme name."""
        return self.config.get("theme", "dark")

    def set_theme(self, theme: str):
        """Switch to a new theme and persist the choice."""
        self.config["theme"] = theme
        self.save()

    # -- General Settings --

    def get_auto_reconnect(self) -> bool:
        """Whether to auto-connect to the last device on startup."""
        return self.config.get("auto_reconnect", True)

    def set_auto_reconnect(self, value: bool):
        """Toggle auto-reconnect and save."""
        self.config["auto_reconnect"] = value
        self.save()

    def get_volume_step(self) -> int:
        """How many volume increments each press sends."""
        return self.config.get("volume_step", 1)

    def set_volume_step(self, value: int):
        """Change the volume step and persist."""
        self.config["volume_step"] = value
        self.save()

    def get_button_repeat_delay(self) -> int:
        """How long (ms) to hold a key before it starts repeating."""
        return self.config.get("button_repeat_delay", 300)

    def get_button_repeat_interval(self) -> int:
        """How many ms between each repeated keystroke."""
        return self.config.get("button_repeat_interval", 100)

    def get_screenshot_directory(self) -> Path:
        """Where screenshots land — defaults to ~/Pictures/Roku Screenshots."""
        path = self.config.get("screenshot_directory")
        if path:
            return Path(path)
        return Path.home() / "Pictures" / "Roku Screenshots"

    def set_screenshot_directory(self, path: str):
        """Point screenshots at a new folder and create it if needed."""
        self.config["screenshot_directory"] = path
        self.save()
        Path(path).mkdir(parents=True, exist_ok=True)

    def get_roku_dev_password(self) -> str:
        """Return the stored developer password (empty string if none)."""
        return self.config.get("roku_dev_password", "")

    def set_roku_dev_password(self, password: str):
        """Persist the developer password."""
        self.config["roku_dev_password"] = password
        self.save()

    def has_roku_dev_password(self) -> bool:
        """True if a developer password has been saved."""
        return bool(self.config.get("roku_dev_password", ""))
