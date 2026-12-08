"""Exercise real Windows local IPC using separate processes."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def worker():
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from single_instance import SingleInstance
    app = QApplication([])
    name, report, *paths = sys.argv[2:]
    instance = SingleInstance(app, name=name)
    if not instance.start(paths):
        return

    def record(items):
        with open(report, "a", encoding="utf-8") as stream:
            stream.write(json.dumps({"pid": os.getpid(), "paths": items}, ensure_ascii=False) + "\n")

    instance.openRequested.connect(record)
    record([str(Path(path).resolve()) for path in paths])
    QTimer.singleShot(15000, app.quit)
    try:
        app.exec()
    finally:
        instance.close()


class SingleInstanceTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.report = Path(self.folder.name) / "events.jsonl"
        self.name = "PDFReader-test-" + uuid.uuid4().hex
        self.processes = []

    def tearDown(self):
        for process in self.processes:
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=10)
        self.folder.cleanup()

    def launch(self, *paths):
        process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()),
                                    "--worker", self.name, str(self.report), *map(str, paths)])
        self.processes.append(process)
        return process

    def events(self, count):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                lines = self.report.read_text(encoding="utf-8").splitlines()
                events = [json.loads(line) for line in lines]
                if len(events) >= count:
                    return events
            except (OSError, ValueError):
                pass
            time.sleep(0.05)
        self.fail(f"Did not receive {count} requests")

    def test_forward_unicode_multiple_files_and_empty_launch(self):
        first = self.launch(ROOT / "tests/fixtures/blank.pdf")
        self.events(1)
        paths = [Path(self.folder.name) / "中文 空格.pdf", ROOT / "tests/fixtures/sample.pdf"]
        second = self.launch(*paths)
        self.assertEqual(second.wait(timeout=12), 0)
        self.assertEqual(self.events(2)[1]["paths"], list(map(str, paths)))
        third = self.launch()
        self.assertEqual(third.wait(timeout=12), 0)
        events = self.events(3)
        self.assertEqual(events[2]["paths"], [])
        self.assertEqual({event["pid"] for event in events}, {first.pid})

    def test_simultaneous_launches_choose_one_owner(self):
        processes = [self.launch(ROOT / f"file-{index}.pdf") for index in range(4)]
        events = self.events(4)
        self.assertEqual(len({event["pid"] for event in events}), 1)
        self.assertEqual({event["paths"][0] for event in events},
                         {str(ROOT / f"file-{index}.pdf") for index in range(4)})
        owner = events[0]["pid"]
        for process in processes:
            if process.pid != owner:
                self.assertEqual(process.wait(timeout=10), 0)

    def test_restart_after_owner_crash(self):
        first = self.launch(ROOT / "first.pdf")
        self.events(1)
        first.terminate()
        first.wait(timeout=10)
        second = self.launch(ROOT / "second.pdf")
        self.assertEqual(self.events(2)[1]["pid"], second.pid)

    def test_invalid_request_does_not_reach_window(self):
        from PySide6.QtCore import QCoreApplication
        from PySide6.QtNetwork import QLocalSocket
        app = QCoreApplication.instance() or QCoreApplication([])
        self.launch(ROOT / "first.pdf")
        self.events(1)
        for payload in [b'{broken\n', b'["relative.pdf"]\n', b'{}\n']:
            socket = QLocalSocket()
            socket.connectToServer(self.name)
            self.assertTrue(socket.waitForConnected(3000))
            self.assertTrue(socket.waitForReadyRead(3000))
            socket.readAll()
            socket.write(payload)
            socket.flush()
            self.assertTrue(socket.waitForReadyRead(3000))
            self.assertEqual(bytes(socket.readAll()), b"ERROR\n")
            socket.abort()
        valid = self.launch(ROOT / "last.pdf")
        self.assertEqual(valid.wait(timeout=12), 0)
        self.assertEqual(len(self.events(2)), 2)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        worker()
    else:
        unittest.main(verbosity=2)
