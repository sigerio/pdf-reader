import hashlib
from pathlib import Path
import shutil
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QEvent, QMimeData, QPoint, QPointF, QSize, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QFont, QImage, QMouseEvent, QPainter, QPdfWriter, QWheelEvent
from PySide6.QtTest import QTest
from reader import DocumentPage, ReaderWindow, create_application
from version import VERSION

FIXTURES = Path(__file__).parent / "fixtures"
APP = create_application()


def wait_until(predicate, timeout=8):
    end = time.monotonic() + timeout
    while not predicate() and time.monotonic() < end:
        QTest.qWait(20)
    if not predicate():
        raise AssertionError("Timed out waiting for Qt")


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.window = DocumentPage()
        self.window.show()
        QTest.qWait(50)

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        APP.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def open_sample(self):
        self.assertTrue(self.window.open_document(str(FIXTURES / "sample.pdf")))
        QTest.qWait(80)

    def search(self, text):
        self.window.show_search()
        self.window.find_text.setText(text)
        wait_until(lambda: not self.window.debounce.isActive() and not self.window.scan.isActive())

    def test_empty_window(self):
        self.assertFalse(self.window.zoom.isEnabled())
        self.assertFalse(self.window.find_action.isEnabled())
        self.assertIn(VERSION, self.window.windowTitle())

    def test_unicode_path_render_and_original_unchanged(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "中文 文件名.pdf"
            shutil.copyfile(FIXTURES / "sample.pdf", path)
            before = hashlib.sha256(path.read_bytes()).digest()
            self.assertTrue(self.window.open_document(str(path)))
            self.assertEqual(self.window.document.pageCount(), 3)
            image = self.window.document.render(0, QSize(595, 842))
            self.assertFalse(image.isNull())
            self.assertNotEqual(image.pixelColor(100, 250), image.pixelColor(10, 10))
            self.search("needle")
            self.window.view.zoom_to(2)
            self.assertEqual(before, hashlib.sha256(path.read_bytes()).digest())
            self.window.open_document(str(FIXTURES / "blank.pdf"))
            APP.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_zoom_controls_wheel_and_bounds(self):
        self.open_sample()
        view = self.window.view
        self.window.zoom_in.trigger()
        self.assertAlmostEqual(view.zoomFactor(), 1.2)
        self.window.zoom_out.trigger()
        self.assertAlmostEqual(view.zoomFactor(), 1)
        self.window.zoom.setValue(175)
        self.assertAlmostEqual(view.zoomFactor(), 1.75)
        event = QWheelEvent(QPointF(180, 180), QPointF(400, 400), QPoint(), QPoint(0, 120),
                            Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier,
                            Qt.ScrollPhase.NoScrollPhase, False)
        APP.sendEvent(view.viewport(), event)
        self.assertAlmostEqual(view.zoomFactor(), 2.1)
        view.zoom_to(100)
        self.assertEqual(view.zoomFactor(), 5)
        view.zoom_to(0)
        self.assertEqual(view.zoomFactor(), 0.1)

    def test_hand_drag_and_release(self):
        self.open_sample()
        view = self.window.view
        view.zoom_to(2)
        h, v = view.horizontalScrollBar(), view.verticalScrollBar()
        h.setValue(200)
        v.setValue(300)
        before = h.value(), v.value()
        QTest.mousePress(view.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(200, 200))
        self.assertEqual(view.viewport().cursor().shape(), Qt.CursorShape.ClosedHandCursor)
        local = QPointF(250, 260)
        global_pos = QPointF(view.viewport().mapToGlobal(local.toPoint()))
        event = QMouseEvent(QEvent.Type.MouseMove, local, global_pos, Qt.MouseButton.NoButton,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        APP.sendEvent(view.viewport(), event)
        self.assertEqual(h.value(), before[0] - 50)
        self.assertEqual(v.value(), before[1] - 60)
        QTest.mouseRelease(view.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(250, 260))
        self.assertIsNone(view._drag_position)
        self.assertEqual(view.viewport().cursor().shape(), Qt.CursorShape.OpenHandCursor)

    def test_outline_navigation(self):
        self.open_sample()
        model = self.window.bookmarks
        self.assertEqual(model.rowCount(), 2)
        parent = model.index(1, 0)
        self.window.jump_to_bookmark(parent)
        self.assertEqual(self.window.view.pageNavigator().currentPage(), 1)
        child = model.index(0, 0, parent)
        self.window.jump_to_bookmark(child)
        self.assertEqual(self.window.view.pageNavigator().currentPage(), 2)

    def test_search_highlight_navigation_and_wrap(self):
        self.open_sample()
        self.search("needle")
        self.assertEqual(self.window.search_model.count(), 3)
        self.assertEqual(self.window.view.currentSearchResultIndex(), 0)
        self.assertTrue(self.window.search_model.resultAtIndex(0).rectangles())
        self.window.next.trigger()
        self.assertEqual(self.window.view.pageNavigator().currentPage(), 1)
        self.window.previous.trigger()
        self.window.previous.trigger()
        self.assertEqual(self.window.search_index, 2)
        self.assertEqual(self.window.view.pageNavigator().currentPage(), 2)
        self.window.next.trigger()
        self.assertEqual(self.window.search_index, 0)

    def test_search_replacement_empty_and_close(self):
        self.open_sample()
        self.search("needle")
        self.search("not-present-anywhere")
        self.assertEqual(self.window.search_model.count(), 0)
        self.assertFalse(self.window.next.isEnabled())
        self.assertEqual(self.window.find_count.text(), "未找到匹配文字")
        self.window.find_text.setText("needle")
        self.window.close_search()
        QTest.qWait(350)
        self.assertEqual(self.window.search_model.count(), 0)
        self.assertFalse(self.window.scan.isActive())
        self.assertFalse(self.window.debounce.isActive())

    def test_zoomed_search_target_is_visible(self):
        self.open_sample()
        self.window.view.zoom_to(3.5)
        self.search("cornerword")
        QTest.qWait(350)
        view = self.window.view
        self.assertGreater(view.horizontalScrollBar().value(), 100)
        self.assertGreater(view.verticalScrollBar().value(), 1000)
        image = view.viewport().grab().toImage().convertToFormat(QImage.Format.Format_RGBA8888)
        self.assertGreater(image.constBits().tobytes().count(b"\x00\xff\xff\xff"), 10,
                           "The current result's cyan outline must be visible after jumping")

    def test_bad_files_keep_current_document(self):
        self.open_sample()
        original = self.window.document
        with tempfile.TemporaryDirectory() as folder, patch("reader.QMessageBox.warning") as warning:
            path = Path(folder) / "invalid.pdf"
            path.write_text("not a PDF")
            self.assertFalse(self.window.open_document(str(path)))
            self.assertFalse(self.window.open_document(str(path.parent / "missing.pdf")))
            self.assertEqual(warning.call_count, 2)
            self.assertIs(self.window.document, original)
            APP.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_password_cancel_wrong_and_correct(self):
        self.open_sample()
        original = self.window.document
        with patch("reader.QInputDialog.getText", return_value=("", False)):
            self.assertFalse(self.window.open_document(str(FIXTURES / "password.pdf")))
        self.assertIs(self.window.document, original)
        with patch("reader.QInputDialog.getText", side_effect=[("wrong", True), ("reader-test", True)]):
            self.assertTrue(self.window.open_document(str(FIXTURES / "password.pdf")))
        self.assertEqual(self.window.document.pageCount(), 3)

    def test_replacement_clears_search_and_outline(self):
        self.open_sample()
        self.search("needle")
        self.assertTrue(self.window.open_document(str(FIXTURES / "blank.pdf")))
        self.assertEqual(self.window.bookmarks.rowCount(), 0)
        self.assertTrue(self.window.no_outline.isVisible())
        self.assertEqual(self.window.search_model.count(), 0)
        self.search("needle")
        self.assertEqual(self.window.find_count.text(), "未找到匹配文字")

    def test_chinese_text_and_multipage_search(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "中文手册.pdf"
            writer = QPdfWriter(str(path))
            writer.setResolution(72)
            painter = QPainter(writer)
            painter.setFont(QFont("Microsoft YaHei", 16))
            for page in range(100):
                if page:
                    writer.newPage()
                painter.drawText(40, 60, f"中文搜索测试 第 {page + 1} 页")
            painter.end()
            del writer
            self.assertTrue(self.window.open_document(str(path)))
            self.search("中文搜索")
            self.assertEqual(self.window.search_model.count(), 100)
            self.window.select_result(99)
            self.assertEqual(self.window.view.pageNavigator().currentPage(), 99)
            self.window.open_document(str(FIXTURES / "blank.pdf"))
            APP.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def test_screenshot(self):
        self.open_sample()
        self.search("needle")
        QTest.qWait(800)
        output = ROOT / "build" / "validation"
        output.mkdir(parents=True, exist_ok=True)
        self.assertTrue(self.window.grab().save(str(output / "reader.png")))

    def test_page_navigation_and_history(self):
        self.open_sample()
        self.assertFalse(self.window.previous_page.isEnabled())
        self.window.next_page.trigger()
        self.assertEqual(self.window.page_number.value(), 2)
        self.window.page_number.setValue(3)
        self.assertFalse(self.window.next_page.isEnabled())
        self.window.back_action.trigger()
        self.assertEqual(self.window.page_number.value(), 2)
        self.window.back_action.trigger()
        self.assertEqual(self.window.page_number.value(), 1)
        self.window.forward_action.trigger()
        self.assertEqual(self.window.page_number.value(), 2)
        self.window.go_to_page(0)
        self.assertFalse(self.window.forward_action.isEnabled())
        self.window.last_page.trigger()
        self.assertEqual(self.window.page_number.value(), 3)
        self.window.first_page.trigger()
        self.assertEqual(self.window.page_number.value(), 1)

    def test_fit_width_page_resize_and_manual_zoom(self):
        self.open_sample()
        view = self.window.view
        self.window.fit_width.trigger()
        QTest.qWait(100)
        self.assertEqual(view.fit_mode, "width")
        self.assertLessEqual(view.horizontalScrollBar().maximum(), 1)
        old_zoom = view.zoomFactor()
        self.window.resize(900, 700)
        QTest.qWait(100)
        self.assertLess(view.zoomFactor(), old_zoom)
        self.window.fit_page.trigger()
        QTest.qWait(100)
        height = self.window.document.pagePointSize(0).height() * view._screen_scale * view.zoomFactor()
        self.assertLessEqual(height + 32, view.viewport().height() + 1)
        self.window.actual_size.trigger()
        self.assertEqual(view.zoomFactor(), 1)
        self.assertIsNone(view.fit_mode)


class TabTests(unittest.TestCase):
    def setUp(self):
        self.window = ReaderWindow()
        self.window.show()
        QTest.qWait(50)

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        APP.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def open_two(self):
        self.window.open_documents([FIXTURES / "sample.pdf", FIXTURES / "blank.pdf"])
        self.assertEqual(self.window.tabs.count(), 2)
        return self.window.tabs.widget(0), self.window.tabs.widget(1)

    def test_independent_reading_search_and_outline(self):
        first, second = self.open_two()
        self.window.tabs.setCurrentIndex(0)
        first.show_search()
        first.find_text.setText("needle")
        wait_until(lambda: not first.debounce.isActive() and not first.scan.isActive())
        first.select_result(1)
        first.view.zoom_to(2)
        first.view.verticalScrollBar().setValue(1700)
        parent = first.bookmarks.index(1, 0)
        first.outline.collapse(parent)
        before = first.view_position()
        self.window.tabs.setCurrentIndex(1)
        second.view.zoom_to(0.5)
        self.assertEqual(second.find_text.text(), "")
        self.assertFalse(second.find_bar.isVisible())
        self.assertTrue(second.no_outline.isVisible())
        self.window.tabs.setCurrentIndex(0)
        QTest.qWait(80)
        self.assertEqual(first.view_position(), before)
        self.assertEqual(first.find_text.text(), "needle")
        self.assertEqual(first.search_index, 1)
        self.assertEqual(first.view.currentSearchResultIndex(), 1)
        self.assertTrue(first.find_bar.isVisible())
        self.assertFalse(first.outline.isExpanded(parent))
        self.assertEqual(first.zoom.value(), 200)
        self.assertEqual(second.zoom.value(), 50)

    def test_duplicate_reorder_close_and_reopen(self):
        first, second = self.open_two()
        first.view.zoom_to(1.8)
        self.assertTrue(self.window.open_document(FIXTURES / "." / "sample.pdf"))
        self.assertEqual(self.window.tabs.count(), 2)
        self.assertIs(self.window.tabs.currentWidget(), first)
        self.assertAlmostEqual(first.view.zoomFactor(), 1.8)
        self.window.tabs.tabBar().moveTab(0, 1)
        self.assertIs(self.window.tabs.widget(1), first)
        self.window.close_tab(0)
        self.assertIs(self.window.tabs.currentWidget(), first)
        self.window.close_tab(0)
        self.assertEqual(self.window.tabs.count(), 0)
        self.assertIs(self.window.pages.currentWidget(), self.window.welcome)
        self.assertEqual(self.window.windowTitle(), f"PDF Reader {VERSION}")
        self.assertTrue(self.window.open_document(FIXTURES / "blank.pdf"))
        self.assertEqual(self.window.tabs.count(), 1)

    def test_keyboard_shortcuts_only_affect_current_tab(self):
        first, second = self.open_two()
        self.window.activateWindow()
        second.view.setFocus()
        QTest.qWait(100)
        QTest.keyClick(second.view, Qt.Key.Key_Equal, Qt.KeyboardModifier.ControlModifier)
        self.assertAlmostEqual(second.view.zoomFactor(), 1.2)
        self.assertAlmostEqual(first.view.zoomFactor(), 1)
        QTest.keyClick(second.view, Qt.Key.Key_Tab, Qt.KeyboardModifier.ControlModifier)
        self.assertIs(self.window.tabs.currentWidget(), first)
        QTest.keyClick(first.view, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
        self.assertTrue(first.find_bar.isVisible())
        first.find_text.setText("needle")
        wait_until(lambda: not first.debounce.isActive() and not first.scan.isActive())
        QTest.keyClick(first.find_text, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(first.search_index, 2)
        QTest.keyClick(first.find_text, Qt.Key.Key_W, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(self.window.tabs.count(), 1)
        self.assertIs(self.window.tabs.currentWidget(), second)

    def test_open_errors_and_cancel_do_not_create_tabs(self):
        first, second = self.open_two()
        with patch("reader.QMessageBox.warning"):
            self.assertFalse(self.window.open_document(FIXTURES / "missing.pdf"))
        with patch("reader.QInputDialog.getText", return_value=("", False)):
            self.assertFalse(self.window.open_document(FIXTURES / "password.pdf"))
        self.assertEqual(self.window.tabs.count(), 2)
        self.assertIs(self.window.tabs.currentWidget(), second)
        self.assertEqual(first.document.pageCount(), 3)

    def test_close_while_searching_releases_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "temporary.pdf"
            shutil.copyfile(FIXTURES / "sample.pdf", path)
            self.window.open_document(path)
            page = self.window.tabs.currentWidget()
            page.show_search()
            page.find_text.setText("needle")
            page.start_search()
            self.window.close_tab(0)
            self.assertFalse(page.debounce.isActive())
            self.assertFalse(page.scan.isActive())
            APP.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            path.unlink()
            self.assertFalse(path.exists())

    def test_drag_drop_multiple_files_and_reject_remote(self):
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(str((FIXTURES / name).resolve()))
                      for name in ("sample.pdf", "blank.pdf")])
        enter = QDragEnterEvent(QPoint(30, 30), Qt.DropAction.CopyAction, data,
                                Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        APP.sendEvent(self.window, enter)
        self.assertTrue(enter.isAccepted())
        drop = QDropEvent(QPointF(30, 30), Qt.DropAction.CopyAction, data,
                         Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        APP.sendEvent(self.window, drop)
        self.assertEqual(self.window.tabs.count(), 2)
        data.setUrls([QUrl("https://example.com/test.pdf")])
        remote = QDragEnterEvent(QPoint(30, 30), Qt.DropAction.CopyAction, data,
                                 Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        APP.sendEvent(self.window, remote)
        self.assertFalse(remote.isAccepted())

    def test_screenshot(self):
        first, _ = self.open_two()
        self.window.tabs.setCurrentIndex(0)
        first.show_search()
        first.find_text.setText("needle")
        wait_until(lambda: not first.debounce.isActive() and not first.scan.isActive())
        first.fit_page.trigger()
        QTest.qWait(800)
        output = ROOT / "build" / "validation"
        output.mkdir(parents=True, exist_ok=True)
        self.assertTrue(self.window.grab().save(str(output / "tabs.png")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
