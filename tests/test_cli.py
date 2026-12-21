import argparse
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from drive_rescue.cli import command_extract, main


class CLIExtractionTests(unittest.TestCase):
    def test_version_reports_the_release_version(self):
        stdout = io.StringIO()
        with redirect_stdout(stdout), self.assertRaises(SystemExit) as context:
            main(["--version"])

        self.assertEqual(context.exception.code, 0)
        self.assertEqual(stdout.getvalue().strip(), "drive-rescue 0.9.1rc1")

    def test_macos_permission_failure_emits_full_disk_access_guidance_without_report(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            report_dir = tmp_path / "reports"
            args = argparse.Namespace(
                source=str(tmp_path / "source"),
                to=str(tmp_path / "destination"),
                dry_run=True,
                no_hidden=False,
                overwrite=False,
                conflict="skip",
                scope="all",
                compress=False,
                verify_copies=False,
                resume=False,
                report_dir=str(report_dir),
                events_json=True,
                selection_file=None,
            )

            stdout = io.StringIO()
            stderr = io.StringIO()
            with patch("drive_rescue.cli.platform.system", return_value="Darwin"), patch(
                "drive_rescue.cli.extract_files",
                side_effect=PermissionError(1, "Operation not permitted", args.source),
            ), redirect_stdout(stdout), redirect_stderr(stderr):
                result = command_extract(args)

            self.assertEqual(result, 4)
            event_line = next(
                line for line in stdout.getvalue().splitlines() if line.startswith("DRA_EVENT ")
            )
            event = json.loads(event_line.removeprefix("DRA_EVENT "))
            self.assertEqual(event["code"], "full_disk_access_required")
            self.assertIn("Full Disk Access", event["message"])
            self.assertIn("Full Disk Access", stderr.getvalue())
            self.assertFalse(report_dir.exists())


if __name__ == "__main__":
    unittest.main()
