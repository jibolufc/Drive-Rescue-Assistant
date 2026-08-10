# Drive Rescue Assistant Product Roadmap

Last reviewed: 10 August 2026

## Product Lines

Drive Rescue Assistant should grow through three clear capability levels instead of exposing every technical feature to every user.

| Product line | Audience | Promise | Distribution |
| --- | --- | --- | --- |
| DRA Safe Rescue | Everyday users | Explain a troublesome drive and safely copy files that are still readable | Mac App Store, Microsoft Store, and signed direct desktop builds |
| DRA Advanced Recovery | Confident home users and technicians | Create a read-only image and recover recently deleted files where data survives | Signed direct macOS, Windows, and Linux builds; limited image-file analysis may be possible in Store builds |
| DRA Forensic | Investigators and specialist technicians | Acquire and analyse evidence with hashes, audit records, and repeatable workflows | Separate signed direct desktop edition only |

The simple workflow remains the default even after advanced editions exist.

## Current Position: v0.9 Public Release Candidate Preparation

Status: v0.9 release engineering is in progress. Direct two-drive,
clean-machine, App Sandbox runtime, and Partner Center validation remain
required before the milestone exit criteria are complete.

Implemented:

- macOS SwiftUI interface.
- Windows and Linux desktop interface.
- Connected-drive discovery and basic diagnosis.
- Source and destination selection.
- Selectable extraction preview.
- Documents, photos, videos, audio, archives, or all-files filters.
- Optional ZIP extraction.
- Read-only source policy for normal extraction.
- Microsoft Store MSIX build pipeline.
- GitHub friend-test releases.
- Approved drive-and-open-chain identity and platform icon assets.
- Determinate extraction progress, current file, elapsed time, and ETA.
- Destination-capacity preflight and low-space blocking.
- Safe cancellation with incomplete ZIP cleanup.
- Partial recovery when individual files are unreadable.
- Clear completion summaries and exportable local JSON reports.
- Self-contained universal Mac extraction engine.
- Developer ID-signed direct Mac package accepted by Apple notarization with
  its ticket stapled.
- Live preview scan progress for very large sources.
- Source-access preflight with direct macOS Full Disk Access guidance.
- Protected operating-system metadata reported separately from unreadable files.
- Privacy-safe diagnostics with bounded error detail and no filenames or paths.
- One source-to-destination workflow for drives, camera cards, and folders.
- Direct transfer without local staging.
- Destination format, capacity, and writable-state confirmation.
- Same-storage-device safety warning.
- Separate Xcode Store configuration and v0.6 Microsoft Store package line.
- Folder selection, selected-size totals, and remembered-drive metadata.
- My Drives comparison with deliberately conservative possible-overlap wording.
- Local drive-inventory export without filenames, paths, hashes, or contents.
- About, version, privacy, licence, and opt-in support surfaces.

Not yet public-release ready:

- App Sandbox runtime approval for the bundled macOS extraction helper.
- Production Windows direct-download signing.
- Store screenshots, listing copy, support site, and final privacy URLs.
- Clean-machine confirmation on macOS, Windows, and Linux.

## v0.4.0: Identity and Usability Beta

Goal: make the existing rescue workflow feel complete and understandable.

Implementation status: complete. Cross-platform package and non-technical
tester validation remain part of the exit criteria below.

- Adopt the approved drive-and-open-chain logo.
- Generate Apple, Microsoft, Windows, Linux, and GitHub icon assets.
- Add extraction progress, current file, elapsed time, and estimated remaining work.
- Add safe cancellation without leaving partial ZIP files presented as complete.
- Check destination capacity before extraction.
- Explain inaccessible files without stopping the whole job.
- Improve empty, disconnected, permission-denied, and low-space states.
- Produce a clear completion summary and exportable local report.
- Add accessibility labels, keyboard navigation, and high-contrast checks.

Exit criteria:

- Successful extraction tests on macOS, Windows, and Linux.
- No source-drive write operations during Safe Rescue.
- Non-technical testers can complete an extraction without instructions.

## v0.5.0: Reliable Rescue Beta

Goal: make long extractions dependable.

- Add optional SHA-256 verification for folder copies and record each digest in
  the local report. Initial implementation is complete; ZIP verification remains
  gated until archive-entry verification is tested.
- Resume interrupted folder extraction using matching completed-file records.
  Initial implementation is complete for folder output.
- Record an atomic local recovery manifest without storing file contents.
  Initial implementation is complete.
- Add conflict choices: skip, keep both with a recovered name, or explicitly
  confirmed replace. Initial implementation is complete.
- Detect source or destination disconnection, stop before the path can change
  disks, and resume folder output after reconnection. Initial implementation is
  complete with manual reconnect-and-resume guidance.
- Add destination-conflict and already-recovered indicators. Initial
  manifest-backed preview labels and safer default selection are complete;
  content-wide duplicate hashing remains outside this milestone.
- Add destination filesystem warnings for file-size and filename limitations.
  Initial FAT32 4 GB blocking and cross-platform filename warnings are complete.
- Expand Time Machine and legacy HFS+ explanations. Initial cross-platform
  guidance for APFS Time Machine, legacy HFS+, Apple Partition Map, and
  permission boundaries is complete.
- Build a synthetic-drive and damaged-file test corpus. Generated, private-data-
  free corpus coverage is complete for malformed media, unreadable files,
  conflicts, manifests, and verified copies.
- Add real-drive permission preflight, protected-location categories, bounded
  failure details, and privacy-safe diagnostics. Complete in v0.5.2.

Exit criteria:

- Interrupted sessions resume without silently duplicating or corrupting output.
- Verification results are included in the final report.
- Real-drive testing covers APFS, HFS+, exFAT, FAT32, and NTFS-readable scenarios.

## v0.6.0: Store Architecture

Goal: separate Store-safe capabilities from direct desktop capabilities.

- Add a dedicated Store build configuration using App Sandbox. Implemented;
  runtime validation remains.
- Use system source and destination pickers. Implemented in the macOS interface.
- Use security-scoped resource access on macOS.
- Replace unrestricted Store drive scanning with user-approved source selection.
- Keep `diskutil` mounting and other low-level actions in the direct edition.
- Finish Microsoft Store package identity and validation. Identity and package
  automation are implemented; Partner Center validation remains.
- Add privacy, support, licence, and third-party notices.
- Ensure the app reports unavailable capabilities instead of showing broken controls.

Exit criteria:

- Mac Store build passes sandbox testing on a clean user account.
- Microsoft Store package passes Partner Center package validation.
- Store builds do not request administrator or root access.

## v0.7.0: Selective Transfer and My Drives Foundation

Goal: make content selection understandable while preserving the source-first,
read-only safety model.

- Group previewed files by folder, with basic filename and folder-path search,
  folder selection, and selected-size totals.
- Treat this first search as a quick way to narrow an already readable preview;
  it does not search inside document contents or imply that an unmounted,
  encrypted, damaged, or unsupported source is readable.
- Keep individual file selection and direct source-to-destination copying on macOS, Windows, and Linux.
- Correctly distinguish a confirmed filesystem from an unmounted partition type.
- Explain when an unmounted Linux or NAS partition needs a compatible read-only environment.
- Add opt-in **Remember This Drive** on macOS. It stores only local drive metadata, never file contents or reports; a drive without a stable OS identity is never guessed after reconnection.
- Retain plain-language disconnection and destination safety guidance.

Exit criteria:

- A tester can find wanted content by folder or search, see the selected total, and copy only that selection.
- An unmounted partition is never represented as a confirmed filesystem merely from its partition type.
- Remembered-drive data remains local and can be removed from the app.

## v0.8.0: Release Experience

Goal: make installation, support, and feedback ready for public users.

- Add About, version, privacy, support, and licence surfaces in every interface.
- Add an opt-in tester feedback path that does not upload drive data.
- Finalize first-run safety wording and installation guidance.
- Complete store screenshots, listing copy, privacy URLs, and support URLs.
- Add update-path documentation for GitHub, Mac App Store, and Microsoft Store.
- Run accessibility, high-contrast, keyboard, and screen-reader review.

Exit criteria:

- A non-technical tester can install, complete a rescue, find the report, and
  send useful feedback without private file contents being collected.
- Store and direct-download descriptions match the capabilities of each build.

## v0.9.0: Public Release Candidate

Goal: complete release engineering and external testing.

- Sign and notarize the direct Mac build.
- Complete Apple Developer signing for the Mac App Store build.
- Sign direct Windows binaries or limit trusted Windows distribution to Microsoft Store.
- Run clean-machine tests on supported OS versions.
- Complete App Store and Microsoft Store screenshots and metadata.
- Add an in-app support link, privacy link, version information, and diagnostic export.
- Complete tester feedback and crash-resolution passes.

Exit criteria:

- No release-blocking test failures.
- Store metadata matches the app's actual capabilities.
- Every package has a documented installation and update path.

## v1.0.0: Safe Rescue

Goal: first stable consumer release.

Core promise:

> Understand the drive, preview what is readable, and copy selected files to safety without modifying the source.

Included:

- Plain-language drive status.
- User-selected source and destination.
- Preview and individual file selection.
- File-group filtering.
- Folder extraction or ZIP output.
- Progress, cancellation, resume, verification, and reports.
- Store-safe Mac edition.
- Microsoft Store Windows edition.
- Signed direct desktop editions where signing is available.

Explicitly excluded:

- Deleted-file reconstruction.
- Raw-sector carving.
- Filesystem repair.
- Encryption bypass.
- Guaranteed recovery claims.

## v1.1.0: Personal Search and Backup Explorer

Goal: make old backup media easier to understand and browse, and help a person
find readable files when they remember only part of a name.

- Add a clear **Find by name** control in the readable-file preview. It performs
  a case-insensitive "contains" match: entering `report` can find names such as
  `Final Report.pdf` or `report-2025.docx`.
- Search readable file and folder names only, then allow the matching items to
  be selected and copied using the normal no-source-write workflow.
- Combine name matches with existing file-type filters, selected-size totals,
  date, extension, and file-size refinements where the platform supplies that
  metadata.
- Show each result's path, type, size, and modified date so similarly named
  files can be distinguished before copying.
- Keep all matching and metadata processing local to the device. Do not upload
  filenames, paths, or document contents.
- Browse mounted Time Machine backup dates.
- Select files across backup snapshots where macOS permits access.
- Explain APFS and legacy HFS+ Time Machine layouts.
- Compare backup copies by date and size.
- Export from a selected backup to a normal destination.
- Preserve the no-source-write policy.

This remains a readable-file workflow, not deleted-file recovery. Full-text
search inside PDFs, Word documents, spreadsheets, email, or other file
contents is explicitly deferred until a later, opt-in capability with
format-by-format support, local indexing rules, performance testing, and clear
privacy wording. It must never be presented as a way to read corrupted,
encrypted, or otherwise inaccessible files.

## v2.0.0: Advanced Recovery - Image First

Goal: protect the original device before deeper analysis.

- Add a clearly separated Advanced Recovery workspace.
- Accept a physical source device or an existing raw disk image.
- Create a read-only, resumable image with a map of readable and unreadable areas.
- Prefer proven imaging engines such as GNU ddrescue where supported.
- Record source identity, image size, start/end times, errors, and SHA-256 hashes.
- Require a destination with enough free space.
- Never use the source device as the recovery destination.
- Pause or stop safely when a device repeatedly disconnects.
- Show an immediate professional-recovery warning for clicking or mechanically unstable drives.

Distribution:

- Physical-device imaging: signed direct desktop builds only.
- Existing image-file inspection: potentially available in sandboxed Store builds after review testing.

## v2.1.0: Deleted File Recovery

Goal: recover recently deleted files using surviving filesystem metadata.

- Integrate a proven filesystem-analysis engine such as The Sleuth Kit after licence review.
- Scan disk images before allowing scans of live physical devices.
- Support filesystems incrementally, beginning with the best-tested formats.
- List allocated, deleted, and orphaned entries distinctly.
- Show original name/path only when surviving metadata supports it.
- Add recoverability indicators without promising success.
- Preview supported recoverable files.
- Recover selected files to a different destination.
- Hash recovered output and record failures.

Important limits shown in the interface:

- Overwritten content cannot be reconstructed.
- SSD TRIM may make deleted data unavailable.
- Encrypted content requires the correct password or recovery key.
- Recovered files may be incomplete or corrupt.

## v2.2.0: Deep File Carving

Goal: find file content when names, folders, and filesystem metadata are gone.

- Add signature-based carving from images and unallocated areas.
- Group results by file type and confidence.
- Explain that carved files may lose original names, paths, and dates.
- Detect and flag likely truncated or fragmented output.
- Add pause, resume, and scan-range controls.
- Keep carving results separate from metadata-based recovery results.
- Complete a licensing decision before selecting or distributing a carving engine.

This version must not ship until performance, false-positive rates, third-party licensing, and output validation are acceptable.

## v3.0.0: DRA Forensic Edition

Goal: provide repeatable evidence acquisition and analysis for trained users.

- Separate case-based interface from consumer Safe Rescue.
- Record case number, examiner, source identifiers, notes, and timestamps.
- Acquire raw and approved forensic image formats.
- Verify acquisition with cryptographic hashes.
- Preserve immutable operation and error logs.
- Read image files without modifying evidence.
- Record tool and engine versions in every report.
- Export acquisition and recovery reports suitable for independent review.
- Add timezone handling and a clear chain-of-custody event log.
- Support hardware write-blocker documentation where used.
- Add reproducible CLI workflows for technical users.

The word `forensic` must not imply legal certification. Before release, this edition needs documented validation against known datasets, repeatability testing, licence review, and specialist review.

## Platform Capability Matrix

| Capability | Mac App Store | Microsoft Store | Signed direct macOS | Signed direct Windows | Linux direct |
| --- | --- | --- | --- | --- | --- |
| Safe Rescue | Yes | Yes | Yes | Yes | Yes |
| Backup Explorer | Where sandbox access permits | Not applicable | Yes | Not applicable | Limited |
| Analyse a selected disk image | Possible after validation | Possible | Yes | Yes | Yes |
| Image a physical device | No | Direct/store policy review required | Yes, with explicit permission | Yes, with explicit permission | Yes, with explicit permission |
| Deleted-file recovery | Image-only candidate | Image-only candidate | Yes | Yes | Yes |
| Deep carving | Image-only candidate | Image-only candidate | Yes | Yes | Yes |
| Forensic acquisition | No | No | Yes | Yes | Yes |

## Permanent Safety Boundaries

DRA will not:

- Recover data that has been overwritten.
- Claim to defeat SSD TRIM.
- Bypass encryption, passwords, operating-system permissions, or access controls.
- Write recovered files back to the source evidence.
- Automatically repair, erase, format, or repartition a source device.
- Present software recovery as suitable for a mechanically failing drive in every case.
- Claim forensic certification without formal evidence and validation.

## Technical and Legal Gates

Before the Advanced Recovery or Forensic editions ship:

1. Select engines only after compatibility, maintenance, and licence review.
2. Add all required open-source notices and source-availability obligations.
3. Build deterministic test images with known deleted and overwritten files.
4. Test each filesystem separately; do not infer support from another platform.
5. Validate that source access is read-only at every layer available to the OS.
6. Test abrupt disconnect, bad-sector, low-space, cancellation, and resume behavior.
7. Obtain specialist review before making forensic marketing claims.

## Reference Technologies

- [GNU ddrescue](https://www.gnu.org/software/ddrescue/manual/ddrescue_manual.html): image a device while prioritising readable areas and retaining a resumable mapfile.
- [The Sleuth Kit](https://sleuthkit.org/sleuthkit/desc.php): filesystem and disk-image analysis, including allocated and deleted metadata across common filesystems.
- [The Sleuth Kit licences](https://www.sleuthkit.org/sleuthkit/licenses.php): licence review is required before redistribution.
- [PhotoRec](https://www.cgsecurity.org/wiki/PhotoRec): proven read-only file carving, distributed under GPL v2 or later; inclusion requires a deliberate licensing and distribution decision.
- [Apple App Review Guidelines](https://developer.apple.com/app-store/review/guidelines/): Mac App Store apps must remain appropriately sandboxed and may not request root privilege.
