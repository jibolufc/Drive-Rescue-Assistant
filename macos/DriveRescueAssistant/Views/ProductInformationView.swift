import SwiftUI

struct ProductInformationView: View {
    @Environment(\.dismiss) private var dismiss
    @Bindable var store: DriveStore

    private var version: String {
        let shortVersion = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "0.9"
        let build = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? ""
        return build.isEmpty ? shortVersion : "\(shortVersion) (\(build))"
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 4) {
                    Text("Drive Rescue Assistant")
                        .font(.title2)
                        .fontWeight(.semibold)
                    Text("Version \(version)")
                        .foregroundStyle(.secondary)
                }
                Spacer()
                Button("Done") { dismiss() }
            }

            section("Safe Rescue") {
                Text("Preview readable files and copy what you select to a separate destination. The source is never modified by the normal rescue workflow.")
            }

            section("Privacy") {
                Text("Drive Rescue Assistant runs locally. It does not upload file contents, names, paths, reports, or drive inventory data. Exported reports and diagnostics are shared only when you choose.")
            }

            section("Support and Feedback") {
                Text("For a useful support request, describe what happened and optionally attach the Safe Diagnostic. It contains aggregate counts and no filenames, paths, or hashes.")
                Button {
                    store.openSupport()
                } label: {
                    Label("Open Support", systemImage: "questionmark.circle")
                }
            }

            section("Licence") {
                Text("MIT License. This app is provided without a guarantee that damaged, deleted, or encrypted data can be recovered.")
            }
        }
        .padding(28)
        .frame(width: 540)
    }

    private func section<Content: View>(_ title: String, @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(title)
                .font(.headline)
            content()
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
    }
}
