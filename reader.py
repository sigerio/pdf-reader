from pathlib import Path

from PySide6.QtCore import QEvent, QMargins, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QIcon, QKeySequence
from PySide6.QtPdf import QPdfBookmarkModel, QPdfDocument, QPdfSearchModel
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import (
    QApplication, QDockWidget, QFileDialog, QInputDialog, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QPushButton, QSpinBox, QStackedWidget, QTabWidget,
    QToolBar, QToolButton, QTreeView, QVBoxLayout, QWidget,
)

from version import VERSION


class PdfView(QPdfView):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPageMode(QPdfView.PageMode.MultiPage)
        self.setDocumentMargins(QMargins(16, 16, 16, 16))
        self.setPageSpacing(16)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("PDF 阅读区域")
        self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
        self._drag_position = None
        self._screen_scale = QApplication.primaryScreen().logicalDotsPerInch() / 72
        self.fit_mode = None
        self.fit_timer = QTimer(self)
        self.fit_timer.setSingleShot(True)
        self.fit_timer.timeout.connect(self.apply_fit)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus()
            self._drag_position = event.globalPosition()
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
        event.accept()

    def mouseMoveEvent(self, event):
        if self._drag_position is not None:
            if event.buttons() & Qt.MouseButton.LeftButton:
                delta = event.globalPosition() - self._drag_position
                self._drag_position = event.globalPosition()
                self.horizontalScrollBar().setValue(
                    self.horizontalScrollBar().value() - round(delta.x()))
                self.verticalScrollBar().setValue(
                    self.verticalScrollBar().value() - round(delta.y()))
            else:
                self.end_drag()
        event.accept()

    def mouseReleaseEvent(self, event):
        self.end_drag()
        event.accept()

    def end_drag(self):
        self._drag_position = None
        self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)

    def viewportEvent(self, event):
        if event.type() == QEvent.Type.UngrabMouse:
            self.end_drag()
        return super().viewportEvent(event)

    def focusOutEvent(self, event):
        self.end_drag()
        super().focusOutEvent(event)

    def zoom_to(self, factor, anchor=None):
        if not self.document() or self.document().status() != QPdfDocument.Status.Ready:
            return
        self.fit_mode = None
        factor = max(0.1, min(5.0, factor))
        anchor = anchor or QPointF(self.viewport().rect().center())
        bars = (self.horizontalScrollBar(), self.verticalScrollBar())
        positions = (anchor.x(), anchor.y())
        fractions = [(bar.value() + pos) / max(1, bar.maximum() + bar.pageStep())
                     for bar, pos in zip(bars, positions)]
        self.setZoomFactor(factor)
        for bar, pos, fraction in zip(bars, positions, fractions):
            bar.setValue(round(fraction * (bar.maximum() + bar.pageStep()) - pos))

    def set_fit(self, mode):
        self.fit_mode = mode
        self.apply_fit()

    def apply_fit(self):
        if not self.fit_mode or not self.document() or not self.document().pageCount():
            return
        mode = self.fit_mode
        page = self.pageNavigator().currentPage()
        size = self.document().pagePointSize(page) * self._screen_scale
        margins = self.documentMargins()
        width = self.viewport().width() - margins.left() - margins.right()
        height = self.viewport().height() - margins.top() - margins.bottom()
        factor = width / size.width()
        if mode == "page":
            factor = min(factor, height / size.height())
        if abs(self.zoomFactor() - max(0.1, min(5, factor))) > 0.001:
            self.zoom_to(factor)
        if mode == "page":
            self.jump_to(page, QPointF())
        self.fit_mode = mode

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.fit_mode:
            self.fit_timer.start(0)

    def jump_to(self, page, location):
        # QPdfView 6.10 jumps to the page only; scroll to the actual PDF location too.
        scale = self._screen_scale * self.zoomFactor()
        sizes = [(self.document().pagePointSize(i) * scale).toSize()
                 for i in range(self.document().pageCount())]
        margins = self.documentMargins()
        width = max(size.width() for size in sizes) + margins.left() + margins.right()
        page_x = (max(width, self.viewport().width()) - sizes[page].width()) / 2
        page_y = margins.top() + sum(size.height() + self.pageSpacing() for size in sizes[:page])
        self.pageNavigator().jump(page, location)
        self.horizontalScrollBar().setValue(round(page_x + location.x() * scale - self.viewport().width() / 2))
        self.verticalScrollBar().setValue(round(page_y + location.y() * scale - 60))

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            steps = event.angleDelta().y() / 120
            if not steps:
                steps = event.pixelDelta().y() / 120
            self.zoom_to(self.zoomFactor() * 1.2 ** max(-5, min(5, steps)),
                         event.position())
            event.accept()
        else:
            super().wheelEvent(event)


class DocumentPage(QMainWindow):
    openRequested = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"PDF Reader {VERSION}")
        self.resize(1180, 820)
        self.setMinimumSize(760, 480)
        self.document = None
        self.current_path = None
        self.search_index = -1
        self.search_page = 0
        self.history = []
        self.history_index = -1
        self.view = PdfView(self)
        self.bookmarks = QPdfBookmarkModel(self)
        self.search_model = QPdfSearchModel(self)
        self.view.setSearchModel(self.search_model)

        self.pages = QStackedWidget(self)
        welcome = QLabel("打开 PDF", self)
        welcome.setAlignment(Qt.AlignmentFlag.AlignCenter)
        welcome.setStyleSheet("color: #64748b; font-size: 20px;")
        self.pages.addWidget(welcome)
        self.pages.addWidget(self.view)
        self.setCentralWidget(self.pages)

        self.outline = QTreeView(self)
        self.outline.setHeaderHidden(True)
        self.outline.setModel(self.bookmarks)
        self.outline.setAccessibleName("文档目录")
        self.outline.setMinimumWidth(160)
        self.outline.clicked.connect(self.jump_to_bookmark)
        self.outline.activated.connect(self.jump_to_bookmark)
        self.no_outline = QLabel(self)
        self.no_outline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.no_outline.setWordWrap(True)
        sidebar = QWidget(self)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(self.no_outline)
        layout.addWidget(self.outline)
        self.outline.hide()
        self.dock = QDockWidget("目录", self)
        self.dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.dock.setWidget(sidebar)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.dock)
        self.resizeDocks([self.dock], [230], Qt.Orientation.Horizontal)

        toolbar = QToolBar("阅读", self)
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.addToolBar(toolbar)
        self.open_action = self.action("打开…", self.openRequested.emit, tooltip="打开 PDF（Ctrl + O）")
        self.open_action.setIcon(self.icon("open"))
        toolbar.addAction(self.open_action)
        toolbar.addSeparator()
        outline_action = self.dock.toggleViewAction()
        outline_action.setIcon(self.icon("outline"))
        toolbar.addAction(outline_action)
        toolbar.addSeparator()
        self.back_action = self.action("←", lambda: self.move_history(-1), ["Alt+Left"], "上一视图（Alt + ←）")
        self.forward_action = self.action("→", lambda: self.move_history(1), ["Alt+Right"], "下一视图（Alt + →）")
        toolbar.addAction(self.back_action)
        toolbar.addAction(self.forward_action)
        self.previous_page = self.action("‹", lambda: self.go_to_page(self.view.pageNavigator().currentPage() - 1),
                                         tooltip="上一页")
        self.next_page = self.action("›", lambda: self.go_to_page(self.view.pageNavigator().currentPage() + 1),
                                     tooltip="下一页")
        toolbar.addAction(self.previous_page)
        self.page_number = QSpinBox(self)
        self.page_number.setRange(1, 1)
        self.page_number.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.page_number.setKeyboardTracking(False)
        self.page_number.setAccessibleName("跳转页码")
        self.page_number.setToolTip("输入页码后按 Enter（Ctrl + Shift + N）")
        self.page_number.setFixedWidth(66)
        self.page_number.valueChanged.connect(lambda value: self.go_to_page(value - 1))
        toolbar.addWidget(self.page_number)
        self.total_pages = QLabel("/ 0", self)
        toolbar.addWidget(self.total_pages)
        toolbar.addAction(self.next_page)
        self.first_page = self.action("首页", lambda: self.go_to_page(0), ["Ctrl+Home"])
        self.last_page = self.action("末页", lambda: self.go_to_page(self.document.pageCount() - 1), ["Ctrl+End"])
        self.goto_page = self.action("跳转页码", self.focus_page_number, ["Ctrl+Shift+N"])
        toolbar.addSeparator()
        self.zoom_out = self.action("−", lambda: self.view.zoom_to(self.view.zoomFactor() / 1.2),
                                    ["Ctrl+-"], "缩小（Ctrl + −）")
        self.zoom_in = self.action("＋", lambda: self.view.zoom_to(self.view.zoomFactor() * 1.2),
                                   ["Ctrl++", "Ctrl+="], "放大（Ctrl + ＋）")
        toolbar.addAction(self.zoom_out)
        self.zoom = QSpinBox(self)
        self.zoom.setRange(10, 500)
        self.zoom.setValue(100)
        self.zoom.setSuffix(" %")
        self.zoom.setKeyboardTracking(False)
        self.zoom.setAccessibleName("缩放比例")
        self.zoom.setToolTip("缩放比例；也可按 Ctrl + 滚轮")
        self.zoom.valueChanged.connect(lambda value: self.view.zoom_to(value / 100))
        self.view.zoomFactorChanged.connect(self.update_zoom)
        toolbar.addWidget(self.zoom)
        toolbar.addAction(self.zoom_in)
        self.fit_page = self.action("整页", lambda: self.view.set_fit("page"), ["Ctrl+0"], "适合整页（Ctrl + 0）")
        self.fit_width = self.action("页宽", lambda: self.view.set_fit("width"), ["Ctrl+2"], "适合宽度（Ctrl + 2）")
        self.actual_size = self.action("实际大小", lambda: self.view.zoom_to(1), ["Ctrl+1"])
        toolbar.addAction(self.fit_page)
        toolbar.addAction(self.fit_width)
        toolbar.addSeparator()
        self.find_action = self.action("搜索", self.show_search, ["Ctrl+F"], "搜索（Ctrl + F）")
        self.find_action.setIcon(self.icon("search"))
        toolbar.addAction(self.find_action)
        toolbar.addSeparator()
        hand_icon = QLabel(self)
        hand_icon.setPixmap(self.icon("hand").pixmap(20, 20))
        hand_icon.setAccessibleName("手形工具")
        hand_icon.setToolTip("按住鼠标左键拖动页面")
        toolbar.addWidget(hand_icon)

        self.addToolBarBreak()
        self.find_bar = QToolBar("搜索", self)
        self.find_bar.setMovable(False)
        self.addToolBar(self.find_bar)
        self.find_text = QLineEdit(self)
        self.find_text.setPlaceholderText("搜索")
        self.find_text.setAccessibleName("搜索文字")
        self.find_text.setClearButtonEnabled(True)
        self.find_text.setMinimumWidth(180)
        self.find_text.setMaximumWidth(360)
        self.find_bar.addWidget(self.find_text)
        self.previous = self.action("上一个", lambda: self.move_result(-1), ["Shift+F3"])
        self.next = self.action("下一个", lambda: self.move_result(1), ["F3"])
        self.find_bar.addAction(self.previous)
        self.find_bar.addAction(self.next)
        self.find_count = QLabel(self)
        self.find_count.setMinimumWidth(160)
        self.find_bar.addWidget(self.find_count)
        self.find_bar.addAction(self.action("关闭", self.close_search, ["Escape"]))
        self.find_bar.hide()
        self.find_text.returnPressed.connect(lambda: self.move_result(1))
        previous_enter = self.action("上一个匹配", lambda: self.move_result(-1), ["Shift+Return", "Shift+Enter"])
        previous_enter.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        self.removeAction(previous_enter)
        self.find_text.addAction(previous_enter)
        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.setInterval(250)
        self.debounce.timeout.connect(self.start_search)
        self.scan = QTimer(self)
        self.scan.setInterval(0)
        self.scan.timeout.connect(self.search_next_page)
        self.find_text.textChanged.connect(self.search_edited)

        self.page_label = QLabel(self)
        self.page_label.setAccessibleName("页码")
        self.statusBar().addPermanentWidget(self.page_label)
        self.view.pageNavigator().currentPageChanged.connect(self.update_page_label)
        self.set_document_controls(False)

    def action(self, text, callback, shortcuts=(), tooltip=None):
        action = QAction(text, self)
        action.triggered.connect(callback)
        action.setShortcuts([QKeySequence(s) for s in shortcuts])
        action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        action.setToolTip(tooltip or text)
        self.addAction(action)
        return action

    def icon(self, name):
        return QIcon(str(Path(__file__).parent / "assets" / f"{name}.svg"))

    def set_document_controls(self, enabled):
        for control in (self.zoom, self.zoom_in, self.zoom_out, self.find_action,
                        self.page_number, self.previous_page, self.next_page,
                        self.first_page, self.last_page, self.goto_page,
                        self.fit_page, self.fit_width, self.actual_size):
            control.setEnabled(enabled)
        self.previous.setEnabled(False)
        self.next.setEnabled(False)
        self.update_history_actions()

    def open_document(self, path):
        candidate = QPdfDocument(self)
        error = candidate.load(str(path))
        while error == QPdfDocument.Error.IncorrectPassword:
            password, accepted = QInputDialog.getText(
                self, "文档密码", "此 PDF 需要密码（密码错误时会再次询问）：",
                QLineEdit.EchoMode.Password)
            if not accepted:
                candidate.close()
                candidate.deleteLater()
                return False
            candidate.setPassword(password)
            error = candidate.load(str(path))
        if error != QPdfDocument.Error.None_ or candidate.pageCount() == 0:
            messages = {
                QPdfDocument.Error.FileNotFound: "文件不存在或无法读取。",
                QPdfDocument.Error.InvalidFileFormat: "文件已损坏，或不是有效的 PDF。",
                QPdfDocument.Error.UnsupportedSecurityScheme: "不支持此 PDF 的加密方式。",
            }
            QMessageBox.warning(self, "无法打开 PDF", messages.get(error, "无法读取此 PDF 的页面。"))
            candidate.close()
            candidate.deleteLater()
            return False

        # Keep the current document intact if loading the replacement fails.
        self.close_search()
        old_document = self.document
        self.document = candidate
        self.current_path = Path(path)
        self.view.setDocument(candidate)
        self.bookmarks.setDocument(candidate)
        self.search_model.setDocument(candidate)
        self.view.pageNavigator().clear()
        self.view.setZoomFactor(1.0)
        self.view.pageNavigator().jump(0, QPointF())
        self.view.horizontalScrollBar().setValue(0)
        self.view.verticalScrollBar().setValue(0)
        self.pages.setCurrentWidget(self.view)
        has_outline = self.bookmarks.rowCount() > 0
        self.outline.setVisible(has_outline)
        self.no_outline.setVisible(not has_outline)
        self.no_outline.setText("此文档无目录")
        self.outline.expandToDepth(0)
        self.setWindowTitle(f"{self.current_path.name} — PDF Reader {VERSION}")
        self.set_document_controls(True)
        self.history.clear()
        self.history_index = -1
        self.update_history_actions()
        self.page_number.setMaximum(candidate.pageCount())
        self.total_pages.setText(f"/ {candidate.pageCount()}")
        self.update_page_label()
        self.view.setFocus()
        if old_document:
            old_document.close()
            old_document.deleteLater()
        return True

    def update_zoom(self, factor):
        self.zoom.blockSignals(True)
        self.zoom.setValue(round(factor * 100))
        self.zoom.blockSignals(False)

    def update_page_label(self, *_):
        if self.document:
            page = self.view.pageNavigator().currentPage() + 1
            self.page_label.setText(f"{page} / {self.document.pageCount()}  ")
            self.page_number.blockSignals(True)
            self.page_number.setValue(page)
            self.page_number.blockSignals(False)
            self.previous_page.setEnabled(page > 1)
            self.next_page.setEnabled(page < self.document.pageCount())

    def focus_page_number(self):
        self.page_number.setFocus()
        self.page_number.selectAll()

    def go_to_page(self, page):
        if self.document and 0 <= page < self.document.pageCount():
            self.navigate(page, QPointF())

    def view_position(self):
        return (self.view.pageNavigator().currentPage(), self.view.zoomFactor(),
                self.view.horizontalScrollBar().value(), self.view.verticalScrollBar().value(),
                self.view.fit_mode)

    def navigate(self, page, location):
        before = self.view_position()
        if self.history_index >= 0:
            self.history[self.history_index] = before
            del self.history[self.history_index + 1:]
        else:
            self.history.append(before)
            self.history_index = 0
        self.view.jump_to(page, location)
        after = self.view_position()
        if after != before:
            self.history.append(after)
            self.history_index += 1
        self.update_history_actions()

    def move_history(self, direction):
        target = self.history_index + direction
        if 0 <= target < len(self.history):
            self.history[self.history_index] = self.view_position()
            self.history_index = target
            page, zoom, x, y, fit = self.history[target]
            self.view.zoom_to(zoom)
            self.view.jump_to(page, QPointF())
            self.view.horizontalScrollBar().setValue(x)
            self.view.verticalScrollBar().setValue(y)
            self.view.fit_mode = fit
            self.update_history_actions()

    def update_history_actions(self):
        self.back_action.setEnabled(self.history_index > 0)
        self.forward_action.setEnabled(0 <= self.history_index < len(self.history) - 1)

    def jump_to_bookmark(self, index):
        page = index.data(QPdfBookmarkModel.Role.Page)
        location = index.data(QPdfBookmarkModel.Role.Location) or QPointF()
        if self.document and isinstance(page, int) and 0 <= page < self.document.pageCount():
            self.navigate(page, location)

    def show_search(self):
        if self.document:
            self.find_bar.show()
            self.find_text.setFocus()
            self.find_text.selectAll()

    def close_search(self):
        self.find_bar.hide()
        self.find_text.clear()
        self.debounce.stop()
        self.scan.stop()
        self.view.setFocus()

    def search_edited(self):
        self.scan.stop()
        self.debounce.stop()
        self.search_index = -1
        self.view.setCurrentSearchResultIndex(-1)
        self.search_model.setSearchString("")
        self.view.viewport().update()
        self.previous.setEnabled(False)
        self.next.setEnabled(False)
        self.find_count.clear()
        if self.find_text.text() and self.document:
            self.find_count.setText("搜索中…")
            self.debounce.start()

    def start_search(self):
        self.debounce.stop()
        if not self.document or not self.find_text.text():
            return
        self.search_model.setSearchString(self.find_text.text())
        self.search_page = 0
        self.scan.start()

    def search_next_page(self):
        self.search_model.updatePage(self.search_page)
        self.search_page += 1
        total_pages = self.document.pageCount()
        self.find_count.setText(f"搜索中 {self.search_page}/{total_pages} 页")
        if self.search_page >= total_pages:
            self.scan.stop()
            count = self.search_model.count()
            self.previous.setEnabled(count > 0)
            self.next.setEnabled(count > 0)
            if count:
                self.select_result(0)
            else:
                self.find_count.setText("未找到匹配文字")
                self.view.viewport().update()

    def move_result(self, direction):
        if self.debounce.isActive():
            self.start_search()
            return
        count = self.search_model.count()
        if not self.scan.isActive() and count:
            self.select_result((self.search_index + direction) % count)

    def select_result(self, index):
        self.search_index = index
        self.view.setCurrentSearchResultIndex(index)
        result = self.search_model.resultAtIndex(index)
        self.navigate(result.page(), result.location())
        self.find_count.setText(f"  {index + 1} / {self.search_model.count()}  ")
        self.view.viewport().update()

    def closeEvent(self, event):
        self.debounce.stop()
        self.scan.stop()
        self.view.fit_timer.stop()
        if self.document:
            self.document.close()
        super().closeEvent(event)


class ReaderWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.resize(1280, 850)
        self.setMinimumSize(800, 480)
        self.setAcceptDrops(True)
        self.tabs = QTabWidget(self)
        self.tabs.setDocumentMode(True)
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabBar().setExpanding(False)
        self.tabs.tabBar().setElideMode(Qt.TextElideMode.ElideMiddle)
        self.tabs.setAccessibleName("PDF 文档标签")
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.tab_changed)
        self.tabs.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabs.customContextMenuRequested.connect(self.tab_menu)
        self.pages = QStackedWidget(self)
        self.welcome = QWidget(self)
        layout = QVBoxLayout(self.welcome)
        button = QPushButton("打开 PDF", self)
        button.clicked.connect(self.choose_documents)
        layout.addWidget(button, alignment=Qt.AlignmentFlag.AlignCenter)
        self.pages.addWidget(self.welcome)
        self.pages.addWidget(self.tabs)
        self.setCentralWidget(self.pages)
        open_button = QToolButton(self)
        open_button.setText("＋")
        open_button.setAccessibleName("打开 PDF")
        open_button.setToolTip("打开 PDF（Ctrl + O）")
        open_button.clicked.connect(self.choose_documents)
        self.tabs.setCornerWidget(open_button)
        for title, keys, callback in [
            ("打开", ["Ctrl+O"], self.choose_documents),
            ("关闭标签", ["Ctrl+W", "Ctrl+F4"], lambda: self.close_tab(self.tabs.currentIndex())),
            ("下一标签", ["Ctrl+Tab", "Ctrl+PgDown"], lambda: self.cycle_tab(1)),
            ("上一标签", ["Ctrl+Shift+Tab", "Ctrl+PgUp"], lambda: self.cycle_tab(-1)),
        ]:
            action = QAction(title, self)
            action.setShortcuts([QKeySequence(key) for key in keys])
            action.triggered.connect(callback)
            self.addAction(action)
        self.tab_changed()

    def choose_documents(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "打开 PDF", "", "PDF 文件 (*.pdf)")
        self.open_documents(paths)

    def open_documents(self, paths):
        for path in paths:
            self.open_document(path)

    def open_external_documents(self, paths):
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()
        self.open_documents(paths)

    def open_document(self, path):
        path = Path(path).resolve()
        for index in range(self.tabs.count()):
            if self.tabs.widget(index).current_path == path:
                self.tabs.setCurrentIndex(index)
                return True
        page = DocumentPage()
        page.openRequested.connect(self.choose_documents)
        if not page.open_document(path):
            page.close()
            page.deleteLater()
            return False
        index = self.tabs.addTab(page, path.name)
        self.tabs.setTabToolTip(index, str(path))
        self.pages.setCurrentWidget(self.tabs)
        self.tabs.setCurrentIndex(index)
        self.tab_changed()
        return True

    def tab_changed(self, *_):
        page = self.tabs.currentWidget()
        title = f"{page.current_path.name} — " if page else ""
        self.setWindowTitle(f"{title}PDF Reader {VERSION}")
        if page:
            page.view.setFocus()

    def close_tab(self, index):
        page = self.tabs.widget(index)
        if page is None:
            return
        page.close()
        self.tabs.removeTab(index)
        page.deleteLater()
        if not self.tabs.count():
            self.pages.setCurrentWidget(self.welcome)

    def cycle_tab(self, direction):
        if self.tabs.count():
            self.tabs.setCurrentIndex((self.tabs.currentIndex() + direction) % self.tabs.count())

    def tab_menu(self, position):
        from PySide6.QtWidgets import QMenu
        index = self.tabs.tabBar().tabAt(self.tabs.tabBar().mapFrom(self.tabs, position))
        if index < 0:
            return
        menu = QMenu(self)
        close = menu.addAction("关闭")
        others = menu.addAction("关闭其他标签")
        all_tabs = menu.addAction("关闭所有标签")
        selected = menu.exec(self.tabs.mapToGlobal(position))
        if selected == close:
            self.close_tab(index)
        elif selected == others:
            for other in reversed(range(self.tabs.count())):
                if other != index:
                    self.close_tab(other)
        elif selected == all_tabs:
            for other in reversed(range(self.tabs.count())):
                self.close_tab(other)

    def dragEnterEvent(self, event):
        urls = event.mimeData().urls()
        if urls and all(url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() == ".pdf" for url in urls):
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        self.open_documents(paths)
        event.acceptProposedAction()

    def closeEvent(self, event):
        for index in reversed(range(self.tabs.count())):
            self.close_tab(index)
        super().closeEvent(event)


def create_application():
    app = QApplication.instance() or QApplication([])
    app.setApplicationName("PDF Reader")
    app.setApplicationVersion(VERSION)
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "assets" / "app.ico")))
    app.setStyleSheet("""
        QMainWindow { background: #f5f5f5; }
        QToolBar { background: white; spacing: 6px; padding: 6px; border: 0; border-bottom: 1px solid #dedede; }
        QToolButton { padding: 6px 10px; border-radius: 4px; }
        QToolButton:hover { background: #e2e8f0; }
        QLineEdit, QSpinBox { padding: 5px; }
        QTreeView { border: 0; background: #f5f5f5; }
        QTreeView::item { padding: 5px 2px; }
        QDockWidget::title { padding: 8px; }
        QStatusBar { color: #475569; }
        QTabWidget::pane { border: 0; }
        QTabBar::tab { background: #e9e9e9; padding: 9px 16px; min-width: 120px; max-width: 240px; border-right: 1px solid #d0d0d0; }
        QTabBar::tab:selected { background: white; border-top: 2px solid #2563eb; }
        QTabBar::tab:!selected { margin-top: 2px; }
    """)
    return app
