import Foundation
import Security

extension ReleaseUpdate {
    final class Installation {
        private let destination: URL
        private let directory: URL
        private let candidate: URL
        private let originalID: AnyHashable
        private var preserve = false

        private static func identity(_ app: URL) throws -> AnyHashable {
            let values = try app.resourceValues(forKeys: [.isSymbolicLinkKey, .fileResourceIdentifierKey])
            guard values.isSymbolicLink == false, let id = values.fileResourceIdentifier as? AnyHashable else { throw CheckError.invalidApplication }
            return id
        }

        private static func validate(_ app: URL, version: String, build: Int) throws -> String? {
            let plist = app.appendingPathComponent("Contents/Info.plist")
            guard let info = try PropertyListSerialization.propertyList(from: Data(contentsOf: plist), format: nil) as? [String: Any],
                  info["CFBundleIdentifier"] as? String == "io.lliooly.wuwa-tappo.mac",
                  info["CFBundleExecutable"] as? String == "WuwaTappo",
                  info["WuwaDistributionVariant"] as? String == "standard",
                  info["CFBundleShortVersionString"] as? String == version,
                  info["CFBundleVersion"] as? String == String(build),
                  FileManager.default.isExecutableFile(atPath: app.appendingPathComponent("Contents/MacOS/WuwaTappo").path)
            else { throw CheckError.invalidApplication }
            var code: SecStaticCode?
            var signing: CFDictionary?
            guard SecStaticCodeCreateWithPath(app as CFURL, [], &code) == errSecSuccess, let code,
                  SecStaticCodeCheckValidity(code, SecCSFlags(rawValue: kSecCSStrictValidate | kSecCSCheckAllArchitectures), nil) == errSecSuccess,
                  SecCodeCopySigningInformation(code, SecCSFlags(rawValue: kSecCSSigningInformation), &signing) == errSecSuccess,
                  let details = signing as? [String: Any], details[kSecCodeInfoIdentifier as String] as? String == "io.lliooly.wuwa-tappo.mac"
            else { throw CheckError.invalidApplication }
            return details[kSecCodeInfoTeamIdentifier as String] as? String
        }

        init(update: Available, destination: URL, version: String, build: Int, archive: URL) throws {
            self.destination = destination
            originalID = try Self.identity(destination)
            let team = try Self.validate(destination, version: version, build: build)
            try update.package.verify(Data(contentsOf: archive, options: .mappedIfSafe))
            try Task.checkCancellation()
            let fm = FileManager.default
            directory = try fm.url(for: .itemReplacementDirectory, in: .userDomainMask, appropriateFor: destination, create: true)
            candidate = directory.appendingPathComponent("Wuwa Tappo.app")
            do {
                let process = Process()
                process.executableURL = URL(fileURLWithPath: "/usr/bin/ditto")
                process.arguments = ["-x", "-k", archive.path, directory.path]
                try process.run()
                process.waitUntilExit()
                try Task.checkCancellation()
                guard process.terminationStatus == 0, try Self.identity(candidate) != originalID else { throw CheckError.invalidApplication }
                let newTeam = try Self.validate(candidate, version: update.version, build: update.build)
                if let team, team != newTeam { throw CheckError.invalidApplication }
            } catch {
                try? fm.removeItem(at: directory)
                throw error
            }
        }

        deinit { if !preserve { try? FileManager.default.removeItem(at: directory) } }

        // Called only after the original frontend has flushed its pending writes.
        func install(archiveOld: (URL) throws -> Void = { try FileManager.default.trashItem(at: $0, resultingItemURL: nil) },
                     launch: (URL) throws -> Void) throws {
            guard try Self.identity(URL(fileURLWithPath: destination.path)) == originalID else { throw CheckError.replacementFailed }
            func swap() -> Bool { renamex_np(candidate.path, destination.path, UInt32(RENAME_SWAP)) == 0 }
            guard swap() else { throw CheckError.replacementFailed }
            preserve = true
            do {
                try launch(destination)
            } catch {
                guard swap() else { throw CheckError.rollbackFailed }
                preserve = false
                throw error
            }
            // Keep the previous application recoverable even after a successful launch.
            guard (try? archiveOld(candidate)) != nil else { return }
            preserve = false
        }
    }

    private final class DownloadMonitor: NSObject, URLSessionTaskDelegate {
        let report: @MainActor @Sendable (Int) -> Void
        let size: Int

        init(size: Int, report: @escaping @MainActor @Sendable (Int) -> Void) {
            self.size = size
            self.report = report
        }

        func urlSession(_ session: URLSession, didCreateTask task: URLSessionTask) {
            Task { @MainActor in
                while task.state == .running || task.state == .suspended {
                    let bytes = Int(task.countOfBytesReceived)
                    if bytes > size { task.cancel(); return }
                    report(bytes * 100 / size)
                    try? await Task.sleep(nanoseconds: 250_000_000)
                }
            }
        }
    }

    static func prepare(_ update: Available, destination: URL, version: String, build: Int,
                        progress: @escaping @MainActor @Sendable (Int) -> Void = { _ in }) async throws -> Installation {
        let config = URLSessionConfiguration.ephemeral
        config.httpShouldSetCookies = false
        config.timeoutIntervalForRequest = 45
        config.timeoutIntervalForResource = 1800
        let monitor = DownloadMonitor(size: update.package.size, report: progress)
        let session = URLSession(configuration: config, delegate: monitor, delegateQueue: nil)
        defer { session.invalidateAndCancel() }
        let (archive, response) = try await session.download(from: update.downloadURL)
        defer { try? FileManager.default.removeItem(at: archive) }
        guard (response as? HTTPURLResponse)?.statusCode == 200, response.url?.scheme == "https",
              try archive.resourceValues(forKeys: [.fileSizeKey]).fileSize == update.package.size else { throw CheckError.unexpectedResponse }
        await progress(100)
        try Task.checkCancellation()
        return try Installation(update: update, destination: destination, version: version, build: build, archive: archive)
    }
}
