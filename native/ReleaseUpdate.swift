import Foundation
import CryptoKit

enum ReleaseUpdate {
    struct Available {
        let version: String
        let build: Int
        let page: URL
        let package: Asset
        var downloadURL: URL { ReleaseUpdate.download(version, package.name) }
    }

    struct Asset: Decodable {
        let name: String
        let state: String
        let size: Int
        let digest: String?

        func verify(_ data: Data) throws {
            guard data.count == size, digest == "sha256:" + SHA256.hash(data: data).map({ String(format: "%02x", $0) }).joined()
            else { throw CheckError.checksum }
        }
    }

    private struct Release: Decodable {
        let tag_name: String
        let draft: Bool
        let prerelease: Bool
        let assets: [Asset]
    }

    private struct Manifest: Decodable {
        struct Package: Decodable {
            let name: String
            let variant: String
            let sha256: String
            let size: Int
        }
        let version: String
        let macosBuild: Int
        let packages: [Package]
    }

    enum CheckError: Error {
        case unexpectedResponse, invalidRelease, missingPackage, checksum, invalidApplication, replacementFailed, rollbackFailed
    }

    private static let repository = "dzp62442/wuwa-tappo-mac"
    private static func download(_ version: String, _ name: String) -> URL {
        URL(string: "https://github.com/\(repository)/releases/download/v\(version)/\(name)")!
    }

    static func check(currentVersion: String, currentBuild: Int) async throws -> Available? {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.httpShouldSetCookies = false
        configuration.timeoutIntervalForRequest = 15
        configuration.timeoutIntervalForResource = 40
        let session = URLSession(configuration: configuration)
        defer { session.finishTasksAndInvalidate() }
        func get(_ url: URL) async throws -> Data {
            var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData)
            request.setValue("Wuwa-Tappo-mac/\(currentVersion)", forHTTPHeaderField: "User-Agent")
            let (data, response) = try await session.data(for: request)
            guard (response as? HTTPURLResponse)?.statusCode == 200, response.url?.scheme == "https" else { throw CheckError.unexpectedResponse }
            return data
        }
        let data = try await get(URL(string: "https://api.github.com/repos/\(repository)/releases/latest")!)
        return try await evaluate(data, currentVersion: currentVersion, currentBuild: currentBuild, fetch: get)
    }

    static func evaluate(_ data: Data, currentVersion: String, currentBuild: Int,
                         fetch: (URL) async throws -> Data) async throws -> Available? {
        let release = try JSONDecoder().decode(Release.self, from: data)
        let version = String(release.tag_name.dropFirst())
        guard !release.draft, !release.prerelease, release.tag_name.hasPrefix("v"),
              let latest = versionComponents(version), let installed = versionComponents(currentVersion), currentBuild > 0
        else { throw CheckError.invalidRelease }
        if latest.lexicographicallyPrecedes(installed) { return nil }
        func asset(_ name: String, limit: Int) throws -> Asset {
            let matches = release.assets.filter { $0.name == name }
            guard matches.count == 1, let file = matches.first, file.state == "uploaded", (1...limit).contains(file.size),
                  file.digest?.range(of: "^sha256:[a-f0-9]{64}$", options: .regularExpression) != nil else { throw CheckError.missingPackage }
            return file
        }
        let archive = try asset("Wuwa-Tappo-mac-\(version)-arm64.zip", limit: 1024 * 1024 * 1024)
        let manifest = try asset("RELEASE-MANIFEST.json", limit: 1024 * 1024)
        let bytes = try await fetch(download(version, manifest.name))
        try manifest.verify(bytes)
        let info = try JSONDecoder().decode(Manifest.self, from: bytes)
        let packages = info.packages.filter { $0.variant == "standard" }
        guard info.version == version, info.macosBuild > 0, packages.count == 1, let package = packages.first,
              package.name == archive.name, package.size == archive.size, "sha256:" + package.sha256 == archive.digest
        else { throw CheckError.invalidRelease }
        if latest == installed && info.macosBuild <= currentBuild { return nil }
        return Available(version: version, build: info.macosBuild,
                         page: URL(string: "https://github.com/\(repository)/releases/tag/v\(version)")!, package: archive)
    }

    private static func versionComponents(_ version: String) -> [Int]? {
        let parts = version.split(separator: ".", omittingEmptySubsequences: false)
        guard parts.count == 3, parts.allSatisfy({
            !$0.isEmpty && ($0.count == 1 || $0.first != "0") && $0.utf8.allSatisfy { (48...57).contains($0) }
        }) else { return nil }
        let numbers = parts.compactMap { Int($0) }
        return numbers.count == 3 ? numbers : nil
    }
}
