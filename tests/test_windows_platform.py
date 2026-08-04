import json
import subprocess
import unittest
from unittest.mock import patch

from drive_rescue.platforms import windows


class WindowsPlatformTests(unittest.TestCase):
    def test_scan_drives_hides_the_powershell_child_window(self):
        payload = json.dumps(
            {
                "DriveLetter": "D",
                "FileSystemLabel": "Test drive",
                "FileSystem": "exFAT",
                "Size": 1000,
                "SizeRemaining": 500,
                "DriveType": "Removable",
            }
        )

        with patch("drive_rescue.platforms.windows.subprocess.check_output", return_value=payload) as command:
            drives = windows.scan_drives()

        self.assertEqual(len(drives), 1)
        self.assertEqual(str(drives[0].mount_path), "D:\\")
        self.assertEqual(command.call_args.kwargs["timeout"], 15)
        self.assertEqual(
            command.call_args.kwargs["creationflags"],
            getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    def test_scan_drives_returns_no_drives_when_volume_query_times_out(self):
        with patch(
            "drive_rescue.platforms.windows.subprocess.check_output",
            side_effect=subprocess.TimeoutExpired("powershell", 15),
        ):
            self.assertEqual(windows.scan_drives(), [])


if __name__ == "__main__":
    unittest.main()
