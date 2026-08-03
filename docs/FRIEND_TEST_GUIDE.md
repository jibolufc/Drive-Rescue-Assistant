# Drive Rescue Assistant Friend Test Guide

Thank you for testing Drive Rescue Assistant.

This is an early test build shared directly by the developer. It is not an App Store release yet.

## What The App Does

Drive Rescue Assistant helps preview and copy readable files from external storage or from a folder on the Mac to another destination.

It is designed to be careful:

- It does not erase drives.
- It does not format drives.
- It does not repartition drives.
- It does not delete source files.
- It asks you to preview before copying.

## How To Open On Mac

1. Download `DriveRescueAssistant-mac-friend-test.zip`.
2. Double-click the zip file.
3. Open `DriveRescueAssistant.app`.
4. If macOS blocks it because it is not yet notarized, right-click the app and choose `Open`, then confirm.

If macOS says the app is damaged, delete that copy and download the latest package again. Do not move it to the Bin until you have confirmed you downloaded the latest replacement build.

The v0.8 Mac package includes its extraction engine and does not require Python
to be installed separately.

## How To Open On Windows

1. Download `DriveRescueAssistant-windows-x64.zip` from the latest GitHub Release.
2. Extract the zip, then open `DriveRescueAssistant.exe`.
3. If Microsoft Defender SmartScreen appears, choose `More info`, verify the app name, then choose `Run anyway` for this known friend-test build.

The Windows package is self-contained and does not require Python.

## How To Open On Linux

1. Download `DriveRescueAssistant-linux-x64.tar.gz` from the latest GitHub Release.
2. Extract the archive.
3. Mark `DriveRescueAssistant` as executable in the file manager, or run `chmod +x DriveRescueAssistant`.
4. Open it from the file manager or terminal.

The Linux package is self-contained. It targets mainstream x86-64 distributions compatible with Ubuntu 22.04.

## What To Test

### Copy Readable Files

1. Connect an external drive.
2. Open the app.
3. Select the drive in the sidebar. It should appear as the Source.
4. To test a camera card or ordinary folder instead, click `Choose Drive or Folder`.
5. Choose a destination folder.
6. Choose `All`, `Documents`, `Photos`, `Videos`, `Audio`, or `Archives`.
7. Optionally tick `Compress to ZIP`.
8. Click `Preview`.
9. Select only the files you want, then click `Copy Files`.
10. During a longer copy, confirm that the current file, progress, elapsed time,
    and estimated remaining time update.
11. Try Cancel on test data only and confirm the app reports cancellation
    without leaving an incomplete ZIP.

Confirm that the destination summary shows its format, free space, and whether
it is writable. If source and destination are on the same physical storage
device, the app should recommend another drive but still allow a deliberate
copy.

After a preview, compare the planned size with the free space on the
destination. After copying, open the local report and confirm its totals match
what you selected.

### My Drives (Mac)

Choose **Remember This Drive** only for a drive you want the app to remember on
this Mac. The My Drives tab records drive-level details and optional preview
totals locally. It does not upload an inventory or declare files to be
duplicates. Any **Possible overlap** message is only a metadata clue.

### Support and Privacy

Use the toolbar `i` button on Mac, or the `Help` menu on Windows and Linux, to
read the in-app privacy summary and open support. The support action opens a
browser only. It does not attach any report, diagnostic, filename, path, or
drive information automatically.

## What Feedback To Send

Please send:

- Mac model and macOS version.
- Whether the app opened normally.
- Whether your drive appeared.
- Whether Preview worked.
- Whether Extract or Copy worked.
- Whether progress, Cancel, and the completion report behaved clearly.
- On Windows/Linux, whether individual file selection worked.
- Any exact error message shown in the Activity area.
- A screenshot if something looked confusing.

Do not send private recovered files.

## Known Limits

- This is not a full forensic recovery tool.
- It cannot recover files from physically failed drives.
- It cannot bypass encryption or macOS permissions.
- Unmounted or badly damaged drives may need Disk Utility or professional recovery first.
- The app is local-first and does not upload files.
