import sys
from pathlib import Path

# The embedded Python used for Windows builds does not add the script directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from reader import create_application, ReaderWindow


if __name__ == "__main__":
    app = create_application()
    window = ReaderWindow()
    window.show()
    window.open_documents(sys.argv[1:])
    sys.exit(app.exec())
