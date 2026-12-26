use super::*;
use crate::routines::ROUTINES;

const DT: f32 = 1.0 / 60.0;

fn glows() -> Glows {
    Glows::new(|_, _| 0.0)
}

fn run(g: &mut Glows, seconds: f32, feet: [f32; 3], speed: f32) -> u32 {
    (0..(seconds / DT) as u32).fold(0, |e, _| e | g.update(DT, feet, speed))
}

fn under(p: [f32; 3]) -> [f32; 3] {
    [p[0], 0.0, p[2]]
}

const FAR: [f32; 3] = [500.0, 0.0, 500.0];

#[test]
fn every_place_is_on_a_route_and_lanterns_stand_apart() {
    for p in GLOW_AT.iter().chain(&LANTERN_AT) {
        let on = ROUTINES.iter().any(|r| {
            r.start == *p || r.stops.iter().any(|s| s.path.iter().any(|q| (q[0] - p[0]).hypot(q[1] - p[1]) < 0.02))
        });
        assert!(on, "{p:?}");
    }
    for (i, a) in LANTERN_AT.iter().enumerate() {
        assert!(LANTERN_AT[i + 1..].iter().all(|b| (a[0] - b[0]).hypot(a[1] - b[1]) > 2.0 * GIVE_REACH), "{a:?}");
    }
}

#[test]
fn a_high_glow_needs_a_jump() {
    let mut g = glows();
    let at = under(g.glows[1].home);
    run(&mut g, 1.0, at, 0.0);
    assert_eq!(g.glows[1].state, State::Free);
    run(&mut g, 0.1, [at[0], 1.0, at[2]], 0.0);
    assert_eq!(g.glows[1].state, State::Held);
}

#[test]
fn a_shy_glow_draws_back_then_comes_to_a_still_hero() {
    let mut g = glows();
    let home = g.glows[2].home;
    let feet = [home[0] + 1.5, 0.0, home[2]];
    run(&mut g, 1.0, feet, 3.0);
    assert!(g.glows[2].at[0] < home[0] - 0.7);
    run(&mut g, 2.0, feet, 0.0);
    assert_eq!(g.glows[2].state, State::Held);
}

#[test]
fn a_touch_on_it_calls_a_shy_glow() {
    let mut g = glows();
    let at = g.glows[2].at;
    // Looks straight down +Z: the glow lands in the middle of the screen.
    let mut m = [0.0; 16];
    (m[0], m[5], m[15]) = (1.0, 1.0, 1.0);
    (m[12], m[13]) = (-at[0], -at[1]);
    let feet = [at[0] + 6.0, 0.0, at[2]];
    assert!(!g.touch([10.0, 10.0], [844.0, 390.0], &m, feet));
    assert!(g.touch([422.0, 195.0], [844.0, 390.0], &m, feet));
    run(&mut g, 4.0, feet, 2.0);
    assert_eq!(g.glows[2].state, State::Held);
}

#[test]
fn a_whole_evening_lights_every_lantern_without_a_jump_in_anything() {
    let mut g = glows();
    let mut events = 0;
    let mut last = [Sprite::default(); SPRITES];
    g.update(DT, FAR, 0.0);
    let check = |g: &Glows, last: &mut [Sprite; SPRITES]| {
        for (now, was) in g.sprites().iter().zip(last.iter()) {
            if was.at[3] > 0.0 {
                assert!((0..3).all(|k| (now.at[k] - was.at[k]).abs() < 0.3), "{was:?} {now:?}");
                assert!((now.colour[3] - was.colour[3]).abs() < 0.1);
            }
        }
        *last = *g.sprites();
    };
    // Walks in straight lines at a running pace: to a free glow while the hands
    // are not full, to an unlit lantern otherwise, jumping under the high ones.
    let mut feet = [ORIGIN.0, 0.0, ORIGIN.1 + 21.0];
    for _ in 0..60_000 {
        let free = g.glows.iter().position(|w| w.state == State::Free);
        let lantern = g.lanterns.iter().position(|l| l.count < FULL);
        let Some(lantern) = lantern else { break };
        let target = match free {
            Some(i) if g.held() < FULL => under(g.glows[i].at),
            _ => under(g.lanterns[lantern].at),
        };
        let d = flat(target, feet);
        let step = (4.0 * DT / d.max(0.001)).min(1.0);
        feet = [feet[0] + (target[0] - feet[0]) * step, 0.0, feet[2] + (target[2] - feet[2]) * step];
        let up = if d < 0.3 { 1.0 } else { 0.0 };
        events |= g.update(DT, [feet[0], up, feet[2]], if d < 0.3 { 0.0 } else { 4.0 });
        check(&g, &mut last);
    }
    assert_eq!(events, PICKED | GIVEN | LIT | ALL_LIT);
    assert!(g.all_lit());
    for _ in 0..600 {
        g.update(DT, FAR, 0.0);
        check(&g, &mut last);
    }
    assert!(g.sprites()[..GLOWS].iter().all(|s| s.colour[3] > 0.99));
}

#[test]
fn the_save_comes_back_and_nonsense_is_ignored() {
    let mut g = glows();
    let at = under(g.glows[0].home);
    run(&mut g, 0.5, at, 0.0);
    let lantern = under(g.lanterns[3].at);
    run(&mut g, 0.5, lantern, 0.0);
    let other = under(g.glows[3].home);
    run(&mut g, 0.5, other, 0.0);
    let saved = g.save();
    let mut h = glows();
    h.restore(saved);
    assert_eq!(h.save(), saved);
    assert_eq!(h.lanterns[3].count, 1);
    h.restore(u64::MAX);
    assert_eq!(h.save(), saved);
}
