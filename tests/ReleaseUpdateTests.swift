import Foundation
import CryptoKit

@main struct ReleaseUpdateTests {
    static func main() async throws {
        let folder = URL(fileURLWithPath: CommandLine.arguments[1])
        let app = folder.appendingPathComponent("Renamed.app")
        let archive = folder.appendingPathComponent("standard.zip")
        let offline = folder.appendingPathComponent("offline-full-atlas.zip")
        let package = "Wuwa-Tappo-mac-1.0.7-arm64.zip"
        func digest(_ data: Data) -> String { SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined() }
        func evaluate(_ current: String, _ build: Int, zip: URL, tag: String = "v1.0.7", draft: Bool = false,
                      badManifest: Bool = false, variant: String = "standard") async throws -> ReleaseUpdate.Available? {
            let data = try Data(contentsOf: zip)
            let record: [String: Any] = ["variant": variant, "name": package, "sha256": digest(data), "size": data.count]
            let manifest = try JSONSerialization.data(withJSONObject: ["version": "1.0.7", "macosBuild": 22, "packages": [record]])
            func asset(_ name: String, _ bytes: Data) -> [String: Any] {
                ["name": name, "digest": "sha256:" + digest(bytes), "size": bytes.count, "state": "uploaded"]
            }
            let response = try JSONSerialization.data(withJSONObject: ["tag_name": tag, "draft": draft, "prerelease": false,
                "assets": [asset(package, data), asset("RELEASE-MANIFEST.json", manifest)]])
            return try await ReleaseUpdate.evaluate(response, currentVersion: current, currentBuild: build) { url in
                precondition(url.absoluteString == "https://github.com/dzp62442/wuwa-tappo-mac/releases/download/v1.0.7/RELEASE-MANIFEST.json")
                return badManifest ? Data() : manifest
            }
        }
        let newer = try await evaluate("1.0.6", 20, zip: archive)
        let same = try await evaluate("1.0.7", 22, zip: archive)
        let older = try await evaluate("1.0.8", 23, zip: archive)
        precondition(newer?.build == 22 && same == nil && older == nil)
        do { _ = try await evaluate("1.0.6", 20, zip: archive, tag: "v1.0.7/other"); fatalError() } catch ReleaseUpdate.CheckError.invalidRelease {}
        do { _ = try await evaluate("1.0.6", 20, zip: archive, draft: true); fatalError() } catch ReleaseUpdate.CheckError.invalidRelease {}
        do { _ = try await evaluate("1.0.6", 20, zip: archive, badManifest: true); fatalError() } catch ReleaseUpdate.CheckError.checksum {}
        do { _ = try await evaluate("1.0.6", 20, zip: archive, variant: "offline"); fatalError() } catch ReleaseUpdate.CheckError.invalidRelease {}
        let update = try await evaluate("1.0.7", 21, zip: archive)!
        let wrong = try await evaluate("1.0.7", 21, zip: offline)!
        func stage(_ release: ReleaseUpdate.Available, _ zip: URL) throws -> ReleaseUpdate.Installation {
            try .init(update: release, destination: app, version: "1.0.7", build: 21, archive: zip)
        }
        do { _ = try stage(update, offline); fatalError() } catch ReleaseUpdate.CheckError.checksum {}
        do { _ = try stage(wrong, offline); fatalError() } catch ReleaseUpdate.CheckError.invalidApplication {}
        func installedBuild() -> String {
            let data = try! Data(contentsOf: app.appendingPathComponent("Contents/Info.plist"))
            let info = try! PropertyListSerialization.propertyList(from: data, format: nil) as! [String: Any]
            return info["CFBundleVersion"] as! String
        }
        let cancelled = Task {
            withUnsafeCurrentTask { $0?.cancel() }
            _ = try stage(update, archive)
        }
        do { try await cancelled.value; fatalError() } catch is CancellationError {}
        let installer = try stage(update, archive)
        precondition(installedBuild() == "21")
        do {
            try installer.install { url in
                precondition(url == app && installedBuild() == "22")
                throw CocoaError(.executableNotLoadable)
            }
            fatalError()
        } catch CocoaError.executableNotLoadable {}
        precondition(installedBuild() == "21")
        try installer.install(archiveOld: { try FileManager.default.moveItem(at: $0, to: folder.appendingPathComponent("Previous.app")) }) { url in
            let process = Process()
            process.executableURL = url.appendingPathComponent("Contents/MacOS/WuwaTappo")
            try process.run()
            process.waitUntilExit()
            precondition(process.terminationStatus == 0)
        }
        precondition(installedBuild() == "22")
        print("PASS: release and build ordering, manifest and package integrity, edition, atomic update, launch and rollback")
    }
}
