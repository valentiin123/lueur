import Darwin
import Foundation

/// Splits the CPU side of a frame and keeps the parts of the worst ones.
/// Nothing is allocated while drawing.
struct CpuProbe {
    /// One `draw(in:)`, milliseconds.
    struct Parts {
        var gpuWait = 0.0, screenWait = 0.0, core = 0.0, targets = 0.0, ground = 0.0
        var grass = 0.0, scaler = 0.0, encode = 0.0, total = 0.0, thread = 0.0

        mutating func add(_ o: Parts) {
            gpuWait += o.gpuWait; screenWait += o.screenWait; core += o.core
            targets += o.targets; ground += o.ground; grass += o.grass
            scaler += o.scaler; encode += o.encode; total += o.total; thread += o.thread
        }

        func text(dividedBy n: Double) -> String {
            String(format: "attente GPU %.2f · attente écran %.2f · cœur %.2f · cibles %.2f · sol %.2f · herbe %.2f · MetalFX %.2f · encodage %.2f · total draw %.2f (processeur du fil %.2f)",
                   gpuWait / n, screenWait / n, core / n, targets / n, ground / n,
                   grass / n, scaler / n, encode / n, total / n, thread / n)
        }
    }

    private struct Worst {
        var parts = Parts()
        var ms = 0.0, at = 0.0
    }

    /// The frame drawn last, not yet matched with its interval.
    private var last: Parts?
    private var latest = Parts()
    private var sum = Parts()
    private var count = 0
    private var startup = Worst(), play = Worst()

    /// Processor time this thread has used, milliseconds.
    static func threadMs() -> Double { Double(clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID)) / 1e6 }

    /// `ms` lasted from the previous `draw` to this one: it belongs to the
    /// frame kept by the previous call of `keep` (as in core/src/trial.rs).
    mutating func interval(_ ms: Double, at: Double, hidden: Bool) {
        guard let parts = last, !hidden else { return }
        sum.add(parts)
        count += 1
        let frame = Worst(parts: parts, ms: ms, at: at)
        if at < 10 {
            if ms > startup.ms { startup = frame }
        } else if ms > play.ms {
            play = frame
        }
    }

    mutating func keep(_ parts: Parts) {
        last = parts
        latest = parts
    }

    /// After a button: the next figures describe the new setting only.
    mutating func reset() { self = CpuProbe() }

    var live: String { "CPU (ms) : " + latest.text(dividedBy: 1) }

    var report: String {
        var out = "CPU par image, moyenne (ms) : " + sum.text(dividedBy: Double(max(count, 1)))
        for (name, w) in [("au démarrage", startup), ("en jeu", play)] where w.ms > 0 {
            out += String(format: "\nCPU de la pire %@ (%.1f ms à %.1f s, hors draw %.1f) : ",
                          name, w.ms, w.at, max(w.ms - w.parts.total, 0)) + w.parts.text(dividedBy: 1)
        }
        return out
    }
}
