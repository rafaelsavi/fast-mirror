import contextlib
import ctypes
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox

import pystray
from PIL import Image

from gui.icons import apply_window_icon, conceal_window, get_app_icon_path, reveal_window
from utils.logger import is_test_or_agent_mode, logger
from utils.single_instance import release_single_instance

# Win32 Shell_NotifyIcon balloon / toast click notification code (WM_USER + 5 = 0x0405)
NIN_BALLOONUSERCLICK = 0x0405
NIN_POPUPOPEN = 0x0406


def _create_win32_tray_icon(
    name: str,
    icon: Image.Image,
    title: str,
    menu: pystray.Menu,
    on_notification_click: Callable[[], None] | None = None,
) -> pystray.Icon:
    """Create a pystray Icon that also handles Windows toast/balloon click events (NIN_BALLOONUSERCLICK)."""
    base_cls = pystray.Icon

    class _ClickableTrayIcon(base_cls):  # type: ignore[valid-type, misc]
        def _on_notify(self, wparam, lparam):
            # Extract low word in case NOTIFYICON_VERSION_4 packs icon ID in high word
            event_code = lparam & 0xFFFF if isinstance(lparam, int) else lparam
            if lparam == NIN_BALLOONUSERCLICK or event_code == NIN_BALLOONUSERCLICK:
                if on_notification_click is not None:
                    on_notification_click()
                else:
                    self()
                return
            super()._on_notify(wparam, lparam)

    return _ClickableTrayIcon(name, icon, title, menu)


class TrayableTk(tk.Tk):
    """Tkinter root window with modern cross-platform system tray integration via pystray."""

    def __init__(self):
        # Enable System DPI awareness on Windows to prevent DWM bitmap scaling blur
        if hasattr(ctypes, 'windll'):
            with contextlib.suppress(Exception):
                # DPI_AWARENESS_CONTEXT_SYSTEM_AWARE = -2
                if hasattr(ctypes.windll, 'user32') and hasattr(ctypes.windll.user32, 'SetProcessDpiAwarenessContext'):
                    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-2))
                elif hasattr(ctypes.windll, 'shcore') and hasattr(ctypes.windll.shcore, 'SetProcessDpiAwareness'):
                    ctypes.windll.shcore.SetProcessDpiAwareness(1)

        super().__init__()
        conceal_window(self)
        apply_window_icon(self)
        self._tray_icon: pystray.Icon | None = None
        self._is_closing = False
        self._on_sync_now: Callable[[], None] | None = None
        self._on_quick_compare: Callable[[], None] | None = None
        self._on_stop_operation: Callable[[], None] | None = None
        self._on_open_report: Callable[[], None] | None = None
        self._is_running_check: Callable[[], bool] | None = None
        self._on_exit_check: Callable[[], bool] | None = None
        self._on_notification_click: Callable[[], None] | None = None
        self._on_help: Callable[[], None] | None = None
        self._on_check_updates: Callable[[], None] | None = None

        self.add_system_tray_icon()
        self.protocol('WM_DELETE_WINDOW', self.on_closing)
        self.bind('<Unmap>', self.on_minimizing)

    def set_tray_callbacks(
        self,
        on_sync_now: Callable[[], None] | None = None,
        on_quick_compare: Callable[[], None] | None = None,
        on_stop_operation: Callable[[], None] | None = None,
        on_open_report: Callable[[], None] | None = None,
        is_running: Callable[[], bool] | None = None,
        on_exit_check: Callable[[], bool] | None = None,
        on_notification_click: Callable[[], None] | None = None,
        on_help: Callable[[], None] | None = None,
        on_check_updates: Callable[[], None] | None = None,
    ):
        """Register callbacks for quick actions triggered from the system tray menu and exit verification."""
        self._on_sync_now = on_sync_now
        self._on_quick_compare = on_quick_compare
        self._on_stop_operation = on_stop_operation
        self._on_open_report = on_open_report
        self._is_running_check = is_running
        self._on_exit_check = on_exit_check
        self._on_notification_click = on_notification_click
        self._on_help = on_help
        self._on_check_updates = on_check_updates
        self._update_tray_menu()

    def set_exit_check(self, on_exit_check: Callable[[], bool] | None):
        """Register callback invoked before application finalization/exit."""
        self._on_exit_check = on_exit_check

    # Alias for flexibility
    set_tray_actions = set_tray_callbacks

    def update_tray_tooltip(self, text: str):
        """Update the tooltip text displayed when hovering over the tray icon."""
        if self._tray_icon is not None:
            # Win32 NOTIFYICONDATA szTip limit is 128 characters including null terminator
            safe_text = text[:127] if len(text) > 127 else text
            with contextlib.suppress(Exception):
                self._tray_icon.title = safe_text

    def notify(
        self,
        message: str,
        title: str | None = None,
        on_click: Callable[[], None] | None = None,
    ):
        """Display a system notification balloon/toast from the system tray icon."""
        if on_click is not None:
            self._on_notification_click = on_click
        if self._tray_icon is not None:
            with contextlib.suppress(Exception):
                self._tray_icon.notify(message=message, title=title or 'FastMirror')

    def _handle_notification_click(self):
        """Handle user clicking on the Windows toast/balloon notification."""
        callback = self._on_notification_click
        self.after(0, lambda: self._execute_notification_click(callback))

    def _execute_notification_click(self, callback: Callable[[], None] | None = None):
        self._restore_window()
        if callback is not None:
            with contextlib.suppress(Exception):
                callback()

    def _is_operation_running(self, item=None) -> bool:
        if self._is_running_check is not None:
            try:
                return self._is_running_check()
            except Exception:
                return False
        return False

    def _is_idle(self, item=None) -> bool:
        return not self._is_operation_running(item)

    def _dispatch_action(self, callback: Callable[[], None] | None):
        if callback is not None:
            self.after(0, callback)

    def _build_tray_menu(self) -> pystray.Menu:
        """Construct the contextual menu for the tray icon with dynamic item state."""
        items: list[pystray.MenuItem] = [
            pystray.MenuItem('Show Window', lambda icon, item: self.show_window(), default=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                'Sync Now',
                lambda icon, item: self._dispatch_action(self._on_sync_now),
                enabled=lambda item: self._on_sync_now is not None and self._is_idle(item),
            ),
            pystray.MenuItem(
                'Quick Compare',
                lambda icon, item: self._dispatch_action(self._on_quick_compare),
                enabled=lambda item: self._on_quick_compare is not None and self._is_idle(item),
            ),
            pystray.MenuItem(
                'Stop Operation',
                lambda icon, item: self._dispatch_action(self._on_stop_operation),
                enabled=lambda item: self._on_stop_operation is not None and self._is_operation_running(item),
            ),
            pystray.MenuItem(
                'Open Last Report',
                lambda icon, item: self._dispatch_action(self._on_open_report),
                enabled=lambda item: self._on_open_report is not None,
            ),
        ]
        if self._on_help is not None:
            items.append(
                pystray.MenuItem(
                    'Help & Shortcuts (F1)',
                    lambda icon, item: self._dispatch_action(self._on_help),
                )
            )
        if self._on_check_updates is not None:
            items.append(
                pystray.MenuItem(
                    'Check for Updates...',
                    lambda icon, item: self._dispatch_action(self._on_check_updates),
                )
            )
        items.extend(
            [
                pystray.Menu.SEPARATOR,
                pystray.MenuItem('Quit', lambda icon, item: self.after(0, self.finalize_quit)),
            ]
        )
        return pystray.Menu(*items)

    def _update_tray_menu(self):
        """Update live tray icon menu descriptors."""
        if self._tray_icon is not None:
            with contextlib.suppress(Exception):
                self._tray_icon.menu = self._build_tray_menu()
                self._tray_icon.update_menu()

    def on_minimizing(self, event):
        """Minimize window to system tray when the user minimizes the root window."""
        if event.widget == self and self._tray_icon and not self._is_closing and self.state() == 'iconic':
            self.withdraw()

    def show_window(self):
        """Restore root window to the foreground."""
        self.after(0, self._restore_window)

    def _restore_window(self):
        with contextlib.suppress(Exception):
            if self.state() == 'iconic':
                self.state('normal')
        reveal_window(self)
        self.lift()
        with contextlib.suppress(Exception):
            if hasattr(ctypes, 'windll') and hasattr(ctypes.windll, 'user32'):
                hwnd = self.winfo_id()
                top_hwnd = ctypes.windll.user32.GetAncestor(hwnd, 2) or hwnd
                ctypes.windll.user32.ShowWindow(top_hwnd, 9)  # SW_RESTORE
                ctypes.windll.user32.SetForegroundWindow(top_hwnd)
        with contextlib.suppress(Exception):
            self.focus_force()

    def destroy(self):
        self._is_closing = True
        if self._tray_icon is not None:
            with contextlib.suppress(Exception):
                self._tray_icon.stop()
            self._tray_icon = None
        release_single_instance()
        super().destroy()

    def finalize_quit(self, force: bool = False):
        if not force and self._is_operation_running():
            with contextlib.suppress(Exception):
                self.deiconify()
                self.lift()
            confirm_stop = messagebox.askyesno(
                'Operation in Progress',
                'A backup or comparison operation is currently running.\n\n'
                'Are you sure you want to stop it and quit FastMirror?',
                parent=self,
            )
            if not confirm_stop:
                return
            if self._on_stop_operation is not None:
                with contextlib.suppress(Exception):
                    self._on_stop_operation()

        if not force and self._on_exit_check is not None:
            try:
                can_exit = self._on_exit_check()
            except Exception as e:
                logger.error(f'Error during exit confirmation check: {e}')
                can_exit = True
            if not can_exit:
                return
        self._is_closing = True
        if self._tray_icon is not None:
            with contextlib.suppress(Exception):
                self._tray_icon.stop()
            self._tray_icon = None
        release_single_instance()
        with contextlib.suppress(Exception):
            self.destroy()

    def on_closing(self):
        if not self._tray_icon:
            self.finalize_quit()
            return
        choice = messagebox.askyesnocancel(
            'Close FastMirror',
            'Do you want to minimize FastMirror to the system tray so scheduled backups continue running?\n\n'
            '• Yes: Minimize to System Tray\n'
            '• No: Quit FastMirror completely\n'
            '• Cancel: Keep window open',
            parent=self,
        )
        if choice is True:
            self.withdraw()
        elif choice is False:
            self.finalize_quit()
        else:
            return

    def add_system_tray_icon(self):
        if is_test_or_agent_mode():
            return
        try:
            icon_path = get_app_icon_path()
            if not icon_path:
                return

            image = Image.open(icon_path)
            menu = self._build_tray_menu()
            self._tray_icon = _create_win32_tray_icon(
                'fast_mirror',
                image,
                'FastMirror',
                menu,
                on_notification_click=self._handle_notification_click,
            )
            self._tray_icon.run_detached()
        except Exception as e:
            logger.warning(f'Could not initialize system tray icon. Exception: {e}')
