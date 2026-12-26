import Foundation

@MainActor
enum DiagnosticLog {
    @discardableResult
    static func append(_ messages: [String]) -> [String] {
        let defaults = UserDefaults.standard
        let key = "SSDProbe.debugLines"
        let lines = messages.map { message in
            let timestamp = Date.now.formatted(date: .omitted, time: .standard)
            let line = "[\(timestamp)] \(message)"
            print("[SSDProbe] \(line)")
            return line
        }
        let recent = Array(((defaults.stringArray(forKey: key) ?? []) + lines).suffix(80))
        defaults.set(recent, forKey: key)
        return recent
    }
}
