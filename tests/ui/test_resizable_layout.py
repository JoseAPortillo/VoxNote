"""Resizable workspace: list/notes, transcript/translation and the vertical split."""

from __future__ import annotations

import os

# Before any PySide6 import: the QPA plugin is chosen when QtGui loads.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import tempfile
import unittest
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

import app.ui.main_window as main_window
from app.storage.repository import MediaRepository

_APP = QApplication.instance() or QApplication([])


class ResizableLayoutCase(unittest.TestCase):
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


class TestSplitterWiring(ResizableLayoutCase):
    def test_the_list_and_notes_share_a_horizontal_splitter(self):
        splitter = self.window.list_notes_splitter
        self.assertEqual(splitter.orientation(), Qt.Orientation.Horizontal)
        self.assertEqual(splitter.count(), 2)
        self.assertFalse(splitter.childrenCollapsible())
        self.assertIs(splitter.widget(0), self.window.media_list)
        self.assertTrue(splitter.isAncestorOf(self.window.pane_notes))

    def test_transcription_and_translation_share_a_horizontal_splitter(self):
        splitter = self.window.panes_splitter
        self.assertEqual(splitter.orientation(), Qt.Orientation.Horizontal)
        self.assertEqual(splitter.count(), 2)
        self.assertFalse(splitter.childrenCollapsible())
        self.assertTrue(splitter.isAncestorOf(self.window.pane_transcript))
        self.assertTrue(splitter.isAncestorOf(self.window.pane_translation))

    def test_the_workspace_splits_vertically_between_list_block_and_panes(self):
        splitter = self.window.main_splitter
        self.assertEqual(splitter.orientation(), Qt.Orientation.Vertical)
        self.assertEqual(splitter.count(), 2)
        self.assertFalse(splitter.childrenCollapsible())
        self.assertTrue(splitter.isAncestorOf(self.window.list_notes_splitter))
        self.assertIs(splitter.widget(1), self.window.panes_splitter)


class TestSplitterScaling(ResizableLayoutCase):
    def test_moving_the_list_notes_splitter_resizes_both_sides(self):
        splitter = self.window.list_notes_splitter
        self.window.media_list.reload()
        QApplication.processEvents()
        splitter.setSizes([600, 200])
        QApplication.processEvents()
        list_wide = self.window.media_list.width()
        notes_wide = self.window.pane_notes.width()

        splitter.setSizes([200, 600])
        QApplication.processEvents()

        self.assertGreater(list_wide, self.window.media_list.width())
        self.assertLess(notes_wide, self.window.pane_notes.width())

    def test_moving_the_panes_splitter_resizes_transcript_and_translation(self):
        splitter = self.window.panes_splitter
        splitter.setSizes([600, 200])
        QApplication.processEvents()
        transcript_wide = self.window.pane_transcript.width()

        splitter.setSizes([200, 600])
        QApplication.processEvents()

        self.assertLess(self.window.pane_transcript.width(), transcript_wide)
        self.assertGreater(
            self.window.pane_translation.width(),
            self.window.pane_transcript.width(),
        )

    def test_moving_the_vertical_splitter_trades_height_with_the_panes(self):
        splitter = self.window.main_splitter
        splitter.setSizes([200, 400])
        QApplication.processEvents()
        panes_tall = self.window.panes_splitter.height()

        splitter.setSizes([400, 200])
        QApplication.processEvents()

        self.assertGreater(panes_tall, self.window.panes_splitter.height())

    def test_no_splitter_child_can_be_collapsed_to_zero(self):
        self.window.list_notes_splitter.setSizes([0, 1000])
        self.window.panes_splitter.setSizes([0, 1000])
        self.window.main_splitter.setSizes([0, 1000])
        QApplication.processEvents()

        self.assertGreater(self.window.list_notes_splitter.sizes()[0], 0)
        self.assertGreater(self.window.panes_splitter.sizes()[0], 0)
        self.assertGreater(self.window.main_splitter.sizes()[0], 0)


if __name__ == "__main__":
    unittest.main()
