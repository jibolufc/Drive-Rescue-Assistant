enum DriveHealthStatus: String {
    case canExtract = "Can extract"
    case readOnly = "Read-only"
    case notMounted = "Not mounted"
    case timeMachine = "Time Machine"
    case locked = "Locked"
    case unknown = "Unknown"
}

enum ExtractionMode {
    case idle
    case previewing
    case extracting
    case cancelling
    case complete
    case cancelled
    case interrupted
    case failed
}

struct ExtractionSummary: Equatable {
    var status: String = "idle"
    var filesSeen: Int = 0
    var filesMatched: Int = 0
    var filesFiltered: Int = 0
    var filesCopied: Int = 0
    var filesSkipped: Int = 0
    var filesFailed: Int = 0
    var filesProtected: Int = 0
    var failureDetailsOmitted: Int = 0
    var filesVerified: Int = 0
    var filesVerificationFailed: Int = 0
    var filesResumed: Int = 0
    var filesAlreadyRecovered: Int = 0
    var filesExistingDestination: Int = 0
    var filesRenamed: Int = 0
    var filesReplaced: Int = 0
    var bytesPlanned: Int64 = 0
    var bytesCopied: Int64 = 0
    var compressed: Bool = false
    var verifyCopies: Bool = false
    var resume: Bool = false
    var dryRun: Bool = false
    var archivePath: String?
    var reportPath: String?
    var diagnosticPath: String?
    var manifestPath: String?
    var destinationFilesystem: String?
    var interruptionReason: String?
    var failures: [String] = []
    var warnings: [String] = []
    var protectedCategories: [String: Int] = [:]

    var fileCountSummary: String {
        if dryRun {
            return "Previewed \(filesMatched) matched file\(filesMatched == 1 ? "" : "s")."
        }
        return "Copied \(filesCopied) file\(filesCopied == 1 ? "" : "s")."
    }

    var failureSummary: String {
        guard filesFailed > 0 else { return "No file failures." }
        return "\(filesFailed) file\(filesFailed == 1 ? "" : "s") could not be read. Other readable files were kept."
    }

    var protectedSummary: String? {
        guard filesProtected > 0 else { return nil }
        return "macOS protected \(filesProtected) item\(filesProtected == 1 ? "" : "s"). Other readable files remained available."
    }

    var verificationSummary: String? {
        guard verifyCopies else { return nil }
        if filesVerificationFailed > 0 {
            return "\(filesVerificationFailed) file verification\(filesVerificationFailed == 1 ? "" : "s") failed."
        }
        return "\(filesVerified) copied file\(filesVerified == 1 ? "" : "s") verified with SHA-256."
    }
}

struct ExtractionProgressState: Equatable {
    var phase: String = "idle"
    var currentFile: String?
    var filesCompleted: Int = 0
    var filesTotal: Int = 0
    var bytesCompleted: Int64 = 0
    var bytesTotal: Int64 = 0

    var fractionCompleted: Double? {
        if bytesTotal > 0 {
            return min(max(Double(bytesCompleted) / Double(bytesTotal), 0), 1)
        }
        if filesTotal > 0 {
            return min(max(Double(filesCompleted) / Double(filesTotal), 0), 1)
        }
        return nil
    }
}

struct PreviewFile: Identifiable, Hashable {
    let path: String
    let sizeBytes: Int64
    let status: String

    var id: String { path }

    var statusLabel: String {
        switch status {
        case "already_recovered":
            return "Already recovered"
        case "destination_exists":
            return "Exists at destination"
        default:
            return "New"
        }
    }

    var statusSystemImage: String {
        switch status {
        case "already_recovered":
            return "checkmark.circle"
        case "destination_exists":
            return "doc.on.doc"
        default:
            return "plus.circle"
        }
    }
}

enum WorkflowMode: String, CaseIterable, Identifiable {
    case driveRescue = "External Drive Rescue"
    case macTransfer = "Move From This Mac"

    var id: String { rawValue }

    var iconName: String {
        switch self {
        case .driveRescue:
            return "externaldrive"
        case .macTransfer:
            return "macbook.and.arrow.down"
        }
    }
}
