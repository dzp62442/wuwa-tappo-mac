import Foundation

@main struct OfflineAtlasStoreTests {
    static func main() throws {
        let suite = "io.lliooly.wuwa.offline-tests." + UUID().uuidString
        let defaults = UserDefaults(suiteName: suite)!
        defer { defaults.removePersistentDomain(forName: suite) }
        let catalog = URL(fileURLWithPath: CommandLine.arguments[1])
        let store = try OfflineAtlasStore(catalog: catalog, defaults: defaults)
        let bag = store.bag()
        precondition(bag.count == 940 && Set(bag.map { $0["asset_id"] as! Int }).count == 940)
        let characters = bag.filter { $0["asset_type"] as? String == "character_skin" }
        let accessory = bag.first { $0["asset_type"] as? String == "accessory" && $0["role_id"] as? String == "0" }!
        let emotes = bag.filter { $0["asset_type"] as? String == "emote" && $0["role_id"] as? String == "0" }
        let appearance: [String: Any] = ["character_asset_id": characters.last!["asset_id"]!,
                                       "accessory_asset_id": accessory["asset_id"]!,
                                       "emote_asset_ids": emotes.prefix(5).map { $0["asset_id"]! }]
        _ = try store.request("appearance", values: appearance)
        _ = try store.request("favorite", values: ["asset_id": characters.last!["asset_id"]!, "enabled": true])
        for _ in 0..<10 { _ = try store.request("create-preset", values: appearance) }
        func rejects(_ action: String, _ values: [String: Any]) {
            do { _ = try store.request(action, values: values); preconditionFailure("Accepted invalid action: \(action)") }
            catch { }
        }
        rejects("create-preset", appearance)
        rejects("appearance", ["character_asset_id": accessory["asset_id"]!])
        rejects("appearance", ["character_asset_id": true])
        rejects("appearance", ["emote_asset_ids": emotes.prefix(6).map { $0["asset_id"]! }])
        rejects("appearance", ["emote_asset_ids": [emotes[0]["asset_id"]!, emotes[0]["asset_id"]!]])
        rejects("favorite", ["asset_id": -1, "enabled": true])
        let firstPresetID = store.presets()[0]["preset_id"]!
        var updated = appearance
        updated["preset_id"] = firstPresetID
        updated["emote_asset_ids"] = [Int]()
        _ = try store.request("update-preset", values: updated)
        precondition(store.presets().count == 10)
        precondition((store.presets()[0]["emotes"] as! [[String: Any]]).isEmpty)
        updated["emote_asset_ids"] = emotes.prefix(2).map { $0["asset_id"]! }
        _ = try store.request("update-preset", values: updated)
        precondition((store.presets()[0]["emotes"] as! [[String: Any]]).count == 2)
        rejects("update-preset", ["preset_id": 99999])
        rejects("delete-preset", ["preset_id": 99999])
        rejects("online", [:])
        let restored = try OfflineAtlasStore(catalog: catalog, defaults: defaults)
        precondition((restored.user()["character"] as! [String: Any])["id"] as! Int == characters.last!["asset_id"] as! Int)
        precondition(restored.presets().count == 10)
        precondition(restored.bag().first { $0["asset_id"] as? Int == characters.last!["asset_id"] as? Int }!["is_collect"] as! Int == 1)
        _ = try restored.request("delete-preset", values: ["preset_id": restored.presets()[0]["preset_id"]!])
        precondition(restored.presets().count == 9)
        // A role change must drop exclusive items, while universal items survive.
        if let exclusive = bag.first(where: { $0["asset_type"] as? String == "emote" && $0["role_id"] as? String != "0" }),
           let owner = characters.first(where: { $0["role_id"] as? String == exclusive["role_id"] as? String }),
           let other = characters.first(where: { $0["role_id"] as? String != exclusive["role_id"] as? String }) {
            _ = try restored.request("appearance", values: ["character_asset_id": owner["asset_id"]!, "emote_asset_ids": [exclusive["asset_id"]!]])
            precondition((restored.user()["emote"] as! [[String: Any]]).count == 1)
            _ = try restored.request("appearance", values: ["character_asset_id": other["asset_id"]!])
            precondition((restored.user()["emote"] as! [[String: Any]]).isEmpty)
        }
        for (previous, current) in [(1605, 3223), (1606, 3224)] {
            var legacy = appearance
            legacy["accessory_asset_id"] = previous
            legacy["preset_id"] = 1
            var saved = legacy
            saved["version"] = 1
            saved["favorites"] = [previous]
            saved["presets"] = [legacy]
            defaults.set(saved, forKey: "offlineFullAtlasV1")
            let migrated = try OfflineAtlasStore(catalog: catalog, defaults: defaults)
            precondition(migrated.recoveryMessage.isEmpty)
            precondition((migrated.user()["accessory"] as? [String: Any])?["id"] as? Int == current)
            precondition(migrated.presets().first?["accessory_asset_id"] as? Int == current)
            precondition(migrated.bag().first { $0["asset_id"] as? Int == current }?["is_collect"] as? Int == 1)
        }
        defaults.set(["version": 1, "character_asset_id": -1], forKey: "offlineFullAtlasV1")
        let recovered = try OfflineAtlasStore(catalog: catalog, defaults: defaults)
        precondition(!recovered.recoveryMessage.isEmpty && recovered.presets().isEmpty)
        print("PASS: 940 mapped items, appearance validation, role restrictions, limits, favorites, presets, persistence and corrupt-state recovery")
    }
}
