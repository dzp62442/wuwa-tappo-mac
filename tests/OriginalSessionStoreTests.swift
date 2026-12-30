import Foundation

@main struct SessionStoreTests {
    static func main() throws {
        let log = redactOriginalLog(#"Authorization: Bearer secret123 token=abc&rm=123 {"accessToken":"hidden", "cuid":"account"} mobile=13800000000"#)
        precondition(!log.contains("secret123") && !log.contains("abc") && !log.contains("hidden") && !log.contains("account") && !log.contains("13800000000"))
        precondition(log.contains("rm=123"))
        let devices = redactOriginalLog(#"{"device_name":"Fixture Personal Mac", "deviceId":"local123"}"#)
        precondition(!devices.contains("Personal Mac") && !devices.contains("local123"))
        let service = "io.lliooly.wuwa-tappo.session-test.\(UUID().uuidString)"
        let defaults = UserDefaults(suiteName: service)!
        defer { defaults.removePersistentDomain(forName: service) }
        precondition(!DeviceMigration(restored: false, defaults: defaults).eligible)
        let migration = DeviceMigration(restored: true, defaults: defaults)
        precondition(migration.begin("main") && !migration.begin("panel"))
        migration.finish("panel", success: true)
        precondition(!migration.begin("panel"))
        defaults.set("fixture", forKey: "loginDeviceID")
        migration.finish("main", success: false)
        let retry = DeviceMigration(restored: true, defaults: defaults)
        precondition(retry.begin("panel"))
        retry.finish("panel", success: true)
        precondition(!retry.begin("main") && !DeviceMigration(restored: true, defaults: defaults).eligible)
        migration.reset()
        precondition(!migration.begin("main"))
        let store = OriginalSessionStore(service: service)
        defer { try? store.clear() }
        precondition(store.snapshot().isEmpty)
        try store.set(name: "infoToken", value: "isolated-test-token", days: 7)
        try store.set(name: "lastLoginTime", value: "123", days: 7)
        try store.set(name: "deviceSleeping", value: "1", days: 1)
        let restored = OriginalSessionStore(service: service)
        precondition(restored.snapshot()["infoToken"]?["value"] as? String == "isolated-test-token")
        precondition(restored.snapshot()["lastLoginTime"]?["value"] as? String == "123")
        precondition(restored.snapshot()["deviceSleeping"]?["value"] as? String == "1")
        try store.set(name: "deviceSleeping", value: "", days: -1)
        precondition(OriginalSessionStore(service: service).snapshot()["deviceSleeping"] == nil)
        let absoluteExpiry = Date().timeIntervalSince1970 * 1000 + 3_600_000
        try store.set(name: "infoToken", value: "renewed-token", days: 1.0 / 24, expiresAt: absoluteExpiry)
        precondition(OriginalSessionStore(service: service).snapshot()["infoToken"]?["expires"] as? Double == absoluteExpiry)
        do { try store.set(name: "infoToken", value: "invalid", days: 1, expiresAt: .infinity); fatalError("Infinite expiry accepted") } catch {}
        do { try store.set(name: "infoToken", value: "invalid", days: 1, expiresAt: absoluteExpiry + 4000 * 86_400_000); fatalError("Unbounded expiry accepted") } catch {}
        try store.set(name: "infoToken", value: "", days: -1)
        precondition(OriginalSessionStore(service: service).snapshot()["infoToken"] == nil)
        do { try store.set(name: "unsupported", value: "value", days: 7); fatalError("Unknown key accepted") } catch {}
        try store.clear()
        try store.clear()
        precondition(store.snapshot().isEmpty)
        precondition(OriginalSessionStore(service: service).snapshot().isEmpty)
        print("PASS: log redaction; isolated Keychain session persistence, restore, clear and key restrictions")
    }
}
