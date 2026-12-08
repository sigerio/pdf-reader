"""Forward external opens to the reader in the same Windows user session."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time

from PySide6.QtCore import QCoreApplication, QLockFile, QObject, QStandardPaths, QTimer, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


class SingleInstance(QObject):
    openRequested = Signal(list)
    MAX_MESSAGE = 1024 * 1024

    def __init__(self, parent=None, name=None):
        super().__init__(parent)
        directory = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)) / "PDFReader"
        directory.mkdir(parents=True, exist_ok=True)
        session = ""
        if sys.platform == "win32":
            import ctypes
            session_id = ctypes.c_ulong()
            if not ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(session_id)):
                raise OSError("无法确定 Windows 会话。")
            session = str(session_id.value)
        identity = str(directory).casefold() + session
        self.name = name or "PDFReader-" + hashlib.sha256(identity.encode()).hexdigest()[:24]
        self.lock = QLockFile(str(directory / (self.name + ".lock")))
        self.lock.setStaleLockTime(0)
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.server.newConnection.connect(self.accept_connections)
        self.connections = {}
        self.pending = []
        self.dispatching = False
        self.owns_lock = False

    def start(self, paths):
        """Return True for the primary process, False after acknowledged forwarding."""
        paths = [str(Path(path).resolve()) for path in paths]
        payload = json.dumps(paths, ensure_ascii=False).encode("utf-8") + b"\n"
        if len(payload) > self.MAX_MESSAGE:
            raise RuntimeError("一次打开的文件过多，请分批打开。")
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if self.lock.tryLock(0):
                self.owns_lock = True
                # The lock also serializes Windows named-pipe servers during simultaneous launches.
                QLocalServer.removeServer(self.name)
                if not self.server.listen(self.name):
                    error = self.server.errorString()
                    self.close()
                    raise RuntimeError(f"无法建立阅读器通信连接：{error}")
                return True
            if self.lock.error() != QLockFile.LockError.LockFailedError:
                raise RuntimeError("无法访问阅读器锁文件，请检查用户目录权限。")
            socket = QLocalSocket()
            socket.connectToServer(self.name)
            if not socket.waitForConnected(200):
                socket.abort()
                time.sleep(0.05)
                continue
            try:
                greeting = self.read_line(socket, 3000)
                pid = int(greeting)
                if sys.platform == "win32":
                    import ctypes
                    ctypes.windll.user32.AllowSetForegroundWindow(pid)
                socket.write(payload)
                socket.flush()
                if self.read_line(socket, 5000) != b"OK\n":
                    raise RuntimeError("已有窗口未接受文件，请稍后重试。")
                return False
            finally:
                socket.abort()
        raise RuntimeError("已有阅读器暂时无法响应，请关闭其对话框后重试。")

    @staticmethod
    def read_line(socket, timeout):
        deadline = time.monotonic() + timeout / 1000
        while not socket.canReadLine():
            remaining = int((deadline - time.monotonic()) * 1000)
            if remaining <= 0 or not socket.waitForReadyRead(remaining):
                raise RuntimeError("无法与已有阅读器通信，请稍后重试。")
        return bytes(socket.readLine())

    def accept_connections(self):
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            socket.setReadBufferSize(self.MAX_MESSAGE + 1)
            timer = QTimer(socket)
            timer.setSingleShot(True)
            timer.timeout.connect(socket.abort)
            timer.start(5000)
            self.connections[socket] = bytearray()
            socket.readyRead.connect(lambda s=socket: self.receive(s))
            socket.disconnected.connect(lambda s=socket: self.discard(s))
            socket.write(f"{QCoreApplication.applicationPid()}\n".encode())
            socket.flush()
            self.receive(socket)

    def discard(self, socket):
        self.connections.pop(socket, None)
        socket.deleteLater()

    def receive(self, socket):
        buffer = self.connections.get(socket)
        if buffer is None:
            return
        buffer.extend(bytes(socket.readAll()))
        if len(buffer) > self.MAX_MESSAGE:
            socket.abort()
            return
        if b"\n" not in buffer:
            return
        try:
            paths = json.loads(buffer.decode("utf-8"))
            if not isinstance(paths, list) or any(
                not isinstance(path, str) or "\0" in path or not Path(path).is_absolute()
                for path in paths
            ):
                raise ValueError("Invalid file paths")
        except (ValueError, UnicodeError):
            socket.write(b"ERROR\n")
            socket.disconnectFromServer()
            return
        self.connections.pop(socket, None)
        self.pending.append(paths)
        socket.write(b"OK\n")
        socket.flush()
        socket.disconnectFromServer()
        QTimer.singleShot(0, self.dispatch)

    def dispatch(self):
        # Opening a password dialog runs a nested event loop; serialize subsequent requests.
        if self.dispatching:
            return
        self.dispatching = True
        try:
            while self.pending:
                self.openRequested.emit(self.pending.pop(0))
        finally:
            self.dispatching = False

    def close(self):
        for socket in list(self.connections):
            socket.abort()
        self.server.close()
        if self.owns_lock:
            self.lock.unlock()
            self.owns_lock = False
