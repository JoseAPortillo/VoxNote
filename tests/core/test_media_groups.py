"""Section (group) persistence and migration for the media registry."""

import json
import tempfile
import unittest
from pathlib import Path

from app.storage.repository import GROUPS_FILE_NAME, MediaRepository


class GroupRepositoryCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.items_file = self.tmp / "items.json"
        self.groups_file = self.tmp / GROUPS_FILE_NAME

    def write_items(self, payload) -> None:
        self.items_file.write_text(json.dumps(payload), encoding="utf-8")

    def fresh(self) -> MediaRepository:
        return MediaRepository(self.items_file)


class TestSectionPersistence(GroupRepositoryCase):
    def test_a_single_add_creates_a_one_file_section_named_after_it(self):
        repo = self.fresh()
        item = repo.add("C:/media/entrevista.mp3")

        groups = repo.groups()
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].name, "entrevista")
        self.assertEqual(item.group_id, groups[0].id)
        self.assertFalse(groups[0].collapsed)

    def test_adding_to_an_existing_section_places_the_file_inside_it(self):
        repo = self.fresh()
        section = repo.add_group("Curso")
        first = repo.add("C:/media/a.mp3", section.id)
        second = repo.add("C:/media/b.wav", section.id)

        self.assertEqual(len(repo.groups()), 1)
        self.assertEqual(first.group_id, section.id)
        self.assertEqual(second.group_id, section.id)
        self.assertEqual(
            [item.path for item in repo.all()],
            [str(Path("C:/media/a.mp3")), str(Path("C:/media/b.wav"))],
        )

    def test_sections_and_membership_survive_a_reload(self):
        repo = self.fresh()
        section = repo.add_group("Curso")
        repo.add("C:/media/a.mp3", section.id)
        repo.add("C:/media/b.wav", section.id)
        repo.add("C:/media/suelto.mp3")

        reloaded = self.fresh()
        self.assertEqual([group.name for group in reloaded.groups()], ["Curso", "suelto"])
        by_path = {item.path: item.group_id for item in reloaded.all()}
        self.assertEqual(by_path[str(Path("C:/media/a.mp3"))], section.id)
        self.assertEqual(by_path[str(Path("C:/media/b.wav"))], section.id)
        self.assertNotEqual(
            by_path[str(Path("C:/media/suelto.mp3"))], section.id
        )

    def test_renaming_and_collapsing_persist(self):
        repo = self.fresh()
        section = repo.add_group("Curso")
        repo.add("C:/media/a.mp3", section.id)
        repo.update_group_name(section.id, "  Nuevo nombre  ")
        repo.set_group_collapsed(section.id, True)

        reloaded = self.fresh()
        group = reloaded.groups()[0]
        self.assertEqual(group.name, "Nuevo nombre")
        self.assertTrue(group.collapsed)

    def test_an_empty_name_does_not_rename_a_section(self):
        repo = self.fresh()
        section = repo.add_group("Curso")
        repo.update_group_name(section.id, "   ")
        self.assertEqual(repo.groups()[0].name, "Curso")

    def test_auto_created_section_names_stay_unique(self):
        repo = self.fresh()
        first = repo.add("C:/uno/entrevista.mp3")
        second = repo.add("C:/dos/entrevista.mp3")

        names = [group.name for group in repo.groups()]
        self.assertEqual(names, ["entrevista", "entrevista (2)"])
        self.assertNotEqual(first.group_id, second.group_id)

    def test_removing_the_last_file_of_a_section_removes_the_section(self):
        repo = self.fresh()
        section = repo.add_group("Curso")
        repo.add("C:/media/a.mp3", section.id)
        repo.add("C:/media/b.wav", section.id)

        repo.remove(repo.index_of("C:/media/a.mp3"))
        self.assertEqual([group.name for group in repo.groups()], ["Curso"])

        repo.remove(repo.index_of("C:/media/b.wav"))
        self.assertEqual(repo.groups(), [])
        self.assertEqual(self.fresh().groups(), [])

    def test_duplicate_paths_are_ignored_and_keep_their_section(self):
        repo = self.fresh()
        first = repo.add_group("Uno")
        second = repo.add_group("Dos")
        item = repo.add("C:/media/a.mp3", first.id)

        again = repo.add("c:/MEDIA/A.MP3", second.id)
        self.assertEqual(again.path, item.path)
        self.assertEqual(again.group_id, first.id)
        self.assertEqual(len(repo.all()), 1)

    def test_add_many_writes_once_and_returns_only_new_items(self):
        repo = self.fresh()
        section = repo.add_group("Carpeta")
        added = repo.add_many(
            ["C:/media/a.mp3", "C:/media/b.wav", "C:/media/a.mp3"], section.id
        )
        self.assertEqual(len(added), 2)
        self.assertTrue(all(item.group_id == section.id for item in added))
        self.assertEqual(len(repo.all()), 2)

    def test_adding_with_an_unknown_section_falls_back_to_its_own(self):
        repo = self.fresh()
        item = repo.add("C:/media/a.mp3", "no-existe")
        self.assertEqual(len(repo.groups()), 1)
        self.assertEqual(item.group_id, repo.groups()[0].id)


class TestLegacyMigration(GroupRepositoryCase):
    def test_a_legacy_list_gives_each_entry_its_own_section(self):
        self.write_items(
            [
                {"path": "C:/media/a.mp3", "alias": "Uno", "added_at": "2026-01-01T00:00:00"},
                {"path": "C:/media/b.mp3", "alias": "Dos", "added_at": "2026-01-02T00:00:00"},
            ]
        )

        repo = self.fresh()
        self.assertEqual([group.name for group in repo.groups()], ["Uno", "Dos"])
        group_ids = {item.group_id for item in repo.all()}
        self.assertEqual(len(group_ids), 2)
        self.assertTrue(all(group_ids))

        reloaded = self.fresh()
        self.assertEqual([group.name for group in reloaded.groups()], ["Uno", "Dos"])

    def test_an_item_pointing_at_a_missing_section_is_recovered(self):
        self.write_items(
            [
                {
                    "path": "C:/media/a.mp3",
                    "alias": "Uno",
                    "added_at": "2026-01-01T00:00:00",
                    "group_id": "fantasma",
                }
            ]
        )
        self.groups_file.write_text("[]", encoding="utf-8")

        repo = self.fresh()
        self.assertEqual(len(repo.groups()), 1)
        self.assertEqual(repo.groups()[0].name, "Uno")
        self.assertEqual(repo.all()[0].group_id, repo.groups()[0].id)

    def test_a_corrupt_sections_file_is_set_aside_and_items_recover(self):
        self.write_items(
            [{"path": "C:/media/a.mp3", "alias": "Uno", "added_at": "2026-01-01T00:00:00"}]
        )
        self.groups_file.write_text("{not json", encoding="utf-8")

        repo = self.fresh()
        self.assertEqual(len(repo.groups()), 1)
        self.assertTrue((self.tmp / "media_groups.json.corrupt").exists())


if __name__ == "__main__":
    unittest.main()
