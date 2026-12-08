"""Build the Windows portable folder. Run with Windows Python 3.13 x64."""
import importlib.metadata
import os
from pathlib import Path
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from version import VERSION


def main():
    if sys.platform != "win32":
        raise SystemExit("Run this script with Windows Python, not WSL Python.")
    if not re.fullmatch(r"\d+\.\d+\.\d+", VERSION):
        raise SystemExit("VERSION must have the form x.x.x")
    version_tuple = tuple(int(part) for part in VERSION.split(".")) + (0,)
    if any(part > 65535 for part in version_tuple):
        raise SystemExit("Windows version fields must not exceed 65535")
    os.chdir(ROOT)
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    version_file = build / "windows-version.txt"
    version_file.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={version_tuple!r}, prodvers={version_tuple!r},
    mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('FileDescription', 'PDF Reader'),
    StringStruct('FileVersion', '{VERSION}'),
    StringStruct('InternalName', 'PDFReader'),
    StringStruct('OriginalFilename', 'PDFReader.exe'),
    StringStruct('ProductName', 'PDF Reader'),
    StringStruct('ProductVersion', '{VERSION}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])])
""", encoding="utf-8")
    import PyInstaller.__main__
    PyInstaller.__main__.run([
        "--noconfirm", "--clean", "--windowed", "--onedir",
        "--name", "PDFReader", "--icon", str(ROOT / "assets" / "app.ico"),
        "--version-file", str(version_file),
        "--add-data", f"{ROOT / 'assets'};assets",
        "--distpath", str(build / "package"),
        "--workpath", str(build / "pyinstaller"),
        "--specpath", str(build),
        str(ROOT / "main.py"),
    ])

    package = build / "package" / "PDFReader"
    shutil.copyfile(ROOT / "README.md", package / "使用说明.md")
    shutil.copyfile(ROOT / "BUILD.md", package / "BUILD.md")
    shutil.copyfile(ROOT / "CHANGELOG.md", package / "CHANGELOG.md")
    shutil.copyfile(ROOT / "THIRD_PARTY_NOTICES.md", package / "THIRD_PARTY_NOTICES.md")
    (package / "VERSION.txt").write_text(VERSION + "\n", encoding="utf-8")
    licenses = package / "licenses"
    shutil.copytree(ROOT / "licenses", licenses, dirs_exist_ok=True)
    for name in ("PySide6", "PySide6_Essentials", "PySide6_Addons", "shiboken6", "pyinstaller"):
        dist = importlib.metadata.distribution(name)
        for file in dist.files or []:
            if ".dist-info/licenses/" in str(file):
                source = Path(dist.locate_file(file))
                target = licenses / name / source.name
                target.parent.mkdir(exist_ok=True)
                shutil.copyfile(source, target)
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    if python_license.exists():
        shutil.copyfile(python_license, licenses / "Python-LICENSE.txt")

    release = ROOT / "release"
    # Replace only our previous generated release, never an unknown directory.
    if release.exists():
        if not (release / "VERSION.txt").is_file():
            raise SystemExit("release exists without VERSION.txt; refusing to replace it.")
        shutil.rmtree(release)
    shutil.copytree(package, release)
    print(f"Ready: {release / 'PDFReader.exe'} ({VERSION})")


if __name__ == "__main__":
    main()
