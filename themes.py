"""
Theme definitions for Roku Remote.

Each theme is a named palette of colors that gets compiled into a full
Qt stylesheet.  Swap themes at runtime via the View → Theme menu.
"""

from typing import Dict
from config import Config


class Theme:
    """A color palette that knows how to render itself as a Qt stylesheet."""

    def __init__(self, name: str, colors: Dict[str, str]):
        self.name = name
        self.colors = colors

    def get_style_sheet(self) -> str:
        """Build the complete stylesheet string for every widget type."""
        c = self.colors
        return f"""
            QMainWindow {{
                background-color: {c['bg_primary']};
            }}
            QWidget {{
                background-color: {c['bg_primary']};
                color: {c['text_primary']};
                font-family: "Segoe UI", Arial, sans-serif;
            }}
            QLabel {{
                color: {c['text_primary']};
            }}
            QLineEdit {{
                background-color: {c['bg_secondary']};
                color: {c['text_primary']};
                border: 2px solid {c['bg_tertiary']};
                border-radius: 8px;
                padding: 10px 15px;
                font-size: 14px;
            }}
            QLineEdit:focus {{
                border-color: {c['accent']};
            }}
            QPushButton {{
                background-color: {c['button_bg']};
                color: {c['text_primary']};
                border: none;
                border-radius: 8px;
                padding: 12px 20px;
                font-size: 14px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {c['button_hover']};
            }}
            QPushButton:pressed {{
                background-color: {c['accent']};
            }}
            QPushButton:disabled {{
                background-color: {c['bg_tertiary']};
                color: {c['text_secondary']};
            }}
            QGroupBox {{
                font-weight: bold;
                font-size: 14px;
                color: {c['text_primary']};
                border: 2px solid {c['bg_tertiary']};
                border-radius: 10px;
                margin-top: 12px;
                padding-top: 12px;
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 15px;
                padding: 0 10px;
                color: {c['accent']};
            }}
            QMenu {{
                background-color: {c['bg_secondary']};
                color: {c['text_primary']};
                border: 2px solid {c['bg_tertiary']};
                border-radius: 8px;
                padding: 5px;
            }}
            QMenu::item {{
                padding: 8px 20px;
                border-radius: 4px;
            }}
            QMenu::item:selected {{
                background-color: {c['button_hover']};
            }}
            QMenu::separator {{
                height: 1px;
                background-color: {c['bg_tertiary']};
                margin: 5px 10px;
            }}
            QListWidget {{
                background-color: {c['bg_secondary']};
                color: {c['text_primary']};
                border: 2px solid {c['bg_tertiary']};
                border-radius: 8px;
                padding: 10px;
            }}
            QListWidget::item {{
                padding: 10px;
                border-radius: 5px;
            }}
            QListWidget::item:selected {{
                background-color: {c['accent']};
            }}
            QListWidget::item:hover {{
                background-color: {c['button_hover']};
            }}
            QScrollBar:vertical {{
                background-color: {c['bg_secondary']};
                width: 12px;
                border-radius: 6px;
            }}
            QScrollBar::handle:vertical {{
                background-color: {c['bg_tertiary']};
                border-radius: 6px;
                min-height: 30px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0px;
            }}
            QDialog {{
                background-color: {c['bg_primary']};
            }}
            QComboBox {{
                background-color: {c['bg_secondary']};
                color: {c['text_primary']};
                border: 2px solid {c['bg_tertiary']};
                border-radius: 8px;
                padding: 8px 15px;
            }}
            QComboBox::drop-down {{
                border: none;
                padding-right: 10px;
            }}
            QComboBox QAbstractItemView {{
                background-color: {c['bg_secondary']};
                color: {c['text_primary']};
                border: 2px solid {c['bg_tertiary']};
                selection-background-color: {c['accent']};
            }}
            QTableWidget {{
                background-color: {c['bg_secondary']};
                color: {c['text_primary']};
                border: 2px solid {c['bg_tertiary']};
                border-radius: 8px;
                gridline-color: {c['bg_tertiary']};
            }}
            QTableWidget::item {{
                padding: 8px;
            }}
            QTableWidget::item:selected {{
                background-color: {c['accent']};
            }}
            QHeaderView::section {{
                background-color: {c['bg_tertiary']};
                color: {c['text_primary']};
                padding: 8px;
                border: none;
                font-weight: bold;
            }}
            QTextEdit {{
                background-color: {c['bg_secondary']};
                color: {c['text_primary']};
                border: 2px solid {c['bg_tertiary']};
                border-radius: 8px;
                padding: 10px;
            }}
            QProgressBar {{
                background-color: {c['bg_tertiary']};
                border-radius: 5px;
                text-align: center;
            }}
            QProgressBar::chunk {{
                background-color: {c['accent']};
                border-radius: 5px;
            }}
            QMessageBox {{
                background-color: {c['bg_primary']};
            }}
        """

    def get_dpad_style(self) -> str:
        """Stylesheet for the directional arrow buttons."""
        c = self.colors
        return f"""
            QPushButton {{
                background-color: {c['button_bg']};
                color: {c['text_primary']};
                border: none;
                border-radius: 35px;
                font-size: 18px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {c['button_hover']};
            }}
            QPushButton:pressed {{
                background-color: {c['accent']};
            }}
        """

    def get_ok_button_style(self) -> str:
        """Stylesheet for the centered OK button (accent-colored)."""
        c = self.colors
        return f"""
            QPushButton {{
                background-color: {c['accent']};
                color: {c['text_primary']};
                border: none;
                border-radius: 40px;
                font-size: 16px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {c['accent_hover']};
            }}
            QPushButton:pressed {{
                background-color: {c['accent_pressed']};
            }}
        """

    def get_action_button_style(self) -> str:
        """Stylesheet for Home / Back / Options buttons."""
        c = self.colors
        return f"""
            QPushButton {{
                background-color: {c['bg_tertiary']};
                color: {c['text_primary']};
                border: none;
                border-radius: 10px;
                padding: 15px 25px;
                font-size: 13px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {c['button_hover']};
            }}
            QPushButton:pressed {{
                background-color: {c['accent']};
            }}
        """

    def get_volume_button_style(self) -> str:
        """Stylesheet for volume buttons (green press feedback)."""
        c = self.colors
        return f"""
            QPushButton {{
                background-color: {c['bg_tertiary']};
                color: {c['text_primary']};
                border: none;
                border-radius: 8px;
                padding: 12px 18px;
                font-size: 14px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {c['button_hover']};
            }}
            QPushButton:pressed {{
                background-color: {c['success']};
            }}
        """

    def get_success_button_style(self) -> str:
        """Stylesheet for emphasis / success-colored buttons."""
        c = self.colors
        return f"""
            QPushButton {{
                background-color: {c['success']};
                color: {c['bg_primary']};
                border: none;
                border-radius: 8px;
                padding: 12px 18px;
                font-size: 14px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {c['success_hover']};
            }}
            QPushButton:pressed {{
                background-color: {c['success_pressed']};
            }}
        """


# ---------------------------------------------------------------------------
# Built-in themes — each one maps a semantic color name to a hex value.
# ---------------------------------------------------------------------------

THEMES = {
    "dark": Theme("dark", {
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
    }),

    "light": Theme("light", {
        "bg_primary": "#f5f5f5",
        "bg_secondary": "#ffffff",
        "bg_tertiary": "#e0e0e0",
        "accent": "#2196F3",
        "accent_hover": "#42A5F5",
        "accent_pressed": "#1976D2",
        "text_primary": "#212121",
        "text_secondary": "#757575",
        "button_bg": "#e0e0e0",
        "button_hover": "#d0d0d0",
        "success": "#4CAF50",
        "success_hover": "#66BB6A",
        "success_pressed": "#388E3C",
    }),

    "neon": Theme("neon", {
        "bg_primary": "#0a0a0f",
        "bg_secondary": "#12121a",
        "bg_tertiary": "#1a1a2e",
        "accent": "#00ff88",
        "accent_hover": "#00ffaa",
        "accent_pressed": "#00cc66",
        "text_primary": "#ffffff",
        "text_secondary": "#888888",
        "button_bg": "#1a1a2e",
        "button_hover": "#2a2a3e",
        "success": "#ff00ff",
        "success_hover": "#ff33ff",
        "success_pressed": "#cc00cc",
    }),

    "high_contrast": Theme("high_contrast", {
        "bg_primary": "#000000",
        "bg_secondary": "#1a1a1a",
        "bg_tertiary": "#333333",
        "accent": "#ffff00",
        "accent_hover": "#ffffff",
        "accent_pressed": "#cccc00",
        "text_primary": "#ffffff",
        "text_secondary": "#cccccc",
        "button_bg": "#333333",
        "button_hover": "#444444",
        "success": "#00ff00",
        "success_hover": "#33ff33",
        "success_pressed": "#00cc00",
    }),

    "ocean": Theme("ocean", {
        "bg_primary": "#0d1b2a",
        "bg_secondary": "#1b263b",
        "bg_tertiary": "#415a77",
        "accent": "#00b4d8",
        "accent_hover": "#0096c7",
        "accent_pressed": "#0077b6",
        "text_primary": "#e0e1dd",
        "text_secondary": "#a0a0a0",
        "button_bg": "#1b263b",
        "button_hover": "#2d3f5a",
        "success": "#90e0ef",
        "success_hover": "#ade8f4",
        "success_pressed": "#77c9d6",
    }),

    "sunset": Theme("sunset", {
        "bg_primary": "#2d132c",
        "bg_secondary": "#401f41",
        "bg_tertiary": "#5c2a5c",
        "accent": "#f72585",
        "accent_hover": "#ff4d94",
        "accent_pressed": "#d41f72",
        "text_primary": "#ffffff",
        "text_secondary": "#c0c0c0",
        "button_bg": "#401f41",
        "button_hover": "#5a2f5a",
        "success": "#fee440",
        "success_hover": "#ffee66",
        "success_pressed": "#ddc420",
    }),
}


class ThemeManager:
    """Handles theme selection and stylesheet generation."""

    def __init__(self, config: Config):
        self.config = config
        self.current_theme: Theme = THEMES.get(config.get_theme(), THEMES["dark"])

    def get_theme(self, name: str) -> Theme:
        """Look up a theme by name, falling back to dark."""
        return THEMES.get(name, THEMES["dark"])

    def get_current_theme(self) -> Theme:
        """Return the currently active theme."""
        return self.current_theme

    def set_theme(self, name: str):
        """Switch to a new theme and persist the choice in config."""
        if name in THEMES:
            self.current_theme = THEMES[name]
            self.config.set_theme(name)

    def get_theme_names(self) -> list:
        """Return all available theme names."""
        return list(THEMES.keys())

    def get_full_stylesheet(self) -> str:
        """Render the current theme into a complete Qt stylesheet string."""
        return self.current_theme.get_style_sheet()
