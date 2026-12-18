"""MediaList sections: creation from files/folders, rename, collapse, removal."""

from __future__ import annotations

import os

# Before any PySide6 import: the QPA plugin is chosen when QtGui loads.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import app.ui.main_window as main_window
from app.storage.repository import MediaRepository
from app.ui.media_list import _GROUP_ROLE, _PATH_ROLE, MediaList

_APP = QApplication.instance() or QApplication([])


class MediaListSectionsCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.repo = MediaRepository(self.tmp / "items.json")
        self.view = MediaList(self.repo)
        self.view.resize(320, 400)
        self.view.show()
        QApplication.processEvents()
        self.addCleanup(self.view.close)

    def make_file(self, relative: str) -> Path:
        path = self.tmp / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"media")
        return path

    def group_item(self, index: int = 0):
        return self.view.topLevelItem(index)

    def drop(self, paths: list[Path], pos) -> None:
        drop_on(self.view, paths, pos)


def drop_on(widget, paths: list[Path], pos) -> None:
    """Send a file-URL drop to ``widget`` the way Explorer would."""
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(path)) for path in paths])
    event = QDropEvent(
        QPointF(pos),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    widget.dropEvent(event)


class TestSectionCreation(MediaListSectionsCase):
    def test_a_single_file_creates_a_section_with_it_as_child(self):
        media = self.make_file("entrevista.mp3")
        self.view.add_paths([str(media)])

        self.assertEqual(self.view.topLevelItemCount(), 1)
        group = self.group_item()
        self.assertEqual(group.text(0), "entrevista")
        self.assertTrue(group.data(0, _GROUP_ROLE))
        self.assertEqual(group.childCount(), 1)
        child = group.child(0)
        self.assertEqual(child.text(0), "entrevista")
        self.assertEqual(child.data(0, _PATH_ROLE), str(media))

    def test_a_folder_creates_one_section_named_after_it_with_media_inside(self):
        folder = self.tmp / "Clase 1"
        self.make_file("Clase 1/a.mp3")
        self.make_file("Clase 1/sub/b.wav")
        self.make_file("Clase 1/notas.txt")
        self.view.add_paths([str(folder)])

        self.assertEqual(self.view.topLevelItemCount(), 1)
        group = self.group_item()
        self.assertEqual(group.text(0), "Clase 1")
        self.assertEqual(group.childCount(), 2)
        names = {group.child(i).text(0) for i in range(group.childCount())}
        self.assertEqual(names, {"a", "b"})

    def test_a_folder_without_supported_media_creates_nothing(self):
        folder = self.tmp / "Vacia"
        folder.mkdir()
        (folder / "notas.txt").write_text("hola", encoding="utf-8")
        self.view.add_paths([str(folder)])

        self.assertEqual(self.view.topLevelItemCount(), 0)
        self.assertEqual(self.repo.groups(), [])

    def test_dropping_the_same_file_twice_creates_no_second_section(self):
        media = self.make_file("a.mp3")
        self.view.add_paths([str(media)])
        self.view.add_paths([str(media)])

        self.assertEqual(self.view.topLevelItemCount(), 1)
        self.assertEqual(self.group_item().childCount(), 1)

    def test_a_section_row_is_not_selectable_and_has_no_play_button(self):
        self.make_file("a.mp3")
        self.view.add_paths([str(self.tmp / "a.mp3")])

        group = self.group_item()
        self.assertFalse(group.flags() & Qt.ItemFlag.ItemIsSelectable)
        self.view.setCurrentItem(group)
        self.assertIsNone(self.view.selected_path())

    def test_a_drop_without_a_local_path_reports_it(self):
        messages: list[str] = []
        self.view.status_message.connect(messages.append)
        mime = QMimeData()
        mime.setUrls([QUrl("https://example.com/a.mp3")])
        event = QDropEvent(
            QPointF(10, 10),
            Qt.DropAction.CopyAction,
            mime,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )

        self.view.dropEvent(event)

        self.assertIn("No se pudo leer la ruta", messages[-1])
        self.assertEqual(self.view.topLevelItemCount(), 0)

    def test_a_section_row_paints_a_light_gray_band(self):
        media = self.make_file("a.mp3")
        self.view.add_paths([str(media)])
        QApplication.processEvents()
        image = self.view.viewport().grab().toImage()
        rect = self.view.visualItemRect(self.group_item())
        pixel = image.pixelColor(rect.right() - 4, rect.center().y())

        self.assertEqual(pixel.name(), "#d9dce3")
        child_rect = self.view.visualItemRect(self.group_item().child(0))
        child_pixel = image.pixelColor(child_rect.right() - 4, child_rect.center().y())
        self.assertNotEqual(child_pixel.name(), "#d9dce3")

    def test_selecting_a_child_returns_its_path(self):
        media = self.make_file("a.mp3")
        self.view.add_paths([str(media)])
        child = self.group_item().child(0)
        self.view.setCurrentItem(child)
        self.assertEqual(self.view.selected_path(), str(media))


class TestDropOnSection(MediaListSectionsCase):
    def test_dropping_a_file_onto_a_section_adds_it_inside(self):
        first = self.make_file("primero.mp3")
        second = self.make_file("segundo.wav")
        self.view.add_paths([str(first)])
        group = self.group_item()
        self.view.scrollToItem(group)
        QApplication.processEvents()

        self.drop([second], self.view.visualItemRect(group).center())

        self.assertEqual(self.view.topLevelItemCount(), 1)
        refreshed = self.group_item()
        self.assertEqual(refreshed.childCount(), 2)
        item = self.repo.get(self.repo.index_of(str(second)))
        self.assertEqual(item.group_id, refreshed.data(0, _GROUP_ROLE))

    def test_dropping_onto_a_collapsed_section_expands_it_and_reports(self):
        first = self.make_file("primero.mp3")
        second = self.make_file("segundo.wav")
        self.view.add_paths([str(first)])
        group = self.group_item()
        self.view.scrollToItem(group)
        QApplication.processEvents()
        group.setExpanded(False)
        QApplication.processEvents()
        messages: list[str] = []
        self.view.status_message.connect(messages.append)

        self.drop([second], self.view.visualItemRect(group).center())

        refreshed = self.group_item()
        self.assertTrue(refreshed.isExpanded())
        self.assertEqual(refreshed.childCount(), 2)
        self.assertEqual(messages[-1], "1 archivo añadido.")

    def test_dropping_a_file_already_present_says_so(self):
        first = self.make_file("primero.mp3")
        self.view.add_paths([str(first)])
        messages: list[str] = []
        self.view.status_message.connect(messages.append)

        self.drop([first], QPointF(20, self.view.viewport().height() - 2))

        self.assertEqual(messages[-1], "Ya estaban en la lista.")
        self.assertEqual(self.view.topLevelItemCount(), 1)

    def test_dropping_a_folder_onto_a_section_adds_its_media_inside(self):
        first = self.make_file("primero.mp3")
        self.view.add_paths([str(first)])
        folder = self.tmp / "Extra"
        self.make_file("Extra/uno.mp3")
        self.make_file("Extra/dos.wav")
        group = self.group_item()
        self.view.scrollToItem(group)
        QApplication.processEvents()

        self.drop([folder], self.view.visualItemRect(group).center())

        self.assertEqual(self.view.topLevelItemCount(), 1)
        self.assertEqual(self.group_item().childCount(), 3)

    def test_dropping_onto_a_child_targets_its_section(self):
        first = self.make_file("primero.mp3")
        second = self.make_file("segundo.wav")
        self.view.add_paths([str(first)])
        child = self.group_item().child(0)
        self.view.scrollToItem(child)
        QApplication.processEvents()

        self.drop([second], self.view.visualItemRect(child).center())

        self.assertEqual(self.view.topLevelItemCount(), 1)
        self.assertEqual(self.group_item().childCount(), 2)

    def test_dropping_on_empty_space_creates_a_new_section(self):
        first = self.make_file("primero.mp3")
        second = self.make_file("segundo.wav")
        self.view.add_paths([str(first)])
        QApplication.processEvents()

        self.drop([second], QPointF(5, 390))

        self.assertEqual(self.view.topLevelItemCount(), 2)


class TestSectionRenameAndCollapse(MediaListSectionsCase):
    def test_renaming_a_section_updates_view_and_persists(self):
        media = self.make_file("a.mp3")
        self.view.add_paths([str(media)])
        group = self.group_item()
        group_id = group.data(0, _GROUP_ROLE)

        self.view.rename_group(group_id, "Nueva sección")

        self.assertEqual(group.text(0), "Nueva sección")
        self.assertEqual(self.repo.group(group_id).name, "Nueva sección")
        self.view.reload()
        self.assertEqual(self.group_item().text(0), "Nueva sección")

    def test_renaming_to_blank_keeps_the_previous_name(self):
        media = self.make_file("a.mp3")
        self.view.add_paths([str(media)])
        group = self.group_item()
        group_id = group.data(0, _GROUP_ROLE)

        self.view.rename_group(group_id, "   ")

        self.assertEqual(group.text(0), "a")
        self.assertEqual(self.repo.group(group_id).name, "a")

    def test_collapsing_a_section_persists_across_reload(self):
        media = self.make_file("a.mp3")
        self.view.add_paths([str(media)])
        group = self.group_item()
        group_id = group.data(0, _GROUP_ROLE)
        self.assertTrue(group.isExpanded())

        group.setExpanded(False)
        QApplication.processEvents()

        self.assertTrue(self.repo.group(group_id).collapsed)
        self.view.reload()
        self.assertFalse(self.group_item().isExpanded())

    def test_expanding_a_collapsed_section_persists(self):
        media = self.make_file("a.mp3")
        self.view.add_paths([str(media)])
        group = self.group_item()
        group_id = group.data(0, _GROUP_ROLE)
        group.setExpanded(False)
        QApplication.processEvents()

        self.group_item().setExpanded(True)
        QApplication.processEvents()

        self.assertFalse(self.repo.group(group_id).collapsed)

    def test_double_clicking_a_section_requests_rename(self):
        media = self.make_file("a.mp3")
        self.view.add_paths([str(media)])
        group = self.group_item()
        requested: list = []
        self.view._edit_group = requested.append
        QApplication.processEvents()

        QTest.mouseDClick(
            self.view.viewport(),
            Qt.MouseButton.LeftButton,
            pos=self.view.visualItemRect(group).center(),
        )

        self.assertEqual([item.text(0) for item in requested], ["a"])

    def test_double_clicking_a_child_requests_alias_edit(self):
        media = self.make_file("a.mp3")
        self.view.add_paths([str(media)])
        child = self.group_item().child(0)
        requested: list = []
        self.view._edit_alias = requested.append
        QApplication.processEvents()
        pos = self.view.visualItemRect(child).center()
        # A real double click is two clicks in a row; the first click sets the
        # pressed index that the item view needs before it emits the signal.
        QTest.mouseClick(self.view.viewport(), Qt.MouseButton.LeftButton, pos=pos)
        QTest.mouseDClick(self.view.viewport(), Qt.MouseButton.LeftButton, pos=pos)

        self.assertEqual([item.text(0) for item in requested], ["a"])

    def test_editing_a_child_alias_updates_that_item_not_the_last_one(self):
        first = self.make_file("a.mp3")
        second = self.make_file("b.wav")
        self.view.add_paths([str(first)])
        self.view.add_paths([str(second)])
        child = self.group_item(0).child(0)

        with patch(
            "app.ui.media_list.QInputDialog.getText", return_value=("Renombrado", True)
        ):
            self.view._edit_alias(child)

        self.assertEqual(child.text(0), "Renombrado")
        self.assertEqual(self.repo.get(0).alias, "Renombrado")
        self.assertEqual(self.repo.get(1).alias, "b")

    def test_removing_the_last_child_removes_the_section(self):
        media = self.make_file("a.mp3")
        self.view.add_paths([str(media)])

        self.view.remove_path(str(media))

        self.assertEqual(self.view.topLevelItemCount(), 0)
        self.assertEqual(self.repo.groups(), [])
        self.assertEqual(self.repo.all(), [])


class TestWindowWideDrop(unittest.TestCase):
    """The real window: drops outside the list, status wiring, add button."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self._saved = main_window.MediaRepository
        main_window.MediaRepository = lambda *a, **k: MediaRepository(
            self.tmp / "items.json"
        )
        self.addCleanup(self._restore)
        self.window = main_window.MainWindow()
        self.window.resize(900, 700)
        self.window.show()
        QApplication.processEvents()
        self.addCleanup(self.window.close)

    def _restore(self) -> None:
        main_window.MediaRepository = self._saved

    def make_file(self, name: str) -> Path:
        path = self.tmp / name
        path.write_bytes(b"media")
        return path

    def test_a_drop_outside_the_list_still_adds_the_file(self):
        media = self.make_file("ventana.mp3")

        drop_on(self.window, [media], QPointF(5, 5))

        groups = self.window.repository.groups()
        self.assertEqual([group.name for group in groups], ["ventana"])
        self.assertEqual(self.window.media_list.topLevelItemCount(), 1)
        self.assertEqual(self.window.status_label.text(), "1 archivo añadido.")

    def test_a_list_drop_reports_through_the_window_status_label(self):
        first = self.make_file("uno.mp3")
        second = self.make_file("dos.wav")
        self.window.media_list.add_paths([str(first)])
        QApplication.processEvents()
        drop_on(
            self.window.media_list,
            [second],
            QPointF(20, self.window.media_list.viewport().height() - 2),
        )

        self.assertEqual(self.window.status_label.text(), "1 archivo añadido.")
        self.assertEqual(self.window.media_list.topLevelItemCount(), 2)

    def test_a_folder_without_media_reports_that_nothing_was_found(self):
        folder = self.tmp / "Solo notas"
        folder.mkdir()
        (folder / "notas.txt").write_text("hola", encoding="utf-8")

        drop_on(self.window, [folder], QPointF(5, 5))

        self.assertEqual(
            self.window.status_label.text(),
            "No se encontraron audios o vídeos compatibles.",
        )
        self.assertEqual(self.window.repository.groups(), [])

    def test_the_add_button_offers_files_and_folder(self):
        actions = [action.text() for action in self.window.btn_add.menu().actions()]
        self.assertEqual(actions, ["Añadir archivos…", "Añadir carpeta…"])


if __name__ == "__main__":
    unittest.main()
