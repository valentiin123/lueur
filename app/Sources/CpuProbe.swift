import Darwin
import Foundation

/// The last six frames, milliseconds after each was sent. Main thread only.
struct FrameHistory {
    private struct Frame {
        var number = 0
        var done: Double?, gpu = 0.0, shown: Double?
    }
    private var frames = [Frame](repeating: Frame(), count: 6)

    mutating func sent(_ n: Int) { frames[n % frames.count] = Frame(number: n) }

    mutating func done(_ n: Int, after ms: Double, gpu: Double) {
        let k = n % frames.count
        guard frames[k].number == n else { return }
        (frames[k].done, frames[k].gpu) = (ms, gpu)
    }

    /// `ms` below zero: the drawable never reached the screen.
    mutating func shown(_ n: Int, after ms: Double) {
        let k = n % frames.count
        if frames[k].number == n { frames[k].shown = ms }
    }

    /// Oldest first; "?" is a report that has not arrived.
    var text: String {
        let list = frames.filter { $0.number > 0 }.sorted { $0.number < $1.number }.map { f -> String in
            let done = f.done.map { String(format: "%.0f (%.1f)", $0, f.gpu) } ?? "?"
            let shown = f.shown.map { $0 < 0 ? "jamais" : String(format: "%.0f", $0) } ?? "?"
            return done + "/" + shown
        }
        return "\n  images (fin GPU (durée)/affichage) : " + list.joined(separator: " · ")
    }
}

/// Splits the CPU side of a frame and keeps the parts of the worst ones.
/// Nothing is allocated while drawing.
struct CpuProbe {
    /// One `draw(in:)`, milliseconds.
    struct Parts {
        var gpuWait = 0.0, screenWait = 0.0, core = 0.0, targets = 0.0, ground = 0.0
        var grass = 0.0, scaler = 0.0, encode = 0.0, total = 0.0, thread = 0.0
        /// Refresh of the panel, inside `total`.
        var panel = 0.0
        /// Terrain nodes meshed and grass cells taken in by this frame.
        var nodes = 0, sown = 0

        mutating func add(_ o: Parts) {
            gpuWait += o.gpuWait; screenWait += o.screenWait; core += o.core
            targets += o.targets; ground += o.ground; grass += o.grass
            scaler += o.scaler; encode += o.encode; total += o.total; thread += o.thread
            panel += o.panel; nodes += o.nodes; sown += o.sown
        }

        func text(dividedBy n: Double) -> String {
            String(format: "attente GPU %.2f · attente écran %.2f · cœur %.2f · cibles %.2f · sol %.2f · herbe %.2f · MetalFX %.2f · encodage %.2f · panneau %.2f · total draw %.2f (processeur du fil %.2f) · tuiles %.2f · cellules d'herbe %.2f",
                   gpuWait / n, screenWait / n, core / n, targets / n, ground / n,
                   grass / n, scaler / n, encode / n, panel / n, total / n, thread / n,
                   Double(nodes) / n, Double(sown) / n)
        }
    }

    /// What happened between two frames, or in the one just drawn.
    struct Events: OptionSet {
        let rawValue: Int
        static let reset = Events(rawValue: 1), targets = Events(rawValue: 2), button = Events(rawValue: 4)
        static let runEnd = Events(rawValue: 8), rate = Events(rawValue: 16), heat = Events(rawValue: 32)
        static let memory = Events(rawValue: 64), screenshot = Events(rawValue: 128)

        private static let names = ["remise à zéro", "cibles refaites", "bouton", "fin de mesure",
                                    "cadence changée", "chaleur changée", "alerte mémoire", "capture d'écran"]
        static var count: Int { names.count }
        var text: String {
            let out = Self.names.indices.filter { rawValue & (1 << $0) != 0 }.map { Self.names[$0] }
            return out.isEmpty ? "aucun" : out.joined(separator: ", ")
        }
    }

    /// Counters of the whole process: a reading, or the difference of two.
    struct System {
        var cpu = 0.0
        var faults: Int32 = 0, pageins: Int32 = 0, switches: Int32 = 0

        static func now() -> System {
            var out = System()
            out.cpu = Double(clock_gettime_nsec_np(CLOCK_PROCESS_CPUTIME_ID)) / 1e6
            var info = task_events_info_data_t()
            var count = mach_msg_type_number_t(MemoryLayout<task_events_info_data_t>.size / MemoryLayout<natural_t>.size)
            let result = withUnsafeMutablePointer(to: &info) {
                $0.withMemoryRebound(to: integer_t.self, capacity: Int(count)) {
                    task_info(mach_task_self_, task_flavor_t(TASK_EVENTS_INFO), $0, &count)
                }
            }
            if result == KERN_SUCCESS {
                (out.faults, out.pageins, out.switches) = (info.faults, info.pageins, info.csw)
            }
            return out
        }

        func since(_ o: System) -> System {
            System(cpu: cpu - o.cpu, faults: faults &- o.faults, pageins: pageins &- o.pageins,
                   switches: switches &- o.switches)
        }

        var text: String {
            String(format: "processeur du processus %.1f ms · défauts %d · lectures disque %d · changements de contexte %d",
                   cpu, faults, pageins, switches)
        }
    }

    private struct Worst {
        var parts = Parts()
        var system = System()
        var events = Events()
        var context = ""
        var ms = 0.0, at = 0.0

        // Causes first: the end of a long line has been cut off a screenshot.
        var text: String {
            "événements : " + events.text + " · " + context
                + "\n  " + parts.text(dividedBy: 1) + "\n  " + system.text
        }
    }

    /// Frames longer than this are written to the journal, a hundred at most.
    private static let slowMs = 50.0
    private var logged = 0
    private var before: System?

    /// The frame drawn last, not yet matched with its interval.
    private var last: Parts?
    private var latest = Parts()
    private var sum = Parts()
    private var count = 0
    private var startup = Worst(), play = Worst()
    /// When each event last happened, seconds since the first frame: a stall
    /// may follow its cause by a few frames. Allocated once.
    private var seen = [Double](repeating: -.infinity, count: Events.count)

    private mutating func note(_ events: Events, at: Double) {
        guard !events.isEmpty else { return }
        for k in seen.indices where events.rawValue & (1 << k) != 0 { seen[k] = at }
    }

    /// Events of the two seconds before `at`, with their age.
    private func recent(_ at: Double) -> String {
        let out = seen.indices.filter { at - seen[$0] <= 2 }.map {
            String(format: "%@ il y a %.2f s", Events(rawValue: 1 << $0).text, at - seen[$0])
        }
        return "2 s avant : " + (out.isEmpty ? "rien" : out.joined(separator: ", "))
    }

    /// Processor time this thread has used, milliseconds.
    static func threadMs() -> Double { Double(clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID)) / 1e6 }

    /// `ms` lasted from the previous `draw` to this one: it belongs to the
    /// frame kept by the previous call of `keep` (as in core/src/trial.rs).
    /// `system` is read at every `draw`, `events` are those since the last one.
    /// Returns the journal line of a slow frame.
    /// `context` (run, cadence) is only built for a frame that is kept.
    mutating func interval(_ ms: Double, at: Double, hidden: Bool, system now: System, events: Events,
                           context: () -> String) -> String? {
        // Recorded even on a frame left out of the figures.
        note(events, at: at)
        let system = before.map { now.since($0) } ?? System()
        before = now
        guard let parts = last, !hidden else { return nil }
        sum.add(parts)
        count += 1
        let worst = ms > (at < 10 ? startup.ms : play.ms)
        let slow = ms > Self.slowMs && logged < 100
        guard worst || slow else { return nil }
        let frame = Worst(parts: parts, system: system, events: events,
                          context: recent(at) + " · " + context(), ms: ms, at: at)
        if worst {
            if at < 10 { startup = frame } else { play = frame }
        }
        guard slow else { return nil }
        logged += 1
        return String(format: "à-coup %.1f ms à %.1f s : ", ms, at) + frame.text
    }

    /// A `draw` with no interval to judge: the counters restart from it. `ms`
    /// is positive for a stall too long to be a frame, returned as a line with
    /// the parts of the frame drawn before it.
    mutating func gap(_ ms: Double, at: Double, system now: System, events: Events,
                      context: () -> String) -> String? {
        note(events, at: at)
        let system = before.map { now.since($0) } ?? System()
        before = now
        guard ms > 0 else { return nil }
        let frame = Worst(parts: last ?? Parts(), system: system, events: events,
                          context: recent(at) + " · " + context(), ms: ms, at: at)
        return String(format: "intervalle de %.0f ms hors arrière-plan à %.1f s, non compté : ", ms, at) + frame.text
    }

    mutating func keep(_ parts: Parts) {
        last = parts
        latest = parts
    }

    /// After a button: the next averages describe the new setting only. The
    /// worst frames stay, like those of the core, which cover the whole session.
    mutating func reset() { (sum, count) = (Parts(), 0) }

    var live: String { "CPU (ms) : " + latest.text(dividedBy: 1) }

    var report: String {
        var out = "CPU par image, moyenne (ms) : " + sum.text(dividedBy: Double(max(count, 1)))
        for (name, w) in [("au démarrage", startup), ("en jeu", play)] where w.ms > 0 {
            out += String(format: "\nCPU de la pire %@ (%.1f ms à %.1f s, hors draw %.1f) : ",
                          name, w.ms, w.at, max(w.ms - w.parts.total, 0)) + w.text
        }
        return out
    }
}
