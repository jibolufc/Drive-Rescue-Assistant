from __future__ import annotations

import io
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

from script.verify_release_assets import (
    EXPECTED_ASSETS,
    ReleaseValidationError,
    validate_release_directory,
    write_checksums,
)


class ReleaseIntegrityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary.name)
        self._write_valid_assets()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _write_valid_assets(self) -> None:
        with zipfile.ZipFile(
            self.directory / "DriveRescueAssistant-windows-x64.zip", "w"
        ) as archive:
            archive.writestr("DriveRescueAssistant.exe", b"windows-binary")

        with tarfile.open(
            self.directory / "DriveRescueAssistant-linux-x64.tar.gz", "w:gz"
        ) as archive:
            payload = b"linux-binary"
            info = tarfile.TarInfo("DriveRescueAssistant")
            info.size = len(payload)
            info.mode = 0o755
            archive.addfile(info, io.BytesIO(payload))

        with zipfile.ZipFile(
            self.directory / "DriveRescueAssistant-macOS.zip", "w"
        ) as archive:
            archive.writestr(
                "DriveRescueAssistant.app/Contents/MacOS/DriveRescueAssistant",
                b"mac-binary",
            )

    def test_valid_release_bundle_and_checksums(self) -> None:
        assets = validate_release_directory(self.directory)
        self.assertEqual({path.name for path in assets}, set(EXPECTED_ASSETS))
        manifest = write_checksums(self.directory, assets)
        lines = manifest.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 3)
        self.assertTrue(all("  DriveRescueAssistant-" in line for line in lines))

    def test_missing_asset_blocks_release(self) -> None:
        (self.directory / "DriveRescueAssistant-macOS.zip").unlink()
        with self.assertRaisesRegex(ReleaseValidationError, "missing=.*macOS"):
            validate_release_directory(self.directory)

    def test_unexpected_asset_blocks_release(self) -> None:
        (self.directory / "private-report.json").write_text("private")
        with self.assertRaisesRegex(ReleaseValidationError, "unexpected"):
            validate_release_directory(self.directory)

    def test_unsafe_archive_member_blocks_release(self) -> None:
        with zipfile.ZipFile(
            self.directory / "DriveRescueAssistant-windows-x64.zip", "w"
        ) as archive:
            archive.writestr("../DriveRescueAssistant.exe", b"bad")
        with self.assertRaisesRegex(ReleaseValidationError, "Unsafe archive member"):
            validate_release_directory(self.directory)

    def test_empty_required_executable_blocks_release(self) -> None:
        with zipfile.ZipFile(
            self.directory / "DriveRescueAssistant-windows-x64.zip", "w"
        ) as archive:
            archive.writestr("DriveRescueAssistant.exe", b"")
        with self.assertRaisesRegex(ReleaseValidationError, "missing non-empty"):
            validate_release_directory(self.directory)


if __name__ == "__main__":
    unittest.main()
