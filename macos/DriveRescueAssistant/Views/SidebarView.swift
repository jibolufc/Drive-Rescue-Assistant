import SwiftUI

struct SidebarView: View {
    @Bindable var store: DriveStore

    var body: some View {
        List(selection: $store.selectedDriveID) {
            Section("Source") {
                Button {
                    store.chooseSourceFolder()
                } label: {
                    Label("Choose Drive or Folder", systemImage: "folder")
                }
                .buttonStyle(.plain)
            }

            Section("Connected Drives") {
                if store.drives.isEmpty {
                    if store.sourceLooksExternal, let sourceName = store.sourceVolumeName {
                        Label("Selected source: \(sourceName)", systemImage: "externaldrive.badge.checkmark")
                            .foregroundStyle(.green)
                        Text("No other external drives detected. Refresh after connecting another drive.")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    } else {
                        Text("No external drives detected")
                            .foregroundStyle(.secondary)
                    }
                } else {
                    ForEach(store.drives) { drive in
                        DriveRow(drive: drive)
                            .tag(drive.id)
                    }
                }
            }

            if !store.rememberedDrives.isEmpty {
                Section("My Drives") {
                    ForEach(store.rememberedDrives) { drive in
                        Button {
                            store.selectRememberedDrive(drive)
                        } label: {
                            Label {
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(drive.name).lineLimit(1)
                                    Text("\(drive.filesystem?.uppercased() ?? "Format unknown") • \(ByteFormatter.string(drive.sizeBytes))")
                                        .font(.caption)
                                        .foregroundStyle(.secondary)
                                }
                            } icon: {
                                Image(systemName: "externaldrive.badge.checkmark")
                            }
                        }
                        .buttonStyle(.plain)
                        .contextMenu {
                            Button("Forget This Drive", role: .destructive) {
                                store.forgetDrive(drive)
                            }
                        }
                    }
                }
            }
        }
        .listStyle(.sidebar)
        .onChange(of: store.selectedDriveID) { _, driveID in
            store.selectDriveSource(driveID)
        }
    }
}

private struct DriveRow: View {
    let drive: Drive

    var body: some View {
        Label {
            VStack(alignment: .leading, spacing: 2) {
                Text(drive.name)
                    .lineLimit(1)
                Text(status.rawValue)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
            }
        } icon: {
            Image(systemName: iconName)
                .foregroundStyle(statusColor)
        }
    }

    private var status: DriveHealthStatus {
        if drive.mountPath == nil { return .notMounted }
        if drive.isTimeMachine { return .timeMachine }
        if drive.isEncrypted == true { return .locked }
        if drive.isWritable == false { return .readOnly }
        return .canExtract
    }

    private var iconName: String {
        switch status {
        case .notMounted:
            return "externaldrive.badge.questionmark"
        case .readOnly:
            return "externaldrive.badge.exclamationmark"
        case .timeMachine:
            return "clock.arrow.circlepath"
        case .locked:
            return "externaldrive.badge.lock"
        default:
            return "externaldrive"
        }
    }

    private var statusColor: Color {
        switch status {
        case .canExtract:
            return .green
        case .readOnly, .notMounted, .timeMachine:
            return .orange
        case .locked:
            return .red
        case .unknown:
            return .secondary
        }
    }
}
