//! The point the camera follows, moved by the fingers or by the trial path.

use crate::math::{V3, add, scale};
use crate::world::noise::{lerp, smoothstep};
use crate::village::{self, ROOM_BOOM};
use crate::world::terrain::{WATER_LEVEL, World};

/// Lowest ground the player walks on: it wades half a metre deep, no more.
pub const WADE: f32 = -0.5;

/// Sprint: share of the running speed, and how fast it builds beyond it, m/s².
pub const SPRINT: f32 = 1.6;
const SPRINT_PICKUP: f32 = 6.0;
/// Run-up speed a wall must stop to count as a knock, m/s.
const BUMP: f32 = 3.0;
/// Speed (m/s) of the slide out of a slot.
const SLIDE: f32 = 4.0;
const RADIANS: f32 = std::f32::consts::PI / 180.0;
/// Simulation step: longer frames are cut into these.
const TICK: f32 = 1.0 / 60.0;
/// Jump 1.1 m in 0.32 s (`docs/design/camera-mouvement.md` §3).
const GRAVITY: f32 = 21.5;
const JUMP: f32 = 6.9;
const COYOTE: f32 = 0.12;
const BUFFER: f32 = 0.15;
/// Shortest distance of the eye from the head, in the street, in a room, under
/// an upper floor, and against furniture: what is nearer is cut out of the
/// picture instead. Set by the robot against the camera of `main`.
const MIN_ARM: f32 = 1.02;
const MIN_ARM_IN: f32 = 0.81;
const MIN_ARM_UP: f32 = 0.22;
const MIN_ARM_TIGHT: f32 = 0.55;
/// Room behind (m) under which furniture counts as against the back.
const TIGHT_SWEEP: f32 = 0.17;
/// Room kept under a ceiling.
const CEILING_MARGIN: f32 = 0.6;
/// The view is cut open when something comes this close to the sight line.
const SEEN_NEAR: f32 = 0.17;
/// Seconds to open the view, to hold it once clear, and to close it again.
const CUT_IN: f32 = 0.15;
const SEEN_WIDE: f32 = 0.25;
const CUT_HOLD: f32 = 0.25;
const CUT_OUT: f32 = 0.35;
/// How far ahead (s) the motion is followed to open the view before it is
/// blocked: up to a little more than the time to open.
const AHEAD: [f32; 4] = [0.05, 0.1, 0.15, 0.2];
/// Fastest the arm lengthens and shortens, and the eye moves around the head, m/s.
const ARM_SPEED: f32 = 9.0;
const SHORTEN: f32 = 15.0;
const EYE_SPEED: f32 = 21.0;
/// How fast the eye climbs towards ground it is about to be over (m/s), and
/// how far ahead it looks for it: enough for a 1.2 m terrace.
const CLIMB: f32 = 4.0;
const CLIMB_AHEAD: [f32; 6] = [0.05, 0.1, 0.15, 0.2, 0.25, 0.3];
/// Indoors, the eye is eased out of what is closer than `EYE_ROOM`, by at
/// most `NUDGE` m, at `NUDGE_SPEED` m/s.
const EYE_ROOM: f32 = 0.2;
const NUDGE: f32 = 0.3;
const NUDGE_SPEED: f32 = 1.5;
/// Half-life of the first smoothing of where the nudge aims.
const NUDGE_AIM: f32 = 0.02;
/// A step of the eye this short is a still picture.
const STILL: f32 = 0.008;

#[derive(Clone, Copy, Debug)]
pub struct Player {
    pub x: f32,
    pub z: f32,
    pub yaw: f32,
    pub pitch: f32,
    velocity: [f32; 2],
    /// Height of the feet, and its speed when in the air.
    height: f32,
    rise: f32,
    grounded: bool,
    coyote: f32,
    buffer: f32,
    held: bool,
    pressed: bool,
    /// Heading the stick is read in: kept while the camera turns by itself.
    heading: f32,
    since_look: f32,
    sprint: bool,
    /// Ran into a wall since `take_bump`.
    bumped: bool,
    camera: Camera,
    /// Where the walker is sliding to, out of a slot they jumped into.
    way_out: Option<(f32, f32)>,
}

#[derive(Clone, Copy, Debug, Default)]
struct Camera {
    /// Length of the arm, and how long there has been room to let it out.
    arm: f32,
    boom: f32,
    clear_for: f32,
    /// How much less the camera dives, under a low ceiling; how high the
    /// street has pushed the eye up.
    lid: f32,
    raise: f32,
    /// Smoothed share of indoors.
    inside: f32,
    /// Head and heading of the last step: the motion the cut looks ahead with.
    was: Option<(V3, f32)>,
    /// How far the view is cut open, 0 to 1, and the seconds it is still held.
    cut: f32,
    hold: f32,
    /// Smoothed share of the sprint, for the arm and the lens.
    rush: f32,
    /// Offset of the point looked at, ahead of the walker.
    ahead: [f32; 2],
    /// Smoothed offset of the eye out of walls and ceilings.
    nudge: V3,
    /// Where the nudge aims, smoothed once already.
    aim: V3,
    /// The last step of the eye about the walker's head.
    step: V3,
    /// Smoothed height followed.
    anchor: f32,
    focus: V3,
    /// How far the focus sits from the head.
    reach: f32,
    eye: V3,
    /// From the head to the eye at the last step.
    offset: V3,
    dir: V3,
}

#[derive(Clone, Copy, Debug)]
pub struct View {
    pub eye: V3,
    pub target: V3,
}

pub fn forward(yaw: f32) -> [f32; 2] {
    [yaw.sin(), -yaw.cos()]
}

fn direction(yaw: f32, pitch: f32) -> V3 {
    let f = forward(yaw);
    [f[0] * pitch.cos(), pitch.sin(), f[1] * pitch.cos()]
}

/// Share of a gap closed in `dt` with half-life `half`.
fn ease(dt: f32, half: f32) -> f32 {
    1.0 - (-dt / half).exp2()
}

impl Player {
    pub fn new(world: &World) -> Self {
        // With a village, the walk starts at its way in, looking up the lane.
        let (x, z, yaw, pitch) = if village::site().is_some() {
            (village::ORIGIN.0 + 0.2, village::ORIGIN.1 + 21.0, 0.0, -0.08)
        } else {
            (0.0, 0.0, -0.06, -0.11)
        };
        let mut p = Self {
            x,
            z,
            yaw,
            pitch,
            velocity: [0.0; 2],
            height: 0.0,
            rise: 0.0,
            grounded: true,
            coyote: 0.0,
            buffer: 0.0,
            held: false,
            pressed: false,
            heading: yaw,
            since_look: 0.0,
            sprint: false,
            bumped: false,
            way_out: None,
            camera: Camera::default(),
        };
        p.place(world, x, z, yaw, pitch);
        p
    }

    /// World position of the feet.
    pub fn feet(&self) -> V3 {
        [self.x, self.height, self.z]
    }

    /// Height of the feet.
    pub fn foot_height(&self) -> f32 {
        self.height
    }

    /// In a jump or a fall.
    /// What holds up the walker here, or would: a floor upstairs, a step, the
    /// ground under a jump.
    pub fn floor_below(&self, world: &World) -> f32 {
        support(world, self.x, self.z, self.height)
    }

    pub fn airborne(&self) -> bool {
        !self.grounded
    }

    /// Horizontal speed, m/s.
    pub fn speed(&self) -> f32 {
        self.velocity[0].hypot(self.velocity[1])
    }

    /// The point the camera looks at, on the walker.
    pub fn focus(&self) -> V3 {
        self.camera.focus
    }

    /// The jump finger, down or up.
    pub fn jump(&mut self, held: bool) {
        self.pressed |= held && !self.held;
        self.held = held;
    }

    /// The thumb asks to sprint.
    pub fn sprint(&mut self, on: bool) {
        self.sprint = on;
    }

    /// Whether a wall stopped him dead since the last call.
    pub fn take_bump(&mut self) -> bool {
        std::mem::take(&mut self.bumped)
    }

    /// How much of the sprint the camera shows, 0 to 1, none indoors.
    pub fn rush(&self) -> f32 {
        self.camera.rush * (1.0 - self.camera.inside)
    }

    /// `stick`: right and forward, each -1..1. `look`: yaw and pitch radians.
    /// `speed`: the running speed.
    pub fn step(&mut self, world: &World, dt: f32, stick: [f32; 2], look: [f32; 2], speed: f32) {
        self.yaw = (self.yaw + look[0]).rem_euclid(std::f32::consts::TAU);
        self.pitch = (self.pitch + look[1]).clamp(-40.0 * RADIANS, 15.0 * RADIANS);
        let looking = look[0].abs() + look[1].abs() > 1e-5;
        self.since_look = if looking { 0.0 } else { self.since_look + dt };
        let ticks = (dt / TICK - 0.01).ceil().max(1.0);
        for _ in 0..ticks as u32 {
            self.tick(world, dt / ticks, stick, looking, speed);
        }
    }

    fn tick(&mut self, world: &World, dt: f32, stick: [f32; 2], looking: bool, speed: f32) {
        let push = stick[0].hypot(stick[1]);
        // The stick keeps its frame while only the camera turns by itself.
        if looking || push < 0.05 || self.since_look < 1.5 {
            self.heading = self.yaw;
        }
        let pace = if self.sprint && push > 0.95 { speed * SPRINT } else { speed };
        let l = push.max(1.0);
        let f = forward(self.heading);
        let r = [-f[1], f[0]];
        let want = [(r[0] * stick[0] + f[0] * stick[1]) / l * pace, (r[1] * stick[0] + f[1] * stick[1]) / l * pace];
        // Water holds the legs back.
        let deep = (WATER_LEVEL - self.height).clamp(0.0, -WADE) / -WADE;
        let want = want.map(|w| w * (1.0 - 0.45 * deep));
        // Accelerate at 14 m/s² up to the run and gently beyond, brake at 20,
        // half of it in the air.
        let now = self.velocity[0].hypot(self.velocity[1]);
        let faster = want[0].hypot(want[1]) > now;
        let pickup = if now < speed - 0.1 { 14.0 } else { SPRINT_PICKUP };
        let most = if faster { pickup } else { 20.0 } * if self.grounded { dt } else { dt * 0.5 };
        let gap = [want[0] - self.velocity[0], want[1] - self.velocity[1]];
        let share = (most / gap[0].hypot(gap[1]).max(1e-6)).min(1.0);
        for (v, g) in self.velocity.iter_mut().zip(gap) {
            *v += g * share;
        }
        if let Some((x, z)) = self.way_out {
            // Over a few frames, never in one jump.
            let (dx, dz) = (x - self.x, z - self.z);
            let share = (SLIDE * dt / dx.hypot(dz).max(1e-6)).min(1.0);
            (self.x, self.z) = (self.x + dx * share, self.z + dz * share);
            // Walked, not slid: the feet follow the speed.
            self.velocity = if share < 1.0 { [dx * share / dt, dz * share / dt] } else { [0.0; 2] };
            if share == 1.0 {
                self.way_out = None;
            }
            self.follow(world, dt, stick, speed);
            return;
        }
        let (ox, oz) = (self.x, self.z);
        let before = (self.x, self.height, self.z);
        self.walk(world, self.velocity[0] * dt, self.velocity[1] * dt);
        // Against a wall, only what was really covered is kept.
        if dt > 1e-4 {
            let run_up = self.velocity[0].hypot(self.velocity[1]);
            let covered = (self.x - ox).hypot(self.z - oz) / dt;
            // The deep water's edge stops him too, but is no wall.
            let ahead = world.height(ox + self.velocity[0] * 0.2, oz + self.velocity[1] * 0.2) >= WADE;
            self.bumped |= self.grounded && run_up > BUMP && covered < 0.35 * run_up && ahead;
            self.velocity = [(self.x - ox) / dt, (self.z - oz) / dt];
        }
        let airborne = !self.grounded;
        self.fall(world, dt);
        self.keep_out(before);
        if let (true, true, Some(v)) = (airborne, self.grounded, village::site()) {
            let to = v.out_of_slot(self.x, self.z, self.height);
            self.way_out = (to != (self.x, self.z)).then_some(to);
        }
        self.follow(world, dt, stick, speed);
    }

    fn walk(&mut self, world: &World, dx: f32, dz: f32) {
        let long = dx.hypot(dz);
        if long < 1e-6 {
            return;
        }
        // Short moves: nothing is thin enough to be stepped over.
        let parts = (long / 0.08).ceil();
        let (dx, dz) = (dx / parts, dz / parts);
        for _ in 0..parts as u32 {
            let (nx, nz) = match village::site() {
                Some(v) => v.walk(self.x, self.z, self.height, dx, dz),
                None => (self.x + dx, self.z + dz),
            };
            // Slide along the shore; the stream is crossed on the bridge only.
            let dry = |x: f32, z: f32| world.height(x, z) >= WADE && village::site().is_none_or(|v| v.free(x, z, self.height));
            if world.height(nx, nz) >= WADE {
                (self.x, self.z) = (nx, nz);
            } else if dry(nx, self.z) {
                self.x = nx;
            } else if dry(self.x, nz) {
                self.z = nz;
            }
        }
    }

    fn fall(&mut self, world: &World, dt: f32) {
        let support = support(world, self.x, self.z, self.height);
        self.buffer = if std::mem::take(&mut self.pressed) { BUFFER } else { (self.buffer - dt).max(0.0) };
        // Down a step or a slope, the feet stay on the ground.
        if self.grounded && self.height - support <= 0.35 {
            self.height = support;
            self.coyote = COYOTE;
        } else {
            self.grounded = false;
            self.coyote = (self.coyote - dt).max(0.0);
        }
        if self.buffer > 0.0 && self.coyote > 0.0 {
            (self.rise, self.grounded, self.coyote, self.buffer) = (JUMP, false, 0.0, 0.0);
        }
        if self.grounded {
            self.rise = 0.0;
            return;
        }
        // Lighter at the top while held, heavier on the way down.
        let pull = if self.held && self.rise.abs() < 1.0 { 0.5 } else if self.rise < 0.0 { 1.4 } else { 1.0 };
        if !self.held && self.rise > JUMP * 0.5 {
            self.rise = JUMP * 0.5;
        }
        self.rise = (self.rise - GRAVITY * pull * dt).max(-15.0);
        let mut height = self.height + self.rise * dt;
        let ceiling = village::site().map_or(f32::INFINITY, |v| v.ceiling(self.x, self.z, self.height));
        if self.rise > 0.0 && height + village::walk::HEIGHT > ceiling {
            height = (ceiling - village::walk::HEIGHT).max(self.height);
            self.rise = 0.0;
        }
        // The head and body stop under what juts out too.
        let shut = |v: &village::Site| v.in_solid(self.x, height, self.z) || !v.free(self.x, self.z, height) && v.free(self.x, self.z, self.height);
        if self.rise > 0.0 && village::site().is_some_and(shut) {
            (height, self.rise) = (self.height, 0.0);
        }
        if self.rise <= 0.0 && height <= support {
            (height, self.rise, self.grounded) = (support, 0.0, true);
        }
        self.height = height;
    }

    /// The height changed after the walk: the walker is put back somewhere it
    /// may be (`Site::landing`), so that the next walk never has to jump it out.
    fn keep_out(&mut self, before: (f32, f32, f32)) {
        let Some(v) = village::site() else { return };
        let (x, height, z) = v.landing(before, (self.x, self.height, self.z));
        if (x, z) != (self.x, self.z) {
            self.velocity = [0.0; 2];
        }
        if height != self.height {
            self.rise = 0.0;
        }
        (self.x, self.height, self.z) = (x, height, z);
    }

    /// Moves the camera after the walker.
    fn follow(&mut self, world: &World, dt: f32, stick: [f32; 2], speed: f32) {
        let pace = self.velocity[0].hypot(self.velocity[1]);
        let inside = village::site().map_or(0.0, |v| v.indoors(self.x, self.z));
        // Left alone for a while, the camera swings behind a walker going on.
        if self.since_look > 1.5 && pace > 1.0 && inside == 0.0 && stick[1] > -0.7 {
            let to = self.velocity[0].atan2(-self.velocity[1]);
            let turn = (to - self.yaw + std::f32::consts::PI).rem_euclid(std::f32::consts::TAU) - std::f32::consts::PI;
            let most = 60.0 * RADIANS * dt;
            self.yaw = (self.yaw + (turn * ease(dt, 1.2)).clamp(-most, most)).rem_euclid(std::f32::consts::TAU);
        }
        let mut c = self.camera;
        // Distance: 4.6 m still, 5 running, 5.6 sprinting.
        let over = ((pace / speed.max(0.1) - 1.0) / (SPRINT - 1.0)).clamp(0.0, 1.0);
        let boom = if pace <= speed { 4.6 + 0.4 * pace / speed.max(0.1) } else { 5.0 + 0.6 * over };
        c.rush += (over - c.rush) * ease(dt, 0.25);
        c.boom += (boom - c.boom) * ease(dt, 0.4);
        let lead = if inside > 0.0 { 0.0 } else { 0.25 / (pace * 0.25).max(1.0) };
        for k in 0..2 {
            c.ahead[k] += (self.velocity[k] * lead - c.ahead[k]) * ease(dt, 0.35);
        }
        // In the air the height is held, within a window.
        if self.grounded {
            c.anchor += (self.height - c.anchor) * ease(dt, 0.1);
        }
        c.anchor = c.anchor.clamp(self.height - 1.2, self.height + 0.6).clamp(self.height - 0.5, f32::MAX);
        self.aim(world, &mut c, inside, dt);
        self.camera = c;
    }

    /// Places focus and eye; `dt` of 0 settles at once. The camera does not run
    /// from obstacles: it keeps its distance, and what is in the way is cut out
    /// by the shader (`cut`). Algorithm: `docs/tech/camera-collisions.md`.
    fn aim(&mut self, world: &World, c: &mut Camera, inside: f32, dt: f32) {
        let settle = dt == 0.0;
        let most = ARM_SPEED * dt;
        c.inside = if settle { inside } else { c.inside + (inside - c.inside) * ease(dt, 0.25) };
        let lift = 1.15;
        let longest = lerp(c.boom, ROOM_BOOM, c.inside);
        let site = village::site();
        // From the head to the point looked at, never through anything.
        let head = [self.x, self.height + 0.75, self.z];
        let to = [c.ahead[0], c.anchor + lift - head[1], c.ahead[1]];
        let far = (to[0] * to[0] + to[1] * to[1] + to[2] * to[2]).sqrt();
        c.focus = head;
        if far > 1e-4 {
            let unit = scale(to, 1.0 / far);
            let clear = site.map_or(far, |v| v.sweep(head, unit, far));
            let half = if clear < c.reach { 0.05 } else { 0.35 };
            c.reach = if settle { clear } else { c.reach + ((clear - c.reach) * ease(dt, half)).clamp(-most, most) };
            c.focus = add(head, scale(unit, c.reach));
        }
        let mut pitch = lerp(self.pitch, self.pitch.min(-16.0 * RADIANS), c.inside);
        // Indoors the eye stays under the ceiling: less dive where it is low.
        let ceiling = site.map_or(f32::INFINITY, |v| v.ceiling(self.x, self.z, self.height));
        let mut lid = 0.0;
        if inside > 0.5 && ceiling.is_finite() {
            let room = (ceiling - CEILING_MARGIN - c.focus[1]) / c.arm.max(MIN_ARM_IN);
            lid = (-room.clamp(-0.3, 0.95).asin() - pitch).max(0.0);
        }
        c.lid = if settle { lid } else { c.lid + ((lid - c.lid) * ease(dt, 0.1)).clamp(-2.0 * dt, 2.0 * dt) };
        pitch += c.lid;
        // A side about to close turns the camera gently to the other one.
        if !settle && self.since_look > 1.0 && self.velocity[0].hypot(self.velocity[1]) > 0.5 {
            let side = |yaw: f32| site.map_or(longest, |v| v.sweep(c.focus, scale(direction(yaw, pitch), -1.0), longest));
            let (left, right) = (side(self.yaw - 18.0 * RADIANS), side(self.yaw + 18.0 * RADIANS));
            if (left - right).abs() > 0.8 {
                self.yaw = (self.yaw + 45.0 * RADIANS * dt * (right - left).signum()).rem_euclid(std::f32::consts::TAU);
            }
        }
        c.dir = direction(self.yaw, pitch);
        let back = scale(c.dir, -1.0);
        let free = site.map_or(longest, |v| {
            let open = v.sweep(c.focus, back, longest);
            // Well inside a room, the camera stays in it.
            let (exit, weight) = v.room_exit(self.x, self.height, self.z, c.focus, back);
            if weight > 0.0 { lerp(open, open.min(exit), weight) } else { open }
        });
        // The shortest arm leaves the eye `least` metres from the walker's head,
        // wherever the focus is (ahead of them, or above).
        let upstairs = site.and_then(|v| v.surface(self.x, self.z)).is_some_and(|g| self.height > g + 0.5);
        let room_least = if upstairs { MIN_ARM_UP } else if free < TIGHT_SWEEP {
            // Not in the doorway: a room's arm until well inside.
            lerp(MIN_ARM_IN, MIN_ARM_TIGHT, smoothstep(0.75, 1.0, c.inside))
        } else {
            MIN_ARM_IN
        };
        let least = lerp(MIN_ARM, room_least, c.inside);
        let off = [c.focus[0] - head[0], c.focus[1] - head[1], c.focus[2] - head[2]];
        let along = off[0] * back[0] + off[1] * back[1] + off[2] * back[2];
        let across = off[0] * off[0] + off[1] * off[1] + off[2] * off[2] - along * along;
        let least = (least * least - across).max(0.0).sqrt() - along;
        let want = free.max(least).min(longest.max(least));
        if settle {
            (c.arm, c.clear_for) = (want, 0.0);
        } else {
            if c.arm < least {
                c.arm += (least - c.arm).min(most);
            }
            if want < c.arm {
                c.arm -= ((c.arm - want) * ease(dt, 0.005)).min(SHORTEN * dt);
                c.clear_for = 0.0;
            } else if want > c.arm + 0.15 {
                c.clear_for += dt;
            }
            if c.clear_for > 0.3 {
                c.arm += ((want - c.arm) * ease(dt, 0.35)).min(most);
            }
        }
        c.eye = add(c.focus, scale(back, c.arm));
        // Speed of the walker and of the turn, from the last step.
        let motion = c.was.filter(|_| !settle).map(|(was, yaw)| {
            let v = scale([head[0] - was[0], head[1] - was[1], head[2] - was[2]], 1.0 / dt);
            let turn = ((self.yaw - yaw + std::f32::consts::PI).rem_euclid(std::f32::consts::TAU) - std::f32::consts::PI) / dt;
            (v, turn)
        });
        let moving = motion.filter(|(v, turn)| v[0].abs() + v[1].abs() + v[2].abs() > 0.1 || turn.abs() > 0.05);
        // Where the head and the eye will be `t` seconds on.
        let later = |offset: V3, v: V3, turn: f32, t: f32| {
            let next = add(head, scale(v, t));
            let (sin, cos) = (turn * t).sin_cos();
            let [x, y, z] = offset;
            (next, add(next, [x * cos - z * sin, y, x * sin + z * cos]))
        };
        // Never under the land, which the field only knows inside the village.
        let low = world.height(c.eye[0], c.eye[2]).max(0.0) + 0.35;
        // The highest ground around, less 2 m per metre away: the eye starts
        // rising before a terrace edge instead of jumping onto it.
        let ground = |v: &village::Site| {
            let here = v.surface(c.eye[0], c.eye[2])?;
            let mut high = here;
            for r in [0.3, 0.6, 0.9] {
                for (dx, dz) in [(r, 0.0), (-r, 0.0), (0.0, r), (0.0, -r)] {
                    if let Some(g) = v.surface(c.eye[0] + dx, c.eye[2] + dz) {
                        if inside == 0.0 {
                            high = high.max(g - 2.0 * r);
                        }
                    }
                }
            }
            Some(high)
        };
        let floor = match site.and_then(ground) {
            // Under the street; indoors, higher than the focus is another storey.
            Some(ground) if ground < c.focus[1] || inside == 0.0 => ground + 0.2,
            Some(_) => f32::MIN,
            None => low,
        };
        // Ground about to be under the eye: climb towards it beforehand.
        let floor = match (site, moving) {
            (Some(v), Some((speed, turn))) if inside == 0.0 => CLIMB_AHEAD.iter().fold(floor, |floor, &t| {
                let (_, eye) = later(c.offset, speed, turn, t);
                v.surface(eye[0], eye[2]).map_or(floor, |g| floor.max(g + 0.2 - CLIMB * t))
            }),
            _ => floor,
        };
        // Up quickly but not in one go: a terrace edge is no jump.
        let raise = (floor - c.eye[1]).max(0.0);
        // Down no faster than it climbs: stopping short of an edge is no drop.
        c.raise = if settle { raise } else { raise.clamp((c.raise - CLIMB * dt).max(0.0), c.raise + 1.5) };
        c.eye[1] += c.raise;
        // Indoors, out of the wall or the ceiling the arm left it in.
        let out = site.filter(|_| c.inside > 0.0).map_or([0.0; 3], |v| {
            let out = eased_out(v, c.eye, head);
            scale(out, c.inside)
        });
        let held = c.nudge;
        for k in 0..3 {
            let most = NUDGE_SPEED * dt;
            c.aim[k] = if settle { out[k] } else { c.aim[k] + (out[k] - c.aim[k]) * ease(dt, NUDGE_AIM) };
            c.nudge[k] = if settle { out[k] } else { c.nudge[k] + ((c.aim[k] - c.nudge[k]) * ease(dt, 0.06)).clamp(-most, most) };
        }
        c.eye = add(c.eye, c.nudge);
        // Indoors the nudge does not let the eye turn back on its last step.
        if !settle && c.inside > 0.01 {
            let moved: V3 = std::array::from_fn(|k| c.eye[k] - head[k] - c.offset[k]);
            let own: V3 = std::array::from_fn(|k| c.nudge[k] - held[k]);
            let kept = not_back(c.step, moved, own, NUDGE_SPEED * dt);
            let fix: V3 = std::array::from_fn(|k| kept[k] - own[k]);
            c.nudge = add(c.nudge, fix);
            c.eye = add(c.eye, fix);
        }
        // Whatever moved it, the eye never crosses the picture in one step.
        let from = [c.eye[0] - head[0], c.eye[1] - head[1], c.eye[2] - head[2]];
        let step = [from[0] - c.offset[0], from[1] - c.offset[1], from[2] - c.offset[2]];
        let long = (step[0] * step[0] + step[1] * step[1] + step[2] * step[2]).sqrt();
        let limit = EYE_SPEED * dt;
        if !settle && long > limit {
            c.eye = add(head, add(c.offset, scale(step, limit / long)));
        }
        // Never under the ground seen, even for the frame the step is held back.
        if let Some(g) = site.and_then(|v| v.surface(c.eye[0], c.eye[2])) {
            if inside == 0.0 {
                c.eye[1] = c.eye[1].max(g + 0.11);
            }
        }
        let offset = [c.eye[0] - head[0], c.eye[1] - head[1], c.eye[2] - head[2]];
        let step: V3 = std::array::from_fn(|k| offset[k] - c.offset[k]);
        c.step = if settle { [0.0; 3] } else { remembered(c.step, step) };
        c.offset = offset;
        // The eye close to geometry, or the line to it meeting some.
        let gets_in = |head: V3, eye: V3, room: f32, near: f32| {
            site.is_some_and(|v| {
                let to = [eye[0] - head[0], eye[1] - head[1], eye[2] - head[2]];
                let far = (to[0] * to[0] + to[1] * to[1] + to[2] * to[2]).sqrt().max(1e-4);
                v.clearance(eye).is_some_and(|f| f < room) || crosses_near(v, head, scale(to, 1.0 / far), far, near)
            })
        };
        let in_the_way = |room: f32, near: f32| free < c.arm - 0.02 || gets_in(head, c.eye, room, near);
        let mut blocked = in_the_way(0.3, SEEN_NEAR);
        // About to be: the same test where the motion leads, so that the view
        // is open on arrival (`docs/tech/camera-collisions.md`).
        if let (false, true, Some((v, turn))) = (blocked, c.cut < 1.0 || c.hold <= dt, moving) {
            blocked = AHEAD.iter().any(|&t| {
                let (next, eye) = later(c.offset, v, turn, t);
                gets_in(next, eye, 0.3, SEEN_NEAR)
            });
        }
        c.was = Some((head, self.yaw));
        // Hysteresis: once open, it takes more room to start closing.
        c.hold = if blocked || (c.cut > 0.0 && in_the_way(0.4, SEEN_WIDE)) { CUT_HOLD } else { (c.hold - dt).max(0.0) };
        c.cut = if settle {
            f32::from(u8::from(blocked))
        } else if blocked {
            (c.cut + dt / CUT_IN).min(1.0)
        } else if c.hold > 0.0 {
            c.cut
        } else {
            (c.cut - dt / CUT_OUT).max(0.0)
        };
    }

    /// The point on the walker to clear the view to and how far it is open,
    /// while something is or was just in it.
    pub fn cut(&self) -> Option<(V3, f32)> {
        (self.camera.cut > 0.0).then_some((self.camera.focus, self.camera.cut))
    }

    /// Jumps to a place (trial path, teleport): on the ground, at rest.
    pub fn place(&mut self, world: &World, x: f32, z: f32, yaw: f32, pitch: f32) {
        let ground = support(world, x, z, f32::MIN);
        self.settle(world, x, ground, z, yaw, pitch);
    }

    fn settle(&mut self, world: &World, x: f32, y: f32, z: f32, yaw: f32, pitch: f32) {
        (self.x, self.z) = village::site().map_or((x, z), |v| v.nearest_free(x, z, y));
        (self.yaw, self.heading, self.pitch) = (yaw, yaw, pitch);
        (self.velocity, self.rise, self.grounded) = ([0.0; 2], 0.0, true);
        self.way_out = None;
        self.height = support(world, self.x, self.z, y);
        (self.since_look, self.buffer, self.coyote) = (0.0, 0.0, COYOTE);
        (self.sprint, self.bumped) = (false, false);
        let inside = village::site().map_or(0.0, |v| v.indoors(self.x, self.z));
        let mut c = Camera { boom: 4.6, anchor: self.height, ..Camera::default() };
        // Twice: the dive under a ceiling depends on the arm the first finds.
        self.aim(world, &mut c, inside, 0.0);
        self.aim(world, &mut c, inside, 0.0);
        self.camera = c;
    }

    pub fn view(&self, _world: &World) -> View {
        let c = &self.camera;
        View { eye: c.eye, target: add(c.eye, scale(c.dir, 5.2)) }
    }
}

/// What `not_back` compares the next step with: `step`, or the direction of
/// `last` when the eye has just stopped, so that it does not go back after one
/// still picture either. Held that once: 2 mm is under `STILL`.
fn remembered(last: V3, step: V3) -> V3 {
    let length = |v: V3| (v[0] * v[0] + v[1] * v[1] + v[2] * v[2]).sqrt();
    if length(step) <= STILL && length(last) > STILL { scale(last, 0.002 / length(last)) } else { step }
}

/// The nudge's step `own`, changed so that the eye's step `moved` does not go
/// back on the one before, `last`; no longer than `most` once changed.
fn not_back(last: V3, moved: V3, own: V3, most: f32) -> V3 {
    let dot = |a: V3, b: V3| a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    let (back, long) = (-dot(moved, last), dot(last, last));
    // Under 1 mm the last step has no direction to speak of.
    if back <= 0.0 || long <= 1e-6 {
        return own;
    }
    let want = add(own, scale(last, back / long));
    let far = dot(want, want).sqrt();
    if far > most { scale(want, most / far) } else { want }
}

/// How far to move `eye` so that nothing is closer than `EYE_ROOM`, along the
/// slope of the distance field, without bringing it onto the walker.
fn eased_out(v: &village::Site, eye: V3, head: V3) -> V3 {
    let mut p = eye;
    for _ in 0..2 {
        let Some(room) = v.clearance(p) else { break };
        if room >= EYE_ROOM {
            break;
        }
        let slope: V3 = std::array::from_fn(|k| {
            let mut side = [0.0; 3];
            side[k] = 0.1;
            let at = |s: f32| v.clearance(add(p, scale(side, s))).unwrap_or(room);
            at(1.0) - at(-1.0)
        });
        let long = slope.iter().map(|s| s * s).sum::<f32>().sqrt();
        if long < 1e-4 {
            break;
        }
        p = add(p, scale(slope, (EYE_ROOM - room) / long));
    }
    let mut out: V3 = std::array::from_fn(|k| p[k] - eye[k]);
    let long = out.iter().map(|s| s * s).sum::<f32>().sqrt();
    if long > NUDGE {
        out = scale(out, NUDGE / long);
    }
    // What would pull it towards a head already close is left out.
    let from: V3 = std::array::from_fn(|k| eye[k] - head[k]);
    let far = from.iter().map(|s| s * s).sum::<f32>().sqrt().max(1e-4);
    let along = (0..3).map(|k| out[k] * from[k]).sum::<f32>() / far;
    let least = (MIN_ARM_IN + 0.06 - far).min(0.0);
    if along < least {
        out = std::array::from_fn(|k| out[k] + from[k] / far * (least - along));
    }
    out
}

/// Whether the sight line passes close enough to geometry to meet it.
fn crosses_near(v: &village::Site, from: V3, dir: V3, far: f32, near: f32) -> bool {
    let mut d = 0.1;
    while d < far {
        let room = v.clearance(add(from, scale(dir, d))).unwrap_or(9.0);
        if room < near {
            return true;
        }
        d += (room - near).max(0.1);
    }
    false
}

/// Height under the feet: what the village built, else the land.
fn support(world: &World, x: f32, z: f32, feet: f32) -> f32 {
    match village::site() {
        Some(v) if v.outside(x, z) == 0.0 => v.support(x, z, feet, 0.0),
        _ => world.height(x, z),
    }
}

/// The walk through the village: lane, bridge, square, then out to the meadow.
const VILLAGE_PATH: [[f32; 2]; 10] = [
    [0.0, 21.0],
    [-0.4, 13.5],
    [-0.4, 9.4],
    [0.9, 1.0],
    [0.6, -4.8],
    [-4.8, -6.0],
    [-6.6, -3.2],
    [-2.6, 0.9],
    [0.0, 4.4],
    [0.2, 16.0],
];

/// Waypoints of the automatic walk: meadow, great tree, grove, lake shore.
const PATH: [[f32; 2]; 10] = [
    [0.0, 0.0],
    [-6.0, -22.0],
    [-18.0, -36.0],
    [-40.0, -44.0],
    [-58.0, -28.0],
    [-50.0, 2.0],
    [-26.0, 26.0],
    [6.0, 34.0],
    [26.0, 18.0],
    [18.0, 2.0],
];

/// Position and heading after `t` seconds: a closed Catmull-Rom loop walked at
/// about 2.5 m/s, with a slow look to both sides.
pub fn path(t: f32) -> ([f32; 2], f32, f32) {
    if village::site().is_some() {
        village_path(t)
    } else {
        around(&PATH, (0.0, 0.0), t)
    }
}

pub fn village_path(t: f32) -> ([f32; 2], f32, f32) {
    around(&VILLAGE_PATH, village::ORIGIN, t)
}

fn around(path: &[[f32; 2]; 10], origin: (f32, f32), t: f32) -> ([f32; 2], f32, f32) {
    const SEGMENT: f32 = 9.0;
    let at = |t: f32| {
        let u = (t / SEGMENT).rem_euclid(path.len() as f32);
        let i = u as usize;
        let f = u - i as f32;
        let p = |k: usize| path[(i + k + path.len() - 1) % path.len()];
        let (a, b, c, d) = (p(0), p(1), p(2), p(3));
        std::array::from_fn::<f32, 2, _>(|k| {
            0.5 * (2.0 * b[k]
                + (c[k] - a[k]) * f
                + (2.0 * a[k] - 5.0 * b[k] + 4.0 * c[k] - d[k]) * f * f
                + (3.0 * b[k] - a[k] - 3.0 * c[k] + d[k]) * f * f * f)
        })
    };
    let here = at(t);
    let ahead = at(t + 1.2);
    let heading = (ahead[0] - here[0]).atan2(-(ahead[1] - here[1]));
    ([here[0] + origin.0, here[1] + origin.1], heading + (t * 0.21).sin() * 0.55, -0.13 + (t * 0.13).sin() * 0.07)
}

#[cfg(test)]
impl Player {
    fn restore(&mut self, world: &World, x: f32, y: f32, z: f32, yaw: f32) {
        self.settle(world, x, y, z, yaw, -0.14);
    }
}

#[cfg(test)]
#[path = "robot.rs"]
mod robot;

#[cfg(test)]
mod tests {
    use super::*;

    const W: World = World { seed: 7 };

    #[test]
    fn walking_never_goes_out_of_its_depth() {
        let mut p = Player::new(&W);
        let mut state = 12345u32;
        let mut stick = [0.0, 1.0];
        for i in 0..100_000 {
            if i % 240 == 0 {
                state = state.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
                stick = [(state >> 8 & 255) as f32 / 127.5 - 1.0, (state >> 20 & 255) as f32 / 127.5 - 1.0];
            }
            p.step(&W, 1.0 / 60.0, stick, [0.0, 0.0], 4.2);
            assert!(W.height(p.x, p.z) >= WADE);
        }
    }

    #[test]
    fn walking_into_the_lake_wades() {
        let mut p = Player::new(&W);
        let (lx, lz) = crate::world::terrain::LAKE;
        let yaw = (lx - p.x).atan2(-(lz - p.z));
        p.place(&W, p.x, p.z, yaw, 0.0);
        for _ in 0..1800 {
            p.step(&W, 1.0 / 60.0, [0.0, 1.0], [0.0, 0.0], 4.2);
        }
        assert!(p.feet()[1] < -0.3, "{:?}", p.feet());
    }

    #[test]
    fn the_last_step_is_remembered_over_one_still_picture() {
        let held = super::remembered([0.02, 0.0, 0.0], [0.001, 0.0, 0.0]);
        assert!((held[0] - 0.002).abs() < 1e-6, "{held:?}");
        // Only once, and never over a step that moves.
        assert_eq!(super::remembered(held, [0.0; 3]), [0.0; 3]);
        assert_eq!(super::remembered([0.02, 0.0, 0.0], [-0.01, 0.0, 0.0]), [-0.01, 0.0, 0.0]);
    }

    #[test]
    fn the_nudge_does_not_turn_the_eye_back() {
        let last = [0.02, 0.0, 0.0];
        // The arm holds still and the nudge pulls back: the pull is taken out.
        let own = [-0.02, 0.01, 0.0];
        assert_eq!(super::not_back(last, own, own, 0.025), [0.0, 0.01, 0.0]);
        // Going on, or coming from a still eye: left alone.
        assert_eq!(super::not_back(last, last, own, 0.025), own);
        assert_eq!(super::not_back([0.0; 3], own, own, 0.025), own);
        // Against a long step back of the arm, only as fast as the nudge goes.
        let kept = super::not_back(last, [-0.2, 0.0, 0.0], [0.0; 3], 0.025);
        assert!((kept[0] - 0.025).abs() < 1e-6 && kept[1] == 0.0);
    }

    #[test]
    fn pushing_forward_moves_towards_the_heading() {
        let mut p = Player::new(&W);
        for _ in 0..60 {
            p.step(&W, 1.0 / 60.0, [0.0, 1.0], [0.0, 0.0], 4.0);
        }
        assert!(p.z < -3.0 && p.x.abs() < 1.0, "{} {}", p.x, p.z);
    }

    #[test]
    fn the_sprint_builds_up_past_the_run_and_brakes() {
        let mut p = Player::new(&W);
        p.place(&W, -40.0, -44.0, 0.0, 0.0);
        let go = |p: &mut Player, frames: u32, stick: f32| {
            for _ in 0..frames {
                p.step(&W, 1.0 / 60.0, [0.0, stick], [0.0, 0.0], 4.2);
            }
            p.speed()
        };
        // Running straight for long is not a sprint.
        assert!((go(&mut p, 150, 1.0) - 4.2).abs() < 0.05);
        assert!(p.rush() < 0.01);
        p.sprint(true);
        let soon = go(&mut p, 12, 1.0);
        assert!(soon > 4.5 && soon < 6.0, "{soon}");
        assert!((go(&mut p, 90, 1.0) - 4.2 * SPRINT).abs() < 0.05);
        assert!(p.rush() > 0.9);
        p.sprint(false);
        assert!((go(&mut p, 30, 1.0) - 4.2).abs() < 0.05);
        assert!(go(&mut p, 30, 0.0) < 0.01);
        assert!(!p.take_bump(), "open ground");
    }

    #[test]
    fn the_trial_path_is_dry_and_smooth() {
        let mut last = path(0.0).0;
        for i in 1..1200 {
            let p = path(i as f32 * 0.1).0;
            assert!(W.height(p[0], p[1]) > 0.35, "{p:?}");
            assert!((p[0] - last[0]).hypot(p[1] - last[1]) < 0.8);
            last = p;
        }
    }
}
