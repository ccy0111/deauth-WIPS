"""Tkinter user interface for the Linux WIPS desktop application."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import tkinter as tk
from tkinter import ttk
from typing import Callable, TypeVar

from .demo import DemoSession
from .records import AttackRecordStore
from .settings import (
    SUPPORTED_LANGUAGES,
    DesktopSettings,
    load_settings,
    save_settings,
    set_autostart,
)
from .systemd import ServiceStatus, SystemdService


_T = TypeVar("_T")

_TEXT = {
    "ko": {
        "title": "Deauth WIPS",
        "start": "감시 시작",
        "demo_start": "시연 시작",
        "demo_stop": "시연 종료",
        "demo_mode": "DEMO · 합성 입력",
        "demo_wait": "합성 입력 대기 중 · 터미널에서 deauth-wips-mock-streamer 실행",
        "demo_error": "시연 실패: {error}",
        "refresh": "기록 새로고침",
        "autostart": "로그인 시 자동 실행",
        "language": "언어",
        "total": "누적 공격",
        "occurred_at": "발생 시각 (UTC)",
        "source_id": "캡처 세션",
        "group_key": "탐지 그룹",
        "service_active": "서비스 실행 중",
        "service_inactive": "서비스 중지됨",
        "service_unknown": "서비스 상태 확인 중",
        "enabled": "자동 시작 활성",
        "disabled": "자동 시작 비활성",
        "records_error": "공격 기록을 읽을 수 없습니다",
        "invalid_records": "읽을 수 없는 레코드 {count}개 제외",
        "settings_error": "설정을 저장하지 못했습니다: {error}",
        "service_error": "systemd 요청 실패: {error}",
        "service_started": "감시 서비스를 시작했습니다",
        "load_settings_error": "설정을 읽지 못해 기본값으로 시작합니다: {error}",
        "language_ko": "한국어",
        "language_en": "English",
    },
    "en": {
        "title": "Deauth WIPS",
        "start": "Start monitoring",
        "demo_start": "Start demo",
        "demo_stop": "Stop demo",
        "demo_mode": "DEMO · Synthetic input",
        "demo_wait": "Waiting for synthetic input · Run deauth-wips-mock-streamer in a terminal",
        "demo_error": "Demo failed: {error}",
        "refresh": "Refresh records",
        "autostart": "Launch at login",
        "language": "Language",
        "total": "Confirmed attacks",
        "occurred_at": "Occurred at (UTC)",
        "source_id": "Capture session",
        "group_key": "Detection group",
        "service_active": "Service running",
        "service_inactive": "Service stopped",
        "service_unknown": "Checking service status",
        "enabled": "Autostart enabled",
        "disabled": "Autostart disabled",
        "records_error": "Unable to read attack records",
        "invalid_records": "Skipped {count} unreadable record(s)",
        "settings_error": "Could not save settings: {error}",
        "service_error": "systemd request failed: {error}",
        "service_started": "Monitoring service started",
        "load_settings_error": "Could not read settings; using defaults: {error}",
        "language_ko": "한국어",
        "language_en": "English",
    },
}


class DesktopApp:
    demo_session: DemoSession | None = None
    _live_refresh: str | None = None

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.record_store = AttackRecordStore()
        self.service = SystemdService()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="wips-desktop")
        self._closing = False
        self._status_message = ""
        self._settings_error = ""
        try:
            self.settings = load_settings()
        except (OSError, UnicodeError, ValueError, TypeError) as error:
            self.settings = DesktopSettings()
            self._settings_error = str(error)

        self.root.geometry("780x460")
        self.root.minsize(640, 360)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self._build_widgets()
        self._render_language()
        if self._settings_error:
            self._set_status(self._text("load_settings_error").format(error=self._settings_error))
        self.refresh_records()
        self._run_service_task(self.service.status, self._show_service_status)

    def _build_widgets(self) -> None:
        self.toolbar = ttk.Frame(self.root, padding=(16, 14))
        self.toolbar.pack(fill="x")

        self.start_button = ttk.Button(self.toolbar, command=self.start_monitoring)
        self.start_button.pack(side="left")
        self.demo_button = ttk.Button(self.toolbar, command=self.toggle_demo)
        self.demo_button.pack(side="left", padx=(8, 0))
        self.refresh_button = ttk.Button(self.toolbar, command=self.refresh_records)
        self.refresh_button.pack(side="left", padx=(8, 20))

        self.autostart_var = tk.BooleanVar(value=self.settings.autostart)
        self.autostart_check = ttk.Checkbutton(
            self.toolbar,
            variable=self.autostart_var,
            command=self._on_autostart_changed,
        )
        self.autostart_check.pack(side="right")

        self.language_var = tk.StringVar(value=self.settings.language)
        self.language_label = ttk.Label(self.toolbar)
        self.language_label.pack(side="right", padx=(16, 6))
        self.language_select = ttk.Combobox(
            self.toolbar,
            state="readonly",
            width=12,
            textvariable=self.language_var,
        )
        self.language_select.pack(side="right")
        self.language_select.bind("<<ComboboxSelected>>", self._on_language_changed)

        self.service_label = ttk.Label(self.root, padding=(16, 0, 16, 10))
        self.service_label.pack(fill="x")
        self.total_label = ttk.Label(self.root, padding=(16, 6, 16, 10))
        self.total_label.pack(fill="x")

        table_frame = ttk.Frame(self.root, padding=(16, 0, 16, 12))
        table_frame.pack(fill="both", expand=True)
        columns = ("occurred_at", "source_id", "group_key")
        self.records_table = ttk.Treeview(table_frame, columns=columns, show="headings")
        self.records_table.column("occurred_at", width=210, stretch=True)
        self.records_table.column("source_id", width=200, stretch=True)
        self.records_table.column("group_key", width=180, stretch=True)
        self.records_table.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.records_table.yview)
        scrollbar.pack(side="right", fill="y")
        self.records_table.configure(yscrollcommand=scrollbar.set)

        self.status_label = ttk.Label(self.root, anchor="w", padding=(16, 8))
        self.status_label.pack(fill="x")

    def _render_language(self) -> None:
        language = self.settings.language
        demo = self.demo_session is not None
        title = self._text("title")
        self.root.title(f"{title} · {self._text('demo_mode')}" if demo else title)
        self.start_button.configure(text=self._text("start"))
        self.demo_button.configure(text=self._text("demo_stop" if demo else "demo_start"))
        self.refresh_button.configure(text=self._text("refresh"))
        self.autostart_check.configure(text=self._text("autostart"))
        self.language_label.configure(text=self._text("language"))
        labels = tuple(self._text(f"language_{code}") for code in SUPPORTED_LANGUAGES)
        self.language_select.configure(values=labels)
        self.language_var.set(self._text(f"language_{language}"))
        self.records_table.heading("occurred_at", text=self._text("occurred_at"))
        self.records_table.heading("source_id", text=self._text("source_id"))
        self.records_table.heading("group_key", text=self._text("group_key"))
        self._render_service_status()
        if self._status_message:
            self.status_label.configure(text=self._status_message)

    def _on_language_changed(self, _event: tk.Event[tk.Misc]) -> None:
        selected = self.language_var.get()
        language = next(
            code
            for code in SUPPORTED_LANGUAGES
            if selected == self._text(f"language_{code}")
        )
        updated = DesktopSettings(autostart=self.settings.autostart, language=language)
        try:
            save_settings(updated)
        except (OSError, ValueError) as error:
            self.language_var.set(self._text(f"language_{self.settings.language}"))
            self._set_status(self._text("settings_error").format(error=error))
            return
        self.settings = updated
        self._render_language()
        self.refresh_records()

    def _on_autostart_changed(self) -> None:
        enabled = self.autostart_var.get()
        updated = DesktopSettings(autostart=enabled, language=self.settings.language)
        try:
            set_autostart(enabled)
            save_settings(updated)
        except (OSError, ValueError) as error:
            self.autostart_var.set(self.settings.autostart)
            self._set_status(self._text("settings_error").format(error=error))
            return
        self.settings = updated
        self._render_service_status()
        self._set_status(self._text("enabled" if enabled else "disabled"))

    def refresh_records(self) -> None:
        if self.demo_session is None and self._live_refresh is None:
            self._live_refresh = self.root.after(5000, self._refresh_live_records)
        try:
            snapshot = self.record_store.read_snapshot()
        except OSError:
            self.total_label.configure(text=self._text("records_error"))
            return

        for item in self.records_table.get_children():
            self.records_table.delete(item)
        for record in snapshot.recent_records:
            self.records_table.insert(
                "",
                "end",
                values=(record.occurred_at, record.source_id, record.group_key),
            )
        self.total_label.configure(text=f"{self._text('total')}: {snapshot.total_count}")
        if snapshot.invalid_count:
            self._set_status(
                self._text("invalid_records").format(count=snapshot.invalid_count)
            )

    def _refresh_live_records(self) -> None:
        self._live_refresh = None
        if self.demo_session is None:
            self.refresh_records()

    def toggle_demo(self) -> None:
        if self.demo_session is not None:
            self.demo_session.stop()
            self._restore_live_view()
            return
        try:
            session = DemoSession.start()
        except (OSError, ValueError) as error:
            self._set_status(self._text("demo_error").format(error=error))
            return
        self.demo_session = session
        self.record_store = AttackRecordStore(session.attack_directory)
        self.start_button.configure(state="disabled")
        self._set_status(self._text("demo_wait"))
        self._render_language()
        self._poll_demo(session)

    def _poll_demo(self, session: DemoSession) -> None:
        if self._closing or self.demo_session is not session:
            return
        code = session.process.poll()
        if code is not None:
            self._restore_live_view()
            error = session.error_message() or f"wipsd exited ({code})"
            self._set_status(self._text("demo_error").format(error=error))
            return
        self.refresh_records()
        self.root.after(500, lambda: self._poll_demo(session))

    def _restore_live_view(self) -> None:
        self.demo_session = None
        self.record_store = AttackRecordStore()
        self.start_button.configure(state="normal")
        self._set_status("")
        self._render_language()
        self.refresh_records()

    def start_monitoring(self) -> None:
        if self.demo_session is not None:
            return
        self.start_button.configure(state="disabled")
        self._run_service_task(self.service.enable_and_start, self._on_service_started)

    def _run_service_task(
        self,
        operation: Callable[[], _T],
        on_success: Callable[[_T], None],
    ) -> None:
        future = self.executor.submit(operation)

        def check_result() -> None:
            if self._closing:
                return
            if not future.done():
                self.root.after(100, check_result)
                return
            try:
                result = future.result()
            except Exception as error:
                self._set_status(self._text("service_error").format(error=error))
            else:
                on_success(result)
            finally:
                if self.demo_session is None:
                    self.start_button.configure(state="normal")

        self.root.after(100, check_result)

    def _on_service_started(self, status: ServiceStatus) -> None:
        self._show_service_status(status)
        if self.demo_session is None:
            self._set_status(self._text("service_started"))

    def _show_service_status(self, status: ServiceStatus) -> None:
        self._service_status = status
        self._render_service_status()

    def _render_service_status(self) -> None:
        if self.demo_session is not None:
            self.service_label.configure(text=self._text("demo_mode"))
            return
        status = getattr(self, "_service_status", None)
        if status is None:
            text = self._text("service_unknown")
        else:
            text = self._text("service_active" if status.active else "service_inactive")
            text += "  |  " + self._text("enabled" if status.enabled else "disabled")
        self.service_label.configure(text=text)

    def _set_status(self, message: str) -> None:
        self._status_message = message
        self.status_label.configure(text=message)

    def _text(self, key: str) -> str:
        return _TEXT[self.settings.language][key]

    def close(self) -> None:
        self._closing = True
        if self.demo_session is not None:
            self.demo_session.stop()
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    DesktopApp(root)
    root.mainloop()
