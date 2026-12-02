import Foundation

@main struct ResourceDirectoryTests {
    static func main() throws {
        let fm = FileManager.default
        let base = fm.temporaryDirectory.appendingPathComponent("wuwa-resource-test-\(UUID().uuidString)")
        defer { try? fm.removeItem(at: base) }
        let app = base.appendingPathComponent("Original.app")
        let relative = "Contents/Resources/original"
        let root = app.appendingPathComponent(relative)
        try fm.createDirectory(at: root, withIntermediateDirectories: true)
        let directory = OriginalResourceDirectory(url: root)
        let asset = "library/assets/配件/素材图/accessory_1089.png"
        let file = root.appendingPathComponent(asset)
        try fm.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
        let bytes = Data("verified accessory".utf8)
        try bytes.write(to: file)

        func checkAsset() throws {
            let loaded = try Data(contentsOf: directory.url.appendingPathComponent(asset))
            precondition(loaded == bytes)
        }
        try checkAsset()
        let renamed = base.appendingPathComponent("Renamed.app")
        try fm.moveItem(at: app, to: renamed)
        try checkAsset()
        precondition(directory.url.path == renamed.appendingPathComponent(relative).path)
        let moved = base.appendingPathComponent("Another folder/Moved.app")
        try fm.createDirectory(at: moved.deletingLastPathComponent(), withIntermediateDirectories: true)
        try fm.moveItem(at: renamed, to: moved)
        try checkAsset()
        precondition(directory.url.path == moved.appendingPathComponent(relative).path)
        try fm.removeItem(at: moved)
        precondition(!fm.fileExists(atPath: directory.url.path), "Missing resources must not redirect to unrelated assets")
        print("PASS: bundled accessories survive app rename and repeated relocation")
    }
}
