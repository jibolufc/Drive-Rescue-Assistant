import SwiftUI

struct ContentView: View {
    @Bindable var store: DriveStore
    @State private var workspace: Workspace = .rescue
    @State private var showingProductInformation = false

    var body: some View {
        NavigationSplitView {
            SidebarView(store: store)
                .navigationSplitViewColumnWidth(min: 220, ideal: 260, max: 320)
        } detail: {
            switch workspace {
            case .rescue:
                DetailView(store: store)
            case .myDrives:
                MyDrivesView(store: store) {
                    workspace = .rescue
                }
            }
        }
        .task {
            await store.refresh()
        }
        .toolbar {
            ToolbarItemGroup {
                Picker("Workspace", selection: $workspace) {
                    ForEach(Workspace.allCases) { workspace in
                        Label(workspace.title, systemImage: workspace.systemImage).tag(workspace)
                    }
                }
                .pickerStyle(.segmented)

                Button {
                    Task { await store.refresh() }
                } label: {
                    Label("Refresh", systemImage: "arrow.clockwise")
                }
                .help("Refresh drives")
                .disabled(store.isRefreshing)

                Button {
                    showingProductInformation = true
                } label: {
                    Label("About and Support", systemImage: "info.circle")
                }
                .help("About, privacy, support, and licence")
            }
        }
        .sheet(isPresented: $showingProductInformation) {
            ProductInformationView(store: store)
        }
    }
}

private enum Workspace: String, CaseIterable, Identifiable {
    case rescue
    case myDrives

    var id: String { rawValue }
    var title: String { self == .rescue ? "Rescue" : "My Drives" }
    var systemImage: String { self == .rescue ? "cross.case" : "externaldrive" }
}
