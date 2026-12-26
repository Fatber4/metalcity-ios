import Dispatch
import Foundation

enum XboxClockDiagnostic {
    private typealias Version = @convention(c) () -> UInt32
    private typealias Run = @convention(c) (MetalCityXboxClockNow?, UnsafeMutablePointer<MetalCityXboxClockReport>?) -> Int32

    static func run() -> [String] {
        EmbeddedARM64Library.measure { lines in
            var ran = false
            defer {
                if !ran { lines.append("Named system import checks: NOT RUN") }
            }
            EmbeddedARM64Library.withLibrary(
                path: "Frameworks/MetalCityXboxClock.framework/MetalCityXboxClock",
                missing: "Package the Xbox clock framework before signing.",
                lines: &lines
            ) { library, log in
                guard let version = EmbeddedARM64Library.symbol("metalcity_xbox_clock_version", in: library, lines: &log),
                      let entry = EmbeddedARM64Library.symbol("metalcity_xbox_clock_run", in: library, lines: &log)
                else { return }
                let abi = unsafeBitCast(version, to: Version.self)()
                log.append("Clock framework ABI: \(abi == 1 ? "PASS" : "FAIL"), version \(abi)")
                guard abi == 1 else { return }
                var report = MetalCityXboxClockReport()
                let now: MetalCityXboxClockNow = { DispatchTime.now().uptimeNanoseconds }
                let start = ContinuousClock.now
                let status = unsafeBitCast(entry, to: Run.self)(now, &report)
                ran = true
                let ok = status == 0 && report.guestResult == 0 && report.calls == 7
                log.append("Kernel32.dll named import dispatch: \(ok ? "PASS" : "FAIL"), \(report.calls)/7 calls")
                let frequency = report.calls < 1 ? "NOT RUN" : (report.frequency == 1_000_000_000 ? "PASS" : "FAIL")
                let counter = report.calls < 3 ? "NOT RUN" : (report.counterFirst <= report.counterLast ? "PASS" : "FAIL")
                let ticks = report.calls < 5 ? "NOT RUN" : (report.tickFirst <= report.tickLast ? "PASS" : "FAIL")
                log.append("QueryPerformanceFrequency: \(frequency), expected 1000000000, actual \(report.frequency) Hz")
                log.append("QueryPerformanceCounter: \(counter), expected nondecreasing, actual \(report.counterFirst) → \(report.counterLast)")
                log.append("GetTickCount64: \(ticks), expected nondecreasing, actual \(report.tickFirst) → \(report.tickLast) ms")
                log.append("Rejected guest destinations: \(report.rejectedPointers)/2, unknown import tokens: \(report.rejectedImports)/1")
                log.append("Guest allocation and handle cleanup: NOT RUN, clock calls acquire neither resource")
                log.append("Guest result: \(report.guestResult), runtime status \(status)")
                log.append("Guest execution elapsed: \(EmbeddedARM64Library.elapsed(since: start))")
            }
        }
    }
}
