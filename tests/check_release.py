"""Launch the actual EXE with a clean environment and a different working directory."""
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from version import VERSION

from PySide6.QtWidgets import QApplication


def main():
    app = QApplication([])
    output = ROOT / "build" / "validation"
    output.mkdir(parents=True, exist_ok=True)
    sample = output / "中文 sample.pdf"
    shutil.copyfile(ROOT / "tests" / "fixtures" / "sample.pdf", sample)
    env = {key: value for key, value in os.environ.items()
           if key.upper() in {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE",
                              "LOCALAPPDATA", "APPDATA", "SYSTEMDRIVE"}}
    env["PATH"] = str(Path(os.environ["SYSTEMROOT"]) / "System32")
    process = subprocess.Popen([str(ROOT / "release" / "PDFReader.exe"),
                                str(ROOT / "tests" / "fixtures" / "blank.pdf"), str(sample)],
                               cwd=output, env=env)
    user32 = ctypes.windll.user32
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.IsIconic.argtypes = [wintypes.HWND]
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
    windows = []

    @callback_type
    def collect(hwnd, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == process.pid and user32.IsWindowVisible(hwnd):
            title = ctypes.create_unicode_buffer(1024)
            user32.GetWindowTextW(hwnd, title, len(title))
            windows.append((hwnd, title.value))
        return True

    started = time.monotonic()
    hwnd = None
    try:
        while time.monotonic() - started < 30:
            assert process.poll() is None, f"EXE exited early: {process.returncode}"
            windows.clear()
            user32.EnumWindows(collect, 0)
            match = next(((h, t) for h, t in windows if sample.name in t and VERSION in t), None)
            if match:
                hwnd, title = match
                break
            time.sleep(0.1)
        assert hwnd, f"Reader window did not appear; windows: {windows}"
        startup = round(time.monotonic() - started, 2)
        time.sleep(2)
        assert app.primaryScreen().grabWindow(hwnd).save(str(output / "release.png"))
        user32.SetForegroundWindow(hwnd)
        assert user32.GetForegroundWindow() == hwnd, "Cannot safely send shortcuts to the reader"

        def shortcut(key):
            user32.keybd_event(0x11, 0, 0, 0)  # Ctrl
            try:
                user32.keybd_event(key, 0, 0, 0)
                user32.keybd_event(key, 0, 2, 0)
            finally:
                user32.keybd_event(0x11, 0, 2, 0)

        def wait_title(name):
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                value = ctypes.create_unicode_buffer(1024)
                user32.GetWindowTextW(hwnd, value, len(value))
                if name in value.value:
                    return
                time.sleep(0.05)
            raise AssertionError(f"Expected {name} in title, got {value.value}")

        forwarded = output / "第二份 PDF.pdf"
        shutil.copyfile(sample, forwarded)
        user32.ShowWindow(hwnd, 6)  # Minimize the original window before the external open.
        second = subprocess.Popen([str(ROOT / "release" / "PDFReader.exe"), str(forwarded)],
                                  cwd=output, env=env)
        try:
            assert second.wait(timeout=15) == 0, "Second launch did not forward successfully"
        finally:
            if second.poll() is None:
                second.terminate()
                second.wait(timeout=10)
        wait_title(forwarded.name)
        assert not user32.IsIconic(hwnd), "Existing window was not restored"
        repeat = subprocess.run([str(ROOT / "release" / "PDFReader.exe"), str(forwarded)],
                                cwd=output, env=env, timeout=15)
        assert repeat.returncode == 0
        user32.SetForegroundWindow(hwnd)
        assert user32.GetForegroundWindow() == hwnd
        shortcut(0x57)  # Close the forwarded tab once; duplicates must not remain.
        wait_title(sample.name)
        shortcut(0x09)  # Ctrl+Tab
        wait_title("blank.pdf")
        shortcut(0x57)  # Ctrl+W
        wait_title(sample.name)
        user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
        assert process.wait(timeout=15) == 0
        report = {"version": VERSION, "platform": sys.getwindowsversion().build,
                  "exe": "release/PDFReader.exe", "window_title": title,
                  "startup_seconds": startup, "clean_environment": True,
                  "unicode_pdf_opened": True, "multi_file_launch": True,
                  "second_launch_forwarded": True, "duplicate_external_open_reused": True,
                  "minimized_window_restored": True,
                  "tab_switch_and_close": True, "exit_code": process.returncode}
        (output / "release-check.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=True, indent=2))
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=10)


if __name__ == "__main__":
    main()
