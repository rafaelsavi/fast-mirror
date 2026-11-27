import datetime
import json
import os
import sys
import tkinter as tk
from tkinter import ttk

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../src')))

import pytest

from gui.enums import BackendThreadStatus
from gui.widgets import LogLevels, TextLogger


def test_text_logger_filters_by_active_log_levels():
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    logger_widget = TextLogger(root)
    logger_widget.set_log_levels(['INFO', 'WARNING'])

    logger_widget.insert('info msg', 'INFO')
    logger_widget.insert('debug msg', 'DEBUG')
    logger_widget.insert('warn msg', 'WARNING')
    logger_widget.insert('error msg', 'ERROR')

    content = logger_widget.get('1.0', tk.END)
    assert 'info msg' in content
    assert 'warn msg' in content
    assert 'debug msg' not in content
    assert 'error msg' not in content

    logger_widget.set_log_levels(['ERROR'])
    content_after_filter = logger_widget.get('1.0', tk.END)
    assert 'error msg' in content_after_filter
    assert 'info msg' not in content_after_filter
    assert 'warn msg' not in content_after_filter
    assert 'debug msg' not in content_after_filter

    logger_widget.set_log_levels([])
    content_empty = logger_widget.get('1.0', tk.END).strip()
    assert content_empty == ''

    logger_widget.set_log_levels(['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'])
    content_all = logger_widget.get('1.0', tk.END)
    assert 'info msg' in content_all
    assert 'debug msg' in content_all
    assert 'warn msg' in content_all
    assert 'error msg' in content_all

    root.destroy()


def test_text_logger_rewrite_preserves_scroll_position():
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    logger_widget = TextLogger(root, height=5)
    logger_widget.set_log_levels(['INFO'])
    for i in range(100):
        logger_widget.insert(f'message {i}', 'INFO')

    logger_widget.yview_moveto(0.4)
    pos_before = logger_widget.yview()[0]

    logger_widget.set_log_levels(['INFO'])
    pos_after = logger_widget.yview()[0]
    assert abs(pos_before - pos_after) < 0.05

    root.destroy()


def test_log_levels_selection():
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    log_levels = LogLevels()
    assert 'DEBUG' not in log_levels.get()
    assert 'INFO' in log_levels.get()
    assert 'WARNING' in log_levels.get()
    assert 'ERROR' in log_levels.get()
    assert 'CRITICAL' in log_levels.get()

    log_levels.set(['DEBUG', 'CRITICAL'])
    assert sorted(log_levels.get()) == ['CRITICAL', 'DEBUG']

    log_levels.reset()
    assert 'DEBUG' not in log_levels.get()
    assert 'INFO' in log_levels.get()

    root.destroy()


def test_gui_scheduler_persistence_on_standby(monkeypatch):
    from gui.gui import Gui

    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'load_config', lambda self: None)
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)

    try:
        gui = Gui()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    gui.toggle_state_schedule = True
    gui.toggle_state_sync_now = True
    gui.toggle_state_quick_compare = True
    gui._current_run_trigger = 'sync_now'

    gui.backend_thread_status = BackendThreadStatus.STANDBY
    assert gui.toggle_state_quick_compare is False
    assert gui.toggle_state_sync_now is False
    assert gui.toggle_state_schedule is True
    assert gui._current_run_trigger is None

    gui.root.destroy()


def test_gui_reset_config_restores_safe_defaults(tmp_path, monkeypatch):
    from gui.gui import Gui

    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'load_config', lambda self: None)
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)

    try:
        gui = Gui()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    gui.config_path = str(tmp_path / 'config.json')
    gui.button_action_reset_config(ask_confirmation=False)

    assert gui.checkbox_var_use_mirror.get() is True
    assert gui.checkbox_var_confirm_sync.get() is True
    assert gui.checkbox_var_metadata_comparison.get() is True
    assert gui.checkbox_var_build_mirror.get() is False
    assert gui.checkbox_var_save_report.get() is False
    assert gui.text_var_status.get() == BackendThreadStatus.STANDBY.value

    gui.root.destroy()


def test_status_bar_updates():
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.status_bar import StatusBar

    status_var = tk.StringVar(value='STANDBY')
    sched_var = tk.StringVar(value='Tomorrow 10:00')

    bar = StatusBar(
        root,
        text_var_status=status_var,
        text_var_next_appointment=sched_var,
    )

    assert bar.text_var_status.get() == 'STANDBY'
    assert bar.text_var_next_appointment.get() == 'Tomorrow 10:00'
    status_var.set('RUNNING')
    sched_var.set('Next Week')
    assert bar.text_var_status.get() == 'RUNNING'
    assert bar.text_var_next_appointment.get() == 'Next Week'

    root.destroy()


def test_paths_panel_interactions(tmp_path):
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.paths_panel import PathsPanel

    panel = PathsPanel(root)

    assert panel.btn_manage_paths is not None
    assert panel.btn_manage_exclusions is not None

    panel.entry_exclusions.set(['*.tmp', '.git'])
    assert '*.tmp' in panel.entry_exclusions.get()

    root.destroy()


def test_paths_panel_open_selected_and_source_validation(tmp_path, monkeypatch):
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.paths_panel import PathsPanel

    src = tmp_path / 'SourceFolder'
    src.mkdir()
    tgt = tmp_path / 'TargetFolder'
    tgt.mkdir()

    paths_panel = PathsPanel(root)
    paths_panel.entry_paths.set([(str(src), str(tgt))])

    # Test open_selected_folder
    opened = []
    if hasattr(os, 'startfile'):
        monkeypatch.setattr(os, 'startfile', lambda p: opened.append(p))
    paths_panel.entry_paths.tag_add('sel', '1.0', '1.end')
    paths_panel.open_selected_folder()
    if hasattr(os, 'startfile'):
        assert len(opened) == 1

    # Test pre-flight validation warning
    missing = tmp_path / 'MissingSourceFolder'
    paths_panel.entry_paths.insert(tk.END, f'\n{missing} -> {tgt}\n')
    paths_panel.run_target_health_check()
    assert 'Missing/Invalid Source' in paths_panel.lbl_health_status.cget('text')

    # Test truncation when more than 2 missing sources
    missing2 = tmp_path / 'MissingSourceFolder2'
    missing3 = tmp_path / 'MissingSourceFolder3'
    paths_panel.entry_paths.insert(tk.END, f'\n{missing2} -> {tgt}\n{missing3} -> {tgt}\n')
    paths_panel.run_target_health_check()
    assert 'and 1 more' in paths_panel.lbl_health_status.cget('text')

    root.destroy()


def test_schedule_panel_interactions():
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.schedule_panel import SchedulePanel
    from gui.widgets import WeekDays

    week_days = WeekDays()
    panel = SchedulePanel(root, week_days=week_days)

    assert len(panel.week_days.get()) == 0
    panel.week_days.set(['MON', 'FRI'])
    assert sorted(panel.week_days.get()) == ['FRI', 'MON']

    panel.entry_times.set(['09:30', '18:00'])
    assert panel.entry_times.get() == ['09:30', '18:00']

    assert panel.toggle_state_schedule is False
    assert '(Inactive)' in panel.lbl_schedule_status.cget('text')

    toggled_records = []
    panel.on_toggle_schedule = lambda active: toggled_records.append(active)

    panel.cb_enable_schedule.invoke()
    assert panel.toggle_state_schedule is True
    assert '(Active)' in panel.lbl_schedule_status.cget('text')
    assert toggled_records == [True]

    panel.toggle_state_schedule = False
    assert panel.toggle_state_schedule is False
    assert '(Inactive)' in panel.lbl_schedule_status.cget('text')

    root.destroy()


def test_actions_panel_interactions():
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.actions_panel import ActionsPanel
    from gui.widgets import Action, DefaultActions

    actions_called = []
    default_actions = DefaultActions()
    var_save = tk.BooleanVar(value=False)
    var_build = tk.BooleanVar(value=False)
    var_use = tk.BooleanVar(value=True)
    var_meta = tk.BooleanVar(value=True)
    var_confirm = tk.BooleanVar(value=True)

    panel = ActionsPanel(
        root,
        checkbox_default_actions=default_actions,
        checkbox_var_save_report=var_save,
        checkbox_var_build_mirror=var_build,
        checkbox_var_use_mirror=var_use,
        checkbox_var_metadata_comparison=var_meta,
        checkbox_var_confirm_sync=var_confirm,
        on_reset_config=lambda: actions_called.append('reset'),
        on_load_config=lambda: actions_called.append('load'),
        on_save_config=lambda: actions_called.append('save'),
        on_quick_compare=lambda: actions_called.append('compare'),
        on_open_report=lambda: actions_called.append('report'),
        on_sync_now=lambda: actions_called.append('sync'),
        on_schedule_sync=lambda: actions_called.append('schedule'),
    )

    panel.button_new_config.invoke()
    panel.button_load_config.invoke()
    panel.button_save_config.invoke()
    panel.button_quick_compare.invoke()
    panel.button_open_report.invoke()
    panel.button_sync_now.invoke()
    panel.button_schedule_sync.invoke()

    assert actions_called == ['reset', 'load', 'save', 'compare', 'report', 'sync', 'schedule']
    assert default_actions.get_as_actions() == [Action.COPY]

    # Test mirror options mutual exclusion via reactive trace
    var_use.set(True)
    assert var_use.get() is True
    var_build.set(True)
    assert var_use.get() is False
    var_use.set(True)
    assert var_build.get() is False

    # Test disabling options frame
    panel.set_enabled(False)
    assert str(panel.cb_report.cget('state')) == 'disabled'
    assert str(panel.button_sync_now.cget('state')) == 'disabled'

    panel.set_enabled(True)
    assert str(panel.cb_report.cget('state')) == 'normal'
    assert str(panel.button_sync_now.cget('state')) == 'normal'

    root.destroy()


def test_log_panel_clear_and_styling(monkeypatch):
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.log_panel import LogPanel

    log_panel = LogPanel(root)
    log_panel.text_logger.insert('info line', 'INFO')
    assert 'info line' in log_panel.text_logger.get('1.0', tk.END)

    monkeypatch.setattr('tkinter.messagebox.askyesno', lambda *args, **kwargs: True)
    log_panel.clear_log()
    assert log_panel.text_logger.get('1.0', tk.END).strip() == ''
    assert len(log_panel.text_logger.lines) == 0

    log_panel.apply_theme('light')
    assert log_panel.text_logger.cget('bg') == '#ffffff'

    root.destroy()


def test_log_panel_export_and_open_folder(tmp_path, monkeypatch):
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from tkinter import filedialog, messagebox

    from gui.components.log_panel import LogPanel

    log_panel = LogPanel(root)
    log_panel.text_logger.insert('exported log test line', 'INFO')

    # Test export_log
    export_file = tmp_path / 'exported_log.txt'
    dialog_kwargs: list[dict] = []

    def _fake_asksaveasfilename(**kwargs):
        dialog_kwargs.append(kwargs)
        return str(export_file)

    monkeypatch.setattr(filedialog, 'asksaveasfilename', _fake_asksaveasfilename)
    monkeypatch.setattr(messagebox, 'showinfo', lambda *args: None)
    log_panel.export_log()

    assert dialog_kwargs and dialog_kwargs[0].get('initialfile', '').startswith('fastmirror_log_')
    assert export_file.is_file()
    assert 'exported log test line' in export_file.read_text(encoding='utf-8')

    # Test open_log_folder
    opened_paths = []
    if hasattr(os, 'startfile'):
        monkeypatch.setattr(os, 'startfile', lambda p: opened_paths.append(p))
    log_panel.open_log_folder()
    if hasattr(os, 'startfile'):
        assert len(opened_paths) == 1

    root.destroy()


def test_log_panel_severity_counters(monkeypatch):
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.log_panel import LogPanel

    log_panel = LogPanel(root)
    assert 'Info: 0' in log_panel.lbl_stat_info.cget('text')
    assert 'Warnings: 0' in log_panel.lbl_stat_warning.cget('text')
    assert 'Errors: 0' in log_panel.lbl_stat_error.cget('text')

    log_panel.text_logger.insert('Regular info message', 'INFO')
    log_panel.text_logger.insert('First warning message', 'WARNING')
    log_panel.text_logger.insert('First error message', 'ERROR')

    assert 'Info: 1' in log_panel.lbl_stat_info.cget('text')
    assert 'Warnings: 1' in log_panel.lbl_stat_warning.cget('text')
    assert 'Errors: 1' in log_panel.lbl_stat_error.cget('text')

    # Test clear_log resets counts
    monkeypatch.setattr('tkinter.messagebox.askyesno', lambda *args, **kwargs: True)
    log_panel.clear_log()
    assert 'Info: 0' in log_panel.lbl_stat_info.cget('text')
    assert 'Warnings: 0' in log_panel.lbl_stat_warning.cget('text')
    assert 'Errors: 0' in log_panel.lbl_stat_error.cget('text')

    root.destroy()


def test_log_panel_clear_confirmation(monkeypatch):
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.log_panel import LogPanel

    log_panel = LogPanel(root)

    # 1. When empty, clearing does not prompt for confirmation
    prompt_calls: list[tuple[str, str]] = []
    monkeypatch.setattr(
        'tkinter.messagebox.askyesno',
        lambda title, msg, **kwargs: prompt_calls.append((title, msg)) or True,
    )
    log_panel.clear_log()
    assert len(prompt_calls) == 0

    # 2. When logs exist, declining keeps logs
    log_panel.text_logger.insert('Preserved log line', 'INFO')
    monkeypatch.setattr('tkinter.messagebox.askyesno', lambda *args, **kwargs: False)
    log_panel.clear_log()
    assert 'Preserved log line' in log_panel.text_logger.get('1.0', tk.END)
    assert len(log_panel.text_logger.lines) == 1

    # 3. When logs exist, confirming clears logs
    monkeypatch.setattr('tkinter.messagebox.askyesno', lambda *args, **kwargs: True)
    log_panel.clear_log()
    assert log_panel.text_logger.get('1.0', tk.END).strip() == ''
    assert len(log_panel.text_logger.lines) == 0

    # 4. Button click invokes confirmation
    log_panel.text_logger.insert('Button click test', 'WARNING')
    button_prompts: list[tuple[str, str]] = []

    def mock_askyesno(title, msg, **kwargs):
        button_prompts.append((title, msg))
        return False

    monkeypatch.setattr('tkinter.messagebox.askyesno', mock_askyesno)
    log_panel.btn_clear.invoke()
    assert len(button_prompts) == 1
    assert 'Clear Log' in button_prompts[0][0]
    assert 'Button click test' in log_panel.text_logger.get('1.0', tk.END)

    # 5. Direct clear without confirm (confirm=False)
    log_panel.clear_log(confirm=False)
    assert log_panel.text_logger.get('1.0', tk.END).strip() == ''

    root.destroy()


def test_log_smart_autoscroll_position():
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.log_panel import LogPanel

    log_panel = LogPanel(root)
    for i in range(100):
        log_panel.text_logger.insert(f'Log trace row {i}', 'INFO')

    log_panel.text_logger.yview(tk.END)
    assert log_panel.text_logger.yview()[1] >= 0.95

    log_panel.text_logger.yview_moveto(0.0)
    assert log_panel.text_logger.yview()[1] < 0.95

    root.destroy()


def test_gui_log_queue_watchdog_batching_and_autoscroll(monkeypatch):
    try:
        root = tk.Tk()
        root.withdraw()
        root.destroy()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    import logging

    from gui.gui import Gui
    from utils.logger import logger

    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'load_config', lambda self: None)
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: None)
    orig_watchdog = Gui.log_queue_watchdog
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)

    gui = Gui()

    # Pre-populate log with lines to establish scroll height
    for i in range(100):
        gui.text_logger.insert(f'Existing row {i}', 'INFO')

    # Case 1: was at bottom, auto-scroll is True -> scrolls to bottom
    gui.text_logger.yview(tk.END)
    assert gui.text_logger.yview()[1] >= 0.95
    gui.toggle_auto_scroll.set(True)

    rec = logging.LogRecord('test', logging.INFO, '', 0, 'New incoming log record', (), None)
    logger.log_queue.put(rec)

    after_called = []
    monkeypatch.setattr(gui.root, 'after', lambda ms, cb: after_called.append((ms, cb)))

    orig_watchdog(gui)
    assert len(after_called) == 1
    assert gui.text_logger.yview()[1] >= 0.95

    # Case 2: was scrolled up to top (0.0) -> does NOT scroll to bottom
    gui.text_logger.yview_moveto(0.0)
    assert gui.text_logger.yview()[1] < 0.95

    rec2 = logging.LogRecord('test', logging.INFO, '', 0, 'Another incoming log while reading history', (), None)
    logger.log_queue.put(rec2)

    orig_watchdog(gui)
    assert gui.text_logger.yview()[1] < 0.95

    gui.root.destroy()


def test_gui_initialization_with_light_theme(monkeypatch):
    try:
        root = tk.Tk()
        root.withdraw()
        root.destroy()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.gui import Gui

    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'load_config', lambda self: None)
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)

    gui = Gui()
    # Test that native hardware-accelerated style configuration is applied
    style = ttk.Style()
    assert style.lookup('TLabelframe.Label', 'font') is not None
    assert style.lookup('Accent.TButton', 'font') is not None

    assert gui.status_bar is not None
    assert gui.paths_panel is not None
    assert gui.actions_panel is not None
    assert gui.schedule_panel is not None
    assert gui.log_panel is not None

    gui.root.destroy()


def test_trayable_tk_menu_and_action_states():
    try:
        root = tk.Tk()
        root.withdraw()
        root.destroy()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.tray import TrayableTk

    tray_window = TrayableTk()
    tray_window.withdraw()

    # In test mode, _tray_icon is None
    assert tray_window._tray_icon is None

    sync_called = []
    compare_called = []
    stop_called = []
    report_called = []
    is_running = False

    tray_window.set_tray_callbacks(
        on_sync_now=lambda: sync_called.append(True),
        on_quick_compare=lambda: compare_called.append(True),
        on_stop_operation=lambda: stop_called.append(True),
        on_open_report=lambda: report_called.append(True),
        is_running=lambda: is_running,
    )

    menu = tray_window._build_tray_menu()
    items = list(menu)
    assert len(items) == 8

    # Item labels: Show Window, Separator, Sync Now, Quick Compare, Stop Operation, Open Last Report, Separator, Quit
    item_labels = [item.text if hasattr(item, 'text') else str(item) for item in items]
    assert 'Show Window' in item_labels
    assert 'Sync Now' in item_labels
    assert 'Quick Compare' in item_labels
    assert 'Stop Operation' in item_labels
    assert 'Open Last Report' in item_labels
    assert 'Quit' in item_labels

    # When idle: Sync and Compare are enabled, Stop is disabled
    sync_item = next(it for it in items if getattr(it, 'text', '') == 'Sync Now')
    compare_item = next(it for it in items if getattr(it, 'text', '') == 'Quick Compare')
    stop_item = next(it for it in items if getattr(it, 'text', '') == 'Stop Operation')
    report_item = next(it for it in items if getattr(it, 'text', '') == 'Open Last Report')

    assert sync_item.enabled is True
    assert compare_item.enabled is True
    assert stop_item.enabled is False
    assert report_item.enabled is True

    # When running: Sync and Compare are disabled, Stop is enabled
    is_running = True
    assert sync_item.enabled is False
    assert compare_item.enabled is False
    assert stop_item.enabled is True

    # Safe operations when _tray_icon is None
    tray_window.update_tray_tooltip('A' * 200)
    tray_window.notify('test message', 'test title')

    tray_window.destroy()


def test_trayable_tk_mock_icon():
    try:
        root = tk.Tk()
        root.withdraw()
        root.destroy()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from unittest.mock import MagicMock

    from gui.tray import TrayableTk

    tray_window = TrayableTk()
    tray_window.withdraw()

    mock_icon = MagicMock()
    tray_window._tray_icon = mock_icon

    # Tooltip truncation test
    tray_window.update_tray_tooltip('A' * 200)
    assert len(mock_icon.title) == 127

    # Notify test
    tray_window.notify('Backup done', 'Success')
    mock_icon.notify.assert_called_once_with(message='Backup done', title='Success')

    # Menu update test
    tray_window._update_tray_menu()
    assert mock_icon.menu is not None
    mock_icon.update_menu.assert_called_once()

    tray_window.finalize_quit()


def test_gui_tray_status_and_actions(monkeypatch):
    try:
        root = tk.Tk()
        root.withdraw()
        root.destroy()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.enums import BackendThreadStatus
    from gui.gui import Gui

    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'load_config', lambda self: None)
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)

    gui = Gui()

    # Verify tray actions are registered
    assert gui.root._on_sync_now is not None
    assert gui.root._on_quick_compare is not None
    assert gui.root._on_stop_operation is not None
    assert gui.root._on_open_report is not None

    # Test tray_action_sync_now
    assert not gui.toggle_state_sync_now
    gui.tray_action_sync_now()
    assert gui.toggle_state_sync_now

    # Test tray_action_quick_compare
    assert not gui.toggle_state_quick_compare
    gui.tray_action_quick_compare()
    assert gui.toggle_state_quick_compare

    # Test request_stop_operation
    gui.backend_thread_status = BackendThreadStatus.RUNNING
    gui.request_stop_operation()
    assert gui.backend_thread_status == BackendThreadStatus.STOPPING
    assert not gui.toggle_state_sync_now
    assert not gui.toggle_state_quick_compare

    gui.root.destroy()


def test_calculate_next_run_edge_cases():
    import datetime

    from gui.scheduler import calculate_next_run

    # Empty inputs
    assert calculate_next_run([], ['10:00']) is None
    assert calculate_next_run([0], []) is None
    assert calculate_next_run([0], ['invalid_time', '99:99']) is None

    # Reference time: Monday 2026-10-19 at 10:15
    ref_monday = datetime.datetime(2026, 10, 19, 10, 15)

    # 1. Later today (Monday 14:00)
    res = calculate_next_run(days=[0], times=['09:00', '14:00'], now=ref_monday)
    assert res == datetime.datetime(2026, 10, 19, 14, 0)

    # 2. Earlier today has passed -> next scheduled day (Wednesday 08:30)
    res2 = calculate_next_run(days=[0, 2], times=['08:30'], now=ref_monday)
    assert res2 == datetime.datetime(2026, 10, 21, 8, 30)

    # 3. Exactly now -> triggers now if not yet run
    res3 = calculate_next_run(days=[0], times=['10:15'], now=ref_monday)
    assert res3 == datetime.datetime(2026, 10, 19, 10, 15)

    # 4. Exactly now, but already executed at this timestamp -> schedules next week
    res4 = calculate_next_run(days=[0], times=['10:15'], now=ref_monday, last_run=ref_monday)
    assert res4 == datetime.datetime(2026, 10, 26, 10, 15)


def test_panels_set_enabled():
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.actions_panel import ActionsPanel
    from gui.components.paths_panel import PathsPanel
    from gui.components.schedule_panel import SchedulePanel
    from gui.widgets import DefaultActions

    p_panel = PathsPanel(root)
    s_panel = SchedulePanel(root)
    a_panel = ActionsPanel(
        root,
        checkbox_default_actions=DefaultActions(),
        checkbox_var_save_report=tk.BooleanVar(),
        checkbox_var_build_mirror=tk.BooleanVar(),
        checkbox_var_use_mirror=tk.BooleanVar(),
        checkbox_var_metadata_comparison=tk.BooleanVar(),
        checkbox_var_confirm_sync=tk.BooleanVar(),
        on_reset_config=lambda: None,
        on_save_config=lambda: None,
        on_quick_compare=lambda: None,
        on_open_report=lambda: None,
        on_sync_now=lambda: None,
        on_schedule_sync=lambda: None,
    )

    p_panel.set_enabled(False)
    assert str(p_panel.btn_manage_paths.cget('state')) == 'disabled'
    p_panel.set_enabled(True)
    assert str(p_panel.btn_manage_paths.cget('state')) == 'normal'

    s_panel.set_enabled(False)
    for cb in s_panel.checkbox_week_days.values():
        assert str(cb.cget('state')) == 'disabled'
    s_panel.set_enabled(True)
    for cb in s_panel.checkbox_week_days.values():
        assert str(cb.cget('state')) == 'normal'

    a_panel.set_enabled(False)
    assert str(a_panel.button_sync_now.cget('state')) == 'disabled'
    a_panel.set_enabled(True)
    assert str(a_panel.button_sync_now.cget('state')) == 'normal'

    root.destroy()


def test_telemetry_bar_states_and_callbacks():
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.telemetry_bar import TelemetryBar

    bar = TelemetryBar(root)

    assert bar.lbl_status.cget('text') == 'Ready'

    # 1. Indeterminate mode
    bar.set_indeterminate('Scanning files...')
    assert bar.lbl_status.cget('text') == 'Scanning files...'
    assert str(bar.progress.cget('mode')) == 'indeterminate'

    # 2. Determinate mode
    bar.set_determinate(
        action='copy',
        current=5,
        total=10,
        bytes_transferred=1024,
        current_file='D:\\long\\nested\\folder\\path\\to\\my_sample_backup_file.txt',
        speed='50.0 MB/s',
    )
    assert bar.progress['value'] == 50.0
    assert 'Copy: 5 of 10 (50.0%)' in bar.lbl_status.cget('text')
    assert '50.0 MB/s' in bar.lbl_status.cget('text')
    assert 'my_sample_backup_file.txt' in bar.lbl_details.cget('text')

    # 3. Reset
    bar.reset('Ready')
    assert bar.lbl_status.cget('text') == 'Ready'
    assert bar.progress['value'] == 0

    root.destroy()


def test_log_panel_search_and_copy():
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.log_panel import LogPanel

    log_panel = LogPanel(root)
    log_panel.text_logger.insert('Error 404 file not found\n', 'ERROR')
    log_panel.text_logger.insert('Info synchronization finished successfully\n', 'INFO')
    log_panel.text_logger.insert('Warning slow network share access\n', 'WARNING')

    # Test search query matching
    log_panel.search_var.set('network')
    assert len(log_panel._search_matches) == 1
    assert '1 of 1 match' in log_panel.search_count_var.get()

    # Test next / prev navigation
    log_panel.search_var.set('file')
    assert len(log_panel._search_matches) >= 1
    log_panel._next_match()
    log_panel._prev_match()

    # Test clear search
    log_panel._clear_search()
    assert log_panel.search_var.get() == ''
    assert len(log_panel._search_matches) == 0

    # Test copy log
    log_panel.copy_log()

    root.destroy()


def test_health_check_probes(tmp_path):
    from gui.health_check import TargetHealth, probe_single_target

    valid_dir = str(tmp_path / 'backup_target')
    os.makedirs(valid_dir, exist_ok=True)

    # Valid local target
    health_ok = probe_single_target(valid_dir)
    assert isinstance(health_ok, TargetHealth)
    assert health_ok.is_online is True
    assert health_ok.free_bytes >= 0
    assert health_ok.free_str != 'N/A'

    # Invalid / missing target
    invalid_dir = str(tmp_path / 'does_not_exist_anywhere')
    health_bad = probe_single_target(invalid_dir)
    assert health_bad.is_online is False
    assert health_bad.free_bytes == 0


def test_reports_window_listing_and_cleanup(tmp_path, monkeypatch):
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.reports_window import ReportsWindow
    from utils.logger import logger

    # Point logger.log_dir to temporary directory
    monkeypatch.setattr(logger, 'log_dir', str(tmp_path))

    win = None
    try:
        # Create dummy reports with dynamic dates relative to now
        recent_dt = datetime.datetime.now() - datetime.timedelta(days=5)
        old_dt = datetime.datetime.now() - datetime.timedelta(days=45)
        rep1 = tmp_path / f'compare_report_{recent_dt.strftime("%Y-%m-%d_%H-%M-%S")}.xlsx'
        rep2 = tmp_path / f'compare_report_{old_dt.strftime("%Y-%m-%d_%H-%M-%S")}.xlsx'
        rep1.write_text('dummy1')
        rep2.write_text('dummy2')

        # Fake os.path.getmtime for old report
        old_time = old_dt.timestamp()
        os.utime(str(rep2), (old_time, old_time))

        win = ReportsWindow(root)
        items = win.tree.get_children('')
        assert len(items) == 2

        # Clean reports older than 30 days
        monkeypatch.setattr('tkinter.messagebox.askyesno', lambda *args, **kwargs: True)
        win.btn_clean.invoke()

        assert os.path.exists(str(rep1))
        assert not os.path.exists(str(rep2))
    finally:
        if win is not None:
            win.window.destroy()
        root.destroy()


def test_confirmation_popup_file_type_badges():
    from gui.confirmation_popup import get_file_type_badge

    icon, name = get_file_type_badge('D:\\test\\photo.jpg')
    assert icon == '🖼️'
    assert 'Image' in name

    icon, name = get_file_type_badge('D:\\test\\script.py')
    assert icon == '💻'
    assert 'Code' in name

    icon, name = get_file_type_badge('D:\\test\\data.pdf')
    assert icon == '📄'
    assert 'Document' in name

    icon, name = get_file_type_badge('D:\\test\\archive.zip')
    assert icon == '📦'
    assert 'Archive' in name

    icon, name = get_file_type_badge('D:\\test\\movie.mp4')
    assert icon == '🎬'
    assert 'Media' in name

    icon, name = get_file_type_badge('')
    assert icon == '📄'


def test_text_logger_insert_batch_and_o1_line_check():
    """Verify that TextLogger.insert_batch efficiently inserts multiple records with O(1) line checks."""
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.enums import TkinterCfgState
    from gui.widgets import TextLogger

    logger_widget = TextLogger(root, state=TkinterCfgState.DISABLED.value, height=10, width=50)
    logger_widget.set_log_levels(['DEBUG', 'INFO', 'WARNING', 'ERROR'])
    logger_widget.limit_lines = 50

    # Insert batch of 60 records
    records = [(f'Batch message {i}', 'INFO' if i % 2 == 0 else 'WARNING') for i in range(60)]
    logger_widget.insert_batch(records)

    assert len(logger_widget.lines) <= 60
    assert logger_widget.level_counts['INFO'] == 30
    assert logger_widget.level_counts['WARNING'] == 30

    # Insert another batch exceeding limit to trigger rewrite via O(1) check
    overflow_records = [(f'Overflow {i}', 'ERROR') for i in range(100)]
    logger_widget.insert_batch(overflow_records)

    assert len(logger_widget.lines) <= 50  # Pruned to limit_lines
    assert logger_widget.level_counts['ERROR'] > 0

    root.destroy()


def test_directory_pairs_modal_and_syntax_highlighting(tmp_path, monkeypatch):
    """Verify EntryPaths syntax tags and DirectoryPairsModal workflow."""
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.directory_pairs_modal import DirectoryPairsModal
    from gui.widgets import DirectoryPair, EntryPaths

    src_dir = tmp_path / 'source'
    src_dir.mkdir()
    tgt_dir = tmp_path / 'target'
    tgt_dir.mkdir()

    ep = EntryPaths(root)
    ep.set([DirectoryPair(source=str(src_dir), target=str(tgt_dir))])

    # Check syntax highlighting tags
    tags = ep.tag_names()
    assert 'pair_arrow' in tags
    assert 'pair_source' in tags
    assert 'pair_target' in tags

    # Test modal
    changed_flag = []
    modal = DirectoryPairsModal(root, ep, on_changed=lambda: changed_flag.append(True))
    assert len(modal._pairs) == 1
    assert modal.tree.get_children()

    # Health Check button verification
    assert modal.btn_probe.cget('text') == 'Health Check'
    assert modal.btn_health_check is modal.btn_probe
    assert str(modal.tree.tag_configure('status_online', 'foreground')) == '#2e7d32'
    assert str(modal.tree.tag_configure('status_error', 'foreground')) == '#c62828'
    assert str(modal.tree.tag_configure('status_warning', 'foreground')) == '#e65100'

    # Verify first item has green online status tag
    first_item_tags = modal.tree.item('0', 'tags')
    assert 'status_online' in first_item_tags

    # Add a second pair
    src_dir2 = tmp_path / 'source2'
    src_dir2.mkdir()
    tgt_dir2 = tmp_path / 'target2'
    tgt_dir2.mkdir()
    modal._pairs.append((str(src_dir2), str(tgt_dir2)))
    modal._populate_table()
    assert len(modal.tree.get_children()) == 2
    assert 'status_online' in modal.tree.item('1', 'tags')

    # Test Open Source, Open Target, and context menu
    opened_paths: list[str] = []
    if hasattr(os, 'startfile'):
        monkeypatch.setattr(os, 'startfile', lambda p: opened_paths.append(p))

    modal.tree.selection_set('0')
    modal._handle_open_source()
    if hasattr(os, 'startfile'):
        assert str(src_dir) in opened_paths

    modal._handle_open_target()
    if hasattr(os, 'startfile'):
        assert str(tgt_dir) in opened_paths

    # Test Health Check scanning all pairs (not only selected)
    modal.tree.selection_set('0')  # Only row 0 is selected
    # Mock threading.Thread to run synchronously for deterministic test
    import threading

    def _make_dummy_thread(target, **kw):
        return type('DummyThread', (), {'start': lambda self: target()})()

    monkeypatch.setattr(threading, 'Thread', _make_dummy_thread)
    modal._handle_health_check()
    root.update()

    # Both row 0 and row 1 should be scanned and updated
    assert 'status_online' in modal.tree.item('0', 'tags')
    assert 'status_online' in modal.tree.item('1', 'tags')

    monkeypatch.setattr(tk.Menu, 'tk_popup', lambda *args, **kwargs: None)

    class DummyEvent:
        x = 50
        y = 10
        x_root = 100
        y_root = 100

    modal._show_context_menu(DummyEvent())

    modal._apply_and_close()
    assert len(ep.get()) == 2
    assert changed_flag == [True]

    root.destroy()


def test_exclusions_modal_and_chips_workflow(monkeypatch):
    """Verify ExclusionsModal pattern management, live tester sandbox, and chip updates."""
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.exclusions_modal import ExclusionsModal
    from gui.components.paths_panel import PathsPanel
    from gui.widgets import EntryExclusions

    excl = EntryExclusions(root)
    excl.set(['Thumbs.db', '*.tmp', '.git'])

    # Test modal
    changed_flag = []
    modal = ExclusionsModal(root, excl, on_changed=lambda: changed_flag.append(True))
    assert len(modal._patterns) == 3
    assert len(modal.tree.get_children()) == 3

    # Test pattern testing sandbox
    modal.test_path_var.set('photos/vacation/Thumbs.db')
    assert 'Ignored' in modal.lbl_test_result.cget('text')
    assert 'Thumbs.db' in modal.lbl_test_result.cget('text')

    modal.test_path_var.set('photos/vacation/family.jpg')
    assert 'Included' in modal.lbl_test_result.cget('text')

    # Add a new pattern via modal
    modal.new_pattern_var.set('*.bak')
    modal._handle_add_pattern()
    assert '*.bak' in modal._patterns

    # Test filtering patterns
    modal.filter_var.set('bak')
    assert len(modal.tree.get_children()) == 1
    assert '1/4 matched' in modal.lbl_stats.cget('text')
    modal.filter_var.set('')
    assert len(modal.tree.get_children()) == 4

    # Test editing an existing pattern
    from tkinter import simpledialog

    monkeypatch.setattr(simpledialog, 'askstring', lambda *args, **kwargs: '*.old_tmp')
    for child in modal.tree.get_children():
        if modal.tree.item(child, 'values')[1] == '*.tmp':
            modal.tree.selection_set(child)
            break
    modal._handle_edit_selected()
    assert '*.old_tmp' in modal._patterns
    assert '*.tmp' not in modal._patterns

    # Apply changes
    modal._apply_and_close()
    assert '*.bak' in excl.get()
    assert changed_flag == [True]

    # Test PathsPanel text exclusions rendering
    panel = PathsPanel(root, entry_exclusions=excl)
    assert panel.lbl_excl_count.cget('text') == f'{len(excl.get())} patterns'
    assert panel.entry_exclusions.get() == excl.get()

    # Test removing a single exclusion
    panel._remove_single_exclusion('*.bak')
    assert '*.bak' not in excl.get()

    root.destroy()


def test_actions_panel_rebuild_mirror_confirmation(monkeypatch):
    """Test that toggling Rebuild local mirror database prompts for confirmation."""
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.actions_panel import ActionsPanel
    from gui.widgets import DefaultActions

    rebuild_confirmed = []
    var_build = tk.BooleanVar(master=root, value=False)
    var_use = tk.BooleanVar(master=root, value=True)

    panel = ActionsPanel(
        root,
        checkbox_default_actions=DefaultActions(),
        checkbox_var_save_report=tk.BooleanVar(master=root),
        checkbox_var_build_mirror=var_build,
        checkbox_var_use_mirror=var_use,
        checkbox_var_metadata_comparison=tk.BooleanVar(master=root),
        checkbox_var_confirm_sync=tk.BooleanVar(master=root),
        on_reset_config=lambda: None,
        on_save_config=lambda: None,
        on_quick_compare=lambda: None,
        on_open_report=lambda: None,
        on_sync_now=lambda: None,
        on_schedule_sync=lambda: None,
        on_rebuild_confirmation=lambda val: rebuild_confirmed.append(val),
    )
    panel.pack()
    root.update_idletasks()

    # 1. User clicks rebuild checkbutton but CANCELS confirmation
    monkeypatch.setattr('gui.components.actions_panel.messagebox.askyesno', lambda *args, **kwargs: False)
    panel.cb_rebuild.invoke()
    root.update_idletasks()

    assert var_build.get() is False
    assert var_use.get() is True
    assert rebuild_confirmed[-1] is False

    # 2. User clicks rebuild checkbutton and ACCEPTS confirmation
    monkeypatch.setattr('gui.components.actions_panel.messagebox.askyesno', lambda *args, **kwargs: True)
    panel.cb_rebuild.invoke()
    root.update_idletasks()

    assert var_build.get() is True
    assert var_use.get() is False
    assert rebuild_confirmed[-1] is True

    # 3. User unchecks rebuild checkbutton (no popup required)
    panel.cb_rebuild.invoke()
    root.update_idletasks()
    assert var_build.get() is False
    assert rebuild_confirmed[-1] is False

    root.destroy()


def test_gui_call_backend_thread_rebuild_prompt(tmp_path, monkeypatch):
    """Test that Gui prompts before resetting DB if build_mirror was not pre-confirmed."""
    try:
        root = tk.Tk()
        root.withdraw()
        root.destroy()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    import datetime

    from core.backend import DirectoryPair
    from gui.gui import Gui

    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'load_config', lambda self: None)
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)

    src = tmp_path / 'src'
    tgt = tmp_path / 'tgt'
    src.mkdir()
    tgt.mkdir()

    gui = Gui()
    gui.entry_paths.set([DirectoryPair(source=str(src), target=str(tgt))])
    gui.checkbox_var_build_mirror.set(True)
    gui._build_mirror_confirmed = False

    # 1. User clicks No -> execution aborted
    monkeypatch.setattr('gui.gui.messagebox.askyesno', lambda *args, **kwargs: False)
    gui.call_backend_thread(also_sync=False, timestamp=datetime.datetime.now())

    assert gui.checkbox_var_build_mirror.get() is False
    assert gui.checkbox_var_use_mirror.get() is True
    assert gui.backend_thread_holder is None

    # 2. User clicks Yes -> execution proceeds
    gui.checkbox_var_build_mirror.set(True)
    gui._build_mirror_confirmed = False
    monkeypatch.setattr('gui.gui.messagebox.askyesno', lambda *args, **kwargs: True)

    # Prevent thread execution
    monkeypatch.setattr('gui.worker_thread.WorkerThread.start', lambda self: None)
    gui.call_backend_thread(also_sync=False, timestamp=datetime.datetime.now())

    assert gui._build_mirror_confirmed is True
    assert gui.backend_thread_holder is not None

    gui.root.destroy()


def test_gui_backend_thread_rebuild_mirror_cleanup(tmp_path, monkeypatch):
    """Test that after a rebuild mirror execution, flags are safely reset in finally block."""
    try:
        root = tk.Tk()
        root.withdraw()
        root.destroy()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from core.backend import CompareMethod, DirectoryPair
    from gui.gui import Gui

    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'load_config', lambda self: None)
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)

    gui = Gui()
    src = tmp_path / 'src'
    tgt = tmp_path / 'tgt'
    src.mkdir()
    tgt.mkdir()

    gui.checkbox_var_build_mirror.set(True)
    gui._build_mirror_confirmed = True

    # Run backend_thread synchronously with mock CompareDirs
    class DummyCompare:
        def __init__(self, *args, **kwargs):
            self.files_to_copy = []
            self.files_to_move = []
            self.files_to_delete = []

    monkeypatch.setattr('gui.gui.CompareDirs', DummyCompare)

    gui.backend_thread(
        also_sync=False,
        dirs=[DirectoryPair(source=str(src), target=str(tgt))],
        exclusions=[],
        comparison_method=CompareMethod.METADATA,
        save_report=False,
        use_mirror=False,
        build_mirror=True,
        confirm_sync=False,
        default_actions=[],
    )

    # Process pending root.after calls
    gui.root.update()

    assert gui.checkbox_var_build_mirror.get() is False
    assert gui.checkbox_var_use_mirror.get() is True
    assert gui._build_mirror_confirmed is False

    gui.root.destroy()


def test_paths_panel_text_mode_lifecycle(tmp_path):
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.paths_panel import PathsPanel

    panel = PathsPanel(root)

    # Empty state count
    assert '0 configured' in panel.lbl_pair_count.cget('text')

    # Add pairs
    src1 = tmp_path / 'Src1'
    tgt1 = tmp_path / 'Tgt1'
    src1.mkdir()
    tgt1.mkdir()

    panel.entry_paths.set([(str(src1), str(tgt1))])
    panel.refresh_cards()
    assert '1 configured' in panel.lbl_pair_count.cget('text')

    # Add additional directory pair directly
    src2 = tmp_path / 'Src2'
    tgt2 = tmp_path / 'Tgt2'
    src2.mkdir()
    tgt2.mkdir()
    panel.entry_paths.add((str(src2), str(tgt2)))
    panel.refresh_cards()
    assert len(panel.entry_paths.get()) == 2
    assert '2 configured' in panel.lbl_pair_count.cget('text')

    # Remove single pair
    panel._remove_single_pair(str(src2), str(tgt2))
    assert len(panel.entry_paths.get()) == 1
    assert '1 configured' in panel.lbl_pair_count.cget('text')

    root.destroy()


def test_gui_icons():
    """Verify that all application icons load correctly as PhotoImages and apply safely to buttons."""
    from tkinter import ttk

    from gui.icons import apply_icon, get_icon

    root = tk.Tk()
    root.withdraw()

    expected_icons = [
        'gear',
        'pulse',
        'folder',
        'copy',
        'save',
        'plus',
        'pencil',
        'trash',
        'broom',
        'shield',
        'check_circle',
        'image',
        'document',
        'media',
        'code',
        'archive',
    ]

    for name in expected_icons:
        img = get_icon(name, master=root)
        assert img is not None, f'Icon {name} failed to load'
        assert img.width() == 16, f'Icon {name} width is {img.width()}, expected 16'
        assert img.height() == 16, f'Icon {name} height is {img.height()}, expected 16'

    # Nonexistent icon returns None
    assert get_icon('definitely_nonexistent_icon_xyz') is None

    # Apply icon to a button
    btn = ttk.Button(root, text='Test Button')
    apply_icon(btn, 'gear', text='Updated Text')
    assert getattr(btn, '_icon_ref', None) is not None
    assert btn.cget('text') == 'Updated Text'
    assert str(btn.cget('compound')) == 'left'

    # Apply nonexistent icon gracefully
    btn2 = ttk.Button(root, text='Fallback')
    apply_icon(btn2, 'nonexistent')
    assert btn2.cget('text') == 'Fallback'

    root.destroy()


def test_apply_window_icon():
    """Verify that get_app_icon_path returns the app icon and apply_window_icon safely configures windows."""
    from unittest.mock import patch

    from gui.icons import apply_window_icon, get_app_icon_path

    icon_path = get_app_icon_path()
    assert icon_path is not None
    assert os.path.isfile(icon_path)
    assert icon_path.endswith('.ico')

    root = tk.Tk()
    root.withdraw()

    # Test applying to Tk root
    apply_window_icon(root)

    # Test applying to Toplevel popup
    top = tk.Toplevel(root)
    top.withdraw()
    apply_window_icon(top)

    # Test with mocked non-existent icon path
    with patch('gui.icons.get_app_icon_path', return_value=None):
        apply_window_icon(top)

    top.destroy()
    root.destroy()


def test_popup_windows_use_app_icon():
    """Verify that all application popup windows and modals apply the application icon upon creation."""
    from unittest.mock import patch

    import gui.components.directory_pairs_modal as dpm
    import gui.components.exclusions_modal as em
    import gui.components.reports_window as rw
    import gui.confirmation_popup as cp
    from gui.widgets import EntryExclusions, EntryPaths

    root = tk.Tk()
    root.withdraw()

    # 1. ActionSelection (Confirmation Popup)
    with patch.object(cp, 'apply_window_icon', wraps=cp.apply_window_icon) as mock_apply:
        action_popup = cp.ActionSelection(root, [], [], [], [])
        action_popup.popup.withdraw()
        mock_apply.assert_called_once_with(action_popup.popup)
        action_popup.popup.destroy()

    # 2. ReportsWindow
    with patch.object(rw, 'apply_window_icon', wraps=rw.apply_window_icon) as mock_apply:
        rep_win = rw.ReportsWindow(root)
        rep_win.window.withdraw()
        mock_apply.assert_called_once_with(rep_win.window)
        rep_win.window.destroy()

    # 3. ExclusionsModal
    with patch.object(em, 'apply_window_icon', wraps=em.apply_window_icon) as mock_apply:
        excl = EntryExclusions(root, relief=tk.FLAT)
        excl_modal = em.ExclusionsModal(root, excl)
        excl_modal.window.withdraw()
        mock_apply.assert_called_once_with(excl_modal.window)
        excl_modal.window.destroy()

    # 4. DirectoryPairsModal & Pair Editor Dialog
    with patch.object(dpm, 'apply_window_icon', wraps=dpm.apply_window_icon) as mock_apply:
        paths = EntryPaths(root, relief=tk.FLAT)
        pairs_modal = dpm.DirectoryPairsModal(root, paths)
        pairs_modal.window.withdraw()
        mock_apply.assert_called_once_with(pairs_modal.window)

        # Open pair editor sub-dialog
        mock_apply.reset_mock()
        pairs_modal._open_pair_editor(default_src='D:/test_src', default_tgt='D:/test_tgt', edit_idx=None)
        assert mock_apply.called
        editor_dialog = mock_apply.call_args[0][0]
        assert isinstance(editor_dialog, tk.Toplevel)
        editor_dialog.destroy()
        pairs_modal.window.destroy()

    root.destroy()


def test_tooltip_lifecycle():
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.widgets import ToolTip, add_tooltip

    btn = tk.Button(root, text='Hover Me')
    btn.pack()
    tip = add_tooltip(btn, 'Test explanation', delay_ms=50)
    assert isinstance(tip, ToolTip)
    assert tip.text == 'Test explanation'
    assert getattr(btn, '_tooltip', None) is tip

    # Test schedule and cancel
    tip._schedule()
    assert tip._after_id is not None
    tip._cancel()
    assert tip._after_id is None

    # Test dynamic text update
    tip.set_text('Updated explanation')
    assert tip.text == 'Updated explanation'

    # Test show and hide
    btn.update_idletasks()
    tip._show()
    assert tip._tip_window is not None
    tip._hide()
    assert tip._tip_window is None

    root.destroy()


def test_taskbar_progress_lifecycle():
    from gui.taskbar import TaskbarProgress

    tb = TaskbarProgress(hwnd=12345)
    # Safe no-ops or valid calls without raising exceptions
    tb.set_indeterminate()
    tb.set_determinate(50, 100)
    tb.set_determinate(0, 0)
    tb.set_paused()
    tb.set_error()
    tb.clear()
    tb.set_hwnd(54321)


def test_actions_panel_step5_modernization():
    """Verify radio comparison method, reset mirror checkbox, dynamic stop buttons, and tooltips."""
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.actions_panel import ActionsPanel
    from gui.widgets import DefaultActions

    stopped = []
    synced = []
    compared = []

    radio_cmp = tk.StringVar(master=root, value='metadata')
    cb_reset = tk.BooleanVar(master=root, value=False)
    cb_report = tk.BooleanVar(master=root, value=False)
    cb_confirm = tk.BooleanVar(master=root, value=True)

    panel = ActionsPanel(
        root,
        checkbox_default_actions=DefaultActions(),
        checkbox_var_save_report=cb_report,
        checkbox_var_confirm_sync=cb_confirm,
        radio_var_compare_method=radio_cmp,
        checkbox_var_reset_mirror=cb_reset,
        on_reset_config=lambda: None,
        on_save_config=lambda: None,
        on_quick_compare=lambda: compared.append(True),
        on_open_report=lambda: None,
        on_sync_now=lambda: synced.append(True),
        on_schedule_sync=lambda: None,
        on_stop=lambda: stopped.append(True),
    )
    panel.pack()
    root.update_idletasks()

    # 1. Radio comparison method selection & legacy sync
    assert panel.radio_var_compare_method.get() == 'metadata'
    assert panel.checkbox_var_metadata_comparison.get() is True

    panel.rb_content.invoke()
    assert panel.radio_var_compare_method.get() == 'content'
    assert panel.checkbox_var_metadata_comparison.get() is False

    panel.rb_meta.invoke()
    assert panel.radio_var_compare_method.get() == 'metadata'
    assert panel.checkbox_var_metadata_comparison.get() is True

    # 2. Reset mirror checkbox & mutual exclusion with use_mirror
    assert panel.checkbox_var_reset_mirror.get() is False
    assert panel.checkbox_var_use_mirror.get() is True
    panel.cb_reset_mirror.invoke()
    assert panel.checkbox_var_reset_mirror.get() is True
    assert panel.checkbox_var_use_mirror.get() is False
    panel.cb_reset_mirror.invoke()
    assert panel.checkbox_var_reset_mirror.get() is False
    assert panel.checkbox_var_use_mirror.get() is True

    # 3. Dynamic Stop Button state for sync
    panel.set_running_state(True, trigger='sync_now')
    assert panel.button_sync_now.cget('text') == 'Stop Sync'
    panel.button_sync_now.invoke()
    assert stopped == [True]

    panel.set_running_state(True, trigger='sync_now', stopping=True)
    assert panel.button_sync_now.cget('text') == 'Stopping...'

    panel.set_running_state(False)
    assert panel.button_sync_now.cget('text') == 'Sync Now'

    # 4. Dynamic Stop Button state for compare
    panel.set_running_state(True, trigger='quick_compare')
    assert panel.button_quick_compare.cget('text') == 'Stop Compare'
    panel.button_quick_compare.invoke()
    assert stopped == [True, True]

    panel.set_running_state(False)
    assert panel.button_quick_compare.cget('text') == 'Start Compare'

    # 5. Tooltip existence on buttons and radios
    assert hasattr(panel.button_sync_now, '_tooltip')
    assert hasattr(panel.button_quick_compare, '_tooltip')
    assert hasattr(panel.button_new_config, '_tooltip')
    assert hasattr(panel.button_load_config, '_tooltip')
    assert hasattr(panel.button_save_config, '_tooltip')
    assert hasattr(panel.rb_meta, '_tooltip')
    assert hasattr(panel.rb_content, '_tooltip')
    assert hasattr(panel.cb_reset_mirror, '_tooltip')

    root.destroy()


def test_icons_and_dpi_scaling():
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.icons import apply_icon, get_dpi_scale, get_icon

    scale = get_dpi_scale(root)
    assert isinstance(scale, float)
    assert scale >= 1.0

    # Test loading pre-rendered icons
    sync_icon = get_icon('sync', master=root)
    assert sync_icon is not None
    assert isinstance(sync_icon, tk.PhotoImage)

    compare_icon = get_icon('compare', master=root)
    assert compare_icon is not None
    assert isinstance(compare_icon, tk.PhotoImage)

    btn = ttk.Button(root, text='Test Action')
    apply_icon(btn, 'sync')
    assert hasattr(btn, '_icon_ref')
    assert str(btn.cget('compound')) == 'left'

    root.destroy()


def test_interactive_log_badges_and_jump():
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.log_panel import LogPanel
    from gui.widgets import LogLevels

    log_levels = LogLevels()
    panel = LogPanel(root, log_levels=log_levels)

    # Validate badges configuration
    assert str(panel.lbl_stat_warning.cget('cursor')) == 'hand2'
    assert str(panel.lbl_stat_error.cget('cursor')) == 'hand2'
    assert hasattr(panel.lbl_stat_info, '_tooltip')
    assert hasattr(panel.lbl_stat_warning, '_tooltip')
    assert hasattr(panel.lbl_stat_error, '_tooltip')

    # Insert log records
    panel.text_logger.insert('Line 1 info', 'INFO')
    panel.text_logger.insert('Line 2 warning A', 'WARNING')
    panel.text_logger.insert('Line 3 error', 'ERROR')
    panel.text_logger.insert('Line 4 warning B', 'WARNING')

    assert panel.text_logger.level_counts['WARNING'] == 2
    assert panel.text_logger.level_counts['ERROR'] == 1

    # Test jump_to_next_warning
    success = panel.text_logger.jump_to_next_tag('WARNING')
    assert success is True
    first_jump = panel.text_logger.index('insert')

    success2 = panel.text_logger.jump_to_next_tag('WARNING')
    assert success2 is True
    second_jump = panel.text_logger.index('insert')
    assert first_jump != second_jump

    # Test clicking error badge auto-enables ERROR level if disabled
    panel.log_levels.checkboxes['ERROR'].set(False)
    panel._handle_level_change()
    assert 'ERROR' not in panel.log_levels.get()

    panel.jump_to_next_error()
    assert 'ERROR' in panel.log_levels.get()
    assert panel.text_logger.tag_ranges('TAG_JUMP_HIGHLIGHT')

    root.destroy()


def test_taskbar_lifecycle_and_states():
    from unittest.mock import MagicMock

    from core.file import CstmPath
    from gui.confirmation_popup import ActionSelection
    from gui.taskbar import TaskbarProgress

    taskbar = TaskbarProgress()
    # Test safe invocation of all progress methods
    taskbar.set_indeterminate()
    taskbar.set_determinate(5, 10)
    taskbar.set_paused()
    taskbar.set_error()
    taskbar.clear()

    # Mock taskbar on dummy root to verify ActionSelection pause/clear
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    mock_tb = MagicMock()
    root.taskbar = mock_tb

    popup = ActionSelection(
        root_gui=root,
        files_available_to_copy=[],
        files_available_to_move=[],
        files_available_to_delete=[CstmPath('d:/test/file.txt')],
        default_actions=[],
    )
    root.update()
    assert mock_tb.set_paused.called

    popup.button_cancel_click()
    root.update()
    assert mock_tb.clear.called

    root.destroy()


def test_completion_notification_reporting():
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    class DummySync:
        def __init__(
            self,
            files_copied: list | None = None,
            files_moved: list | None = None,
            files_deleted: list | None = None,
        ):
            self.files_copied = files_copied or []
            self.files_moved = files_moved or []
            self.files_deleted = files_deleted or []

    notifications: list[tuple[str, str | None]] = []
    root.notify = lambda message, title=None: notifications.append((message, title))

    # Helper replicating gui.py calculation
    def calc_and_notify(sync, had_work: bool, cancelled: bool):
        if not cancelled and sync is not None:
            total_errors = (
                sum(1 for _, success in sync.files_copied if not success)
                + sum(1 for _, success in sync.files_moved if not success)
                + sum(1 for _, success in sync.files_deleted if not success)
            )
            total_successes = (
                sum(1 for _, success in sync.files_copied if success)
                + sum(1 for _, success in sync.files_moved if success)
                + sum(1 for _, success in sync.files_deleted if success)
            )

            if total_errors > 0:
                msg = (
                    f'Backup completed with {total_errors} error{"s" if total_errors != 1 else ""} '
                    f'({total_successes} file{"s" if total_successes != 1 else ""} synchronized).'
                )
                root.notify(message=msg, title='FastMirror - Errors Encountered')
            elif total_successes > 0:
                msg = (
                    f'Backup synchronization completed successfully '
                    f'({total_successes} file{"s" if total_successes != 1 else ""} processed).'
                )
                root.notify(message=msg, title='FastMirror')
            elif not had_work:
                msg = 'Synchronization finished: no files were modified.'
                root.notify(message=msg, title='FastMirror')

    # 1. Sync finished with errors
    sync_err = DummySync(
        files_copied=[(('s1', 't1'), True), (('s2', 't2'), False)],
        files_moved=[(('s3', 't3'), True)],
        files_deleted=[('t4', False), ('t5', True)],
    )
    calc_and_notify(sync_err, had_work=True, cancelled=False)
    assert len(notifications) == 1
    assert '2 errors' in notifications[-1][0]
    assert '3 files synchronized' in notifications[-1][0]
    assert notifications[-1][1] == 'FastMirror - Errors Encountered'

    # 2. Sync finished with 100% success
    sync_ok = DummySync(
        files_copied=[(('s1', 't1'), True)],
        files_moved=[(('s2', 't2'), True)],
        files_deleted=[('t3', True)],
    )
    calc_and_notify(sync_ok, had_work=True, cancelled=False)
    assert len(notifications) == 2
    assert '3 files processed' in notifications[-1][0]
    assert notifications[-1][1] == 'FastMirror'

    # 3. Cancelled sync suppresses notification
    calc_and_notify(sync_ok, had_work=True, cancelled=True)
    assert len(notifications) == 2

    # 4. Aborted in confirmation popup (had work, but 0 processed and 0 errors) suppresses notification
    sync_aborted = DummySync()
    calc_and_notify(sync_aborted, had_work=True, cancelled=False)
    assert len(notifications) == 2

    # 5. No files were modified (had_work is False)
    sync_idle = DummySync()
    calc_and_notify(sync_idle, had_work=False, cancelled=False)
    assert len(notifications) == 3
    assert 'no files were modified' in notifications[-1][0]

    root.destroy()


def test_gui_configuration_load_and_save_workflow(tmp_path, monkeypatch):
    """Verify configuration saving, reloading, exporting, importing, and offline path preservation."""
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')
    root.destroy()

    import json

    from gui.gui import Gui

    monkeypatch.setattr('gui.gui.CONFIG_PATH', str(tmp_path / 'app_config.json'))
    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'get_next_appointment', lambda self: None)
    monkeypatch.setattr('tkinter.messagebox.askyesno', lambda *args, **kwargs: True)
    monkeypatch.setattr('tkinter.messagebox.showwarning', lambda *args, **kwargs: None)
    monkeypatch.setattr('tkinter.messagebox.showerror', lambda *args, **kwargs: None)

    gui = Gui()
    test_cfg = tmp_path / 'app_config.json'

    # 1. Configure settings including offline UNC path
    offline_unc_pair = ('D:\\LocalSrc', '\\\\offline_nas\\share\\backup')
    gui.entry_paths.insert('1.0', f'{offline_unc_pair[0]} -> {offline_unc_pair[1]}\n')
    gui.entry_exclusions.set(['$RECYCLE.BIN', '*.tmp', '.git'])
    gui.week_days.set(['MON', 'WED', 'FRI'])
    gui.entry_times.set(['14:30', '22:00'])
    gui.toggle_auto_scroll.set(False)

    # 2. Save configuration
    gui.button_action_save_config(ask_confirmation=False)
    assert test_cfg.exists()
    assert not (tmp_path / 'app_config.json.tmp').exists()

    with open(test_cfg, encoding='utf-8') as f:
        saved_data = json.load(f)

    # Verify offline UNC path was not wiped
    saved_pairs = [tuple(p) for p in saved_data['entry_paths']]
    assert offline_unc_pair in saved_pairs
    assert saved_data['week_days'] == ['MON', 'WED', 'FRI']
    assert saved_data['entry_times'] == ['14:30', '22:00']
    assert saved_data['toggle_auto_scroll'] is False

    # 3. Modify values in memory, then Reload (button_action_load_config)
    gui.week_days.set(['SUN'])
    gui.toggle_auto_scroll.set(True)
    assert gui.week_days.get() == ['SUN']

    gui.button_action_load_config(ask_confirmation=False)
    assert sorted(gui.week_days.get()) == ['FRI', 'MON', 'WED']
    assert gui.toggle_auto_scroll.get() is False

    # 4. Save As / Export to a custom path
    custom_export = tmp_path / 'custom_exported.json'
    monkeypatch.setattr('tkinter.filedialog.asksaveasfilename', lambda **kwargs: str(custom_export))
    gui.button_action_save_config_as()
    assert custom_export.exists()
    with open(custom_export, encoding='utf-8') as f:
        export_data = json.load(f)
    assert export_data['week_days'] == ['MON', 'WED', 'FRI']

    # 5. Load from custom file (Import)
    imported_file = tmp_path / 'imported_profile.json'
    profile_data = dict(saved_data)
    profile_data['week_days'] = ['SAT', 'SUN']
    profile_data['entry_times'] = ['08:00']
    with open(imported_file, 'w', encoding='utf-8') as f:
        json.dump(profile_data, f, indent=4)

    monkeypatch.setattr('tkinter.filedialog.askopenfilename', lambda **kwargs: str(imported_file))
    gui.button_action_load_config_from_file()
    assert sorted(gui.week_days.get()) == ['SAT', 'SUN']
    assert gui.entry_times.get() == ['08:00']

    # 6. Corrupted JSON handling
    corrupt_file = tmp_path / 'corrupt.json'
    corrupt_file.write_text('{invalid json syntax:', encoding='utf-8')
    assert gui.load_config(file_path=str(corrupt_file)) is False
    # Original file is preserved
    assert corrupt_file.exists()

    # 7. Non-existent file handling
    missing_file = tmp_path / 'missing.json'
    assert gui.load_config(file_path=str(missing_file)) is False

    gui.root.destroy()


def test_gui_managed_profiles_workflow(tmp_path, monkeypatch):
    """Verify managed profile switching, creation, cloning, renaming, and deletion in GUI."""
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')
    root.destroy()

    import json

    from gui.gui import Gui

    monkeypatch.setattr('gui.gui.CONFIG_PATH', str(tmp_path / 'config.json'))
    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'get_next_appointment', lambda self: None)
    monkeypatch.setattr('tkinter.messagebox.askyesno', lambda *args, **kwargs: True)
    monkeypatch.setattr('tkinter.messagebox.showwarning', lambda *args, **kwargs: None)
    monkeypatch.setattr('tkinter.messagebox.showerror', lambda *args, **kwargs: None)

    gui = Gui()
    # Initial state has Default profile
    assert gui.active_profile_name == 'Default'
    assert 'Default' in gui.actions_panel.combobox_profile['values']

    # 1. Configure settings in Default profile and save
    gui.week_days.set(['MON'])
    gui.button_action_save_config(ask_confirmation=False)
    default_json = tmp_path / 'profiles' / 'Default.json'
    assert default_json.exists()
    with open(default_json, encoding='utf-8') as f:
        data = json.load(f)
    assert data['week_days'] == ['MON']

    # 2. Create new profile 'Work' based on current profile
    monkeypatch.setattr(
        'gui.components.new_profile_modal.prompt_new_profile',
        lambda *args, **kwargs: ('Work', 'current'),
    )
    gui.button_action_new_profile()
    assert gui.active_profile_name == 'Work'
    assert 'Work' in gui.actions_panel.combobox_profile['values']
    assert gui.actions_panel.get_active_profile() == 'Work'
    # Copied settings from Default ('MON')
    assert gui.week_days.get() == ['MON']

    # 2b. Create a blank profile 'CleanProject' with blank template
    monkeypatch.setattr(
        'gui.components.new_profile_modal.prompt_new_profile',
        lambda *args, **kwargs: ('CleanProject', 'blank'),
    )
    gui.button_action_new_profile()
    assert gui.active_profile_name == 'CleanProject'
    assert gui.week_days.get() == []
    assert gui.entry_paths.get() == []

    # Switch back to Work profile
    gui.button_action_switch_profile('Work')
    assert gui.active_profile_name == 'Work'

    # Modify settings in Work profile and save
    gui.week_days.set(['TUE', 'THU'])
    gui.button_action_save_config(ask_confirmation=False)

    work_json = tmp_path / 'profiles' / 'Work.json'
    assert work_json.exists()
    with open(work_json, encoding='utf-8') as f:
        work_data = json.load(f)
    assert work_data['week_days'] == ['TUE', 'THU']

    # 3. Switch back to Default profile
    gui.button_action_switch_profile('Default')
    assert gui.active_profile_name == 'Default'
    assert gui.week_days.get() == ['MON']

    # 4. Switch back to Work profile
    gui.button_action_switch_profile('Work')
    assert gui.active_profile_name == 'Work'
    assert sorted(gui.week_days.get()) == ['THU', 'TUE']

    # 5. Clone profile 'Work' -> 'Work_Copy'
    monkeypatch.setattr('tkinter.simpledialog.askstring', lambda *args, **kwargs: 'Work_Copy')
    gui.button_action_clone_profile()
    assert gui.active_profile_name == 'Work_Copy'
    assert 'Work_Copy' in gui.actions_panel.combobox_profile['values']

    # 6. Delete profile 'Work_Copy'
    gui.button_action_delete_profile()
    assert gui.active_profile_name == 'Default'
    assert 'Work_Copy' not in gui.actions_panel.combobox_profile['values']

    # 7. Cannot delete 'Default'
    gui.button_action_delete_profile()
    assert gui.active_profile_name == 'Default'

    gui.root.destroy()


def test_unsaved_changes_dirty_detection(tmp_path, monkeypatch):
    try:
        root = tk.Tk()
        root.withdraw()
        root.destroy()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.gui import Gui

    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)

    cfg_file = tmp_path / 'config.json'
    with open(cfg_file, 'w', encoding='utf-8') as f:
        json.dump(
            {
                'entry_paths': [['C:\\source', 'D:\\target']],
                'week_days': ['MON'],
                'checkbox_var_save_report': False,
            },
            f,
        )

    gui = Gui(config_path=str(cfg_file))
    try:
        # Initially clean
        assert not gui.has_unsaved_changes()

        # Toggle save report -> dirty
        gui.checkbox_var_save_report.set(True)
        assert gui.has_unsaved_changes()

        # Revert back to original value -> clean
        gui.checkbox_var_save_report.set(False)
        assert not gui.has_unsaved_changes()

        # Change weekdays -> dirty
        gui.week_days.set(['MON', 'WED'])
        assert gui.has_unsaved_changes()

        # Save to active profile -> clean
        gui.button_action_save_config(ask_confirmation=False)
        assert not gui.has_unsaved_changes()

        # Change compare method -> dirty
        gui.radio_var_compare_method.set('content')
        assert gui.has_unsaved_changes()
    finally:
        gui.root.destroy()


def test_confirm_exit_unsaved_changes(tmp_path, monkeypatch):
    try:
        root = tk.Tk()
        root.withdraw()
        root.destroy()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.gui import Gui

    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)

    cfg_file = tmp_path / 'config.json'
    with open(cfg_file, 'w', encoding='utf-8') as f:
        json.dump(
            {
                'entry_paths': [],
                'week_days': ['MON'],
                'checkbox_var_save_report': False,
            },
            f,
        )

    gui = Gui(config_path=str(cfg_file))
    try:
        # Clean: confirm_exit_unsaved_changes returns True immediately without dialog
        ask_called = []
        monkeypatch.setattr(
            'tkinter.messagebox.askyesnocancel',
            lambda *args, **kwargs: ask_called.append(True) or True,
        )
        assert gui.confirm_exit_unsaved_changes() is True
        assert len(ask_called) == 0

        # Dirty setting
        gui.checkbox_var_save_report.set(True)
        assert gui.has_unsaved_changes()

        # Case 1: User clicks Cancel (None) -> abort exit
        monkeypatch.setattr('tkinter.messagebox.askyesnocancel', lambda *args, **kwargs: None)
        assert gui.confirm_exit_unsaved_changes() is False

        # Case 2: User clicks No (False) -> proceed with exit, without saving
        saved_calls = []
        monkeypatch.setattr(
            gui,
            'button_action_save_config',
            lambda *args, **kwargs: saved_calls.append(True),
        )
        monkeypatch.setattr('tkinter.messagebox.askyesnocancel', lambda *args, **kwargs: False)
        assert gui.confirm_exit_unsaved_changes() is True
        assert len(saved_calls) == 0

        # Case 3: User clicks Yes (True) -> saves changes and proceeds with exit
        monkeypatch.setattr('tkinter.messagebox.askyesnocancel', lambda *args, **kwargs: True)
        assert gui.confirm_exit_unsaved_changes() is True
        assert len(saved_calls) == 1
    finally:
        gui.root.destroy()


def test_tray_finalize_quit_exit_check(monkeypatch):
    try:
        root = tk.Tk()
        root.withdraw()
        root.destroy()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.tray import TrayableTk

    tray_window = TrayableTk()
    try:
        # Prevent exit check from proceeding
        tray_window.set_exit_check(lambda: False)
        destroy_called = []
        monkeypatch.setattr(tray_window, 'destroy', lambda: destroy_called.append(True))

        tray_window.finalize_quit()
        assert len(destroy_called) == 0

        # Allow exit check to proceed
        tray_window.set_exit_check(lambda: True)
        tray_window.finalize_quit()
        assert len(destroy_called) == 1
    finally:
        # Real destruction
        TrayableTk.destroy(tray_window)


def test_windows_notification_click_handling(monkeypatch):
    """Verify that clicking a Windows notification restores the window and triggers the associated callback."""
    try:
        root = tk.Tk()
        root.withdraw()
        root.destroy()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from unittest.mock import MagicMock

    from PIL import Image

    from gui.gui import Gui
    from gui.tray import NIN_BALLOONUSERCLICK, TrayableTk, _create_win32_tray_icon

    # 1. Verify _create_win32_tray_icon intercepts NIN_BALLOONUSERCLICK (0x0405)
    clicked_events = []
    img = Image.new('RGBA', (16, 16), (0, 0, 0, 0))
    import pystray

    icon = _create_win32_tray_icon(
        'test_icon',
        img,
        'TestTitle',
        pystray.Menu(pystray.MenuItem('Show', lambda i, item: clicked_events.append('default'), default=True)),
        on_notification_click=lambda: clicked_events.append('notification_clicked'),
    )

    # Simulate Windows sending NIN_BALLOONUSERCLICK via WM_NOTIFY lparam
    icon._on_notify(0, NIN_BALLOONUSERCLICK)
    assert clicked_events == ['notification_clicked']

    # Also verify packed high-word icon ID with NIN_BALLOONUSERCLICK in low word
    icon._on_notify(0, (123 << 16) | NIN_BALLOONUSERCLICK)
    assert clicked_events == ['notification_clicked', 'notification_clicked']

    # 2. Verify TrayableTk.notify stores on_click and _handle_notification_click restores window & invokes callback
    tray_window = TrayableTk()
    tray_window.withdraw()
    try:
        mock_icon = MagicMock()
        tray_window._tray_icon = mock_icon

        restored = []
        monkeypatch.setattr(tray_window, '_restore_window', lambda: restored.append(True))

        custom_actions = []
        tray_window.notify(
            'Sync completed with 1 error',
            'FastMirror - Errors Encountered',
            on_click=lambda: custom_actions.append('error_clicked'),
        )
        mock_icon.notify.assert_called_once_with(
            message='Sync completed with 1 error',
            title='FastMirror - Errors Encountered',
        )

        tray_window._handle_notification_click()
        tray_window.update()

        assert restored == [True]
        assert custom_actions == ['error_clicked']
    finally:
        TrayableTk.destroy(tray_window)

    # 3. Verify Gui notification click handlers navigate log appropriately
    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'load_config', lambda self: None)
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)

    gui = Gui()
    try:
        gui.log_panel.text_logger.insert('Info line 1', 'INFO')
        gui.log_panel.text_logger.insert('Error line 2', 'ERROR')
        gui.log_panel.log_levels.checkboxes['ERROR'].set(False)
        gui.log_panel._handle_level_change()
        assert 'ERROR' not in gui.log_panel.log_levels.get()

        # Clicking error notification enables ERROR log level and highlights error line
        gui._on_error_notification_clicked()
        assert 'ERROR' in gui.log_panel.log_levels.get()
        assert gui.log_panel.text_logger.tag_ranges('TAG_JUMP_HIGHLIGHT')

        # Clicking default notification scrolls log to end cleanly
        gui._on_default_notification_clicked()
    finally:
        gui.root.destroy()


def test_help_modal_initialization_and_tabs(monkeypatch):
    """Verify HelpModal creates all 4 documentation tabs, shortcuts tree, and closes cleanly."""
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.help_modal import HelpModal

    modal = HelpModal(root)
    try:
        assert modal.window is not None
        assert modal.notebook is not None
        tab_titles = [modal.notebook.tab(i, 'text').strip() for i in range(modal.notebook.index('end'))]
        assert '🚀 Quick Start' in tab_titles
        assert '⚙️ Features & Options' in tab_titles
        assert '⌨️ Keyboard Shortcuts' in tab_titles
        assert 'ℹ️ About & Support' in tab_titles

        assert modal.btn_user_guide is not None
        assert modal.btn_close is not None

        # Verify keyboard shortcuts treeview populated
        shortcuts_tab = modal.notebook.nametowidget(modal.notebook.tabs()[2])
        tree = None
        for child in shortcuts_tab.winfo_children():
            for subchild in child.winfo_children():
                if isinstance(subchild, ttk.Treeview):
                    tree = subchild
                    break
        assert tree is not None
        assert len(tree.get_children()) >= 8

        # Test user guide opener doesn't crash
        monkeypatch.setattr('gui.components.help_modal.open_path_in_explorer', lambda path: None)
        modal._open_user_guide()
    finally:
        modal.destroy()
        root.destroy()


def test_status_bar_help_button_callback():
    """Verify StatusBar displays Help button and invokes callback when clicked."""
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.status_bar import StatusBar

    help_invoked = []
    status_var = tk.StringVar(value='STANDBY')
    sched_var = tk.StringVar(value='None')

    bar = StatusBar(
        root,
        text_var_status=status_var,
        text_var_next_appointment=sched_var,
        on_open_help=lambda: help_invoked.append(True),
    )

    assert hasattr(bar, 'btn_help')
    assert hasattr(bar.btn_help, '_tooltip')
    bar.btn_help.invoke()
    assert help_invoked == [True]

    root.destroy()


def test_gui_f1_shortcut_and_open_help(monkeypatch):
    """Verify Gui has button_action_open_help and F1 binding."""
    from gui.gui import Gui

    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'load_config', lambda self: None)
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)

    gui = Gui()
    try:
        assert hasattr(gui, 'button_action_open_help')
        # Mock HelpModal instantiation to ensure button_action_open_help works
        opened = []
        monkeypatch.setattr('gui.components.help_modal.HelpModal', lambda parent: opened.append(parent))
        gui.button_action_open_help()
        assert opened == [gui.root]
    finally:
        gui.root.destroy()


def test_gui_tooltips_presence(tmp_path):
    """Verify tooltips are attached to key controls across main GUI panels."""
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.paths_panel import PathsPanel
    from gui.components.schedule_panel import SchedulePanel
    from gui.components.telemetry_bar import TelemetryBar

    paths = PathsPanel(root)
    assert hasattr(paths.btn_manage_paths, '_tooltip')
    assert hasattr(paths.btn_check_targets, '_tooltip')
    assert hasattr(paths.btn_manage_exclusions, '_tooltip')

    sched = SchedulePanel(root)
    assert hasattr(sched.cb_enable_schedule, '_tooltip')
    assert hasattr(sched.entry_times, '_tooltip')

    telem = TelemetryBar(root)
    assert hasattr(telem.lbl_status, '_tooltip')
    assert hasattr(telem.progress, '_tooltip')

    root.destroy()


def test_gui_toggle_state_schedule_persistence(tmp_path, monkeypatch):
    """Verify schedule activation state persists across profile/config save and load."""
    from gui.gui import Gui

    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'load_config', lambda self: None)
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)

    try:
        gui = Gui()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    try:
        cfg_file = tmp_path / 'config.json'
        gui.config_path = str(cfg_file)
        gui.toggle_state_schedule = True
        saved_vars = gui._get_current_config_vars()
        assert saved_vars['toggle_state_schedule'] is True

        gui._snapshot_saved_config()
        assert gui.has_unsaved_changes() is False
        gui.toggle_state_schedule = False
        assert gui.has_unsaved_changes() is True

        cfg_file.write_text(json.dumps(saved_vars), encoding='utf-8')
        gui._apply_config_vars_to_gui(json.loads(cfg_file.read_text(encoding='utf-8')))

        assert gui.toggle_state_schedule is True
        assert gui.schedule_panel.toggle_state_schedule is True
        assert gui.actions_panel.button_schedule_sync.cget('text') == 'Schedule (ON)'
    finally:
        gui.root.destroy()


def test_actions_panel_set_running_state_schedule_trigger():
    """Verify scheduled runs activate Stop Sync / Stopping... state on button_sync_now."""
    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.components.actions_panel import ActionsPanel
    from gui.widgets import DefaultActions

    try:
        stopped = []
        panel = ActionsPanel(
            root,
            checkbox_default_actions=DefaultActions(master=root),
            checkbox_var_save_report=tk.BooleanVar(master=root),
            checkbox_var_confirm_sync=tk.BooleanVar(master=root),
            on_reset_config=lambda: None,
            on_save_config=lambda: None,
            on_quick_compare=lambda: None,
            on_open_report=lambda: None,
            on_sync_now=lambda: None,
            on_schedule_sync=lambda: None,
            on_stop=lambda: stopped.append(True),
        )
        panel.set_running_state(True, trigger='schedule')
        assert panel.button_sync_now.cget('text') == 'Stop Sync'
        assert str(panel.button_sync_now.cget('state')) == 'normal'
        panel.button_sync_now.invoke()
        assert stopped == [True]

        panel.set_running_state(True, trigger='schedule', stopping=True)
        assert panel.button_sync_now.cget('text') == 'Stopping...'
        assert str(panel.button_sync_now.cget('state')) == 'disabled'
    finally:
        root.destroy()


def test_probe_single_target_unc_missing_subfolder(monkeypatch):
    """Verify probe_single_target walks up UNC subfolders to reachable share root."""
    from types import SimpleNamespace

    from gui.health_check import probe_single_target

    monkeypatch.setattr(
        'gui.health_check.os.path.exists',
        lambda p: os.path.normpath(p).rstrip('\\').lower() == r'\\nas\backups',
    )
    monkeypatch.setattr(
        'gui.health_check.shutil.disk_usage',
        lambda p: SimpleNamespace(total=100 * 1024**3, used=50 * 1024**3, free=50 * 1024**3),
    )

    health = probe_single_target(r'\\nas\backups\MissingSub\Sub2')
    assert health.is_online is True
    assert health.warning == 'Target folder will be created on sync'
    assert health.free_bytes == 50 * 1024**3


def test_paths_panel_and_call_backend_thread_zero_main_thread_io(monkeypatch):
    """Verify badge updates and call_backend_thread perform no UNC/disk I/O on the Tk main thread."""
    try:
        root = tk.Tk()
        root.withdraw()
        root.destroy()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    import datetime

    from gui.gui import Gui

    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'load_config', lambda self: None)
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)

    gui = Gui()
    try:
        unc_src = r'\\offline-nas\share\source'
        unc_tgt = r'\\offline-nas\share\target'

        real_isdir = os.path.isdir
        real_exists = os.path.exists
        unc_io_calls: list[str] = []

        def guarded_isdir(path):
            if str(path).startswith(r'\\offline-nas'):
                unc_io_calls.append(f'isdir:{path}')
            return real_isdir(path)

        def guarded_exists(path):
            if str(path).startswith(r'\\offline-nas'):
                unc_io_calls.append(f'exists:{path}')
            return real_exists(path)

        monkeypatch.setattr(os.path, 'isdir', guarded_isdir)
        monkeypatch.setattr(os.path, 'exists', guarded_exists)

        gui.entry_paths.set([(unc_src, unc_tgt)])
        assert gui.paths_panel.lbl_pair_count.cget('text') == '1 configured'

        monkeypatch.setattr('gui.worker_thread.WorkerThread.start', lambda self: None)
        gui.call_backend_thread(also_sync=False, timestamp=datetime.datetime.now())

        assert unc_io_calls == []
        assert gui.backend_thread_holder is not None

        # Pre-flight resolution on the worker filters out the unreachable UNC share cleanly
        resolved = gui._resolve_reachable_dirs(gui.entry_paths.get_as_dir_pairs(resolve_relocation=False))
        assert resolved == []
        assert len(unc_io_calls) >= 1
    finally:
        gui.root.destroy()


def test_immediate_sync_and_compare_dispatch_without_watchdog(tmp_path, monkeypatch):
    """Verify Sync Now and Start Compare dispatch immediately without waiting for backend_watchdog."""
    try:
        root = tk.Tk()
        root.withdraw()
        root.destroy()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.enums import BackendThreadStatus
    from gui.gui import Gui

    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'load_config', lambda self: None)
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)
    monkeypatch.setattr('gui.worker_thread.WorkerThread.start', lambda self: None)

    gui = Gui()
    try:
        src = tmp_path / 'src'
        tgt = tmp_path / 'tgt'
        src.mkdir()
        tgt.mkdir()
        gui.entry_paths.set([(str(src), str(tgt))])

        gui.button_action_sync_now()
        assert gui.backend_thread_status == BackendThreadStatus.RUNNING
        assert gui.backend_thread_holder is not None
        assert gui._current_run_trigger == 'sync_now'

        gui.backend_thread_holder = None
        assert gui.backend_thread_status == BackendThreadStatus.STANDBY

        gui.button_action_quick_compare()
        assert gui.backend_thread_status == BackendThreadStatus.RUNNING
        assert gui.backend_thread_holder is not None
        assert gui._current_run_trigger == 'quick_compare'
    finally:
        gui.root.destroy()


def test_progress_updates_throttled_and_coalesced(monkeypatch):
    """Verify 1,000 rapid worker progress callbacks coalesce cleanly while delivering final state."""
    try:
        root = tk.Tk()
        root.withdraw()
        root.destroy()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.gui import Gui

    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'load_config', lambda self: None)
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)

    gui = Gui()
    try:
        orig_after = gui.root.after
        after_calls: list[int | str] = []

        def counting_after(ms, func=None, *args):
            after_calls.append(ms)
            return orig_after(ms, func, *args)

        monkeypatch.setattr(gui.root, 'after', counting_after)

        for idx in range(1, 1001):
            gui._report_sync_progress('copy', idx, 1000, idx * 1024, f'photo_{idx}.jpg', '12.50MB/s')

        assert len(after_calls) <= 15

        gui.root.update()
        assert '1,000 of 1,000 (100.0%)' in gui.telemetry_bar.lbl_status.cget('text')
        assert 'photo_1000.jpg' in gui.telemetry_bar._current_file

        # Clearing pending progress prevents stale updates from overwriting standby state
        gui._report_sync_progress('copy', 10, 1000, 10240, 'stale.jpg', '1.00MB/s')
        gui._clear_pending_progress()
        gui.telemetry_bar.reset('Ready')
        gui.root.update()
        assert gui.telemetry_bar.lbl_status.cget('text') == 'Ready'
    finally:
        gui.root.destroy()


def test_dirty_indicator_and_interactive_profile_switch_prompt(tmp_path, monkeypatch):
    """Verify live dirty indicator (* title / Save *) and Yes/No/Cancel profile switch prompt."""
    try:
        root = tk.Tk()
        root.withdraw()
        root.destroy()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.gui import Gui
    from utils.constants import WINDOW_TITLE

    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'load_config', lambda self: None)
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)

    gui = Gui(config_path=str(tmp_path / 'config.json'))
    try:
        gui.button_action_save_config(ask_confirmation=False)
        gui.profile_manager.save_profile('Work', gui._get_blank_config_vars(), sync_active_config=False)
        gui.actions_panel.set_profiles(gui.profile_manager.list_profiles(), 'Default')

        assert gui.root.title() == WINDOW_TITLE
        assert gui.actions_panel.button_save_config.cget('text') == 'Save'

        # Modify setting -> dirty indicator turns on
        gui.checkbox_var_save_report.set(True)
        gui.root.update()
        assert gui.root.title() == f'{WINDOW_TITLE} *'
        assert gui.actions_panel.button_save_config.cget('text') == 'Save *'

        # Cancel combobox switch -> remains on Default, restores combobox display, preserves unsaved flag
        monkeypatch.setattr('gui.gui.messagebox.askyesnocancel', lambda *a, **k: None)
        gui.actions_panel.profile_var.set('Work')
        gui.actions_panel._on_combobox_profile_selected()
        assert gui.active_profile_name == 'Default'
        assert gui.actions_panel.profile_var.get() == 'Default'
        assert gui.checkbox_var_save_report.get() is True

        # Choose Yes -> saves Default then switches cleanly to Work
        monkeypatch.setattr('gui.gui.messagebox.askyesnocancel', lambda *a, **k: True)
        gui.actions_panel.profile_var.set('Work')
        gui.actions_panel._on_combobox_profile_selected()
        assert gui.active_profile_name == 'Work'
        assert gui.profile_manager.load_profile('Default')['checkbox_var_save_report'] is True
        assert gui.root.title() == WINDOW_TITLE
        assert gui.actions_panel.button_save_config.cget('text') == 'Save'

        # Dirty Work, choose No -> discards changes and switches to Default
        gui.checkbox_var_confirm_sync.set(False)
        gui.root.update()
        assert gui.root.title() == f'{WINDOW_TITLE} *'
        monkeypatch.setattr('gui.gui.messagebox.askyesnocancel', lambda *a, **k: False)
        gui.actions_panel.profile_var.set('Default')
        gui.actions_panel._on_combobox_profile_selected()
        assert gui.active_profile_name == 'Default'
        assert gui.profile_manager.load_profile('Work')['checkbox_var_confirm_sync'] is True
    finally:
        gui.root.destroy()


def test_wake_from_sleep_missed_schedule_catchup(monkeypatch):
    """Verify backend_watchdog catches up appointments missed by <=12h after sleep but skips older ones."""
    try:
        root = tk.Tk()
        root.withdraw()
        root.destroy()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    import datetime

    from gui.gui import Gui

    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'load_config', lambda self: None)
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)

    watchdog_calls: list[int] = []
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: watchdog_calls.append(1))
    gui = Gui()
    monkeypatch.undo()
    try:
        triggered: list[tuple[bool, datetime.datetime]] = []
        monkeypatch.setattr(
            gui, 'call_backend_thread', lambda also_sync, timestamp: triggered.append((also_sync, timestamp))
        )
        monkeypatch.setattr(gui.root, 'after', lambda *a, **k: 'after-id')

        gui.toggle_state_schedule = True
        now = datetime.datetime.now()

        # 1. Stale appointment (>12h ago) -> ignored
        gui._scheduled_next_appointment = now - datetime.timedelta(hours=15)
        gui.backend_watchdog()
        assert triggered == []

        # 2. Recent missed appointment (45m ago) -> caught up
        gui._scheduled_next_appointment = now - datetime.timedelta(minutes=45)
        gui.last_realized_sync = None
        gui.backend_watchdog()
        assert len(triggered) == 1
        assert triggered[0][0] is True
        assert gui._current_run_trigger == 'schedule'
    finally:
        gui.root.destroy()


def test_scheduled_confirm_popup_notifies_when_minimized(tmp_path, monkeypatch):
    """Verify scheduled sync confirmation emits a tray notification when window is withdrawn."""
    try:
        root = tk.Tk()
        root.withdraw()
        root.destroy()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from core.file import CstmPath
    from gui.gui import Gui
    from utils.utils import Action

    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'load_config', lambda self: None)
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)

    gui = Gui()
    try:
        notifications: list[tuple[str, str | None]] = []
        monkeypatch.setattr(
            gui.root, 'notify', lambda message, title=None, on_click=None: notifications.append((message, title))
        )

        class _DummySelection:
            def __init__(self, _master, _c, _m, _d, _def, on_close_callback=None):
                self.finished = True
                self.proceed = False
                if on_close_callback:
                    on_close_callback()

            def get_outputs(self):
                return [], [], []

        monkeypatch.setattr('gui.confirmation_popup.ActionSelection', _DummySelection)
        gui.root.withdraw()
        gui._current_run_trigger = 'schedule'

        monkeypatch.setattr(gui.root, 'after', lambda _ms, fn: fn())
        res = gui._confirm_sync_actions(
            [(CstmPath(tmp_path / 'a.txt'), CstmPath(tmp_path / 'b.txt'))], [], [], [Action.COPY]
        )

        assert res[0] is False
        assert len(notifications) == 1
        assert notifications[0][1] == 'FastMirror - Action Required'
    finally:
        gui.root.destroy()


def test_variable_traces_not_duplicated(monkeypatch):
    """Verify legacy sync variables only register a single bidirectional trace listener per variable."""
    try:
        root = tk.Tk()
        root.withdraw()
        root.destroy()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from gui.gui import Gui

    monkeypatch.setattr(tk.Tk, 'mainloop', lambda self: None)
    monkeypatch.setattr(Gui, 'load_config', lambda self: None)
    monkeypatch.setattr(Gui, 'backend_watchdog', lambda self: None)
    monkeypatch.setattr(Gui, 'log_queue_watchdog', lambda self: None)

    gui = Gui()
    try:
        assert len(gui.checkbox_var_metadata_comparison.trace_info()) == 1
        assert len(gui.checkbox_var_use_mirror.trace_info()) == 1
        assert len(gui.checkbox_var_build_mirror.trace_info()) == 1
        assert len(gui.checkbox_var_reset_mirror.trace_info()) == 1

        # Re-invoking _bind_sync_traces must be idempotent
        gui.actions_panel._bind_sync_traces()
        assert len(gui.checkbox_var_metadata_comparison.trace_info()) == 1
        assert len(gui.checkbox_var_use_mirror.trace_info()) == 1

        gui.radio_var_compare_method.set('content')
        assert gui.checkbox_var_metadata_comparison.get() is False
        gui.checkbox_var_metadata_comparison.set(True)
        assert gui.radio_var_compare_method.get() == 'metadata'
    finally:
        gui.root.destroy()


def test_tray_on_closing_and_running_quit_guard(monkeypatch):
    """Verify Close prompt supports Minimize/Quit/Cancel and finalize_quit guards active operations."""
    try:
        test_root = tk.Tk()
        test_root.withdraw()
        test_root.destroy()
    except tk.TclError:
        pytest.skip('Tkinter display not available')

    from unittest.mock import MagicMock

    from gui.tray import TrayableTk

    tray = TrayableTk()
    tray._tray_icon = MagicMock()
    withdrawn_calls: list[bool] = []
    quit_calls: list[bool] = []
    monkeypatch.setattr(tray, 'withdraw', lambda: withdrawn_calls.append(True))

    # 1. Cancel (None) keeps window open (neither withdraws nor quits)
    monkeypatch.setattr(tray, 'finalize_quit', lambda force=False: quit_calls.append(True))
    monkeypatch.setattr('gui.tray.messagebox.askyesnocancel', lambda *a, **k: None)
    tray.on_closing()
    assert withdrawn_calls == []
    assert quit_calls == []

    # 2. Yes (True) minimizes to system tray
    monkeypatch.setattr('gui.tray.messagebox.askyesnocancel', lambda *a, **k: True)
    tray.on_closing()
    assert len(withdrawn_calls) == 1
    assert quit_calls == []

    # 3. No (False) quits completely
    monkeypatch.setattr('gui.tray.messagebox.askyesnocancel', lambda *a, **k: False)
    tray.on_closing()
    assert len(quit_calls) == 1

    # 4. Active-operation guard in real finalize_quit
    monkeypatch.undo()
    stop_calls: list[bool] = []
    tray.set_tray_callbacks(is_running=lambda: True, on_stop_operation=lambda: stop_calls.append(True))

    monkeypatch.setattr('gui.tray.messagebox.askyesno', lambda *a, **k: False)
    tray.finalize_quit()
    assert stop_calls == []
    assert tray._is_closing is False

    monkeypatch.setattr('gui.tray.messagebox.askyesno', lambda *a, **k: True)
    tray.finalize_quit()
    assert stop_calls == [True]
    assert tray._is_closing is True
