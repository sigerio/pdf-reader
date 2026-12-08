import sys
from pathlib import Path

# The embedded Python used for Windows builds does not add the script directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from reader import create_application, ReaderWindow
from single_instance import SingleInstance
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMessageBox


if __name__ == "__main__":
    app = create_application()
    try:
        instance = SingleInstance(app)
        primary = instance.start(sys.argv[1:])
    except (OSError, RuntimeError, ValueError) as error:
        QMessageBox.warning(None, "无法打开 PDF Reader", str(error))
        sys.exit(1)
    if not primary:
        sys.exit(0)
    window = ReaderWindow()
    instance.openRequested.connect(window.open_external_documents)
    instance.dispatching = True
    try:
        window.open_external_documents(sys.argv[1:])
    finally:
        instance.dispatching = False
    QTimer.singleShot(0, instance.dispatch)
    try:
        sys.exit(app.exec())
    finally:
        instance.close()
