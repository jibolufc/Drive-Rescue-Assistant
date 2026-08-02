import SwiftUI

struct DetailView: View {
    @Bindable var store: DriveStore

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 24) {
                header
                safetyNotes
                sourceAndDestination
                if let drive = store.selectedDrive {
                    driveDetails(drive)
                }
                options
                actions
                PreviewSelectionView(store: store)
                ExtractionStatusView(store: store)
                activity
            }
            .padding(32)
            .frame(maxWidth: 800, alignment: .leading)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    private var header: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .firstTextBaseline) {
                Text("Copy Readable Files")
                    .font(.largeTitle)
                    .fontWeight(.semibold)
                Spacer()
                StatusBadge(
                    label: canTransfer ? "Ready to preview" : "Choose locations",
                    status: canTransfer ? .canExtract : .unknown
                )
            }

            Text("Preview and copy selected files directly from the source to the destination.")
                .font(.title3)
                .foregroundStyle(.secondary)
        }
    }

    private var safetyNotes: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Safety Notes")
                .font(.headline)
            Label("The source is read only by Drive Rescue Assistant and is not modified.", systemImage: "checkmark.circle")
                .foregroundStyle(.secondary)
            Label("Files copy directly to the selected destination without local staging.", systemImage: "checkmark.circle")
                .foregroundStyle(.secondary)
            if store.sourceAndDestinationShareVolume {
                Label("Source and destination are on the same storage device. Another drive is safer for rescue.", systemImage: "exclamationmark.triangle")
                    .foregroundStyle(.orange)
            }
        }
    }

    private var sourceAndDestination: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Source and Destination")
                .font(.headline)

            locationRow(
                title: "Source",
                name: store.sourceDisplayName,
                path: store.sourcePath.isEmpty ? "Choose a connected drive or folder." : store.sourcePath,
                systemImage: store.selectedDrive == nil ? "folder" : "externaldrive",
                ready: !store.sourcePath.isEmpty,
                action: store.chooseSourceFolder
            )

            locationRow(
                title: "Destination",
                name: destinationName,
                path: store.destinationPath.isEmpty ? "Choose a writable folder, preferably on another drive." : store.destinationPath,
                systemImage: "externaldrive.badge.checkmark",
                ready: destinationIsWritable,
                action: store.chooseDestination
            )

            if let destination = store.destinationInspection {
                HStack(spacing: 14) {
                    Label(destination.filesystem ?? "Format unknown", systemImage: "internaldrive")
                    Label(destination.freeBytes.map(ByteFormatter.string) ?? "Free space unknown", systemImage: "chart.pie")
                    Label(destination.isWritable ? "Writable" : "Read-only", systemImage: destination.isWritable ? "checkmark.circle" : "xmark.circle")
                        .foregroundStyle(destination.isWritable ? Color.secondary : Color.red)
                }
                .font(.caption)
                .foregroundStyle(.secondary)
                .padding(.leading, 4)
            }
        }
    }

    private func locationRow(
        title: String,
        name: String,
        path: String,
        systemImage: String,
        ready: Bool,
        action: @escaping () -> Void
    ) -> some View {
        HStack(spacing: 12) {
            Image(systemName: systemImage)
                .font(.title3)
                .foregroundStyle(ready ? .green : .secondary)
                .frame(width: 24)
            VStack(alignment: .leading, spacing: 3) {
                Text(title)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                Text(name)
                    .fontWeight(.semibold)
                Text(path)
                    .font(.caption)
                    .lineLimit(1)
                    .truncationMode(.middle)
                    .foregroundStyle(.secondary)
            }
            Spacer()
            Button(action: action) {
                Label("Choose", systemImage: "folder")
            }
            .disabled(store.isExtractionActive)
        }
        .padding(12)
        .background(.quaternary.opacity(0.35), in: RoundedRectangle(cornerRadius: 8))
    }

    private func driveDetails(_ drive: Drive) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Source Drive")
                .font(.headline)

            Grid(alignment: .leading, horizontalSpacing: 24, verticalSpacing: 8) {
                DetailRow("Device", drive.deviceID ?? "Unknown")
                DetailRow("Format", drive.filesystem?.uppercased() ?? "Unknown")
                DetailRow("Size", ByteFormatter.string(drive.sizeBytes))
                DetailRow("Writable", drive.isWritable.map { $0 ? "Yes" : "No" } ?? "Unknown")
            }

            HStack {
                Button {
                    store.rememberSelectedDrive()
                } label: {
                    Label("Remember This Drive", systemImage: "bookmark")
                }
                .disabled(store.isExtractionActive)
                Text("Saved only on this Mac.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }

            if drive.mountPath == nil {
                Text(unmountedGuidance(for: drive))
                    .foregroundStyle(.secondary)
                HStack(spacing: 10) {
                    Button {
                        Task { await store.tryReadOnlyMount() }
                    } label: {
                        Label("Try Read-Only Mount", systemImage: "externaldrive.badge.plus")
                    }
                    .disabled(store.isRepairActionRunning)
                    Button {
                        store.openDiskUtility()
                    } label: {
                        Label("Open Disk Utility", systemImage: "stethoscope")
                    }
                    Button {
                        store.copyTerminalCommands()
                    } label: {
                        Label("Copy Commands", systemImage: "terminal")
                    }
                    .disabled(drive.deviceID == nil)
                }
            }
        }
    }

    private var options: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Copy Options")
                .font(.headline)

            Picker("Files", selection: $store.extractionScope) {
                ForEach(ExtractionScope.allCases) { scope in
                    Text(scope.label).tag(scope)
                }
            }
            .pickerStyle(.segmented)
            .disabled(store.isExtractionActive)
            .onChange(of: store.extractionScope) { _, _ in store.clearPreview() }

            Picker("Existing files", selection: $store.conflictPolicy) {
                ForEach(ConflictPolicy.allCases) { policy in
                    Text(policy.label).tag(policy)
                }
            }
            .pickerStyle(.segmented)
            .disabled(store.isExtractionActive)

            Toggle(isOn: $store.compressOutput) {
                Label("Compress to ZIP", systemImage: "archivebox")
            }
            .toggleStyle(.checkbox)
            .disabled(store.isExtractionActive)
            .onChange(of: store.compressOutput) { _, compressed in
                store.clearPreview()
                if compressed {
                    store.verifyCopies = false
                    store.resumeExtractions = false
                }
            }

            Toggle(isOn: $store.verifyCopies) {
                Label("Verify copied files", systemImage: "checkmark.shield")
            }
            .toggleStyle(.checkbox)
            .disabled(store.isExtractionActive || store.compressOutput)

            Toggle(isOn: $store.resumeExtractions) {
                Label("Resume completed files", systemImage: "arrow.clockwise")
            }
            .toggleStyle(.checkbox)
            .disabled(store.isExtractionActive || store.compressOutput)
        }
    }

    private var actions: some View {
        HStack(spacing: 12) {
            Button {
                Task { await store.previewTransfer() }
            } label: {
                Label("Preview", systemImage: "doc.text.magnifyingglass")
            }
            .disabled(!canTransfer || store.isExtractionActive)
            .keyboardShortcut("p", modifiers: [.command, .shift])

            Button {
                Task { await store.transferFiles() }
            } label: {
                Label("Copy Files", systemImage: "square.and.arrow.down")
            }
            .buttonStyle(.borderedProminent)
            .disabled(!canTransfer || store.isExtractionActive || !store.hasPreviewSelection)
            .help(store.hasPreviewSelection ? "Copy the selected preview items" : "Preview and select files first")
            .keyboardShortcut(.return, modifiers: [.command])

            if store.isExtractionActive {
                Button {
                    store.cancelExtraction()
                } label: {
                    Label("Cancel", systemImage: "xmark.circle")
                }
                .keyboardShortcut(.cancelAction)
            }
        }
    }

    private var activity: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Activity")
                .font(.headline)
            Text(store.activityLog)
                .font(.system(.body, design: .monospaced))
                .textSelection(.enabled)
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(12)
                .background(.quaternary.opacity(0.45), in: RoundedRectangle(cornerRadius: 8))
        }
    }

    private var destinationName: String {
        store.destinationInspection?.volumeName
            ?? (store.destinationPath.isEmpty ? "No destination selected" : URL(fileURLWithPath: store.destinationPath).lastPathComponent)
    }

    private func unmountedGuidance(for drive: Drive) -> String {
        if drive.filesystem == nil, (drive.contentType ?? "").localizedCaseInsensitiveContains("linux") || (drive.contentType ?? "").localizedCaseInsensitiveContains("raid") {
            return "This looks like a Linux or NAS partition. macOS cannot confirm its filesystem or mount it here. Do not repair or format it; keep it for a compatible read-only recovery workflow."
        }
        return "This drive is visible but not mounted. Try a read-only mount or inspect it in Disk Utility before copying."
    }

    private var destinationIsWritable: Bool {
        store.destinationInspection?.isWritable == true
    }

    private var canTransfer: Bool {
        !store.sourcePath.isEmpty && !store.destinationPath.isEmpty && destinationIsWritable
    }
}
