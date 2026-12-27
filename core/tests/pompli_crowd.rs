//! Village levels of detail: nothing jumps, what is off screen is left out.
use lueur_core::math::{look_at, mul, perspective_reversed};
use lueur_core::pompli::Uniform;
use lueur_core::pompli_crowd::{BUDGET, FLOOR, flat, prepare, share};

const STRANDS: u32 = 22_024;

fn at(x: f32, z: f32) -> [Uniform; 2] {
    let mut u = Uniform::default();
    (u.root, u.extra[0]) = ([x, 0.0, z, 1.5], 1.0);
    [u, u]
}

fn camera() -> [f32; 16] {
    let view = look_at([0.0, 1.0, 0.0], [0.0, 1.0, -10.0]);
    mul(&perspective_reversed(0.9, 0.46, 0.17, 200.0), &view)
}

#[test]
fn levels_never_jump() {
    let mut before = (share(1.0), flat(1.0));
    for cm in 100..4000 {
        let d = cm as f32 * 0.01;
        let now = (share(d), flat(d));
        assert!((now.0 - before.0).abs() < 0.006 && (now.1 - before.1).abs() < 0.004, "{d}");
        assert!(now.0 >= FLOOR && now.0 <= 1.0);
        before = now;
    }
}

#[test]
fn only_what_is_in_front_is_kept_and_the_crowd_is_capped() {
    let members = [at(0.0, -5.0), at(0.0, 8.0), at(40.0, -5.0), at(0.0, -20.0)];
    let mut out = [[Uniform::default(); 2]; 4];
    let n = prepare(&camera(), [0.0, 1.0, 0.0], STRANDS, &members, &mut out);
    assert_eq!(n, 2);
    assert_eq!((out[0][0].root[2], out[1][0].root[2]), (-5.0, -20.0));

    let close: Vec<_> = (0..20).map(|i| at(0.1 * i as f32 - 1.0, -4.0)).collect();
    let mut out = vec![[Uniform::default(); 2]; 20];
    let n = prepare(&camera(), [0.0, 1.0, 0.0], STRANDS, &close, &mut out);
    let total: f32 = out[..n].iter().map(|m| m[0].turn[3]).sum();
    assert!(n == 20 && total <= BUDGET * 1.001, "{n} {total}");
}
