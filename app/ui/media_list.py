"""The media registry widget: drag & drop, context menu and alias editing."""

from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPalette, QPolygon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QHeaderView,
    QInputDialog,
    QMenu,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTreeWidget,
    QTreeWidgetItem,
)

from app.core.config import SUPPORTED_EXTENSIONS
from app.core.models import MediaItem
from app.storage.repository import MediaRepository
from app.ui.seek_slider import theme_color

_PATH_ROLE = Qt.ItemDataRole.UserRole
_GROUP_ROLE = Qt.ItemDataRole.UserRole + 1
# Fallbacks when the app theme has not published its section colors (tests
# build the widget without ``apply_theme``); same values as the dark theme.
_SECTION_BG_DEFAULT = "#d9dce3"
_SECTION_TEXT_DEFAULT = "#1e2026"


class _PlayButtonDelegate(QStyledItemDelegate):
    """Owns the leading cell of a media row: play/pause icon + active shade.

    It is the single source of truth for where the play button is painted, so
    the click handler hits exactly what the user sees (no QSS sub-element
    drift). While the row is playing/paused the whole cell gets a translucent
    accent tint (pressed-state feedback) and the icon flips to pause.

    Inline editing of the column is disabled here so double-clicking the alias
    keeps going through the dialog (:meth:`MediaList._on_item_double_clicked`).
    """

    # Icon placed like the QSS item padding did (10px left, 7px top).
    ICON_OFFSET = QPoint(10, 7)
    ICON_SIZE = QSize(16, 16)
    # Horizontal room reserved for the icon so the alias text starts after it.
    TEXT_INDENT = 30

    def __init__(self, view: "MediaList", parent=None):
        super().__init__(view)
        self._view = view

    def icon_rect(self, option: QStyleOptionViewItem) -> QRect:
        """The exact rect where the play/pause icon is painted."""
        return QRect(
            option.rect.left() + self.ICON_OFFSET.x(),
            option.rect.top() + self.ICON_OFFSET.y(),
            self.ICON_SIZE.width(),
            self.ICON_SIZE.height(),
        )

    def createEditor(self, parent, option, index):
        return None

    def initStyleOption(self, option, index) -> None:
        super().initStyleOption(option, index)
        if index.data(_GROUP_ROLE):
            # Section rows keep their band on hover: the QSS hover overlay
            # would only cover the text area and leave the band two-toned.
            option.state = option.state & ~QStyle.StateFlag.State_MouseOver

    def paint(self, painter, option, index) -> None:
        view = self._view
        if index.data(_GROUP_ROLE):
            # Section rows carry no play button; the default delegate draws
            # their name and the branch indicator handles expansion.
            super().paint(painter, option, index)
            return
        playing = view.is_playing_path(index.data(_PATH_ROLE))
        # 1) QSS background (hover/selection) + alias text, indented past the icon.
        text_opt = QStyleOptionViewItem(option)
        text_opt.features &= ~QStyleOptionViewItem.ViewItemFeature.HasDecoration
        text_opt.decorationSize = self.ICON_SIZE
        text_opt.rect = text_opt.rect.adjusted(self.TEXT_INDENT, 0, 0, 0)
        super().paint(painter, text_opt, index)
        # 2) Active (pressed) shade over the whole cell, translucent accent.
        if playing:
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            tint = QColor(view.palette().color(QPalette.ColorRole.Highlight))
            tint.setAlpha(70)
            painter.setBrush(tint)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(option.rect.adjusted(2, 2, -2, -2), 6, 6)
            painter.restore()
        # 3) Icon on top: pause while active, play otherwise.
        icon = view._icon_pause if playing else view._icon_play
        icon.paint(painter, self.icon_rect(option))


class MediaList(QTreeWidget):
    """Collapsible sections of media entries backed by a :class:`MediaRepository`.

    Rows are grouped under top-level section items that can be renamed,
    collapsed and expanded. The column renders a play/pause button on media
    rows (delegate-drawn icon + pressed shade while active) and opens the alias
    dialog on double click. Section rows are bold, have no play button and
    double click renames them. The notes themselves are edited in the dedicated
    notes pane to the right, not here.

    Signals:
        items_changed: emitted after any repository mutation.
        alias_changed: emitted with (row, new_alias) after alias editing.
        play_requested: emitted with the path when the row's play icon is clicked.
    """

    items_changed = Signal()
    alias_changed = Signal(int, str)
    play_requested = Signal(str)
    status_message = Signal(str)

    def __init__(self, repository: MediaRepository, parent=None):
        super().__init__(parent)
        self.repository = repository
        self.setColumnCount(1)
        self.setHeaderLabels(["Archivo"])
        self.setRootIsDecorated(True)
        self.setIndentation(14)
        self.setUniformRowHeights(True)
        self.setExpandsOnDoubleClick(False)
        self.setAcceptDrops(True)
        self.setDragEnabled(False)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_context_menu)
        self.itemDoubleClicked.connect(self._on_item_double_clicked)
        self.itemExpanded.connect(self._on_item_expanded)
        self.itemCollapsed.connect(self._on_item_collapsed)
        # Column 0 renders the play button through a delegate (icon + active
        # shade) and never opens an inline editor (alias → dialog only).
        self._play_delegate = _PlayButtonDelegate(self)
        self.setItemDelegateForColumn(0, self._play_delegate)
        self._playing_path: str | None = None
        self._rebuilding = False
        header = self.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._icon_play = self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay)
        self._icon_pause = self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPause)

    # -- public API ----------------------------------------------------------
    def reload(self) -> None:
        self._rebuilding = True
        try:
            self.clear()
            by_group: dict[str, list[MediaItem]] = {}
            for entry in self.repository.all():
                by_group.setdefault(entry.group_id, []).append(entry)
            known: set[str] = set()
            for group in self.repository.groups():
                group_item = QTreeWidgetItem()
                group_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                group_item.setText(0, group.name)
                group_item.setData(0, _GROUP_ROLE, group.id)
                group_item.setToolTip(0, "Sección · doble clic para renombrar")
                font = group_item.font(0)
                font.setBold(True)
                group_item.setFont(0, font)
                self.addTopLevelItem(group_item)
                for entry in by_group.get(group.id, []):
                    group_item.addChild(self._make_media_item(entry))
                group_item.setExpanded(not group.collapsed)
                known.add(group.id)
            # Defensive: a hand-edited file could still point an item at a
            # section that does not exist; keep it reachable at the top level.
            for group_id, entries in by_group.items():
                if group_id in known:
                    continue
                for entry in entries:
                    self.addTopLevelItem(self._make_media_item(entry))
        finally:
            self._rebuilding = False

    def drawRow(self, painter, option, index) -> None:
        """Paint a section row as a light gray band with dark text.

        The band spans the whole row, branch arrow included, so it reads as a
        header strip. The palette handed to the default painter is switched to
        dark text for section rows, which keeps the arrow and the bold name
        readable on the light band in both themes.
        """
        if not index.parent().isValid() and index.data(_GROUP_ROLE):
            background = theme_color("sectionBgColor", _SECTION_BG_DEFAULT)
            foreground = theme_color("sectionTextColor", _SECTION_TEXT_DEFAULT)
            row_rect = QRect(
                0, option.rect.y(), self.viewport().width(), option.rect.height()
            )
            painter.fillRect(row_rect, background)
            option = QStyleOptionViewItem(option)
            palette = QPalette(option.palette)
            for role in (
                QPalette.ColorRole.WindowText,
                QPalette.ColorRole.Text,
                QPalette.ColorRole.ButtonText,
            ):
                palette.setColor(role, foreground)
            option.palette = palette
        super().drawRow(painter, option, index)

    def drawBranches(self, painter, rect, index) -> None:
        """Draw the section row's expand arrow in dark ink on the band.

        Qt paints the branch indicator with the view palette, which is light
        in the dark theme and would vanish on the light gray band. A top-level
        section row has exactly one branch cell: its own arrow.
        """
        if index.parent().isValid() or not index.data(_GROUP_ROLE):
            super().drawBranches(painter, rect, index)
            return
        background = theme_color("sectionBgColor", _SECTION_BG_DEFAULT)
        foreground = theme_color("sectionTextColor", _SECTION_TEXT_DEFAULT)
        painter.fillRect(rect, background)
        if not self.model().hasChildren(index):
            return
        center = rect.center()
        if self.isExpanded(index):
            points = [
                QPoint(center.x() - 4, center.y() - 2),
                QPoint(center.x() + 4, center.y() - 2),
                QPoint(center.x(), center.y() + 3),
            ]
        else:
            points = [
                QPoint(center.x() - 2, center.y() - 4),
                QPoint(center.x() + 3, center.y()),
                QPoint(center.x() - 2, center.y() + 4),
            ]
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(foreground)
        painter.drawPolygon(QPolygon(points))
        painter.restore()

    @staticmethod
    def _make_media_item(entry: MediaItem) -> QTreeWidgetItem:
        item = QTreeWidgetItem()
        item.setFlags(Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled)
        item.setData(0, _PATH_ROLE, entry.path)
        item.setText(0, entry.alias)
        tooltip = f"{entry.path}\nAñadido: {entry.added_at}"
        item.setToolTip(0, tooltip)
        return item

    def selected_path(self) -> str | None:
        item = self.currentItem()
        if item is None or item.data(0, _GROUP_ROLE):
            return None
        return item.data(0, _PATH_ROLE)

    def set_playing(self, path: str) -> None:
        """Mark ``path`` as active: pause icon + pressed shade until stopped."""
        self._playing_path = path
        self.viewport().update()

    def set_stopped(self, path: str) -> None:
        """Restore the normal row rendering for ``path``."""
        if self._playing_path == path:
            self._playing_path = None
            self.viewport().update()

    def is_playing_path(self, path: str) -> bool:
        return self._playing_path is not None and self._playing_path == path

    # -- icon click (playback) ------------------------------------------------
    def mouseReleaseEvent(self, event) -> None:
        """Emit :attr:`play_requested` when the left click lands on the row's
        play/pause button; anything else keeps the default view behavior."""
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            item = self.itemAt(pos)
            if item is not None and not item.data(0, _GROUP_ROLE):
                opt = QStyleOptionViewItem()
                opt.initFrom(self)
                opt.rect = self.visualItemRect(item)
                opt.decorationSize = _PlayButtonDelegate.ICON_SIZE
                opt.features = QStyleOptionViewItem.ViewItemFeature.HasDecoration
                # Hit zone = exactly the painted icon, with a little air around
                # it so real clicks never miss.
                hit_rect = self._play_delegate.icon_rect(opt).adjusted(-4, -4, 4, 4)
                if hit_rect.contains(pos):
                    self.play_requested.emit(item.data(0, _PATH_ROLE))
                    event.accept()
                    return
        super().mouseReleaseEvent(event)

    def add_paths(self, paths: list[str], group_id: str | None = None) -> None:
        """Register dropped files and folders and refresh the view.

        A single media file gets its own one-file section; a folder becomes a
        section named after it with every supported media file inside
        (recursively). When ``group_id`` is given (a drop onto an existing
        section) the new media joins that section instead.

        A drop always leaves a visible trace: a section that receives files is
        expanded, and a drop of files that were already present reveals their
        existing section instead of silently doing nothing.
        """
        added: list[str] = []
        duplicates: list[str] = []
        saw_media = False
        changed = False
        for raw in paths:
            path = Path(raw)
            if path.is_dir():
                files = self._media_files(path)
                if not files:
                    continue
                saw_media = True
                if group_id and self.repository.group(group_id) is not None:
                    existing = [
                        file
                        for file in files
                        if self.repository.index_of(str(file)) is not None
                    ]
                    duplicates.extend(str(file) for file in existing)
                    new_items = self.repository.add_many(files, group_id)
                    if new_items:
                        added.extend(item.path for item in new_items)
                        changed = True
                else:
                    new_files = [
                        file
                        for file in files
                        if self.repository.index_of(str(file)) is None
                    ]
                    duplicates.extend(
                        str(file) for file in files if file not in new_files
                    )
                    if new_files:
                        section = self.repository.add_group(path.name or str(path))
                        new_items = self.repository.add_many(new_files, section.id)
                        if new_items:
                            added.extend(item.path for item in new_items)
                            changed = True
            elif path.suffix.lower() in SUPPORTED_EXTENSIONS:
                saw_media = True
                if self.repository.index_of(str(path)) is not None:
                    duplicates.append(str(path))
                    continue
                item = self.repository.add(str(path), group_id)
                added.append(item.path)
                changed = True
        if changed:
            self.reload()
            self.items_changed.emit()
        if added:
            self._reveal_path(added[0])
            self.status_message.emit(
                f"{len(added)} archivo{'s' if len(added) != 1 else ''} añadido"
                f"{'s' if len(added) != 1 else ''}."
            )
        elif duplicates:
            self._reveal_path(duplicates[0])
            self.status_message.emit("Ya estaban en la lista.")
        elif not saw_media:
            self.status_message.emit(
                "No se encontraron audios o vídeos compatibles."
            )

    @staticmethod
    def _media_files(folder: Path) -> list[Path]:
        found: list[Path] = []
        try:
            for candidate in folder.rglob("*"):
                try:
                    if (
                        candidate.is_file()
                        and candidate.suffix.lower() in SUPPORTED_EXTENSIONS
                    ):
                        found.append(candidate)
                except OSError:
                    # One unreadable entry must not lose the rest of the folder.
                    continue
        except OSError:
            return []
        return sorted(found, key=lambda candidate: str(candidate).lower())

    def _reveal_path(self, path: str) -> bool:
        """Expand and scroll to ``path``; used after a drop so it is visible."""
        for row in range(self.topLevelItemCount()):
            top = self.topLevelItem(row)
            if top.data(0, _PATH_ROLE) == path:
                self.scrollToItem(top)
                return True
            for index in range(top.childCount()):
                child = top.child(index)
                if child.data(0, _PATH_ROLE) == path:
                    top.setExpanded(True)
                    self.scrollToItem(child)
                    return True
        return False

    # -- sections -------------------------------------------------------------
    def rename_group(self, group_id: str, name: str) -> None:
        name = name.strip()
        if not name:
            return
        self.repository.update_group_name(group_id, name)
        for row in range(self.topLevelItemCount()):
            candidate = self.topLevelItem(row)
            if candidate.data(0, _GROUP_ROLE) == group_id:
                candidate.setText(0, name)
                break
        self.items_changed.emit()

    def remove_path(self, path: str) -> None:
        index = self.repository.index_of(path)
        if index is None:
            return
        self.repository.remove(index)
        self.reload()
        self.items_changed.emit()

    def _on_item_expanded(self, item: QTreeWidgetItem) -> None:
        self._remember_collapsed(item, False)

    def _on_item_collapsed(self, item: QTreeWidgetItem) -> None:
        self._remember_collapsed(item, True)

    def _remember_collapsed(self, item: QTreeWidgetItem, collapsed: bool) -> None:
        if self._rebuilding:
            return
        group_id = item.data(0, _GROUP_ROLE)
        if group_id:
            self.repository.set_group_collapsed(group_id, collapsed)

    # -- drag & drop ---------------------------------------------------------
    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.toLocalFile()]
        target = self._group_id_at(event.position().toPoint())
        # A drop must never fail silently: the window runs without a console, so
        # an escaping exception would look exactly like "drag & drop does not
        # work". Everything unexpected lands in the status line instead.
        try:
            if paths:
                self.add_paths(paths, group_id=target)
            else:
                self.status_message.emit(
                    "No se pudo leer la ruta de lo que arrastraste "
                    "(¿un acceso directo o un archivo comprimido?)."
                )
        except Exception as exc:  # noqa: BLE001 - report, never vanish
            self.status_message.emit(f"No se pudo añadir: {exc}")
        event.acceptProposedAction()

    def _group_id_at(self, pos) -> str | None:
        """Section under ``pos``: the row itself or the parent of a media row."""
        item = self.itemAt(pos)
        if item is None:
            return None
        group_id = item.data(0, _GROUP_ROLE)
        if group_id:
            return group_id
        parent = item.parent()
        return parent.data(0, _GROUP_ROLE) if parent is not None else None

    # -- double click ---------------------------------------------------------
    def mouseDoubleClickEvent(self, event) -> None:
        """Rename a section on double click even though it is not selectable.

        ``itemDoubleClicked`` only fires for selectable rows, and sections are
        deliberately non-selectable so clicking one does not replace the
        current media selection.
        """
        if event.button() == Qt.MouseButton.LeftButton:
            item = self.itemAt(event.position().toPoint())
            if item is not None and item.data(0, _GROUP_ROLE):
                self._edit_group(item)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def _on_item_double_clicked(self, item: QTreeWidgetItem, column: int) -> None:
        if column != 0:
            return
        if item.data(0, _GROUP_ROLE):
            self._edit_group(item)
        else:
            # Alias → dialog (the delegate disables inline editing here).
            self._edit_alias(item)

    # -- context menu --------------------------------------------------------
    def _on_context_menu(self, pos) -> None:
        item = self.itemAt(pos)
        if item is None:
            return
        menu = QMenu(self)
        if item.data(0, _GROUP_ROLE):
            action_rename = menu.addAction("Renombrar sección…")
            chosen = menu.exec(self.viewport().mapToGlobal(pos))
            if chosen is action_rename:
                self._edit_group(item)
            return
        path = item.data(0, _PATH_ROLE)
        action_alias = menu.addAction("Cambiar alias…")
        action_copy = menu.addAction("Copiar ruta")
        action_remove = menu.addAction("Eliminar de la lista")
        chosen = menu.exec(self.viewport().mapToGlobal(pos))
        if chosen is action_alias:
            self._edit_alias(item)
        elif chosen is action_copy:
            QApplication.clipboard().setText(path)
        elif chosen is action_remove:
            self.remove_path(path)

    def _edit_alias(self, item: QTreeWidgetItem) -> None:
        path = item.data(0, _PATH_ROLE)
        index = self.repository.index_of(path)
        if index is None:
            return
        alias, ok = QInputDialog.getText(
            self, "Alias", "Alias para el archivo:", text=item.text(0),
        )
        alias = alias.strip() if ok else ""
        if not alias or alias == item.text(0):
            return
        self.repository.update_alias(index, alias)
        item.setText(0, alias)
        self.alias_changed.emit(index, alias)
        self.items_changed.emit()

    def _edit_group(self, item: QTreeWidgetItem) -> None:
        group_id = item.data(0, _GROUP_ROLE)
        name, ok = QInputDialog.getText(
            self, "Sección", "Nombre de la sección:", text=item.text(0),
        )
        name = name.strip() if ok else ""
        if not name or name == item.text(0):
            return
        self.rename_group(group_id, name)