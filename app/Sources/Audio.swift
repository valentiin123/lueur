import AVFoundation
import CNoolumeCore

/// Plays what the core says should be heard (core/src/sound.rs). Built off the
/// main thread after the first picture.
///
/// Threads: everything that may take long (engine start and stop, session,
/// starting loops) runs on `control`; `update` runs on the main thread. Both
/// hold `lock`; `update` only tries it, so a frame never waits for the audio
/// hardware (it skips the sound of that frame instead).
///
/// Cost: 4 zone themes and 4 ambiences streamed from AAC (never decoded whole:
/// that would be 107 MB), the themes always running together, only their levels
/// following the place; the effects held as PCM, 8 voices. Per frame: one call
/// to the core and a few volume ramps; nothing is allocated unless a sound
/// starts or the music starts and stops; while another app plays, the four music
/// streams are stopped. Session `.ambient`: the silent switch mutes the game and the
/// player's own music keeps playing (ours then steps aside).
///
/// Files missing from the bundle are skipped: the game runs without them.
final class Audio: NSObject {
    /// Loop lengths and margin, see scripts/audio/compose.py and process.py.
    private static let musicFrames: AVAudioFrameCount = 3_072_000
    private static let ambienceFrames: AVAudioFrameCount = 576_000
    private static let pad: AVAudioFramePosition = 8192

    private let engine = AVAudioEngine()
    private let space = AVAudioEnvironmentNode()
    private var music: [(node: AVAudioPlayerNode, file: AVAudioFile, stem: Int)] = []
    private var ambience: [(node: AVAudioPlayerNode, file: AVAudioFile, kind: Int)] = []
    private var voices: [AVAudioPlayerNode] = []
    private var nextVoice = 0
    private var effects: [[AVAudioPCMBuffer]] = []
    private var lastTake: [Int] = []
    private var musicLevel: [Float] = [0, 0, 0, 0]
    private var ambienceLevel: [Float] = [0, 0, 0, 0]
    private let lock = NSLock()
    private let control = DispatchQueue(label: "noolume.audio", qos: .userInitiated)
    // All guarded by `lock`.
    private var generation = 0
    private var ambienceGeneration = 0
    private var enabled = false
    private var active = false
    private var otherAudio = false
    /// Ambiences and voices scheduled; false after anything that lost them.
    private var ready = false
    private var musicOn = false
    private var musicWanted = false
    private var musicAsked = false

    /// Effect banks, in the order of `bank(for:)`.
    private static let banks = ["step_grass", "step_stone", "step_wood", "step_sand", "step_water",
                                "splash", "door_open", "door_close", "vox_surprise", "vox_content",
                                "owl", "frog", "bird"]

    private static func url(_ name: String, in bundle: Bundle) -> URL? {
        bundle.url(forResource: name, withExtension: "m4a", subdirectory: "audio")
    }

    private static func read(_ url: URL, from: AVAudioFramePosition, count: AVAudioFrameCount?) -> AVAudioPCMBuffer? {
        guard let file = try? AVAudioFile(forReading: url) else { return nil }
        let frames = count ?? AVAudioFrameCount(file.length)
        guard file.length >= from + AVAudioFramePosition(frames),
              let buffer = AVAudioPCMBuffer(pcmFormat: file.processingFormat, frameCapacity: frames) else { return nil }
        file.framePosition = from
        do { try file.read(into: buffer, frameCount: frames) } catch { return nil }
        return buffer
    }

    /// Nil when no file is in the bundle. Silent until `setEnabled(true)` and `resume()`.
    init?(files: Bundle) {
        super.init()
        let session = AVAudioSession.sharedInstance()
        try? session.setCategory(.ambient)
        guard let mono = AVAudioFormat(standardFormatWithSampleRate: 32000, channels: 1) else { return nil }

        engine.attach(space)
        engine.connect(space, to: engine.mainMixerNode, format: nil)
        let fade = space.distanceAttenuationParameters
        fade.distanceAttenuationModel = .inverse
        fade.referenceDistance = 2.5
        fade.maximumDistance = 30
        fade.rolloffFactor = 1

        for (stem, name) in ["village", "forest", "water", "night"].enumerated() {
            guard let url = Self.url("mus_" + name, in: files), let file = try? AVAudioFile(forReading: url),
                  file.length >= Self.pad + AVAudioFramePosition(Self.musicFrames) else { continue }
            let node = AVAudioPlayerNode()
            engine.attach(node)
            engine.connect(node, to: engine.mainMixerNode, format: file.processingFormat)
            node.volume = 0
            music.append((node, file, stem))
        }
        // Wind and crickets surround; the stream and the fire have a place.
        for (kind, name) in ["wind", "stream", "fire", "crickets"].enumerated() {
            guard let url = Self.url("amb_" + name, in: files),
                  let file = try? AVAudioFile(forReading: url), file.processingFormat.sampleRate == 32000,
                  file.length >= Self.pad + AVAudioFramePosition(Self.ambienceFrames) else { continue }
            let node = AVAudioPlayerNode()
            engine.attach(node)
            let placed = kind == 1 || kind == 2
            engine.connect(node, to: placed ? space : engine.mainMixerNode, format: file.processingFormat)
            if placed { node.renderingAlgorithm = .equalPowerPanning }
            node.volume = 0
            ambience.append((node, file, kind))
        }
        for name in Self.banks {
            var takes: [AVAudioPCMBuffer] = []
            while let url = Self.url("\(name)_\(takes.count)", in: files), let buffer = Self.read(url, from: 0, count: nil) {
                // A voice is wired in mono: another layout would raise.
                guard buffer.format.channelCount == 1, buffer.format.sampleRate == 32000 else { break }
                takes.append(buffer)
            }
            effects.append(takes)
        }
        lastTake = Array(repeating: 0, count: effects.count)
        for _ in 0..<8 {
            let node = AVAudioPlayerNode()
            engine.attach(node)
            engine.connect(node, to: space, format: mono)
            node.renderingAlgorithm = .equalPowerPanning
            voices.append(node)
        }
        if music.isEmpty && ambience.isEmpty && effects.allSatisfy({ $0.isEmpty }) { return nil }

        let center = NotificationCenter.default
        center.addObserver(self, selector: #selector(interruption), name: AVAudioSession.interruptionNotification, object: nil)
        center.addObserver(self, selector: #selector(changed), name: .AVAudioEngineConfigurationChange, object: engine)
        center.addObserver(self, selector: #selector(hint), name: AVAudioSession.silenceSecondaryAudioHintNotification, object: nil)
    }

    func setEnabled(_ on: Bool) { change { $0.enabled = on; $0.apply() } }
    func pause() { change { $0.active = false; $0.apply() } }
    func resume() { change { $0.active = true; $0.apply() } }

    private func change(_ body: @escaping (Audio) -> Void) {
        control.async { [weak self] in
            guard let self else { return }
            self.lock.lock()
            defer { self.lock.unlock() }
            body(self)
        }
    }

    /// Brings the engine to what `enabled` and `active` ask. On `control`.
    private func apply() {
        guard enabled, active else { engine.pause(); return }
        let session = AVAudioSession.sharedInstance()
        try? session.setActive(true)
        // No hint is sent for music started while we were away: ask.
        otherAudio = session.secondaryAudioShouldBeSilencedHint
        if otherAudio { stopMusic() }
        guard ready else { restart(); return }
        guard !engine.isRunning else { return }
        do { try engine.start() } catch { ready = false; return }
        if musicOn { music.forEach { $0.node.play() } }
        ambience.forEach { $0.node.play() }
        voices.forEach { $0.play() }
    }

    /// Everything from the top: at start, after an interruption or a route
    /// change. The music comes back with the next `update`.
    private func restart() {
        ready = false
        stopMusic()
        ambienceGeneration += 1
        ambience.forEach { $0.node.stop() }
        voices.forEach { $0.stop() }
        do { try engine.start() } catch { return }
        for i in ambience.indices {
            queueAmbience(i, ambienceGeneration)
            queueAmbience(i, ambienceGeneration)
            ambience[i].node.play()
        }
        voices.forEach { $0.play() }
        ready = true
    }

    private func startMusic() {
        guard ready, !musicOn, engine.isRunning else { return }
        // One common start, so that the stems stay sample aligned.
        let start = AVAudioTime(hostTime: mach_absolute_time() + AVAudioTime.hostTime(forSeconds: 0.1))
        for i in music.indices {
            queue(i, generation)
            queue(i, generation)
            music[i].node.play(at: start)
        }
        musicOn = true
    }

    private func stopMusic() {
        generation += 1
        for m in music {
            m.node.stop()
            m.node.volume = 0
            musicLevel[m.stem] = 0
        }
        musicOn = false
    }

    /// One more turn of a stem behind the ones already waiting (two are kept).
    private func queue(_ i: Int, _ wanted: Int) {
        let m = music[i]
        m.node.scheduleSegment(m.file, startingFrame: Self.pad, frameCount: Self.musicFrames, at: nil,
                               completionCallbackType: .dataConsumed) { [weak self] _ in
            self?.change {
                guard $0.generation == wanted else { return }
                $0.queue(i, wanted)
            }
        }
    }

    /// The same for an ambience loop.
    private func queueAmbience(_ i: Int, _ wanted: Int) {
        let a = ambience[i]
        a.node.scheduleSegment(a.file, startingFrame: Self.pad, frameCount: Self.ambienceFrames, at: nil,
                               completionCallbackType: .dataConsumed) { [weak self] _ in
            self?.change {
                guard $0.ambienceGeneration == wanted else { return }
                $0.queueAmbience(i, wanted)
            }
        }
    }

    @objc private func interruption(_ note: Notification) {
        let raw = note.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt
        switch raw.flatMap({ AVAudioSession.InterruptionType(rawValue: $0) }) {
        // If `ended` never comes, the next `resume` starts again from the top.
        case .began?: change { $0.ready = false }
        case .ended?: change { $0.apply() }
        default: break
        }
    }

    @objc private func changed() {
        change { $0.ready = false; $0.apply() }
    }

    @objc private func hint() {
        change { $0.otherAudio = AVAudioSession.sharedInstance().secondaryAudioShouldBeSilencedHint }
    }

    private static func ramp(_ level: inout Float, to target: Float, _ step: Float, _ node: AVAudioPlayerNode, _ gain: Float) {
        guard level != target else { return }
        level = target > level ? min(level + step, target) : max(level - step, target)
        node.volume = level * gain
    }

    func update(_ sound: NoolumeSound, dt: Float) {
        guard lock.try() else { return }
        defer { lock.unlock() }
        guard enabled, active, ready, engine.isRunning else { return }
        let listener = AVAudio3DPoint(x: sound.listener.0, y: sound.listener.1, z: sound.listener.2)
        space.listenerPosition = listener
        space.listenerVectorOrientation = AVAudio3DVectorOrientation(
            forward: AVAudio3DVector(x: sin(sound.listener_yaw), y: 0, z: -cos(sound.listener_yaw)),
            up: AVAudio3DVector(x: 0, y: 1, z: 0))

        // Ramps of about 3 s: no clicks, no sudden entries.
        let step = dt / 3
        var wanted = false
        for m in music {
            let target = otherAudio ? 0 : withUnsafeBytes(of: sound.music) { $0.load(fromByteOffset: m.stem * 4, as: Float.self) }
            if musicOn { Self.ramp(&musicLevel[m.stem], to: target, step, m.node, 0.7) }
            wanted = wanted || target > 0 || musicLevel[m.stem] > 0
        }
        // Stopped streams decode nothing. Starting them may take a while: not here.
        musicWanted = wanted
        if wanted != musicOn && !musicAsked {
            musicAsked = true
            change {
                $0.musicAsked = false
                if $0.musicWanted { $0.startMusic() } else { $0.stopMusic() }
            }
        }
        for a in ambience {
            let target = withUnsafeBytes(of: sound.ambience) { $0.load(fromByteOffset: a.kind * 4, as: Float.self) }
            Self.ramp(&ambienceLevel[a.kind], to: target, step * 2, a.node, 0.8)
            if a.kind == 1 { a.node.position = AVAudio3DPoint(x: sound.stream_at.0, y: sound.stream_at.1, z: sound.stream_at.2) }
            if a.kind == 2 { a.node.position = AVAudio3DPoint(x: sound.fire_at.0, y: sound.fire_at.1, z: sound.fire_at.2) }
        }

        withUnsafeBytes(of: sound.events) { raw in
            let events = raw.bindMemory(to: NoolumeSoundEvent.self)
            for i in 0..<min(Int(sound.event_count), events.count) { play(events[i]) }
        }
    }

    private func play(_ event: NoolumeSoundEvent) {
        let variant = Int(event.variant)
        let bank: Int
        switch event.kind {
        case 1: bank = min(variant, 4)
        case 2: bank = 5
        case 3: bank = 6
        case 4: bank = 7
        case 5: bank = 8 + min(variant, 1)
        case 6: bank = 10 + min(variant, 2)
        default: return
        }
        let takes = effects[bank]
        guard !takes.isEmpty else { return }
        // Never the same take twice in a row.
        let take = takes.count < 2 ? 0 : (lastTake[bank] + Int.random(in: 1..<takes.count)) % takes.count
        lastTake[bank] = take
        let node = voices[nextVoice]
        nextVoice = (nextVoice + 1) % voices.count
        node.position = AVAudio3DPoint(x: event.at.0, y: event.at.1, z: event.at.2)
        node.volume = event.gain * Float.random(in: 0.85...1)
        node.rate = event.kind == 1 ? Float.random(in: 0.94...1.06) : 1
        node.scheduleBuffer(takes[take], at: nil, options: .interrupts)
    }
}
