import Foundation

struct Drive: Identifiable, Hashable, Decodable {
    let name: String
    let mountPath: String?
    let deviceID: String?
    let volumeUUID: String?
    let filesystem: String?
    let contentType: String?
    let partitionScheme: String?
    let sizeBytes: Int64?
    let freeBytes: Int64?
    let isExternal: Bool?
    let isRemovable: Bool?
    let isWritable: Bool?
    let isTimeMachine: Bool
    let isEncrypted: Bool?
    let warnings: [String]
    let guidance: [String]

    var id: String {
        volumeUUID ?? deviceID ?? mountPath ?? name
    }

    enum CodingKeys: String, CodingKey {
        case name
        case mountPath = "mount_path"
        case deviceID = "device_id"
        case volumeUUID = "volume_uuid"
        case filesystem
        case contentType = "content_type"
        case partitionScheme = "partition_scheme"
        case sizeBytes = "size_bytes"
        case freeBytes = "free_bytes"
        case isExternal = "is_external"
        case isRemovable = "is_removable"
        case isWritable = "is_writable"
        case isTimeMachine = "is_time_machine"
        case isEncrypted = "is_encrypted"
        case warnings
        case guidance
    }
}
