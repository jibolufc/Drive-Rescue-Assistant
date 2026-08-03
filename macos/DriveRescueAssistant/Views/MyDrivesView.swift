import SwiftUI

struct MyDrivesView: View {
    @Bindable var store: DriveStore
    let useAsSource: () -> Void

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 22) {
                HStack(alignment: .firstTextBaseline) {
                    VStack(alignment: .leading, spacing: 6) {
                        Text("My Drives")
                            .font(.largeTitle)
                            .fontWeight(.semibold)
                        Text("An opt-in, local list of drives you choose to remember.")
                            .font(.title3)
                            .foregroundStyle(.secondary)
                    }
                    Spacer()
                    Button {
                        store.exportDriveInventory()
                    } label: {
                        Label("Export Inventory", systemImage: "square.and.arrow.up")
                    }
                    .disabled(store.rememberedDrives.isEmpty)
                }

                Text("This list never copies files or sends drive details anywhere. Preview summaries are saved only after you remember a drive.")
                    .font(.callout)
                    .foregroundStyle(.secondary)

                if store.rememberedDrives.isEmpty {
                    ContentUnavailableView(
                        "No Remembered Drives",
                        systemImage: "externaldrive.badge.plus",
                        description: Text("Select a connected drive in Rescue, then choose Remember This Drive.")
                    )
                    .frame(maxWidth: .infinity, minHeight: 280)
                } else {
                    LazyVStack(alignment: .leading, spacing: 12) {
                        ForEach(store.rememberedDrives.sorted { $0.lastSeen > $1.lastSeen }) { drive in
                            driveRow(drive)
                        }
                    }
                }
            }
            .padding(32)
            .frame(maxWidth: 800, alignment: .leading)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    private func driveRow(_ drive: RememberedDrive) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(alignment: .firstTextBaseline) {
                Label(drive.name, systemImage: "externaldrive")
                    .font(.headline)
                Spacer()
                Label(
                    store.isConnected(drive) ? "Connected" : "Not connected",
                    systemImage: store.isConnected(drive) ? "checkmark.circle" : "circle.dashed"
                )
                .font(.caption)
                .foregroundStyle(store.isConnected(drive) ? .green : .secondary)
            }

            Grid(alignment: .leading, horizontalSpacing: 24, verticalSpacing: 8) {
                DetailRow("Format", drive.filesystem?.uppercased() ?? "Unknown")
                DetailRow("Capacity", ByteFormatter.string(drive.sizeBytes))
                DetailRow("Last seen", drive.lastSeen.formatted(date: .abbreviated, time: .shortened))
                if let count = drive.previewFileCount, let bytes = drive.previewBytes {
                    DetailRow("Last preview", "\(count) files, \(ByteFormatter.string(bytes))")
                }
            }

            if let overlap = store.possibleOverlapSummary(for: drive) {
                Label(overlap, systemImage: "rectangle.3.group")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }

            HStack(spacing: 10) {
                Button {
                    store.selectRememberedDrive(drive)
                    if store.isConnected(drive) {
                        useAsSource()
                    }
                } label: {
                    Label("Use as Source", systemImage: "arrow.right.circle")
                }
                .disabled(!store.isConnected(drive))

                Button("Forget This Drive", role: .destructive) {
                    store.forgetDrive(drive)
                }
            }
        }
        .padding(16)
        .background(.quaternary.opacity(0.35), in: RoundedRectangle(cornerRadius: 8))
    }
}
