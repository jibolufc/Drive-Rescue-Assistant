import AppKit
import Foundation
import Observation

struct DestinationInspection: Equatable {
    let volumeName: String?
    let filesystem: String?
    let freeBytes: Int64?
    let isWritable: Bool
    let volumeIdentifier: String?
}

@Observable
final class DriveStore {
    var drives: [Drive] = []
    var selectedDriveID: Drive.ID?
    var sourcePath: String = ""
    var destinationPath: String = ""
    var extractionScope: ExtractionScope = .all
    var compressOutput = false
    var verifyCopies = false
    var resumeExtractions = true
    var conflictPolicy: ConflictPolicy = .skip
    var activityLog: String = "Connect or select a drive to begin."
    var extractionMode: ExtractionMode = .idle
    var extractionSummary = ExtractionSummary()
    var extractionProgress = ExtractionProgressState()
    var previewFiles: [PreviewFile] = []
    var selectedPreviewPaths: Set<String> = []
    var previewSearchQuery = ""
    var rememberedDrives: [RememberedDrive] = []
    var extractionStartedAt: Date?
    var extractionElapsedSeconds: TimeInterval = 0
    var isRefreshing = false
    var isRepairActionRunning = false
    var isCancellingExtraction = false
    var destinationFreeBytes: Int64?
    var extractionErrorMessage: String?
    var extractionErrorCode: String?

    private let cli: DriveRescueCLI
    private var extractionRunner: DriveRescueCLI.ProcessRunner?
    private var extractionTimer: Timer?
    private var sourceAccessURL: URL?
    private var destinationAccessURL: URL?

    init(projectRoot: URL = URL(fileURLWithPath: FileManager.default.currentDirectoryPath)) {
        self.cli = DriveRescueCLI(projectRoot: projectRoot)
        self.rememberedDrives = RememberedDriveStore.load()
    }

    var selectedDrive: Drive? {
        guard let selectedDriveID else { return nil }
        return drives.first { $0.id == selectedDriveID }
    }

    var sourceInspection: DestinationInspection? {
        guard !sourcePath.isEmpty else { return nil }
        return inspectLocation(URL(fileURLWithPath: sourcePath))
    }

    var sourceLooksExternal: Bool {
        selectedDrive?.isExternal == true || sourcePath.hasPrefix("/Volumes/")
    }

    var sourceVolumeName: String? {
        sourceInspection?.volumeName
    }

    var sourceDisplayName: String {
        if let selectedDrive {
            return selectedDrive.name
        }
        guard !sourcePath.isEmpty else { return "No source selected" }
        return URL(fileURLWithPath: sourcePath).lastPathComponent
    }

    var destinationInspection: DestinationInspection? {
        guard !destinationPath.isEmpty else { return nil }
        return inspectLocation(URL(fileURLWithPath: destinationPath))
    }

    var sourceAndDestinationShareVolume: Bool {
        guard !sourcePath.isEmpty,
              let source = inspectLocation(URL(fileURLWithPath: sourcePath)),
              let destinationInspection,
              let sourceID = source.volumeIdentifier,
              let destinationID = destinationInspection.volumeIdentifier else {
            return false
        }
        return sourceID == destinationID
    }

    var isExtractionActive: Bool {
        extractionMode == .previewing || extractionMode == .extracting || extractionMode == .cancelling
    }

    var hasPreviewSelection: Bool {
        !previewFiles.isEmpty && !selectedPreviewPaths.isEmpty
    }

    var previewSelectionSummary: String {
        let selected = previewFiles.filter { selectedPreviewPaths.contains($0.path) }
        let bytes = selected.reduce(Int64(0)) { $0 + $1.sizeBytes }
        let recovered = previewFiles.filter { $0.status == "already_recovered" }.count
        let existing = previewFiles.filter { $0.status == "destination_exists" }.count
        var parts = ["\(selected.count) selected", ByteFormatter.string(bytes)]
        if recovered > 0 {
            parts.append("\(recovered) already recovered")
        }
        if existing > 0 {
            parts.append("\(existing) at destination")
        }
        return parts.joined(separator: " • ")
    }

    var previewFolders: [PreviewFolder] {
        let query = previewSearchQuery.trimmingCharacters(in: .whitespacesAndNewlines)
        let matching = previewFiles.filter {
            query.isEmpty || $0.path.localizedCaseInsensitiveContains(query)
        }
        let grouped = Dictionary(grouping: matching) { file in
            URL(fileURLWithPath: file.path).deletingLastPathComponent().path
        }
        return grouped.map { PreviewFolder(path: $0.key, files: $0.value.sorted { $0.path < $1.path }) }
            .sorted { $0.path < $1.path }
    }

    @MainActor
    func refresh() async {
        isRefreshing = true
        defer { isRefreshing = false }

        #if STORE
        drives = []
        selectedDriveID = nil
        activityLog = sourcePath.isEmpty
            ? "Choose a source drive or folder to begin."
            : "Source access is user approved. Choose a destination, then preview."
        #else
        do {
            let scanned = try await cli.scan()
            drives = scanned
            updateRememberedDrives(with: scanned)
            if let selectedDriveID, !scanned.contains(where: { $0.id == selectedDriveID }) {
                self.selectedDriveID = nil
                if scanned.allSatisfy({ $0.mountPath != sourcePath }) {
                    sourcePath = ""
                    clearPreview()
                }
            }
            if selectedDriveID == nil, sourcePath.isEmpty, let first = scanned.first {
                selectDriveSource(first.id)
            }
            activityLog = scanned.isEmpty ? "No mounted or visible external drives found." : "Found \(scanned.count) drive\(scanned.count == 1 ? "" : "s")."
        } catch {
            activityLog = error.localizedDescription
        }
        #endif
    }

    @MainActor
    func chooseSourceFolder() {
        let panel = NSOpenPanel()
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = false
        panel.canCreateDirectories = false
        panel.prompt = "Choose"
        panel.message = "Choose a drive or folder containing the readable files to copy."

        if panel.runModal() == .OK, let url = panel.url {
            replaceSecurityScopedAccess(current: &sourceAccessURL, with: url)
            selectedDriveID = nil
            sourcePath = url.path
            activityLog = "Source selected. Choose a destination, then preview."
            clearPreview()
        }
    }

    @MainActor
    func selectDriveSource(_ driveID: Drive.ID?) {
        selectedDriveID = driveID
        guard let driveID, let drive = drives.first(where: { $0.id == driveID }) else {
            return
        }
        sourcePath = drive.mountPath ?? ""
        activityLog = drive.mountPath == nil
            ? "\(drive.name) is visible but not mounted."
            : "\(drive.name) selected as the source. Choose a destination, then preview."
        clearPreview()
    }

    @MainActor
    func chooseDestination() {
        let panel = NSOpenPanel()
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = false
        panel.canCreateDirectories = true
        panel.prompt = "Choose"
        panel.message = "Choose where recovered files should be copied."

        if panel.runModal() == .OK, let url = panel.url {
            replaceSecurityScopedAccess(current: &destinationAccessURL, with: url)
            destinationPath = url.path
            destinationFreeBytes = availableCapacity(at: url)
            if let inspection = destinationInspection, !inspection.isWritable {
                activityLog = "The selected destination is read-only. Choose a writable folder or drive."
            } else if sourceAndDestinationShareVolume {
                activityLog = "Source and destination are on the same storage device. Another drive is safer for rescue."
            } else {
                activityLog = "Destination selected. Preview is ready when you are."
            }
            clearPreview()
        }
    }

    @MainActor
    func cancelExtraction() {
        guard let runner = extractionRunner, extractionMode == .previewing || extractionMode == .extracting else {
            return
        }

        isCancellingExtraction = true
        extractionMode = .cancelling
        activityLog = "Cancelling current operation..."
        runner.cancel()
    }

    @MainActor
    func clearPreview() {
        previewFiles = []
        selectedPreviewPaths = []
        previewSearchQuery = ""
    }

    @MainActor
    func selectAllPreviewFiles() {
        selectedPreviewPaths.formUnion(previewFolders.flatMap(\.files).map(\.path))
    }

    @MainActor
    func selectRecommendedPreviewFiles() {
        selectedPreviewPaths = Set(
            previewFiles
                .filter { $0.status != "already_recovered" }
                .map(\.path)
        )
    }

    @MainActor
    func clearPreviewSelection() {
        selectedPreviewPaths = []
    }

    @MainActor
    func setPreviewFile(_ path: String, selected: Bool) {
        if selected {
            selectedPreviewPaths.insert(path)
        } else {
            selectedPreviewPaths.remove(path)
        }
    }

    @MainActor
    func setPreviewFolder(_ folder: PreviewFolder, selected: Bool) {
        let paths = folder.files.map(\.path)
        if selected {
            selectedPreviewPaths.formUnion(paths)
        } else {
            selectedPreviewPaths.subtract(paths)
        }
    }

    func isPreviewFolderSelected(_ folder: PreviewFolder) -> Bool {
        !folder.files.isEmpty && folder.files.allSatisfy { selectedPreviewPaths.contains($0.path) }
    }

    @MainActor
    func rememberSelectedDrive() {
        guard let drive = selectedDrive else {
            activityLog = "Select a connected drive before adding it to My Drives."
            return
        }
        var remembered = RememberedDrive(drive: drive)
        if let index = rememberedDrives.firstIndex(where: { $0.identity == remembered.identity }) {
            remembered = rememberedDrives[index].refreshing(from: drive)
        }
        if !previewFiles.isEmpty {
            remembered = remembered.recording(previewFiles: previewFiles)
        }
        if let index = rememberedDrives.firstIndex(where: { $0.identity == remembered.identity }) {
            rememberedDrives[index] = remembered
        } else {
            rememberedDrives.append(remembered)
        }
        RememberedDriveStore.save(rememberedDrives)
        activityLog = "Added \(drive.name) to My Drives on this Mac."
    }

    @MainActor
    func forgetDrive(_ drive: RememberedDrive) {
        rememberedDrives.removeAll { $0.identity == drive.identity }
        RememberedDriveStore.save(rememberedDrives)
        activityLog = "Removed \(drive.name) from My Drives."
    }

    @MainActor
    func selectRememberedDrive(_ remembered: RememberedDrive) {
        guard let connected = drives.first(where: { $0.id == remembered.identity }) else {
            activityLog = "\(remembered.name) is not connected. Connect it, then refresh drives."
            return
        }
        selectDriveSource(connected.id)
    }

    func isConnected(_ remembered: RememberedDrive) -> Bool {
        drives.contains { $0.id == remembered.identity }
    }

    func possibleOverlapSummary(for remembered: RememberedDrive) -> String? {
        guard let folders = remembered.topLevelFolderNames, !folders.isEmpty else { return nil }
        let folderSet = Set(folders)
        let candidate = rememberedDrives
            .filter { $0.identity != remembered.identity }
            .compactMap { other -> (RememberedDrive, Int)? in
                guard let otherFolders = other.topLevelFolderNames else { return nil }
                let shared = folderSet.intersection(otherFolders).count
                return shared > 0 ? (other, shared) : nil
            }
            .max { $0.1 < $1.1 }

        guard let candidate else { return nil }
        return "Possible overlap with \(candidate.0.name): \(candidate.1) shared top-level folder\(candidate.1 == 1 ? "" : "s"). Metadata only, not duplicate proof."
    }

    @MainActor
    func exportDriveInventory() {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = "drive-rescue-inventory.json"
        panel.canCreateDirectories = true
        panel.message = "Save a local drive inventory without file names or paths."

        guard panel.runModal() == .OK, let destinationURL = panel.url else { return }
        let inventory = DriveInventoryExport(drives: rememberedDrives)
        do {
            let encoder = JSONEncoder()
            encoder.dateEncodingStrategy = .iso8601
            encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
            try encoder.encode(inventory).write(to: destinationURL, options: .atomic)
            activityLog = "Drive inventory exported to \(destinationURL.path)."
        } catch {
            activityLog = "The drive inventory could not be exported: \(error.localizedDescription)"
        }
    }

    @MainActor
    func openSupport() {
        guard let url = URL(string: "https://github.com/jibolufc/Drive-Rescue-Assistant/issues/new/choose") else { return }
        NSWorkspace.shared.open(url)
        activityLog = "Opened support. Attach a safe diagnostic only if you choose to share it."
    }

    @MainActor
    func openReport() {
        guard let reportPath = extractionSummary.reportPath else {
            activityLog = "No report is available yet."
            return
        }
        NSWorkspace.shared.open(URL(fileURLWithPath: reportPath))
    }

    @MainActor
    func revealReport() {
        guard let reportPath = extractionSummary.reportPath else {
            activityLog = "No report is available yet."
            return
        }
        NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: reportPath)])
    }

    @MainActor
    func exportReport() {
        guard let reportPath = extractionSummary.reportPath else {
            activityLog = "No report is available yet."
            return
        }

        let sourceURL = URL(fileURLWithPath: reportPath)
        let panel = NSSavePanel()
        panel.nameFieldStringValue = sourceURL.lastPathComponent
        panel.canCreateDirectories = true
        panel.message = "Save a copy of the local extraction report."

        guard panel.runModal() == .OK, let destinationURL = panel.url else { return }
        do {
            let reportData = try Data(contentsOf: sourceURL)
            try reportData.write(to: destinationURL, options: .atomic)
            activityLog = "Report exported to \(destinationURL.path)."
        } catch {
            activityLog = "The report could not be exported: \(error.localizedDescription)"
        }
    }

    @MainActor
    func exportDiagnostic() {
        guard let diagnosticPath = extractionSummary.diagnosticPath else {
            activityLog = "No safe diagnostic is available yet."
            return
        }

        let sourceURL = URL(fileURLWithPath: diagnosticPath)
        let panel = NSSavePanel()
        panel.nameFieldStringValue = sourceURL.lastPathComponent
        panel.canCreateDirectories = true
        panel.message = "Save a privacy-safe diagnostic for support."

        guard panel.runModal() == .OK, let destinationURL = panel.url else { return }
        do {
            let diagnosticData = try Data(contentsOf: sourceURL)
            try diagnosticData.write(to: destinationURL, options: .atomic)
            activityLog = "Safe diagnostic exported to \(destinationURL.path)."
        } catch {
            activityLog = "The safe diagnostic could not be exported: \(error.localizedDescription)"
        }
    }

    @MainActor
    func openFullDiskAccessSettings() {
        let settingsURL = URL(
            string: "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles"
        )
        if let settingsURL, NSWorkspace.shared.open(settingsURL) {
            activityLog = "Opened Full Disk Access. Add or enable Drive Rescue Assistant, then reopen it."
        } else {
            NSWorkspace.shared.open(URL(fileURLWithPath: "/System/Applications/System Settings.app"))
            activityLog = "Opened System Settings. Go to Privacy & Security, then Full Disk Access."
        }
    }

    @MainActor
    func tryReadOnlyMount() async {
        guard let deviceID = selectedDrive?.deviceID else {
            activityLog = "Select a drive with a device identifier first."
            return
        }

        isRepairActionRunning = true
        activityLog = "Trying read-only mount..."
        defer { isRepairActionRunning = false }

        do {
            let output = try await runDiskutil(["mount", "readOnly", deviceID])
            activityLog = output.isEmpty ? "Read-only mount command completed. Refreshing drives..." : output
            await refresh()
        } catch {
            activityLog = error.localizedDescription
        }
    }

    @MainActor
    func openDiskUtility() {
        let url = URL(fileURLWithPath: "/System/Applications/Utilities/Disk Utility.app")
        NSWorkspace.shared.open(url)
        activityLog = "Opened Disk Utility. Select the drive and try Mount or First Aid."
    }

    @MainActor
    func copyTerminalCommands() {
        guard let drive = selectedDrive, let deviceID = drive.deviceID else {
            activityLog = "Select a drive with a device identifier first."
            return
        }

        let commands = [
            "diskutil info \(deviceID)",
            "diskutil mount readOnly \(deviceID)",
            "diskutil verifyVolume \(deviceID)"
        ].joined(separator: "\n")

        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(commands, forType: .string)
        activityLog = "Copied safe diagnostic commands for \(drive.name). Run verify before any repair."
    }

    @MainActor
    func previewTransfer() async {
        await runTransferExtraction(dryRun: true)
    }

    @MainActor
    func transferFiles() async {
        await runTransferExtraction(dryRun: false)
    }

    @MainActor
    private func runTransferExtraction(dryRun: Bool) async {
        guard !sourcePath.isEmpty else {
            activityLog = "Choose a mounted source drive or folder first."
            return
        }
        guard !destinationPath.isEmpty else {
            activityLog = "Choose an external destination folder first."
            return
        }

        await runExtraction(source: sourcePath, dryRun: dryRun)
    }

    @MainActor
    private func runExtraction(source: String, dryRun: Bool) async {
        if let destinationInspection, !destinationInspection.isWritable {
            activityLog = "The destination is read-only. Choose a writable folder or drive."
            return
        }
        guard !isDestinationInsideSource(source: source, destination: destinationPath) else {
            activityLog = "Choose a destination outside the source folder."
            return
        }
        if !dryRun && selectedPreviewPaths.isEmpty {
            activityLog = "Preview the source and select at least one file before copying."
            return
        }
        if !dryRun && conflictPolicy == .replace {
            let alert = NSAlert()
            alert.messageText = "Replace existing files?"
            alert.informativeText = "Matching files at the destination will be replaced. The source remains unchanged."
            alert.alertStyle = .warning
            alert.addButton(withTitle: "Replace")
            alert.addButton(withTitle: "Cancel")
            guard alert.runModal() == .alertFirstButtonReturn else {
                activityLog = "Extraction cancelled before replacing any destination files."
                return
            }
        }
        extractionMode = dryRun ? .previewing : .extracting
        isCancellingExtraction = false
        extractionSummary = ExtractionSummary(
            compressed: compressOutput,
            verifyCopies: verifyCopies,
            resume: resumeExtractions,
            dryRun: dryRun
        )
        extractionProgress = ExtractionProgressState(phase: dryRun ? "planning" : "preparing")
        extractionErrorMessage = nil
        extractionErrorCode = nil
        if dryRun {
            clearPreview()
        }
        extractionStartedAt = Date()
        extractionElapsedSeconds = 0
        startExtractionTimer()
        activityLog = dryRun ? "Previewing files..." : "Copying files..."

        var selectionFile: URL?
        do {
            if !dryRun {
                let url = FileManager.default.temporaryDirectory
                    .appendingPathComponent("drive-rescue-selection-\(UUID().uuidString).json")
                let payload = try JSONEncoder().encode(selectedPreviewPaths.sorted())
                try payload.write(to: url, options: .atomic)
                selectionFile = url
            }
            defer {
                if let selectionFile {
                    try? FileManager.default.removeItem(at: selectionFile)
                }
            }

            let runner = try cli.makeExtractionRunner(
                source: source,
                destination: destinationPath,
                dryRun: dryRun,
                scope: extractionScope,
                compress: compressOutput,
                selectionFile: selectionFile,
                verifyCopies: verifyCopies,
                resume: resumeExtractions,
                conflictPolicy: conflictPolicy
            )
            extractionRunner = runner
            let output = try await runner.run { [weak self] line in
                Task { @MainActor in
                    self?.handleCLIEvent(line)
                }
            }
            extractionRunner = nil
            stopExtractionTimer()
            extractionSummary = Self.parseExtractionSummary(
                from: output,
                compressed: compressOutput,
                verifyCopies: verifyCopies,
                resume: resumeExtractions,
                dryRun: dryRun
            )
            if let errorEvent = Self.parseCLIError(from: output) {
                extractionErrorCode = errorEvent.code
                extractionErrorMessage = errorEvent.message
            }
            if dryRun {
                previewFiles = Self.parsePreviewFiles(from: output)
                selectRecommendedPreviewFiles()
                updateRememberedDrivePreviewSummary()
            }
            if extractionErrorCode == "full_disk_access_required" ||
                extractionErrorCode == "permission_denied" ||
                extractionErrorCode == "source_unavailable" {
                extractionMode = .failed
                activityLog = extractionErrorMessage ?? "The source could not be opened."
            } else if isCancellingExtraction || extractionSummary.status == "cancelled" {
                extractionMode = .cancelled
                activityLog = Self.buildCancellationMessage(summary: extractionSummary, elapsed: extractionElapsedSeconds)
                isCancellingExtraction = false
            } else if extractionSummary.status == "source_disconnected" ||
                        extractionSummary.status == "destination_disconnected" {
                extractionMode = .interrupted
                activityLog = Self.buildInterruptionMessage(
                    summary: extractionSummary,
                    elapsed: extractionElapsedSeconds
                )
            } else if extractionSummary.status == "destination_incompatible" {
                extractionMode = .failed
                activityLog = extractionErrorMessage ??
                    "The destination format cannot store one or more selected files. Choose another destination."
            } else {
                extractionMode = .complete
                activityLog = Self.buildCompletionMessage(summary: extractionSummary, elapsed: extractionElapsedSeconds)
            }
        } catch {
            extractionRunner = nil
            stopExtractionTimer()
            if isCancellingExtraction {
                extractionMode = .cancelled
                activityLog = "Extraction cancelled."
                isCancellingExtraction = false
            } else {
                extractionMode = .failed
                activityLog = extractionErrorMessage ?? error.localizedDescription
            }
        }
    }

    private func isDestinationInsideSource(source: String, destination: String) -> Bool {
        let sourcePath = NSString(string: source).standardizingPath
        let destinationPath = NSString(string: destination).standardizingPath
        return destinationPath == sourcePath || destinationPath.hasPrefix(sourcePath + "/")
    }

    private func updateRememberedDrives(with scanned: [Drive]) {
        var changed = false
        for drive in scanned {
            guard let index = rememberedDrives.firstIndex(where: { $0.identity == drive.id }) else { continue }
            rememberedDrives[index] = rememberedDrives[index].refreshing(from: drive)
            changed = true
        }
        if changed {
            RememberedDriveStore.save(rememberedDrives)
        }
    }

    private func updateRememberedDrivePreviewSummary() {
        guard let selectedDrive,
              let index = rememberedDrives.firstIndex(where: { $0.identity == selectedDrive.id }) else {
            return
        }
        rememberedDrives[index] = rememberedDrives[index].recording(previewFiles: previewFiles)
        RememberedDriveStore.save(rememberedDrives)
    }

    private func availableCapacity(at url: URL) -> Int64? {
        do {
            let values = try url.resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey])
            return values.volumeAvailableCapacityForImportantUsage
        } catch {
            return nil
        }
    }

    private func inspectLocation(_ url: URL) -> DestinationInspection? {
        var candidate = url.standardizedFileURL
        while !FileManager.default.fileExists(atPath: candidate.path), candidate.path != "/" {
            candidate.deleteLastPathComponent()
        }
        do {
            let keys: Set<URLResourceKey> = [
                .volumeAvailableCapacityForImportantUsageKey,
                .volumeIdentifierKey,
                .volumeIsReadOnlyKey,
                .volumeLocalizedFormatDescriptionKey,
                .volumeNameKey,
            ]
            let values = try candidate.resourceValues(forKeys: keys)
            return DestinationInspection(
                volumeName: values.volumeName,
                filesystem: values.volumeLocalizedFormatDescription,
                freeBytes: values.volumeAvailableCapacityForImportantUsage,
                isWritable: values.volumeIsReadOnly != true && FileManager.default.isWritableFile(atPath: candidate.path),
                volumeIdentifier: values.volumeIdentifier.map(String.init(describing:))
            )
        } catch {
            return nil
        }
    }

    private func replaceSecurityScopedAccess(current: inout URL?, with url: URL) {
        current?.stopAccessingSecurityScopedResource()
        _ = url.startAccessingSecurityScopedResource()
        current = url
    }

    private func startExtractionTimer() {
        stopExtractionTimer()
        extractionTimer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in
            Task { @MainActor in
                guard let self, let start = self.extractionStartedAt else { return }
                self.extractionElapsedSeconds = Date().timeIntervalSince(start)
            }
        }
    }

    private func stopExtractionTimer() {
        extractionTimer?.invalidate()
        extractionTimer = nil
    }

    @MainActor
    private func handleCLIEvent(_ line: String) {
        guard line.hasPrefix("DRA_EVENT ") else { return }
        let json = String(line.dropFirst("DRA_EVENT ".count))
        guard let event = try? JSONDecoder().decode(DriveRescueCLIEvent.self, from: Data(json.utf8)) else { return }

        switch event.event {
        case "progress":
            extractionProgress = ExtractionProgressState(
                phase: event.phase ?? extractionProgress.phase,
                currentFile: event.currentPath,
                filesCompleted: event.filesCompleted ?? extractionProgress.filesCompleted,
                filesTotal: event.filesTotal ?? extractionProgress.filesTotal,
                bytesCompleted: event.bytesCompleted ?? extractionProgress.bytesCompleted,
                bytesTotal: event.bytesTotal ?? extractionProgress.bytesTotal
            )
            if let total = event.bytesTotal {
                extractionSummary.bytesPlanned = total
            }
        case "summary":
            applySummaryEvent(event)
        case "error":
            extractionErrorMessage = event.message
            extractionErrorCode = event.code
            if event.code == "source_disconnected" || event.code == "destination_disconnected" {
                extractionSummary.interruptionReason = event.code
            }
            if event.code == "insufficient_space" {
                extractionSummary.bytesPlanned = event.requiredBytes ?? extractionSummary.bytesPlanned
                destinationFreeBytes = event.availableBytes ?? destinationFreeBytes
            }
        default:
            break
        }
    }

    @MainActor
    private func applySummaryEvent(_ event: DriveRescueCLIEvent) {
        extractionSummary.status = event.status ?? extractionSummary.status
        extractionSummary.destinationFilesystem =
            event.destinationFilesystem ?? extractionSummary.destinationFilesystem
        extractionSummary.interruptionReason =
            event.interruptionReason ?? extractionSummary.interruptionReason
        extractionSummary.warnings = event.warnings ?? extractionSummary.warnings
        extractionSummary.filesSeen = event.filesSeen ?? extractionSummary.filesSeen
        extractionSummary.filesMatched = event.filesMatched ?? extractionSummary.filesMatched
        extractionSummary.filesFiltered = event.filesFiltered ?? extractionSummary.filesFiltered
        extractionSummary.filesCopied = event.filesCopied ?? extractionSummary.filesCopied
        extractionSummary.filesSkipped = event.filesSkipped ?? extractionSummary.filesSkipped
        extractionSummary.filesFailed = event.filesFailed ?? extractionSummary.filesFailed
        extractionSummary.filesProtected = event.filesProtected ?? extractionSummary.filesProtected
        extractionSummary.failureDetailsOmitted =
            event.failureDetailsOmitted ?? extractionSummary.failureDetailsOmitted
        extractionSummary.protectedCategories =
            event.protectedCategories ?? extractionSummary.protectedCategories
        extractionSummary.filesVerified = event.filesVerified ?? extractionSummary.filesVerified
        extractionSummary.filesVerificationFailed =
            event.filesVerificationFailed ?? extractionSummary.filesVerificationFailed
        extractionSummary.filesResumed = event.filesResumed ?? extractionSummary.filesResumed
        extractionSummary.filesAlreadyRecovered =
            event.filesAlreadyRecovered ?? extractionSummary.filesAlreadyRecovered
        extractionSummary.filesExistingDestination =
            event.filesExistingDestination ?? extractionSummary.filesExistingDestination
        extractionSummary.filesRenamed = event.filesRenamed ?? extractionSummary.filesRenamed
        extractionSummary.filesReplaced = event.filesReplaced ?? extractionSummary.filesReplaced
        extractionSummary.bytesPlanned = event.bytesPlanned ?? extractionSummary.bytesPlanned
        extractionSummary.bytesCopied = event.bytesCopied ?? extractionSummary.bytesCopied
        extractionSummary.archivePath = event.archivePath
        extractionSummary.reportPath = event.reportPath
        extractionSummary.diagnosticPath = event.diagnosticPath
        extractionSummary.manifestPath = event.manifestPath
    }

    private static func parsePreviewFiles(from output: String) -> [PreviewFile] {
        var files: [PreviewFile] = []
        for rawLine in output.split(separator: "\n") {
            let line = String(rawLine).trimmingCharacters(in: .whitespacesAndNewlines)
            guard line.hasPrefix("DRA_EVENT "),
                  let event = try? JSONDecoder().decode(
                      DriveRescueCLIEvent.self,
                      from: Data(line.dropFirst("DRA_EVENT ".count).utf8)
                  ),
                  event.event == "progress",
                  event.phase == "preview_item",
                  let path = event.currentPath else {
                continue
            }
            files.append(
                PreviewFile(
                    path: path,
                    sizeBytes: event.currentSize ?? 0,
                    status: event.itemStatus ?? "new"
                )
            )
        }
        return files
    }

    private static func parseCLIError(from output: String) -> DriveRescueCLIEvent? {
        for rawLine in output.split(separator: "\n") {
            let line = String(rawLine).trimmingCharacters(in: .whitespacesAndNewlines)
            guard line.hasPrefix("DRA_EVENT "),
                  let event = try? JSONDecoder().decode(
                      DriveRescueCLIEvent.self,
                      from: Data(line.dropFirst("DRA_EVENT ".count).utf8)
                  ),
                  event.event == "error" else {
                continue
            }
            return event
        }
        return nil
    }

    private static func parseExtractionSummary(
        from output: String,
        compressed: Bool,
        verifyCopies: Bool,
        resume: Bool,
        dryRun: Bool
    ) -> ExtractionSummary {
        var summary = ExtractionSummary(
            compressed: compressed,
            verifyCopies: verifyCopies,
            resume: resume,
            dryRun: dryRun
        )
        for rawLine in output.split(separator: "\n") {
            let line = String(rawLine).trimmingCharacters(in: .whitespacesAndNewlines)
            if line.hasPrefix("DRA_EVENT "),
               let event = try? JSONDecoder().decode(
                   DriveRescueCLIEvent.self,
                   from: Data(line.dropFirst("DRA_EVENT ".count).utf8)
               ),
               event.event == "summary" {
                summary.status = event.status ?? summary.status
                summary.destinationFilesystem =
                    event.destinationFilesystem ?? summary.destinationFilesystem
                summary.interruptionReason =
                    event.interruptionReason ?? summary.interruptionReason
                summary.warnings = event.warnings ?? summary.warnings
                summary.filesSeen = event.filesSeen ?? summary.filesSeen
                summary.filesMatched = event.filesMatched ?? summary.filesMatched
                summary.filesFiltered = event.filesFiltered ?? summary.filesFiltered
                summary.filesCopied = event.filesCopied ?? summary.filesCopied
                summary.filesSkipped = event.filesSkipped ?? summary.filesSkipped
                summary.filesFailed = event.filesFailed ?? summary.filesFailed
                summary.filesProtected = event.filesProtected ?? summary.filesProtected
                summary.failureDetailsOmitted =
                    event.failureDetailsOmitted ?? summary.failureDetailsOmitted
                summary.protectedCategories = event.protectedCategories ?? summary.protectedCategories
                summary.filesVerified = event.filesVerified ?? summary.filesVerified
                summary.filesVerificationFailed =
                    event.filesVerificationFailed ?? summary.filesVerificationFailed
                summary.filesResumed = event.filesResumed ?? summary.filesResumed
                summary.filesAlreadyRecovered =
                    event.filesAlreadyRecovered ?? summary.filesAlreadyRecovered
                summary.filesExistingDestination =
                    event.filesExistingDestination ?? summary.filesExistingDestination
                summary.filesRenamed = event.filesRenamed ?? summary.filesRenamed
                summary.filesReplaced = event.filesReplaced ?? summary.filesReplaced
                summary.bytesPlanned = event.bytesPlanned ?? summary.bytesPlanned
                summary.bytesCopied = event.bytesCopied ?? summary.bytesCopied
                summary.archivePath = event.archivePath
                summary.reportPath = event.reportPath
                summary.diagnosticPath = event.diagnosticPath
                summary.manifestPath = event.manifestPath
            } else if line.hasPrefix("Files seen:") {
                summary.filesSeen = valueAfterColon(line)
            } else if line.hasPrefix("Files matched:") {
                summary.filesMatched = valueAfterColon(line)
            } else if line.hasPrefix("Files filtered out:") {
                summary.filesFiltered = valueAfterColon(line)
            } else if line.hasPrefix("Files copied:") {
                summary.filesCopied = valueAfterColon(line)
            } else if line.hasPrefix("Files planned:") {
                summary.filesCopied = valueAfterColon(line)
            } else if line.hasPrefix("Files skipped:") {
                summary.filesSkipped = valueAfterColon(line)
            } else if line.hasPrefix("Files failed:") {
                summary.filesFailed = valueAfterColon(line)
            } else if line.hasPrefix("Protected items:") {
                summary.filesProtected = valueAfterColon(line)
            } else if line.hasPrefix("Files verified:") {
                summary.filesVerified = valueAfterColon(line)
            } else if line.hasPrefix("Verification failures:") {
                summary.filesVerificationFailed = valueAfterColon(line)
            } else if line.hasPrefix("Files resumed:") {
                summary.filesResumed = valueAfterColon(line)
            } else if line.hasPrefix("Already recovered:") {
                summary.filesAlreadyRecovered = valueAfterColon(line)
            } else if line.hasPrefix("Existing at destination:") {
                summary.filesExistingDestination = valueAfterColon(line)
            } else if line.hasPrefix("Files renamed:") {
                summary.filesRenamed = valueAfterColon(line)
            } else if line.hasPrefix("Files replaced:") {
                summary.filesReplaced = valueAfterColon(line)
            } else if line.hasPrefix("Bytes planned:") {
                summary.bytesPlanned = bytesValueAfterColon(line)
            } else if line.hasPrefix("Bytes copied:") {
                summary.bytesCopied = bytesValueAfterColon(line)
            } else if line.hasPrefix("Archive:") {
                summary.archivePath = stringAfterColon(line)
            } else if line.hasPrefix("Report:") {
                summary.reportPath = stringAfterColon(line)
            } else if line.hasPrefix("Safe diagnostic:") {
                summary.diagnosticPath = stringAfterColon(line)
            } else if line.hasPrefix("Manifest:") {
                summary.manifestPath = stringAfterColon(line)
            }
        }
        return summary
    }

    private static func buildCompletionMessage(summary: ExtractionSummary, elapsed: TimeInterval) -> String {
        let elapsedString = Self.formatElapsed(elapsed)
        var lines = [summary.fileCountSummary, summary.failureSummary, "Elapsed: \(elapsedString)"]
        if summary.bytesCopied > 0 {
            lines.append("Bytes copied: \(ByteFormatter.string(summary.bytesCopied))")
        } else if summary.bytesPlanned > 0 {
            lines.append("Bytes planned: \(ByteFormatter.string(summary.bytesPlanned))")
        }
        if let verificationSummary = summary.verificationSummary {
            lines.append(verificationSummary)
        }
        if let protectedSummary = summary.protectedSummary {
            lines.append(protectedSummary)
        }
        if summary.filesResumed > 0 {
            lines.append("\(summary.filesResumed) completed file\(summary.filesResumed == 1 ? "" : "s") resumed from the local manifest.")
        }
        if summary.filesAlreadyRecovered > 0 {
            lines.append(
                "\(summary.filesAlreadyRecovered) selected file\(summary.filesAlreadyRecovered == 1 ? " was" : "s were") already recorded as recovered before this run."
            )
        }
        if summary.filesExistingDestination > 0 {
            lines.append(
                "\(summary.filesExistingDestination) selected file\(summary.filesExistingDestination == 1 ? " has" : "s have") an existing destination path."
            )
        }
        if summary.filesRenamed > 0 {
            lines.append("\(summary.filesRenamed) existing destination file\(summary.filesRenamed == 1 ? "" : "s") kept with a new name.")
        }
        if summary.filesReplaced > 0 {
            lines.append("\(summary.filesReplaced) existing destination file\(summary.filesReplaced == 1 ? "" : "s") replaced.")
        }
        if let filesystem = summary.destinationFilesystem, !filesystem.isEmpty {
            lines.append("Destination format: \(filesystem.uppercased())")
        }
        lines.append(contentsOf: summary.warnings.map { "Warning: \($0)" })
        if let archivePath = summary.archivePath, !archivePath.isEmpty {
            lines.append("Archive: \(archivePath)")
        }
        if let reportPath = summary.reportPath, !reportPath.isEmpty {
            lines.append("Report: \(reportPath)")
        }
        return lines.joined(separator: "\n")
    }

    private static func buildInterruptionMessage(
        summary: ExtractionSummary,
        elapsed: TimeInterval
    ) -> String {
        let sourceWasDisconnected = summary.interruptionReason == "source_disconnected"
        var lines = [
            sourceWasDisconnected
                ? "The source drive was disconnected."
                : "The destination drive was disconnected or changed.",
            "Reconnect the same drive, keep Resume enabled, then select Extract Files again.",
            "Elapsed: \(formatElapsed(elapsed))"
        ]
        if summary.filesCopied > 0 {
            lines.append(
                "\(summary.filesCopied) completed file\(summary.filesCopied == 1 ? "" : "s") were kept."
            )
        }
        if summary.compressed && !summary.resume {
            lines.append("The incomplete ZIP archive was removed; ZIP extraction must restart.")
        } else if summary.compressed {
            lines.append("If created, the incomplete ZIP archive was kept for a possible resume.")
        } else if let manifestPath = summary.manifestPath, !manifestPath.isEmpty {
            lines.append("Resume record: \(manifestPath)")
        }
        return lines.joined(separator: "\n")
    }

    private static func buildCancellationMessage(summary: ExtractionSummary, elapsed: TimeInterval) -> String {
        var lines = ["Extraction cancelled safely.", "Elapsed: \(formatElapsed(elapsed))"]
        if summary.filesCopied > 0 {
            lines.append("\(summary.filesCopied) completed file\(summary.filesCopied == 1 ? "" : "s") were kept.")
        }
        if summary.compressed {
            lines.append(summary.resume ? "If created, the incomplete ZIP archive was kept for a possible resume." : "The incomplete ZIP archive was removed.")
        }
        if let reportPath = summary.reportPath {
            lines.append("Report: \(reportPath)")
        }
        return lines.joined(separator: "\n")
    }

    private static func formatElapsed(_ elapsed: TimeInterval) -> String {
        let formatter = DateComponentsFormatter()
        formatter.unitsStyle = .abbreviated
        formatter.allowedUnits = elapsed >= 3600 ? [.hour, .minute, .second] : [.minute, .second]
        return formatter.string(from: elapsed) ?? "\(Int(elapsed))s"
    }

    private static func valueAfterColon(_ line: String) -> Int {
        let value = line.split(separator: ":", maxSplits: 1, omittingEmptySubsequences: true).dropFirst().first ?? ""
        return Int(value.trimmingCharacters(in: .whitespacesAndNewlines)) ?? 0
    }

    private static func bytesValueAfterColon(_ line: String) -> Int64 {
        let value = line.split(separator: ":", maxSplits: 1, omittingEmptySubsequences: true).dropFirst().first ?? ""
        let trimmed = value.trimmingCharacters(in: .whitespacesAndNewlines)
        let pieces = trimmed.split(separator: " ")
        guard let amountString = pieces.first, let amount = Double(amountString), let unit = pieces.dropFirst().first else {
            return Int64(trimmed) ?? 0
        }

        let multiplier: Double
        switch unit.uppercased() {
        case "B":
            multiplier = 1
        case "KB":
            multiplier = 1024
        case "MB":
            multiplier = 1024 * 1024
        case "GB":
            multiplier = 1024 * 1024 * 1024
        case "TB":
            multiplier = 1024 * 1024 * 1024 * 1024
        case "PB":
            multiplier = 1024 * 1024 * 1024 * 1024 * 1024
        default:
            return Int64(amount)
        }
        return Int64(amount * multiplier)
    }

    private static func stringAfterColon(_ line: String) -> String {
        String(line.split(separator: ":", maxSplits: 1, omittingEmptySubsequences: true).dropFirst().first ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private func runDiskutil(_ arguments: [String]) async throws -> String {
        try await withCheckedThrowingContinuation { continuation in
            let process = Process()
            let outputPipe = Pipe()
            let errorPipe = Pipe()

            process.executableURL = URL(fileURLWithPath: "/usr/sbin/diskutil")
            process.arguments = arguments
            process.standardOutput = outputPipe
            process.standardError = errorPipe

            process.terminationHandler = { process in
                let output = String(data: outputPipe.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
                let error = String(data: errorPipe.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
                let combined = [output, error]
                    .map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
                    .filter { !$0.isEmpty }
                    .joined(separator: "\n")

                if process.terminationStatus == 0 {
                    continuation.resume(returning: combined)
                } else {
                    continuation.resume(throwing: DiskUtilityError.failed(combined.isEmpty ? "diskutil command failed." : combined))
                }
            }

            do {
                try process.run()
            } catch {
                continuation.resume(throwing: error)
            }
        }
    }
}

struct PreviewFolder: Identifiable {
    let path: String
    let files: [PreviewFile]

    var id: String { path }
    var displayName: String {
        let name = URL(fileURLWithPath: path).lastPathComponent
        return name.isEmpty || name == "/" ? "Source root" : name
    }
}

struct RememberedDrive: Identifiable, Codable, Hashable {
    let identity: String
    var name: String
    var filesystem: String?
    var sizeBytes: Int64?
    let firstSeen: Date
    var lastSeen: Date
    var lastPreviewedAt: Date?
    var previewFileCount: Int?
    var previewBytes: Int64?
    var topLevelFolderNames: [String]?

    var id: String { identity }

    init(drive: Drive) {
        identity = drive.id
        name = drive.name
        filesystem = drive.filesystem
        sizeBytes = drive.sizeBytes
        firstSeen = Date()
        lastSeen = Date()
        lastPreviewedAt = nil
        previewFileCount = nil
        previewBytes = nil
        topLevelFolderNames = nil
    }

    func refreshing(from drive: Drive) -> RememberedDrive {
        RememberedDrive(
            identity: identity,
            name: drive.name,
            filesystem: drive.filesystem,
            sizeBytes: drive.sizeBytes,
            firstSeen: firstSeen,
            lastSeen: Date(),
            lastPreviewedAt: lastPreviewedAt,
            previewFileCount: previewFileCount,
            previewBytes: previewBytes,
            topLevelFolderNames: topLevelFolderNames
        )
    }

    func recording(previewFiles: [PreviewFile]) -> RememberedDrive {
        let folders = Set(previewFiles.compactMap { file -> String? in
            let components = URL(fileURLWithPath: file.path).pathComponents
            return components.count > 1 ? components[1] : nil
        })

        return RememberedDrive(
            identity: identity,
            name: name,
            filesystem: filesystem,
            sizeBytes: sizeBytes,
            firstSeen: firstSeen,
            lastSeen: lastSeen,
            lastPreviewedAt: Date(),
            previewFileCount: previewFiles.count,
            previewBytes: previewFiles.reduce(Int64(0)) { $0 + $1.sizeBytes },
            topLevelFolderNames: folders.sorted()
        )
    }

    private init(
        identity: String,
        name: String,
        filesystem: String?,
        sizeBytes: Int64?,
        firstSeen: Date,
        lastSeen: Date,
        lastPreviewedAt: Date?,
        previewFileCount: Int?,
        previewBytes: Int64?,
        topLevelFolderNames: [String]?
    ) {
        self.identity = identity
        self.name = name
        self.filesystem = filesystem
        self.sizeBytes = sizeBytes
        self.firstSeen = firstSeen
        self.lastSeen = lastSeen
        self.lastPreviewedAt = lastPreviewedAt
        self.previewFileCount = previewFileCount
        self.previewBytes = previewBytes
        self.topLevelFolderNames = topLevelFolderNames
    }
}

private enum RememberedDriveStore {
    private static let storageKey = "rememberedDrives.v1"

    static func load() -> [RememberedDrive] {
        guard let data = UserDefaults.standard.data(forKey: storageKey) else { return [] }
        return (try? JSONDecoder().decode([RememberedDrive].self, from: data)) ?? []
    }

    static func save(_ drives: [RememberedDrive]) {
        guard let data = try? JSONEncoder().encode(drives) else { return }
        UserDefaults.standard.set(data, forKey: storageKey)
    }
}

private struct DriveInventoryExport: Encodable {
    let schema = "drive-rescue-inventory-v1"
    let createdAtUTC: Date
    let drives: [DriveInventoryEntry]

    init(drives: [RememberedDrive]) {
        createdAtUTC = Date()
        self.drives = drives.map(DriveInventoryEntry.init)
    }
}

private struct DriveInventoryEntry: Encodable {
    let name: String
    let filesystem: String?
    let sizeBytes: Int64?
    let firstSeen: Date
    let lastSeen: Date
    let lastPreviewedAt: Date?
    let previewFileCount: Int?
    let previewBytes: Int64?

    init(_ drive: RememberedDrive) {
        name = drive.name
        filesystem = drive.filesystem
        sizeBytes = drive.sizeBytes
        firstSeen = drive.firstSeen
        lastSeen = drive.lastSeen
        lastPreviewedAt = drive.lastPreviewedAt
        previewFileCount = drive.previewFileCount
        previewBytes = drive.previewBytes
    }
}

private enum DiskUtilityError: Error, LocalizedError {
    case failed(String)

    var errorDescription: String? {
        switch self {
        case .failed(let message):
            return message
        }
    }
}
