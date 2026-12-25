//! Where the walker may stand, on any number of levels. A position is only ever
//! taken when it is free, so the walker cannot end up inside a shape or shut in
//! by two of them. No allocation; a step costs a few passes over some 300 boxes.

use super::{Block, INDOOR_RADIUS, PLAYER_RADIUS, Site, push_out};

/// Highest rise walked onto without jumping.
pub const STEP: f32 = 0.3;
/// Height of the walker, from its feet.
pub const HEIGHT: f32 = 0.9;

/// A floor above the ground, or a flight of stairs (`rise` > 0): its top goes
/// from `block.height[1] - rise` at local -z to `block.height[1]` at local +z.
/// `block.height[0]` is the underside, the ceiling of whoever is below.
pub struct Deck {
    pub block: Block,
    pub rise: f32,
}

impl Deck {
    fn top(&self, x: f32, z: f32) -> Option<f32> {
        let p = self.block.local(x, z);
        if p[0].abs() > self.block.half[0] || p[1].abs() > self.block.half[1] {
            return None;
        }
        let along = (p[1] / self.block.half[1].max(1e-3) + 1.0) * 0.5;
        Some(self.block.height[1] - self.rise * (1.0 - along))
    }
}

/// Whether a body standing at `feet` meets the height range of `b`.
fn level(b: &Block, feet: f32) -> bool {
    b.height[0] < feet + HEIGHT && b.height[1] > feet + STEP
}

fn overlaps(b: &Block, x: f32, z: f32, radius: f32) -> bool {
    let p = b.local(x, z);
    p[0].abs() < b.half[0] + radius - 0.004 && p[1].abs() < b.half[1] + radius - 0.004
}

impl Site {
    /// Every upright shape near `(x, z)` at this height, with the radius to keep.
    fn solids(&self, x: f32, z: f32, feet: f32) -> impl Iterator<Item = (&Block, f32)> {
        let rooms = self
            .rooms
            .iter()
            .filter(move |r| (r.inside.x - x).hypot(r.inside.z - z) < 8.0)
            .flat_map(|r| r.walls.iter().chain(&r.furniture))
            .map(|b| (b, INDOOR_RADIUS));
        self.boxes
            .iter()
            .chain(&self.rails)
            .map(|b| (b, PLAYER_RADIUS))
            .chain(rooms)
            .filter(move |(b, _)| level(b, feet))
    }

    /// The height stood on at `(x, z)` by someone whose feet are at `feet`: the
    /// highest floor not above a step, `land` standing for the ground itself.
    pub fn support(&self, x: f32, z: f32, feet: f32, land: f32) -> f32 {
        let ground = self.surface(x, z).unwrap_or(land);
        self.decks.iter().filter_map(|d| d.top(x, z)).filter(|&t| t <= feet + STEP).fold(ground, f32::max)
    }

    /// The lowest underside above the head of someone at `(x, z, feet)`.
    pub fn ceiling(&self, x: f32, z: f32, feet: f32) -> f32 {
        let floors = self
            .decks
            .iter()
            .filter(|d| d.top(x, z).is_some() && d.block.height[0] >= feet + HEIGHT - 0.05)
            .map(|d| d.block.height[0]);
        // A room closes over whoever is in it, unless stairs lead out of it.
        let room = self
            .rooms
            .iter()
            .filter(|r| overlaps(&r.inside, x, z, 0.0) && !self.decks.iter().any(|d| d.top(x, z).is_some()))
            .map(|r| r.inside.height[1])
            .filter(|&c| c >= feet + HEIGHT - 0.05);
        floors.chain(room).fold(f32::INFINITY, f32::min)
    }

    /// Whether the walker may be at `(x, z)` with its feet at `feet`.
    pub fn free(&self, x: f32, z: f32, feet: f32) -> bool {
        if self.outside(x, z) > 2.0 {
            return true;
        }
        let wet = self.flag(x, z) & 2 != 0 && !self.on_bridge(x, z);
        !wet && self.surface(x, z).is_none_or(|g| g <= feet + STEP)
            // The side of stairs and the edge of a floor at body height.
            && !self.decks.iter().any(|d| d.top(x, z).is_some_and(|t| t > feet + STEP && d.block.height[0] < feet + HEIGHT))
            && !self.circles.iter().any(|&[cx, cz, r]| (x - cx).hypot(z - cz) < r + PLAYER_RADIUS - 0.004)
            && !self.solids(x, z, feet).any(|(b, r)| overlaps(b, x, z, r))
    }

    /// `(x, z)` pushed out of the shapes it overlaps.
    fn pushed(&self, mut x: f32, mut z: f32, feet: f32) -> (f32, f32) {
        for _ in 0..3 {
            for &[cx, cz, radius] in &self.circles {
                let (dx, dz) = (x - cx, z - cz);
                let (d, r) = (dx.hypot(dz), radius + PLAYER_RADIUS);
                if d < r && d > 1e-4 {
                    (x, z) = (cx + dx / d * r, cz + dz / d * r);
                }
            }
            for (b, r) in self.solids(x, z, feet) {
                push_out(b, &mut x, &mut z, r);
            }
        }
        (x, z)
    }

    /// One short move (under the radius of the walker), sliding along what is in
    /// the way. Returns a free position, or the one it started from.
    pub fn walk(&self, x: f32, z: f32, feet: f32, dx: f32, dz: f32) -> (f32, f32) {
        if !self.free(x, z, feet) {
            return self.nearest_free(x, z, feet);
        }
        // Straight and pushed back; then turned more and more, both ways, which
        // runs along walls the push cannot solve and slips round corners.
        const TURNS: [(f32, f32); 7] = [(1.0, 0.0), (0.866, 0.5), (0.866, -0.5), (0.5, 0.866), (0.5, -0.866), (0.17, 0.985), (0.17, -0.985)];
        for (c, s) in TURNS {
            let (mx, mz) = ((dx * c - dz * s) * c, (dx * s + dz * c) * c);
            let (px, pz) = self.pushed(x + mx, z + mz, feet);
            if (px - x).hypot(pz - z) <= dx.hypot(dz) * 1.5 && self.free(px, pz, feet) {
                return (px, pz);
            }
        }
        (x, z)
    }

    /// The closest free place, searched on growing rings.
    pub fn nearest_free(&self, x: f32, z: f32, feet: f32) -> (f32, f32) {
        if self.free(x, z, feet) {
            return (x, z);
        }
        for ring in 1..60 {
            let r = ring as f32 * 0.1;
            for k in 0..24 {
                let (s, c) = (k as f32 * std::f32::consts::TAU / 24.0).sin_cos();
                if self.free(x + r * c, z + r * s, feet) {
                    return (x + r * c, z + r * s);
                }
            }
        }
        (x, z)
    }
}

#[cfg(test)]
mod tests {
    use super::super::{LEVEL, ORIGIN, tests::tiny};
    use super::*;

    /// A mock of two levels: stairs going south to north, a floor, a railing.
    fn two_levels() -> Site {
        let mut s = Site::parse(&tiny()).unwrap();
        let block = |x: f32, z: f32, hx: f32, hz: f32, y0: f32, y1: f32| Block {
            x: x + ORIGIN.0,
            z: z + ORIGIN.1,
            half: [hx, hz],
            sin: 0.0,
            cos: 1.0,
            height: [LEVEL + y0, LEVEL + y1],
        };
        // Stairs over z -6..-3 rising towards +z, floor over z -3..1 at 1.8 m.
        s.decks.push(Deck { block: block(-10.0, -4.5, 0.6, 1.5, 0.0, 1.8), rise: 1.8 });
        s.decks.push(Deck { block: block(-10.0, -1.0, 2.0, 2.0, 1.6, 1.8), rise: 0.0 });
        for (x, z, hx, hz) in [(-12.0, -1.0, 0.05, 2.0), (-8.0, -1.0, 0.05, 2.0), (-10.0, 1.0, 2.0, 0.05)] {
            s.rails.push(block(x, z, hx, hz, 1.8, 3.3));
        }
        s
    }

    fn go(s: &Site, p: &mut (f32, f32, f32), dx: f32, dz: f32, steps: usize) {
        for _ in 0..steps {
            (p.0, p.1) = s.walk(p.0, p.1, p.2, dx, dz);
            p.2 = s.support(p.0, p.1, p.2, LEVEL);
        }
    }

    #[test]
    fn stairs_lead_to_the_floor_and_back_and_the_railing_holds() {
        let s = two_levels();
        let mut p = (ORIGIN.0 - 10.0, ORIGIN.1 - 7.0, LEVEL);
        go(&s, &mut p, 0.0, 0.05, 120);
        assert!((p.2 - LEVEL - 1.8).abs() < 0.01 && p.1 > ORIGIN.1 - 2.0, "{p:?}");
        // Against the three railings, straight and aslant: it stays up there.
        for (dx, dz) in [(0.05, 0.0), (-0.05, 0.0), (0.0, 0.05), (0.04, 0.04), (-0.04, 0.04)] {
            go(&s, &mut p, dx, dz, 120);
            assert!(p.2 > LEVEL + 1.7 && s.free(p.0, p.1, p.2), "{p:?}");
        }
        // Back to the head of the stairs and down.
        p = (ORIGIN.0 - 10.0, ORIGIN.1 - 2.0, LEVEL + 1.8);
        go(&s, &mut p, 0.0, -0.05, 120);
        assert!((p.2 - LEVEL).abs() < 0.01, "{p:?}");
    }

    #[test]
    fn under_a_floor_there_is_a_ceiling_and_stairs_have_sides() {
        let s = two_levels();
        let mut p = (ORIGIN.0 - 11.5, ORIGIN.1 - 1.0, LEVEL);
        go(&s, &mut p, 0.05, 0.0, 20);
        assert_eq!(p.2, LEVEL);
        assert_eq!(s.ceiling(p.0, p.1, p.2), LEVEL + 1.6);
        let mut p = (ORIGIN.0 - 12.0, ORIGIN.1 - 4.0, LEVEL);
        go(&s, &mut p, 0.05, 0.0, 100);
        assert!(p.0 < ORIGIN.0 - 10.6 && p.2 == LEVEL, "{p:?}");
    }
}
