"""Release folder rule: packages/releases holds only the latest revision of each package.

Owner rule (2026-11-02): after a release version is superseded by its fix, move it to
packages/archive/ in the same change and update packages/checklist.md. Release files are
git-ignored, so the folder checks skip when none are present."""

import re
import unittest
from pathlib import Path

from tools.diag.manifest import load_components, match_component

ROOT = Path(__file__).resolve().parents[1]
RELEASES = ROOT / "packages" / "releases"
ARCHIVE = ROOT / "packages" / "archive"
CHECKLIST = ROOT / "packages" / "checklist.md"
FILE_LIST = re.compile(r"<!-- release-files:start -->(.*?)<!-- release-files:end -->", re.S)
VERSIONED = re.compile(r"^(?P<name>.+?)_v(?P<version>\d+(?:\.\d+)+(?:-r\d+)?)(?:_[A-Za-z0-9_]+)?\.[A-Za-z0-9]+$")


def files(folder: Path) -> list[str]:
    if not folder.exists():
        return []
    return sorted(p.name for p in folder.iterdir() if p.is_file() and not p.name.startswith("."))


def identity(name: str, components: list) -> tuple[str, str | None]:
    """(package key, version): the registry component when known, else the filename stem."""
    comp = match_component(name, components)
    if comp["componentId"] != "UNKNOWN" and comp["version"]:
        return comp["componentId"], comp["version"]
    m = VERSIONED.match(name)
    return (m["name"], m["version"]) if m else (name, None)


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", version))


def checklist_files() -> list[str]:
    match = FILE_LIST.search(CHECKLIST.read_text(encoding="utf-8"))
    return re.findall(r"`([^`]+)`", match.group(1)) if match else []


class RuleHelperTests(unittest.TestCase):
    def test_revisions_of_one_package_share_a_key(self):
        comps = load_components()
        self.assertEqual(identity("ERP_Intake_600000_v1.2.0.zip", comps)[0],
                         identity("ERP_Intake_600000_v1.2.1.zip", comps)[0])
        self.assertEqual(identity("ERP_Intake_Error_Logging_v1.2.2.zip", comps),
                         ("ERP_Intake_Error_Logging", "1.2.2"))
        self.assertNotEqual(identity("ERP_Site_Facelift_v1.1.7.zip", comps)[0],
                            identity("ERP_Site_Facelift_Restore_v1.1.7.zip", comps)[0])
        self.assertEqual(identity("ERP_Mockup_Review.zip", comps), ("ERP_Mockup_Review.zip", None))

    def test_version_order(self):
        self.assertLess(version_key("1.1.3-r2"), version_key("1.1.7"))
        self.assertLess(version_key("1.2.0"), version_key("1.2.0-r1"))
        self.assertLess(version_key("1.2.1"), version_key("1.2.2"))


class ChecklistTests(unittest.TestCase):
    def test_checklist_has_release_file_list(self):
        names = checklist_files()
        self.assertTrue(names, "packages/checklist.md needs the release-files list between its markers")
        self.assertEqual(len(names), len(set(names)), "duplicate entries in the checklist release-files list")


@unittest.skipUnless(files(RELEASES), "local release files not present (git-ignored)")
class ReleaseFolderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        components = load_components()
        cls.releases = {name: identity(name, components) for name in files(RELEASES)}
        cls.archive = {name: identity(name, components) for name in files(ARCHIVE)}

    def test_one_revision_per_package(self):
        by_key: dict[str, list[str]] = {}
        for name, (key, _) in self.releases.items():
            by_key.setdefault(key, []).append(name)
        self.assertEqual({k: v for k, v in by_key.items() if len(v) > 1}, {},
                         "move the superseded revision to packages/archive/")

    def test_no_file_in_both_folders(self):
        self.assertEqual(sorted(set(self.releases) & set(self.archive)), [])

    def test_archived_revisions_are_older(self):
        current = {key: (version, name) for name, (key, version) in self.releases.items() if version}
        newer = [f"{name} is not older than {current[key][1]}"
                 for name, (key, version) in self.archive.items()
                 if version and key in current and version_key(version) >= version_key(current[key][0])]
        self.assertEqual(newer, [], "the latest revision belongs in packages/releases/")

    def test_checklist_lists_every_release_file(self):
        self.assertEqual(sorted(checklist_files()), sorted(self.releases),
                         "update the release-files list in packages/checklist.md")


if __name__ == "__main__":
    unittest.main()
