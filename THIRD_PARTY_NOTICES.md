# Third-party components

This portable build uses the official Windows x64 wheels from PyPI.
The application does not require a separately installed Python or Qt runtime.

| Component | Version | License / source |
| --- | --- | --- |
| CPython | 3.13.7 in the initial build | PSF license; https://www.python.org/ |
| PySide6 / Shiboken6 | 6.10.2 | LGPLv3 / GPL / commercial; https://pypi.org/project/PySide6/6.10.2/ |
| Qt Core, Gui, Widgets, SVG | 6.10.2 | LGPLv3 / GPL / commercial; https://www.qt.io/licensing/ |
| Qt PDF / PDF Widgets | 6.10.2 | GPLv3 / commercial; https://doc.qt.io/qt-6/qtpdf-index.html#licenses |
| PDFium and its dependencies | Included in Qt PDF | BSD-style and other third-party terms; https://doc.qt.io/qt-6/qtwebengine-licensing.html |
| PyInstaller bootloader | 6.19.0 | GPL with bootloader exception; https://pyinstaller.org/ |

Copies of the primary license texts are in `licenses/`. Qt's third-party attributions
and source are available at https://code.qt.io/cgit/qt/qtwebengine.git/tree/?h=v6.10.2
and https://download.qt.io/archive/qt/6.10/6.10.2/submodules/ .

The LGPL terms for the bindings do not replace Qt PDF's GPL/commercial terms.
Before distributing this application to third parties, provide the required notices
and corresponding source under compatible terms, or obtain appropriate commercial licenses.
This build has not been commercially signed.
