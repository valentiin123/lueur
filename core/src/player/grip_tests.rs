use super::*;
use crate::pompli::{Input, Pompli};
use crate::world::solids::Solid;

const W: World = World { seed: crate::game::SEED };
const DT: f32 = 1.0 / 60.0;

/// Climbable trees of the open country, of every kind met.
fn trees() -> Vec<Tree> {
    let mut out: Vec<Tree> = Vec::new();
    for (cx, cz) in [(-24.0, -46.0), (-96.0, 32.0), (60.0, 90.0), (150.0, -120.0), (-200.0, -180.0)] {
        let mut at = Vec::new();
        solids::near(&W, cx, cz, |s| {
            if let Solid::Trunk { x, z, .. } = *s {
                if (x - cx).hypot(z - cz) < 60.0 && W.height(x, z) > 0.6 {
                    at.push([x, z]);
                }
            }
        });
        out.extend(at.into_iter().step_by(7).filter_map(|[x, z]| climb::find(&W, x, z)));
    }
    let great = crate::world::terrain::GREAT_TREE;
    out.push(climb::find(&W, great.0, great.1).expect("great tree"));
    out
}

/// A player standing before `tree` on side `angle`, looking at it.
fn before(tree: &Tree, angle: f32) -> Option<Player> {
    let (x, z) = (tree.foot[0] + angle.sin() * (tree.clear + 0.1), tree.foot[2] + angle.cos() * (tree.clear + 0.1));
    let ground = support(&W, x, z, W.height(x, z));
    if !solids::free(&W, x, z, ground) || (ground - tree.foot[1]).abs() > 0.5 {
        return None;
    }
    let mut p = Player::new(&W);
    p.place(&W, x, z, (tree.foot[0] - x).atan2(-(tree.foot[2] - z)), -0.14);
    ((p.x - x).hypot(p.z - z) < 0.01).then_some(p)
}

fn run(p: &mut Player, frames: u32, stick: [f32; 2]) {
    for _ in 0..frames {
        p.step(&W, DT, stick, [0.0, 0.0], 4.2);
    }
}

fn jump(p: &mut Player, stick: [f32; 2], frames: u32) {
    p.jump(true);
    run(p, frames, stick);
    p.jump(false);
}

fn caught(tree: &Tree, angle: f32) -> Option<Player> {
    let mut p = before(tree, angle)?;
    jump(&mut p, [0.0, 1.0], 20);
    p.grip().is_some().then_some(p)
}

/// Walks off in the way that takes him furthest from the trunk.
fn walks_away(p: &mut Player, tree: &Tree) {
    let (dx, dz) = (p.x - tree.foot[0], p.z - tree.foot[2]);
    p.yaw = dx.atan2(-dz);
    (p.heading, p.since_look) = (p.yaw, 0.0);
    let at = (p.x, p.z);
    run(p, 40, [0.0, 1.0]);
    assert!(p.grip().is_none() && (p.x - at.0).hypot(p.z - at.1) > 0.3, "stuck at {at:?} {tree:?}");
}

#[test]
fn only_a_jump_towards_a_tree_catches_it() {
    let (mut tried, mut held) = (0, 0);
    for tree in trees() {
        let Some(mut p) = before(&tree, 1.0) else { continue };
        tried += 1;
        run(&mut p, 60, [0.0, 1.0]);
        assert!(p.grip().is_none(), "caught on foot");
        let Some(mut p) = before(&tree, 1.0) else { continue };
        jump(&mut p, [0.0, -1.0], 40);
        assert!(p.grip().is_none(), "caught going away");
        held += u32::from(caught(&tree, 1.0).is_some());
    }
    println!("GRIP caught {held} of {tried}");
    assert!(tried > 20 && held * 10 >= tried * 9);
    // Nothing else is held: jumps pushed forward all over the open land.
    let mut p = Player::new(&W);
    for i in 0..600 {
        let (x, z) = ((i % 25) as f32 * 9.0 - 110.0, (i / 25) as f32 * 9.0 - 110.0);
        if W.height(x, z) < 0.6 || climb::find(&W, x, z).is_some() {
            continue;
        }
        p.place(&W, x, z, 0.3, -0.14);
        if climb::find(&W, p.x, p.z).is_some() {
            continue;
        }
        jump(&mut p, [0.0, 0.5], 12);
        assert!(p.grip().is_none() || climb::find(&W, p.x, p.z).is_some());
    }
}

#[test]
fn up_out_along_the_limb_and_back_down() {
    let (mut limbs, mut done) = (0, 0);
    for tree in trees().into_iter().filter(|t| t.fork[1] - t.foot[1] < 6.0) {
        let Some(mut p) = caught(&tree, 2.0) else { continue };
        done += 1;
        let start = p.height;
        run(&mut p, 60, [0.0, 1.0]);
        assert!(p.height > start + 0.2 || p.grip().unwrap().place != Place::Trunk);
        // The limb is taken on the side he caught it from.
        let tree = p.grip().unwrap().tree;
        run(&mut p, 480, [0.0, 1.0]);
        if tree.limb.is_some() {
            assert_ne!(p.grip().unwrap().place, Place::Trunk, "{tree:?}");
            limbs += 1;
            run(&mut p, 40, [0.0, 0.0]);
            assert_eq!(p.grip().unwrap().place, Place::Limb);
            // Out towards the tip, then sat.
            let (a, b) = (tree.fork, tree.limb.unwrap());
            p.yaw = (b[0] - a[0]).atan2(-(b[2] - a[2]));
            (p.heading, p.since_look) = (p.yaw, 0.0);
            let from = (p.x, p.z);
            run(&mut p, 60, [0.0, 1.0]);
            assert!((p.x - from.0).hypot(p.z - from.1) > 0.15, "moved {from:?} -> {:?} {:?} {:?}", p.feet(), p.grip(), tree);
            run(&mut p, 120, [0.0, 0.0]);
            assert!(p.hold().unwrap().sit > 0.99);
            // Back to the trunk.
            p.yaw = (a[0] - b[0]).atan2(-(a[2] - b[2]));
            (p.heading, p.since_look) = (p.yaw, 0.0);
            run(&mut p, 240, [0.0, 1.0]);
            run(&mut p, 5, [0.0, 0.0]);
            assert_eq!(p.grip().unwrap().place, Place::Trunk, "{tree:?}");
        }
        // Down until he lets go at the foot, not walking on from there.
        for _ in 0..360 {
            if p.grip().is_some() {
                run(&mut p, 1, [0.0, -1.0]);
            }
        }
        run(&mut p, 60, [0.0, 0.0]);
        assert!(p.grip().is_none() && !p.airborne(), "{tree:?} {:?}", p.feet());
        assert!(solids::free(&W, p.x, p.z, p.height + 0.01), "inside {tree:?}");
        walks_away(&mut p, &tree);
    }
    println!("GRIP climbed {done}, limbs {limbs}");
    assert!(done > 15 && limbs > 8);
}

#[test]
fn letting_go_never_traps() {
    let mut leaps = 0;
    for tree in trees() {
        for k in 0..4 {
            for (climbed, stick) in [(0, [0.0, 0.0]), (90, [0.0, 0.0]), (200, [0.0, 1.0])] {
                let Some(mut p) = caught(&tree, k as f32 * 1.6) else { continue };
                run(&mut p, climbed, [0.0, 1.0]);
                run(&mut p, 10, [0.0, 0.0]);
                // Leaping, even while still pushing at the tree.
                jump(&mut p, stick, 5);
                assert!(p.grip().is_none());
                leaps += 1;
                run(&mut p, 150, [0.0, 0.0]);
                if p.grip().is_some() {
                    continue;
                }
                assert!(!p.airborne() && solids::free(&W, p.x, p.z, p.height + 0.01), "{tree:?} {:?}", p.feet());
                walks_away(&mut p, &tree);
            }
        }
    }
    println!("GRIP leaps {leaps}");
    assert!(leaps > 100);
}

#[test]
fn hands_hold_the_bark_and_stay_put() {
    let (mut worst, mut slip, mut most, mut frames) = (0.0f32, 0.0f32, 1.0f32, 0);
    for tree in trees().into_iter().filter(|t| t.fork[1] - t.foot[1] < 6.0) {
        let Some(mut p) = before(&tree, 0.5) else { continue };
        let mut pompli = Pompli::default();
        let mut was: [Option<([f32; 3], [f32; 3])>; 2] = [None; 2];
        for f in 0..200 {
            p.jump((10..25).contains(&f));
            p.step(&W, DT, [0.0, if f < 10 { 0.0 } else { 1.0 }], [0.0, 0.0], 4.2);
            pompli.hold(p.hold());
            let input = Input {
                at: p.feet(),
                view_yaw: p.yaw,
                airborne: p.airborne(),
                ground: tree.foot[1],
                // The stick held forward, as the game reports it.
                pushing: true,
                indoor: 0.0,
                bump: false,
                resident: None,
                room: [0.0, 0.0, 1.0],
            };
            pompli.update(DT, &input, p.view(&W).eye, 24_000);
            assert!(p.grip().is_none() || pompli.reaction() != Some(crate::pompli::Reaction::Effort), "pushing a wall while climbing");
            most = most.max(pompli.stretch()[0]).max(pompli.stretch()[1]);
            let Some(hands) = p.hold().filter(|h| h.age > 0.4).and_then(|h| h.hands) else {
                was = [None; 2];
                continue;
            };
            for i in 0..2 {
                let at = pompli.hand(i);
                let gap = (0..3).map(|c| (at[c] - hands[i][c]).powi(2)).sum::<f32>().sqrt();
                worst = worst.max(gap);
                frames += 1;
                // Same hold as the frame before: the hand has not moved.
                if let Some((hold, hand)) = was[i] {
                    if (0..3).all(|c| (hold[c] - hands[i][c]).abs() < 1e-5) {
                        slip = slip.max((0..3).map(|c| (at[c] - hand[c]).powi(2)).sum::<f32>().sqrt());
                    }
                }
                was[i] = Some((hands[i], at));
            }
        }
    }
    println!("GRIP hands {frames}: gap {:.1} mm, slip {:.2} mm, stretch {most:.2}", worst * 1000.0, slip * 1000.0);
    assert!(frames > 1000 && worst <= 0.02 && slip <= 0.001 && most <= 1.7);
}
