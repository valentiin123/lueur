use super::*;
use crate::routines::ROUTINES;

const DT: f32 = 1.0 / 60.0;
const OPEN: fn([f32; 3], [f32; 3], f32) -> bool = |_, _, _| true;

fn glows() -> Glows {
    Glows::new(|_, _| 0.0)
}

fn run(g: &mut Glows, seconds: f32, feet: [f32; 3], speed: f32) -> u32 {
    (0..(seconds / DT) as u32).fold(0, |e, _| e | g.update(DT, feet, speed, OPEN))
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
    g.update(DT, FAR, 0.0, OPEN);
    last = *g.sprites();
    let check = |g: &Glows, last: &mut [Sprite; SPRITES]| {
        // The trail hangs from the hero's feet, which this walk teleports up.
        for (now, was) in g.sprites()[..TRAIL_AT].iter().zip(last.iter()) {
            // A dark light may be moved: nobody sees it.
            if was.colour[3] > 0.05 && now.colour[3] > 0.05 {
                assert!((0..3).all(|k| (now.at[k] - was.at[k]).abs() < 0.3), "{was:?} {now:?}");
            }
            assert!((now.colour[3] - was.colour[3]).abs() < 0.1, "{was:?} {now:?}");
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
        events |= g.update(DT, [feet[0], up, feet[2]], if d < 0.3 { 0.0 } else { 4.0 }, OPEN);
        check(&g, &mut last);
    }
    assert_eq!(events, PICKED | GIVEN | LIT | ALL_LIT);
    assert!(g.all_lit());
    for _ in 0..600 {
        g.update(DT, FAR, 0.0, OPEN);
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

#[test]
fn a_called_glow_stops_at_a_wall_and_can_still_go_home() {
    let mut g = glows();
    let home = g.glows[2].home;
    let wall = home[0] + 2.0;
    let open = |a: [f32; 3], b: [f32; 3], _: f32| a[0].max(b[0]) < wall;
    g.glows[2].called = true;
    let feet = [home[0] + 6.0, 0.0, home[2]];
    for _ in 0..600 {
        g.update(DT, feet, 2.0, open);
        assert!(g.glows[2].at[0] < wall);
    }
    assert!(g.glows[2].at[0] > home[0] + 1.5);
    assert_eq!(g.glows[2].state, State::Free);
    for _ in 0..600 {
        g.update(DT, FAR, 0.0, open);
    }
    assert!(flat(g.glows[2].at, home) < 0.2, "home, give or take its swaying");
}

#[test]
fn a_damaged_save_never_breaks_the_evening() {
    let mut x = 0x9e37_79b9_7f4a_7c15u64;
    for n in 0..20_000u64 {
        x ^= x << 13;
        x ^= x >> 7;
        x ^= x << 17;
        let mut g = glows();
        // Sparse words get past the consistency check, dense ones do not.
        g.restore(if n % 2 == 0 { x } else { x & (x >> 11) & (x >> 23) });
        g.update(DT, FAR, 0.0, OPEN);
        let mut h = glows();
        h.restore(g.save());
        assert_eq!(h.save(), g.save());
    }
}

const WAY_IN: [f32; 3] = [ORIGIN.0 + 0.2, 0.0, ORIGIN.1 + 21.0];

#[test]
fn the_first_minute_leads_to_a_glow_then_to_the_lantern_then_stops() {
    let mut g = glows();
    run(&mut g, 2.0, WAY_IN, 0.0);
    let first = g.lanterns[0].at;
    assert!(g.teaching());
    assert_eq!(g.shown(WAY_IN), Some(("brioche", [first[0], first[2]])), "the baker shows the first one");
    assert!(flat(g.glance(WAY_IN).unwrap(), g.glows[0].at) < 0.01);
    assert!(g.sprites()[TRAIL_AT..].iter().any(|s| s.colour[3] > 0.5));
    assert!(g.sprites()[COLUMN_AT].colour[3] > 0.1);
    let at = under(g.glows[0].at);
    run(&mut g, 0.5, at, 0.0);
    assert_eq!(g.goal(at), Some(first), "glow in hand: to the lantern");
    for i in [3, 4] {
        let at = under(g.glows[i].home);
        run(&mut g, 0.5, at, 0.0);
    }
    let mut lit = None;
    for _ in 0..180 {
        if g.update(DT, under(first), 0.0, OPEN) & LIT != 0 {
            lit = g.just_lit();
        }
    }
    assert_eq!(lit, Some(("brioche", [first[0], first[2]])));
    assert!(!g.teaching());
    assert_eq!((g.shown(WAY_IN), g.glance(WAY_IN), g.just_lit()), (None, None, None));
    run(&mut g, 3.0, FAR, 0.0);
    assert!(g.sprites()[TRAIL_AT..].iter().all(|s| s.colour[3] < 0.01), "no trail once understood");
    run(&mut g, STALLED, FAR, 0.0);
    assert!(g.trail > 0.9, "it comes back to someone who is lost");
}

#[test]
fn given_glows_stay_in_sight_and_the_empty_places_count_down() {
    let mut g = glows();
    let places = |g: &Glows| (0..3).filter(|k| g.sprites()[PLACE_AT + k].colour[3] > 0.1).count();
    run(&mut g, 1.0, FAR, 0.0);
    assert_eq!(places(&g), 3);
    // Never quite still, or the shy one comes too.
    let at = under(g.glows[0].home);
    run(&mut g, 0.5, at, 1.0);
    let lantern = g.lanterns[0].at;
    run(&mut g, 4.0, under(lantern), 1.0);
    assert_eq!(places(&g), 2);
    let s = g.sprites()[0];
    assert!(s.colour[3] > 0.99 && flat(s.at[..3].try_into().unwrap(), lantern) < RING + 0.3);
    assert!(SPRITES * std::mem::size_of::<Sprite>() <= 4096);
}

#[test]
fn the_camera_turns_to_the_goal_only_when_left_alone() {
    let world = crate::world::terrain::World { seed: 1 };
    let mut p = crate::player::Player::new(&world);
    let [x, y, z] = p.feet();
    let aside = [x + 5.0, y, z];
    let start = p.yaw;
    p.glance(aside, DT);
    assert_eq!(p.yaw, start, "not in the first moments");
    for _ in 0..600 {
        p.step(&world, DT, [0.0; 2], [0.0; 2], 4.0);
        let was = p.yaw;
        p.glance(aside, DT);
        assert!(crate::residents::angle(was, p.yaw).abs() < 0.011, "gently");
    }
    assert!(crate::residents::angle(p.yaw, std::f32::consts::FRAC_PI_2).abs() < 0.05, "{}", p.yaw);
    p.step(&world, DT, [0.0; 2], [0.3, 0.0], 4.0);
    let mine = p.yaw;
    p.glance(aside, DT);
    assert_eq!(p.yaw, mine, "the player's hand wins");
}

#[test]
fn every_lantern_has_an_owner_and_the_baker_is_always_by_the_first() {
    for (i, (name, _)) in OWNERS.iter().enumerate() {
        assert!(ROUTINES.iter().any(|r| r.name == *name), "{name}");
        assert!(OWNERS[i + 1..].iter().all(|o| o.0 != *name), "{name} twice");
    }
    let baker = ROUTINES.iter().find(|r| r.name == OWNERS[0].0).unwrap();
    for p in baker.stops.iter().flat_map(|s| s.path) {
        assert!((p[0] - LANTERN_AT[0][0]).hypot(p[1] - LANTERN_AT[0][1]) < 8.0, "{p:?}");
    }
}

/// With `NOOLUME_VILLAGE` (run by the CI): every place is outdoors, clear of
/// walls and walkable to from the way in.
#[test]
fn the_cooked_village_holds_every_glow_in_reach() {
    let Ok(path) = std::env::var("NOOLUME_VILLAGE") else { return };
    let data = std::fs::read(path).unwrap();
    let site = crate::village::Site::parse(&crate::pack::load(&data).unwrap()).unwrap();
    // Two grids: the finer one threads narrow lanes, the coarser one climbs stairs.
    let mut seen = Vec::new();
    for cell in [0.1f32, 0.2] {
        let at = |c: (i32, i32)| (ORIGIN.0 + c.0 as f32 * cell, ORIGIN.1 + c.1 as f32 * cell);
        let start = (0, (19.0 / cell).round() as i32);
        let (x, z) = at(start);
        let mut found = std::collections::HashMap::from([(start, site.surface(x, z).unwrap())]);
        let mut todo = vec![start];
        let edge = (26.0 / cell) as i32;
        while let Some(c) = todo.pop() {
            let ((x, z), feet) = (at(c), found[&c]);
            for n in [(c.0 + 1, c.1), (c.0 - 1, c.1), (c.0, c.1 + 1), (c.0, c.1 - 1)] {
                if found.contains_key(&n) || n.0.abs() > edge || n.1.abs() > edge {
                    continue;
                }
                let (nx, nz) = at(n);
                let (px, pz) = site.walk(x, z, feet, nx - x, nz - z);
                if (px - nx).hypot(pz - nz) < cell * 0.25 {
                    found.insert(n, site.support(px, pz, feet, feet));
                    todo.push(n);
                }
            }
        }
        seen.extend(found.into_iter().map(|(c, feet)| (at(c), feet)));
    }
    let mut bad = Vec::new();
    let places = GLOW_AT.iter().enumerate().map(|(i, p)| ("glow", i, p, HEIGHTS[i % 3], REACH));
    let lanterns = LANTERN_AT.iter().enumerate().map(|(i, p)| ("lantern", i, p, LANTERN_HEIGHT, GIVE_REACH));
    for (kind, i, p, up, reach) in places.chain(lanterns) {
        let (x, z) = (p[0] + ORIGIN.0, p[1] + ORIGIN.1);
        let Some(ground) = site.surface(x, z) else {
            bad.push(format!("{kind} {i}: water"));
            continue;
        };
        let free = site.free(x, z, ground);
        let walled = site.in_solid(x, ground + up - crate::village::walk::HEIGHT * 0.5, z);
        let indoors = site.room_index(x, z).is_some();
        let near = seen.iter().any(|&((a, b), feet)| (a - x).hypot(b - z) < reach * 0.8 && (feet - ground).abs() < 0.3);
        println!("{kind} {i:2} at {p:?}: ground {ground:.2} free {free} walled {walled} indoors {indoors} walkable {near}");
        if (kind == "glow" && !free) || walled || indoors || !near {
            bad.push(format!("{kind} {i}: free {free} walled {walled} indoors {indoors} walkable {near}"));
        }
    }
    // Where the pictures are taken from (engine tests): 4.5 m away, clear sight.
    let places = GLOW_AT.iter().map(|p| (p, false)).chain(LANTERN_AT.iter().map(|p| (p, true)));
    for (p, _) in places {
        let (x, z) = (p[0] + ORIGIN.0, p[1] + ORIGIN.1);
        let ground = site.surface(x, z).unwrap();
        let spot = [4.5f32, 5.5, 3.5, 2.5, 1.5].iter().find_map(|&d| {
            (0..16).map(|k| k as f32 * TAU / 16.0).find_map(|yaw| {
                let [fx, fz] = crate::player::forward(yaw);
                let (a, b) = (x - fx * d, z - fz * d);
                open_way(&site, [x, 0.0, z], [a, 0.0, b], ground).then_some((a, b, yaw))
            })
        });
        let (a, b, yaw) = spot.unwrap_or((x, z + 3.0, 0.0));
        println!("SPOT ({a:.2}, {b:.2}, {yaw:.3}),");
    }
    let from = (ORIGIN.0, ORIGIN.1 + 19.0);
    let ground = site.surface(from.0, from.1).unwrap();
    let began = std::time::Instant::now();
    for _ in 0..1000 {
        let a = std::hint::black_box([from.0, 0.0, from.1]);
        std::hint::black_box(open_way(&site, a, [a[0], 0.0, a[2] - 8.0], ground));
    }
    println!("open_way over 8 m: {:?}", began.elapsed() / 1000);
    assert!(bad.is_empty(), "{bad:#?}");
}

/// The highest the feet go for a jump held that many frames.
fn apex(held: u32) -> f32 {
    let world = crate::world::terrain::World { seed: 1 };
    let mut p = crate::player::Player::new(&world);
    let mut top = 0.0f32;
    let mut ground = 0.0;
    for n in 0..150 {
        p.jump(n >= 30 && n < 30 + held);
        p.step(&world, DT, [0.0; 2], [0.0; 2], 4.0);
        if n == 29 {
            ground = p.feet()[1];
        } else if n > 29 {
            top = top.max(p.feet()[1] - ground);
        }
    }
    top
}

/// A tap is one frame of jump: it must be enough for a high glow.
#[test]
fn a_tap_reaches_a_high_glow_and_standing_does_not() {
    let under_it = HEIGHTS[1] - 0.45 - HERO_HEIGHT;
    assert!(HEIGHTS[1] - 0.06 > HERO_HEIGHT + 0.45);
    assert!(apex(1) > under_it + 0.06, "{}", apex(1));
}
