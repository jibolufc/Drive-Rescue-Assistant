from pathlib import Path
import unittest

from drive_rescue.core.models import DriveInfo
from drive_rescue.core.safety import diagnose_drive, with_guidance


class SafetyTests(unittest.TestCase):
    def test_diagnose_ntfs_read_only_time_machine(self):
        drive = DriveInfo(
            name="Backup",
            mount_path=Path("/Volumes/Backup"),
            filesystem="NTFS",
            is_writable=False,
            is_time_machine=True,
        )

        messages = " ".join(diagnose_drive(drive))

        self.assertIn("read-only", messages)
        self.assertIn("NTFS", messages)
        self.assertIn("Time Machine", messages)

    def test_legacy_hfs_time_machine_guidance_is_specific_and_non_destructive(self):
        drive = DriveInfo(
            name="Old Backup",
            mount_path=Path("/Volumes/Old Backup"),
            filesystem="HFS+",
            partition_scheme="Apple_partition_scheme",
            is_time_machine=True,
        )

        messages = " ".join(diagnose_drive(drive))

        self.assertIn("Legacy HFS+ Time Machine", messages)
        self.assertIn("Apple Partition Map", messages)
        self.assertIn("do not by themselves prove corruption", messages)
        self.assertIn("does not rebuild", messages)

    def test_unmounted_hfs_guidance_prioritizes_recovery_before_repair(self):
        drive = DriveInfo(
            name="Damaged Backup",
            mount_path=None,
            filesystem="hfs",
        )

        messages = " ".join(diagnose_drive(drive))

        self.assertIn("not mounted", messages)
        self.assertIn("recover readable data before", messages)

    def test_unmounted_linux_nas_partition_is_not_presented_as_a_confirmed_filesystem(self):
        drive = DriveInfo(
            name="disk6s4",
            mount_path=None,
            content_type="Linux_RAID",
        )

        messages = " ".join(diagnose_drive(drive))

        self.assertIn("filesystem could not be confirmed", messages)
        self.assertIn("Linux or NAS data partition", messages)
        self.assertIn("Do not repair, erase, or format", messages)

    def test_apfs_time_machine_guidance_explains_permission_boundary(self):
        guided = with_guidance(
            DriveInfo(
                name="Modern Backup",
                mount_path=Path("/Volumes/Modern Backup"),
                filesystem="APFS",
                is_time_machine=True,
            )
        )

        messages = " ".join(guided.guidance)

        self.assertIn("APFS Time Machine", messages)
        self.assertIn("system allows it to read", messages)


if __name__ == "__main__":
    unittest.main()
