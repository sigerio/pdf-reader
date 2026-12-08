# PDF Reader

Windows 11 x64 的 PDF 阅读器，采用 Acrobat 风格的顶部标签页、阅读工具栏和左侧目录。
支持多文档阅读、缩放、搜索、手形拖动、文档目录和阅读导航。
采用 Qt6 官方 Python 绑定 PySide6 和 Qt PDF，不修改原 PDF。
当前版本见 `VERSION.txt`（发布包）或 `version.py`（源码）。

## 直接运行

打开 `release` 文件夹，双击 **PDFReader.exe**。
不需要安装 Python、Qt、WebView2，也不需要联网。

移动到其他位置或其他 Windows 11 x64 电脑时，请复制**整个 release 文件夹**。
`_internal` 中是必要的运行库，不能只复制 EXE 或删除此目录。
EXE 未进行商业代码签名。

首次使用时，右键 PDF →“打开方式”→“选择其他应用”，选择此目录下的
`PDFReader.exe` 并选择“始终”。之后双击 PDF 会打开阅读器；若阅读器已经运行，
文件会在原窗口中新增标签，重复文件切换到已有标签，最小化窗口恢复显示。
无需管理员权限。更新到此版本后，请先关闭旧版窗口再启动新版。

## 操作

| 操作 | 使用方式 |
| --- | --- |
| 打开 PDF | 点击“打开”或标签栏 ＋，或按 Ctrl + O；可多选，也可将多个 PDF 拖入窗口或 EXE 图标 |
| 切换标签 | 点击标签，或 Ctrl + Tab / Ctrl + Shift + Tab |
| 关闭标签 | 标签上的 ×，或 Ctrl + W / Ctrl + F4；右键标签可关闭其他 / 全部标签 |
| 标签排序 | 拖动顶部标签 |
| 翻页 / 跳页 | 上一页 / 下一页按钮；输入页码后按 Enter；Ctrl + Shift + N 聚焦页码 |
| 首页 / 末页 | Ctrl + Home / Ctrl + End |
| 上一视图 / 下一视图 | 工具栏 ← / →，或 Alt + ← / Alt + → |
| 放大 / 缩小 | 顶部 ＋ / −；Ctrl + 滚轮；Ctrl + ＋ / Ctrl + − |
| 指定缩放 | 输入百分比后按 Enter，范围 10%～500% |
| 适合整页 / 页宽 | “整页” / “页宽”，或 Ctrl + 0 / Ctrl + 2；Ctrl + 1 恢复实际大小 |
| 手形拖动 | 阅读区域按住鼠标左键拖动，滚轮上下滚动 |
| 搜索 | Ctrl + F 输入文字；Enter / F3 下一个，Shift + Enter / Shift + F3 上一个 |
| 关闭搜索 | 搜索栏“关闭”或 Esc，同时清除高亮 |
| 文档目录 | 左侧目录树点击跳转；顶部“目录”显示 / 隐藏侧栏 |

目录读取 PDF 自带书签，不自动生成目录。搜索依赖文档文字层；纯扫描图片无 OCR。
搜索不区分英文大小写。搜索结果会循环切换。加密文档在打开时询问密码。
搜索仅作用于所在标签的文档。切换标签保留各自的阅读位置、缩放、搜索和目录状态。
重复打开同一路径会切换到已有标签。关闭标签或退出程序后不保存会话状态。
可从命令行启动多个文档：`PDFReader.exe "A.pdf" "B.pdf"`。
本版不提供编辑、批注、打印、账号、云同步或阅读历史。

## 源码开发及构建

完整步骤见 [BUILD.md](BUILD.md)。先克隆本仓库：

```powershell
git clone git@github.com:sigerio/pdf-reader.git
cd pdf-reader
```

以下命令在 **Windows Python 3.13 x64** 环境中运行：

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.venv\Scripts\python.exe tests\test_reader.py
.venv\Scripts\python.exe tests\test_single_instance.py
.venv\Scripts\python.exe build.py
```

`build.py` 生成 `release/PDFReader.exe` 和运行依赖。成功构建后会替换此前生成的
`release`，不要把个人 PDF 存入这个目录。构建过程文件位于 `build`。

测试使用真实 Qt PDF 引擎，覆盖阅读功能、中文文字、密码、错误文件、多标签状态隔离、
快捷键、拖入文件和关闭时的资源释放。截图输出到 `build/validation/tabs.png`。
构建后可运行 `tests/check_release.py` 验证实际 EXE；夹具已随源码提供，重新生成夹具才需要额外安装 pypdf。

## 版本管理

唯一版本来源为 `version.py`，格式必须是 `x.x.x`，首版为 `0.1.0`。
更新它及 `CHANGELOG.md` 后重新构建，窗口标题、EXE 的文件版本 / 产品版本、
发布包 `VERSION.txt` 会同步更新。Windows 内部四段数值表示为 `x.x.x.0`。

## 第三方组件

许可证及来源见 `THIRD_PARTY_NOTICES.md` 和 `licenses`。
Qt PDF 有 GPLv3 / 商业授权要求；对外分发前需要确认整个应用与所选授权兼容。
