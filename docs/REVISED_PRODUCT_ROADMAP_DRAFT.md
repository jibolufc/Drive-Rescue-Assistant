# Drive Rescue Assistant Revised Product Roadmap

**Draft for owner review**  
**Date:** 10 August 2026
**Status:** Not approved for implementation

## 1. Proposed Product Direction

Drive Rescue Assistant should use one clear workflow for copying readable data
from a selected source to a separate selected destination. The source and
destination can both be external drives. Files are copied directly between
them; the Mac or PC is not used as a temporary staging location.

The product should no longer present **Move From This Mac** as a separate mode.
Instead, it should use one universal source-and-destination workflow:

1. Select or confirm the source drive or folder.
2. Select a different destination drive or folder.
3. Preview and understand the readable contents.
4. Select the folders and files to copy.
5. Copy directly to the destination, leaving the source unchanged.

The interface should use **Copy** or **Rescue**, not **Move**, because Drive
Rescue Assistant does not delete the originals after copying.

## 2. Core Product Promise

> Understand what is readable, choose what matters, and copy it directly to a
> safe destination without modifying the source.

This promise applies to technical and non-technical users. The default
experience remains calm, guided, and minimal. Advanced imaging, deleted-file
recovery, and forensic tools remain separate later product levels.

## 3. Primary User Workflow

### Step 1: Choose the source

- Show connected removable drives first.
- Allow a user-approved folder or mounted volume to be selected manually.
- Explain whether the source is mounted, readable, read-only, restricted, or
  unavailable.
- Never mount forcibly, repair, format, erase, or write to the source.

### Step 2: Choose the destination

- Show other connected writable drives as the preferred destinations.
- Also permit a user-selected writable folder where the operating system
  allows it.
- Clearly identify which device holds the destination.
- Block the source itself, a folder inside the source, or an unsafe destination.
- Check available capacity and filesystem limitations before copying.

### Step 3: Preview and select

- Scan with visible progress and cancellation.
- Present a folder tree with files beneath it.
- Allow whole folders, individual files, or file groups to be selected.
- Include Documents, Photos, Videos, Audio, Archives, and All Files filters.
- Include a basic filename and folder-path search to narrow the current
  readable preview. This is not a document-content search and does not make an
  unreadable, unmounted, encrypted, or unsupported source searchable.
- Show readable, inaccessible, already recovered, conflicting, and unsupported
  items distinctly.
- Show the selected file count and estimated copy size before starting.

### Step 4: Copy directly

- Stream data from source to destination without first copying it onto the Mac
  or PC.
- Preserve the source unchanged.
- Support pause or safe cancellation, resumable folder copies, destination
  conflict choices, and optional SHA-256 verification.
- Stop safely if either device disconnects or its identity changes.

### Step 5: Finish clearly

- Summarise copied, skipped, resumed, verified, and unreadable files.
- Save a privacy-conscious local report and recovery manifest.
- Offer **Show Copied Files** and **Export Report** actions.

## 4. My Drives Library

Drive Fleet's strongest concept should be incorporated as an optional **My
Drives** workspace rather than as a separate rescue engine.

The library should:

- Remember a drive only after the user chooses **Remember This Drive**.
- Record a stable volume identifier where available, capacity, filesystem,
  previous labels, first seen, and last seen.
- Reuse the rescue preview to create file-type and top-level-folder summaries,
  avoiding a second full scan.
- Show connected, disconnected, last inspected, and needs-attention states.
- Allow a remembered drive to be selected as either the source or destination.
- Keep its local catalogue outside the Git repository and outside cloud-sync
  folders by default.
- Provide export, reset, and delete-catalogue controls.

Similarity based only on names, sizes, or folder structure must be labelled
**Possible overlap**. The app must not claim that files are duplicates until
content verification confirms it, and it must never declare a drive safe to
erase.

## 5. Interface Direction

The first screen should remain a working utility, not a landing page. Use two
top-level views:

**Rescue | My Drives**

### Rescue

- Source selector
- Direction indicator
- Destination selector
- Preview contents
- Selection summary
- Copy to Safety action
- Live progress and completion summary

There should be no **Move From This Mac** mode. Selecting a folder on the Mac,
where permitted, is simply one source choice within the same workflow rather
than a separate product feature.

### My Drives

- Remembered drive list
- Connected or disconnected status
- Last inspected date
- Capacity and format
- Content summary
- Possible overlap
- Use as Source, Use as Destination, or Inspect actions

## 6. Safety and Privacy Requirements

- Source access remains read-only during Safe Rescue.
- Never delete originals after a successful copy.
- Never use the source as its own destination.
- Verify device identity before starting and throughout long operations.
- Do not continue if a disconnected path is replaced by a different device.
- Treat filenames, paths, drive labels, catalogue information, and reports as
  private data.
- Make catalogue storage opt-in and local-first.
- Store builds use operating-system pickers and approved access only.
- No administrator or root request in Store editions.
- No guaranteed recovery, duplicate, health, or safe-to-erase claims.

## 7. Revised Version Roadmap

### v0.5.2 - Real-Drive Reliability Beta

**Position:** Current owner-testing baseline.

Keep the existing selectable preview, progress, capacity preflight, resume,
verification, conflict handling, disconnection protection, and privacy-safe
diagnostics. Use this as the stable base for the revised workflow.

### v0.6.0 - Direct Transfer and Store Architecture

**Goal:** Establish one safe source-to-destination workflow and the correct
Store permission boundaries.

- Remove **Move From This Mac** as a separate mode.
- Replace mode selection with a universal source and destination layout.
- Prefer another connected writable drive as the destination.
- Confirm destination device identity, writable state, capacity, and filesystem
  limitations.
- Make direct source-to-destination copying explicit; no local staging.
- Add Mac App Sandbox configuration, security-scoped access, and system pickers.
- Finish Microsoft Store package identity and validation.
- Keep low-level device actions in signed direct builds only.

**Exit criteria:** A tester can copy selected data directly between two external
drives; Store builds use only user-approved locations; the source remains
unchanged.

### v0.7.0 - Selective Transfer and My Drives Foundation

**Goal:** Make content selection understandable and begin safe drive memory.

- Promote the existing selectable preview into a hierarchical folder-and-file
  browser.
- Add folder selection, search, filtering, selected-size totals, and clear
  inaccessible-item states.
- Add opt-in **Remember This Drive**.
- Implement stable drive identity with explicit confirmation for uncertain
  matches.
- Save first seen, last seen, labels, format, capacity, and preview-derived
  content summaries.
- Normalise behaviour and error guidance across macOS, Windows, and Linux.

**Exit criteria:** A non-technical tester can identify a source, choose another
drive as destination, select only wanted content, and understand exactly what
will be copied.

### v0.8.0 - Drive Comparison and Release Experience

**Goal:** Help users understand several drives without making unsafe duplicate
or deletion claims.

- Add the **My Drives** list and detail views.
- Show possible overlap based on metadata as a clue, not proof.
- Add opt-in SHA-256 verification for selected duplicate candidates.
- Cache verified hashes locally so unchanged files are not repeatedly read.
- Export a privacy-reviewed drive inventory report.
- Add About, privacy, support, licence, version, and tester-feedback surfaces.
- Complete accessibility and clean installation review.

**Exit criteria:** Comparison language distinguishes possible overlap from
verified duplicates; no workflow recommends erasing a drive.

### v0.9.0 - Public Release Candidate

**Goal:** Stabilise the complete Safe Rescue experience without adding major
new features.

- Complete clean-machine testing on supported macOS, Windows, and Linux
  versions.
- Validate direct drive-to-drive transfer, large selections, reconnection,
  resume, verification, and catalogue migrations.
- Complete signing, notarisation, Store validation, screenshots, listings,
  support links, privacy links, and update instructions.
- Resolve tester feedback and release-blocking defects.

**Exit criteria:** Every package has a trusted installation route; equivalent
jobs produce equivalent reports; store descriptions match actual capabilities.

### v1.0.0 - Safe Rescue

**Goal:** First stable consumer release.

Included:

- Direct source-to-destination copying without local staging.
- External-drive-to-external-drive transfer.
- Preview, folder and file selection, filters, search, and size estimates.
- Progress, cancellation, resume, conflict handling, verification, and reports.
- Optional My Drives catalogue and cautious possible-overlap guidance.
- Store-safe Mac and Windows editions plus supported signed direct builds.

Excluded:

- Deleting originals or automatically moving files.
- Filesystem repair, formatting, repartitioning, or force mounting.
- Deleted-file reconstruction and raw-sector carving.
- Encryption bypass.
- Automatic safe-to-wipe decisions or guaranteed recovery claims.

### v1.1.0 - Personal Search and Backup Explorer

**Goal:** Help people find readable files when they remember only part of a
file or folder name, while making older mounted backups easier to browse.

- Add **Find by name** to the Personal/Backup Explorer preview. It uses a
  case-insensitive contains match: `report` can match `Final Report.pdf` and
  `report-2025.docx`.
- Search readable file and folder names only, and let users select matching
  results before copying them through the ordinary safe-rescue workflow.
- Combine name matching with existing file-type filters plus date, extension,
  and file-size refinements when available.
- Show result path, type, size, and modified date so similar names are easy to
  identify.
- Process names and metadata locally; never upload filenames, paths, or file
  contents.
- Keep document-content search out of this version. Any later opt-in search
  inside supported document formats requires format-by-format testing, local
  privacy rules, and performance limits. It must not be described as a way to
  read damaged, encrypted, or inaccessible files.

- Browse readable mounted Time Machine and other supported backup layouts.
- Select files across available snapshots where the operating system permits.
- Compare backup copies by date and size.
- Copy selected files directly to a separate destination.
- Preserve the no-source-write policy.

### v2.0.0 and Later - Advanced Recovery and Forensic Editions

Keep the previously planned separation:

- v2.0: image-first acquisition and analysis.
- v2.1: deleted-file recovery from images using a proven engine.
- v2.2: deep file carving with validation and licensing review.
- v3.0: separately distributed forensic workflows, audit records, hashing, and
  chain-of-custody support.

Mechanically unstable or clicking drives receive an immediate stop-and-seek-
professional-help warning rather than repeated scanning.

## 8. Store and Platform Position

### Mac App Store

The Store edition uses user-selected source and destination locations,
security-scoped access, and sandbox-safe catalogue storage. It does not offer
force mounting, raw device access, or administrator operations.

### Microsoft Store

The Store edition uses approved file and folder selection, the registered
package identity, and no administrator requirement. Low-level or advanced raw
device functions remain outside the Store package.

### Direct macOS, Windows, and Linux Builds

Signed direct builds can provide broader device discovery and diagnostics where
the operating system permits. The same no-source-write policy remains in force
for Safe Rescue.

## 9. Approval Decisions

Before implementation, confirm or amend these proposed decisions:

1. Approve one universal source-to-destination workflow.
2. Remove **Move From This Mac** as a separate mode and label.
3. Keep manual Mac-folder selection available only as an ordinary source choice.
4. Prefer and clearly support external-drive-to-external-drive copying.
5. Add the optional **My Drives** catalogue beginning in v0.7.
6. Use **Possible overlap** until SHA-256 verification proves duplicate content.
7. Keep v0.9 feature-frozen for release testing.

No implementation work should begin from this document until the owner gives
explicit green light or supplies amendments.
