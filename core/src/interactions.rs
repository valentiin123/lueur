//! What the player can do with the nine Pompli villagers, named here by trade
//! (`docs/design/interactions.md`); their names and colours are art data.
//! One engagement at a time, started only by a tap within reach: untouched,
//! they keep ignoring us. O(1) a frame, no allocation. Nothing is wired to the
//! game yet.

use std::fmt::Write as _;
use std::fs::{self, File};
use std::io::{self, Write as _};
use std::path::{Path, PathBuf};

use crate::character::Anim;
use crate::residents::{Walker, angle, turn};

pub const REACH: f32 = 1.6;
pub const LEAVE: f32 = 3.0;
pub const NOTICE_S: f32 = 0.4;
/// Without progress for this long, the villager goes back to work.
pub const IDLE_S: f32 = 8.0;
pub const THANKS_S: f32 = 1.5;
pub const WAIT_S: f32 = 6.0;
pub const HOLD_S: f32 = 3.0;
pub const WALK_S: f32 = 6.0;
/// Least time between two counted moments with the same villager.
pub const COUNT_GAP_S: i64 = 600;
pub const SAVE_VERSION: u32 = 1;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Villager {
    Baker,
    Fisher,
    Lamplighter,
    Gardener,
    Postman,
    Sweeper,
    Washer,
    Miller,
    Clockmaker,
}

/// Forms of the `noolum-learn` crate that have a villager's work to live in.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Shape {
    Sequence,
    Sort,
    Timeline,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Task {
    /// Touch the offered object this many times.
    Touch(u8),
    /// Stay still beside them.
    Wait,
    /// Take something elsewhere.
    Carry,
    /// Walk at their side.
    Accompany,
    /// Keep the finger on the object.
    Hold,
}

impl Villager {
    pub const ALL: [Self; 9] = [
        Self::Baker,
        Self::Fisher,
        Self::Lamplighter,
        Self::Gardener,
        Self::Postman,
        Self::Sweeper,
        Self::Washer,
        Self::Miller,
        Self::Clockmaker,
    ];

    /// Stable key in the save file.
    pub fn key(self) -> &'static str {
        ["baker", "fisher", "lamplighter", "gardener", "postman", "sweeper", "washer", "miller", "clockmaker"]
            [self as usize]
    }

    /// Key of the routine in `ROUTINES`, inherited from the former creatures.
    pub fn routine(self) -> &'static str {
        ["brioche", "sillage", "falot", "mousse", "pli", "brosse", "clapotis", "farine", "tictac"][self as usize]
    }

    fn named(name: &str) -> Option<Self> {
        Self::ALL.into_iter().find(|v| v.key() == name)
    }

    pub fn task(self) -> Task {
        match self {
            Self::Baker | Self::Lamplighter => Task::Touch(1),
            Self::Fisher => Task::Wait,
            Self::Gardener => Task::Touch(3),
            Self::Postman | Self::Washer => Task::Carry,
            Self::Sweeper => Task::Touch(2),
            Self::Miller => Task::Accompany,
            Self::Clockmaker => Task::Hold,
        }
    }

    pub fn lesson_shape(self) -> Option<Shape> {
        match self {
            Self::Gardener => Some(Shape::Sequence),
            Self::Postman => Some(Shape::Sort),
            Self::Lamplighter => Some(Shape::Timeline),
            _ => None,
        }
    }

    fn bit(self) -> u16 {
        1 << self as u16
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Carried {
    Letter(Villager),
    Linen,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Tap {
    Villager(Villager),
    /// What the engaged villager offers.
    Object,
    /// The washing line; the app only reports it within reach.
    Line,
}

#[derive(Debug, Clone, Copy, Default)]
pub struct Input {
    /// Unix seconds.
    pub now: i64,
    pub dt: f32,
    pub hero: [f32; 2],
    pub moving: bool,
    pub tap: Option<Tap>,
    /// Finger kept on the offered object.
    pub holding: bool,
    /// Positions, in `Villager::ALL` order.
    pub villagers: [[f32; 2]; 9],
    /// Bit per villager: walking this frame.
    pub walking: u16,
    /// Bit per villager: asleep, not to be called.
    pub asleep: u16,
    /// Bit per villager: the learning side has an item for their work.
    pub lessons: u16,
    /// The app closed the lesson, its attempt already on disk.
    pub lesson_over: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Phase {
    Noticing,
    Offering,
    Doing,
    Lesson,
    Thanking,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Engagement {
    pub who: Villager,
    pub phase: Phase,
    /// Time since the phase began or last progressed.
    idle: f32,
    /// Touches made, or seconds waited, held or walked.
    pub progress: f32,
}

/// What the app must react to. All but `Lesson` change the save.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Effect {
    Took(Carried),
    Lesson { villager: Villager, shape: Shape },
    Done(Villager),
    Delivered(Carried),
}

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct Bond {
    pub count: u32,
    pub last: i64,
}

impl Bond {
    /// 0 to 3; never goes down.
    pub fn familiarity(self) -> u8 {
        match self.count {
            0 => 0,
            1..=2 => 1,
            3..=6 => 2,
            _ => 3,
        }
    }

    fn share(&mut self, now: i64) {
        // A clock set back delays the next count, it removes nothing.
        if self.count == 0 || now.saturating_sub(self.last) >= COUNT_GAP_S {
            *self = Self { count: self.count.saturating_add(1), last: now };
        }
    }
}

/// The part that is saved.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct Memory {
    pub bonds: [Bond; 9],
    pub carried: Option<Carried>,
    /// Letters entrusted so far; picks the next recipient.
    pub letters: u32,
}

impl Memory {
    pub fn bond(&self, v: Villager) -> Bond {
        self.bonds[v as usize]
    }

    fn share(&mut self, v: Villager, now: i64) {
        self.bonds[v as usize].share(now);
    }

    fn next_recipient(&self) -> Villager {
        let others = Villager::ALL.into_iter().filter(|&v| v != Villager::Postman);
        others.cycle().nth(self.letters as usize % 8).unwrap_or(Villager::Baker)
    }

    pub fn encode(&self) -> String {
        let mut out = format!("noolum-villagers {SAVE_VERSION}\nletters {}\n", self.letters);
        for v in Villager::ALL {
            let b = self.bond(v);
            if b.count > 0 {
                let _ = writeln!(out, "met {} {} {}", v.key(), b.count, b.last);
            }
        }
        match self.carried {
            Some(Carried::Letter(to)) => {
                let _ = writeln!(out, "carry letter {}", to.key());
            }
            Some(Carried::Linen) => out.push_str("carry linen\n"),
            None => {}
        }
        out
    }

    pub fn decode(text: &str) -> Result<Self, LoadError> {
        // A file cut short has no final newline.
        if !text.ends_with('\n') {
            return Err(LoadError::Corrupt);
        }
        let mut lines = text.lines();
        let version = lines.next().and_then(|l| l.strip_prefix("noolum-villagers "));
        let version: u32 = version.and_then(|v| v.parse().ok()).ok_or(LoadError::Corrupt)?;
        if version > SAVE_VERSION {
            return Err(LoadError::Newer(version));
        }
        let mut out = Self::default();
        for line in lines {
            let mut words = line.split(' ');
            let mut word = || words.next().ok_or(LoadError::Corrupt);
            match word()? {
                "letters" => out.letters = word()?.parse().map_err(|_| LoadError::Corrupt)?,
                "met" => {
                    let v = Villager::named(word()?).ok_or(LoadError::Corrupt)?;
                    let count = word()?.parse().map_err(|_| LoadError::Corrupt)?;
                    let last = word()?.parse().map_err(|_| LoadError::Corrupt)?;
                    out.bonds[v as usize] = Bond { count, last };
                }
                "carry" => {
                    out.carried = Some(match word()? {
                        "linen" => Carried::Linen,
                        "letter" => Carried::Letter(Villager::named(word()?).ok_or(LoadError::Corrupt)?),
                        _ => return Err(LoadError::Corrupt),
                    })
                }
                _ => return Err(LoadError::Corrupt),
            }
        }
        Ok(out)
    }
}

#[derive(Debug)]
pub enum LoadError {
    Io(io::Error),
    Corrupt,
    /// Written by a newer game: must not be overwritten.
    Newer(u32),
}

fn sibling(path: &Path, suffix: &str) -> PathBuf {
    let mut name = path.as_os_str().to_owned();
    name.push(suffix);
    name.into()
}

fn read(path: &Path) -> Result<Memory, LoadError> {
    Memory::decode(&fs::read_to_string(path).map_err(LoadError::Io)?)
}

/// Falls back to the `.bak` copy; a first launch gives an empty memory.
pub fn load(path: &Path) -> Result<Memory, LoadError> {
    let error = match read(path) {
        Ok(memory) => return Ok(memory),
        Err(LoadError::Newer(v)) => return Err(LoadError::Newer(v)),
        Err(e) => e,
    };
    let missing = |e: &LoadError| matches!(e, LoadError::Io(e) if e.kind() == io::ErrorKind::NotFound);
    match read(&sibling(path, ".bak")) {
        Ok(memory) => Ok(memory),
        Err(e) if missing(&e) && missing(&error) => Ok(Memory::default()),
        Err(_) => Err(error),
    }
}

/// Atomic replace; the previous readable file is kept as `.bak`.
pub fn store(path: &Path, memory: &Memory) -> io::Result<()> {
    let old = read(path);
    if let Err(LoadError::Newer(_)) = old {
        return Err(io::Error::other("save written by a newer game"));
    }
    let tmp = sibling(path, ".tmp");
    let mut file = File::create(&tmp)?;
    file.write_all(memory.encode().as_bytes())?;
    file.sync_all()?;
    if old.is_ok() {
        fs::rename(path, sibling(path, ".bak"))?;
    }
    fs::rename(&tmp, path)
}

#[derive(Debug, Clone, Default)]
pub struct Interactions {
    pub memory: Memory,
    engaged: Option<Engagement>,
}

impl Interactions {
    pub fn new(memory: Memory) -> Self {
        Self { memory, engaged: None }
    }

    pub fn engaged(&self) -> Option<Engagement> {
        self.engaged
    }

    /// The villager must not advance their routine: call `attend` instead.
    pub fn holds(&self, v: Villager) -> bool {
        self.engaged.is_some_and(|e| e.who == v && !(e.phase == Phase::Doing && v.task() == Task::Accompany))
    }

    pub fn step(&mut self, input: &Input) -> Option<Effect> {
        let near = |v: Villager, limit: f32| {
            let at = input.villagers[v as usize];
            (at[0] - input.hero[0]).hypot(at[1] - input.hero[1]) <= limit
        };
        match input.tap {
            Some(Tap::Villager(v)) if near(v, REACH) && input.asleep & v.bit() == 0 => {
                if self.memory.carried == Some(Carried::Letter(v)) {
                    self.memory.carried = None;
                    self.memory.share(Villager::Postman, input.now);
                    self.memory.share(v, input.now);
                    self.engaged = Some(Engagement { who: v, phase: Phase::Thanking, idle: 0.0, progress: 0.0 });
                    return Some(Effect::Delivered(Carried::Letter(v)));
                }
                if self.engaged.is_none_or(|e| e.who != v) {
                    self.engaged = Some(Engagement { who: v, phase: Phase::Noticing, idle: 0.0, progress: 0.0 });
                    return None;
                }
            }
            Some(Tap::Line) if self.memory.carried == Some(Carried::Linen) => {
                self.memory.carried = None;
                self.memory.share(Villager::Washer, input.now);
                return Some(Effect::Delivered(Carried::Linen));
            }
            _ => {}
        }

        let mut e = self.engaged?;
        if e.phase != Phase::Thanking && !near(e.who, LEAVE) {
            self.engaged = None;
            return None;
        }
        e.idle += input.dt;
        let object = input.tap == Some(Tap::Object);
        let mut effect = None;
        match e.phase {
            Phase::Noticing => {
                if e.idle >= NOTICE_S {
                    (e.phase, e.idle) = (Phase::Offering, 0.0);
                }
            }
            Phase::Offering | Phase::Doing => {
                let lesson = (e.phase == Phase::Offering && input.lessons & e.who.bit() != 0)
                    .then(|| e.who.lesson_shape())
                    .flatten();
                // Seconds needed, and whether this frame adds to them.
                let timed = match e.who.task() {
                    Task::Wait => Some((WAIT_S, !input.moving)),
                    Task::Hold => Some((HOLD_S, input.holding)),
                    Task::Accompany => {
                        let walking = e.phase == Phase::Doing && input.walking & e.who.bit() != 0;
                        Some((WALK_S, walking))
                    }
                    Task::Touch(_) | Task::Carry => None,
                };
                if let Some(shape) = lesson {
                    if object {
                        (e.phase, e.idle) = (Phase::Lesson, 0.0);
                        effect = Some(Effect::Lesson { villager: e.who, shape });
                    }
                } else if let Some((needed, adds)) = timed {
                    if e.who.task() == Task::Accompany && e.phase == Phase::Offering {
                        if object {
                            (e.phase, e.idle) = (Phase::Doing, 0.0);
                        }
                    } else if adds {
                        (e.phase, e.idle) = (Phase::Doing, 0.0);
                        e.progress += input.dt;
                        if e.progress >= needed {
                            effect = Some(self.done(&mut e, input.now));
                        }
                    } else if e.who.task() == Task::Wait {
                        e.progress = 0.0;
                    }
                } else if object {
                    match e.who.task() {
                        Task::Touch(times) => {
                            (e.phase, e.idle) = (Phase::Doing, 0.0);
                            e.progress += 1.0;
                            if e.progress >= f32::from(times) {
                                effect = Some(self.done(&mut e, input.now));
                            }
                        }
                        Task::Carry if self.memory.carried.is_none() => {
                            let item = if e.who == Villager::Postman {
                                let to = self.memory.next_recipient();
                                self.memory.letters = self.memory.letters.wrapping_add(1);
                                Carried::Letter(to)
                            } else {
                                Carried::Linen
                            };
                            self.memory.carried = Some(item);
                            (e.phase, e.idle) = (Phase::Thanking, 0.0);
                            effect = Some(Effect::Took(item));
                        }
                        _ => {}
                    }
                }
                let walking_along = e.phase == Phase::Doing && e.who.task() == Task::Accompany;
                if e.idle >= IDLE_S && !walking_along && matches!(e.phase, Phase::Offering | Phase::Doing) {
                    self.engaged = None;
                    return effect;
                }
            }
            Phase::Lesson => {
                if input.lesson_over {
                    effect = Some(self.done(&mut e, input.now));
                }
            }
            Phase::Thanking => {
                if e.idle >= THANKS_S {
                    self.engaged = None;
                    return None;
                }
            }
        }
        self.engaged = Some(e);
        effect
    }

    fn done(&mut self, e: &mut Engagement, now: i64) -> Effect {
        (e.phase, e.idle) = (Phase::Thanking, 0.0);
        self.memory.share(e.who, now);
        Effect::Done(e.who)
    }
}

/// A held villager turns to the hero where they stand. `Walker::advance` then
/// turns them back and resumes, its place and timer untouched.
pub fn attend(walker: &mut Walker, hero: [f32; 2], dt: f32) -> (Anim, f32) {
    let (dx, dz) = (hero[0] - walker.at[0], hero[1] - walker.at[1]);
    let heading = dx.atan2(dz);
    if angle(walker.yaw, heading).abs() > 0.01 {
        walker.yaw = turn(walker.yaw, heading, 6.0 * dt);
        (Anim::Walk, 0.5)
    } else {
        (Anim::Idle, 1.0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::routines::ROUTINES;

    const DT: f32 = 0.1;

    /// Villagers 10 m apart on a line, the hero beside `v`.
    fn beside(v: Villager) -> Input {
        Input {
            now: 1000,
            dt: DT,
            hero: [v as usize as f32 * 10.0 + 1.0, 0.0],
            villagers: std::array::from_fn(|i| [i as f32 * 10.0, 0.0]),
            ..Input::default()
        }
    }

    fn run(world: &mut Interactions, input: Input, seconds: f32) -> Vec<Effect> {
        (0..(seconds / DT).round() as usize).filter_map(|_| world.step(&input)).collect()
    }

    /// Engages `v` and lets the offer come.
    fn offer(world: &mut Interactions, v: Villager) -> Input {
        let input = beside(v);
        world.step(&Input { tap: Some(Tap::Villager(v)), ..input });
        // Still moving, so that Fisher's wait has not begun.
        run(world, Input { moving: true, ..input }, 0.5);
        assert_eq!(world.engaged().map(|e| (e.who, e.phase)), Some((v, Phase::Offering)));
        input
    }

    fn touch(world: &mut Interactions, input: Input) -> Option<Effect> {
        world.step(&Input { tap: Some(Tap::Object), ..input })
    }

    #[test]
    fn every_trade_has_a_routine() {
        for v in Villager::ALL {
            assert!(ROUTINES.iter().any(|r| r.name == v.routine()), "{}", v.key());
        }
    }

    #[test]
    fn a_sleeper_is_left_alone_and_the_letter_waits() {
        let v = Villager::Gardener;
        let memory = Memory { carried: Some(Carried::Letter(v)), ..Memory::default() };
        let mut world = Interactions::new(memory.clone());
        let tap = Input { tap: Some(Tap::Villager(v)), asleep: v.bit(), ..beside(v) };
        assert_eq!(world.step(&tap), None);
        assert_eq!((world.engaged(), &world.memory), (None, &memory));
    }

    #[test]
    fn untouched_or_too_far_nothing_happens() {
        let mut world = Interactions::default();
        let input = beside(Villager::Baker);
        assert!(run(&mut world, input, 20.0).is_empty());
        let far = Input { hero: [2.0, 0.0], tap: Some(Tap::Villager(Villager::Baker)), ..input };
        world.step(&far);
        assert_eq!(world.engaged(), None);
        assert!(!world.holds(Villager::Baker));
    }

    #[test]
    fn each_villager_can_be_completed() {
        for v in Villager::ALL {
            let mut world = Interactions::default();
            let input = offer(&mut world, v);
            let effects: Vec<Effect> = match v.task() {
                Task::Touch(n) => (0..n).filter_map(|_| touch(&mut world, input)).collect(),
                Task::Wait => run(&mut world, input, WAIT_S + 0.2),
                Task::Hold => run(&mut world, Input { holding: true, ..input }, HOLD_S + 0.2),
                Task::Accompany => {
                    touch(&mut world, input);
                    assert!(!world.holds(v));
                    run(&mut world, Input { walking: v.bit(), ..input }, WALK_S + 0.2)
                }
                Task::Carry => {
                    let Some(Effect::Took(item)) = touch(&mut world, input) else { panic!("{v:?}") };
                    let (at, tap) = match item {
                        Carried::Letter(to) => (beside(to), Tap::Villager(to)),
                        Carried::Linen => (input, Tap::Line),
                    };
                    let delivered = world.step(&Input { tap: Some(tap), ..at });
                    assert_eq!(delivered, Some(Effect::Delivered(item)));
                    assert_eq!(world.memory.carried, None);
                    vec![Effect::Done(v)]
                }
            };
            assert_eq!(effects, [Effect::Done(v)], "{v:?}");
            assert_eq!(world.memory.bond(v).count, 1, "{v:?}");
            run(&mut world, input, THANKS_S + 0.2);
            assert_eq!(world.engaged(), None, "{v:?}");
        }
    }

    #[test]
    fn walking_away_or_waiting_leaves_without_trace() {
        let mut world = Interactions::default();
        let input = offer(&mut world, Villager::Gardener);
        touch(&mut world, input);
        world.step(&Input { hero: [99.0, 0.0], ..input });
        assert_eq!(world.engaged(), None);
        let input = offer(&mut world, Villager::Baker);
        run(&mut world, input, IDLE_S + 0.2);
        assert_eq!(world.engaged(), None);
        assert_eq!(world.memory, Memory::default());
    }

    #[test]
    fn moving_restarts_the_wait_but_a_pause_keeps_the_hold() {
        let mut world = Interactions::default();
        let input = offer(&mut world, Villager::Fisher);
        run(&mut world, input, 4.0);
        run(&mut world, Input { moving: true, ..input }, 0.2);
        assert!(run(&mut world, input, 4.0).is_empty());
        let input = offer(&mut world, Villager::Clockmaker);
        run(&mut world, Input { holding: true, ..input }, 2.0);
        run(&mut world, input, 1.0);
        let effects = run(&mut world, Input { holding: true, ..input }, 1.2);
        assert_eq!(effects, [Effect::Done(Villager::Clockmaker)]);
    }

    #[test]
    fn one_thing_carried_and_recipients_go_round() {
        let mut world = Interactions::default();
        let mut seen = Vec::new();
        for _ in 0..8 {
            let input = offer(&mut world, Villager::Postman);
            let Some(Effect::Took(Carried::Letter(to))) = touch(&mut world, input) else { panic!() };
            run(&mut world, input, 2.0);
            // Hands are full (calling the washer would deliver her own letter).
            if to != Villager::Washer {
                let other = offer(&mut world, Villager::Washer);
                assert_eq!(touch(&mut world, other), None);
                assert_eq!(world.memory.carried, Some(Carried::Letter(to)));
            }
            world.step(&Input { tap: Some(Tap::Villager(to)), ..beside(to) });
            run(&mut world, beside(to), 2.0);
            assert!(!seen.contains(&to) && to != Villager::Postman);
            seen.push(to);
        }
    }

    #[test]
    fn a_lesson_replaces_the_task_and_never_judges_the_bond() {
        for v in Villager::ALL {
            let mut world = Interactions::default();
            let mut input = offer(&mut world, v);
            input.lessons = u16::MAX;
            let effect = touch(&mut world, input);
            let Some(shape) = v.lesson_shape() else {
                assert!(!matches!(effect, Some(Effect::Lesson { .. })), "{v:?}");
                continue;
            };
            assert_eq!(effect, Some(Effect::Lesson { villager: v, shape }));
            assert!(run(&mut world, input, 30.0).is_empty(), "no time limit");
            assert_eq!(world.step(&Input { lesson_over: true, ..input }), Some(Effect::Done(v)));
        }
    }

    #[test]
    fn familiarity_is_spaced_and_never_drops() {
        let mut bond = Bond::default();
        bond.share(0);
        bond.share(COUNT_GAP_S - 1);
        bond.share(-50_000);
        assert_eq!((bond.count, bond.familiarity()), (1, 1));
        for i in 1..7 {
            bond.share(i * COUNT_GAP_S);
        }
        assert_eq!((bond.count, bond.familiarity()), (7, 3));
    }

    #[test]
    fn save_round_trip_backup_and_newer_version() {
        let dir = std::env::temp_dir().join(format!("noolum-villagers-{}", std::process::id()));
        fs::create_dir_all(&dir).unwrap();
        let path = dir.join("villagers");
        assert_eq!(load(&path).unwrap(), Memory::default());
        let mut memory = Memory { carried: Some(Carried::Letter(Villager::Gardener)), letters: 4, ..Memory::default() };
        memory.share(Villager::Postman, 123);
        store(&path, &memory).unwrap();
        assert_eq!(load(&path).unwrap(), memory);
        let linen = Memory { carried: Some(Carried::Linen), ..memory.clone() };
        store(&path, &linen).unwrap();
        fs::write(&path, "noolum-villagers 1\nmet postman 1").unwrap();
        assert_eq!(load(&path).unwrap(), memory, "cut file: previous copy");
        fs::write(&path, "noolum-villagers 2\n").unwrap();
        assert!(matches!(load(&path), Err(LoadError::Newer(2))));
        assert!(store(&path, &memory).is_err());
        assert_eq!(fs::read_to_string(&path).unwrap(), "noolum-villagers 2\n");
        fs::remove_dir_all(dir).unwrap();
    }

    /// A villager stopped anywhere on the way resumes from the same place,
    /// without a jump, and still goes through every stop.
    #[test]
    fn held_walkers_resume_their_routine() {
        let dt = 1.0 / 60.0;
        for v in Villager::ALL {
            let routine = ROUTINES.iter().find(|r| r.name == v.routine()).unwrap();
            let mut walker = Walker::new(routine);
            let mut visited = vec![false; routine.stops.len()];
            for frame in 0..72_000 {
                let (at, stop) = (walker.at, walker.stop);
                if frame % 900 < 300 {
                    attend(&mut walker, [at[0] - 1.0, at[1] - 1.0], dt);
                    assert_eq!((walker.at, walker.stop), (at, stop));
                } else {
                    walker.advance(0.5, dt);
                    assert!((walker.at[0] - at[0]).hypot(walker.at[1] - at[1]) <= 0.5 * dt + 1e-4);
                }
                if walker.stop != stop {
                    visited[stop] = true;
                }
            }
            assert!(visited.iter().all(|&s| s), "{}", v.key());
        }
    }
}
