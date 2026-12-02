import Foundation

/// A running app can be moved or renamed without restarting its WebViews.
/// Keep a bookmark so subsequent wuwa:// requests follow the same directory.
final class OriginalResourceDirectory {
    private var location: URL
    private var bookmark: Data?

    init(url: URL) {
        location = url.standardizedFileURL.resolvingSymlinksInPath()
        bookmark = try? location.bookmarkData(options: [.minimalBookmark, .withoutImplicitSecurityScope],
                                             includingResourceValuesForKeys: nil, relativeTo: nil)
    }

    var url: URL {
        if FileManager.default.fileExists(atPath: location.path) { return location }
        guard let bookmark else { return location }
        var stale = false
        guard let resolved = try? URL(resolvingBookmarkData: bookmark, options: [.withoutUI, .withoutMounting],
                                      relativeTo: nil, bookmarkDataIsStale: &stale),
              FileManager.default.fileExists(atPath: resolved.path) else { return location }
        location = resolved.standardizedFileURL.resolvingSymlinksInPath()
        if stale {
            self.bookmark = try? location.bookmarkData(options: [.minimalBookmark, .withoutImplicitSecurityScope],
                                                      includingResourceValuesForKeys: nil, relativeTo: nil)
        }
        return location
    }
}
