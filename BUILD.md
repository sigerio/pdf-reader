# Windows 构建说明

## 环境

- Windows 11 x64。
- Python 3.13 x64，已验证版本为 3.13.7。
- Git；通过 SSH 克隆需要配置 GitHub SSH 密钥。
- 首次安装依赖需要联网。构建完成的阅读器可离线运行。

使用 Windows PowerShell 或 Windows Terminal。WSL 的 Linux Python 不能生成此 Windows EXE。
无需单独安装 Qt SDK、C++ 编译器或 WebView2；Qt 由 PySide6 提供。

## 克隆与安装

```powershell
git clone git@github.com:sigerio/pdf-reader.git
cd pdf-reader
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-build.txt
```

没有配置 SSH 时，也可使用公开的 HTTPS 地址：

```powershell
git clone https://github.com/sigerio/pdf-reader.git
```

以上命令直接使用虚拟环境里的 Python，无需激活环境或修改 PowerShell 执行策略。
`requirements.txt` 固定 PySide6 版本，`requirements-build.txt` 固定 PyInstaller 和构建 hook 版本。

## 开发与测试

运行源码：

```powershell
.venv\Scripts\python.exe main.py
.venv\Scripts\python.exe main.py "C:\Documents\A.pdf" "C:\Documents\B.pdf"
```

运行功能测试：

```powershell
.venv\Scripts\python.exe tests\test_reader.py
.venv\Scripts\python.exe tests\test_single_instance.py
```

测试会显示 Qt 窗口，请在已登录的 Windows 桌面会话中运行。
测试 PDF 已包含在 `tests/fixtures`，无需准备个人文档。
覆盖多标签、搜索、目录、缩放、拖动、导航、中文、密码及文件资源释放。
单实例测试使用多个独立进程，验证文件转交、并发启动、异常退出恢复和非法通信输入。
截图写入 `build/validation`。

仅在需要重新生成 PDF 夹具时，额外安装 `pypdf` 并运行 `tests/make_fixtures.py`；
普通运行、测试和打包均不依赖它。

## 生成运行包

```powershell
.venv\Scripts\python.exe build.py
```

成功后的目录：

```text
release/
  PDFReader.exe
  _internal/               Python、Qt 和相关 DLL
  licenses/                第三方许可证
  VERSION.txt
  使用说明.md
  CHANGELOG.md
  THIRD_PARTY_NOTICES.md
```

双击 `release/PDFReader.exe` 运行。复制到其他 Windows 11 x64 电脑时必须复制整个
`release` 目录。目标电脑不需要安装 Python 或 Qt。

再次构建会替换本工具此前生成的 `release`，不要在其中保存个人文件。
源码仓库不提交 `release`、`build`、`.venv`、`.build-tools` 和 Python 缓存。

## 验证实际 EXE

```powershell
.venv\Scripts\python.exe tests\check_release.py
```

此检查使用精简环境变量启动实际发布包，验证中文文件路径、多文件打开、标签切换、
标签关闭和退出。它会短暂激活阅读器并发送快捷键，运行时请勿操作键盘或切换窗口。
还会再次启动 EXE，验证第二个文件转交到原窗口、重复文件复用标签和最小化恢复。
结果写入 `build/validation/release-check.json`，截图写入 `build/validation/release.png`。

## 版本与分发

1. 在 `version.py` 修改唯一版本号，格式为 `x.x.x`。
2. 更新 `CHANGELOG.md`。
3. 运行测试、构建和 EXE 验证。

窗口标题、EXE 文件属性和 `VERSION.txt` 由同一个版本号生成。
EXE 尚未进行代码签名；第三方授权及分发要求见 `THIRD_PARTY_NOTICES.md`。
