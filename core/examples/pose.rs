// Probe: the palette of one clip at one time, to compare with the glTF.
//   cargo run --release --example pose -- characters.nchr model clip seconds
use lueur_core::character::{Anim, Animator, Library};

fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    let library = Library::parse(&lueur_core::pack::load(&std::fs::read(&a[0]).expect("read")).expect("pack")).expect("library");
    let model = library.models.iter().find(|m| m.name == a[1]).expect("model");
    let anim = [Anim::Idle, Anim::Walk, Anim::Run, Anim::Jump, Anim::Sit, Anim::Talk, Anim::Wave, Anim::Peck]
        .into_iter()
        .find(|&x| model.clip(x).is_some_and(|c| c.name == a[2]))
        .expect("clip");
    let mut animator = Animator::new(anim);
    let mut rate = [0.0; 8];
    rate[anim as usize] = 1.0;
    animator.advance(model, anim, a[3].parse().expect("seconds"), &rate);
    let mut out = vec![0.0; model.bones.len() * 12];
    animator.pose(model, [0.0; 3], 0.0, 1.0, &mut out);
    for v in out {
        println!("{v}");
    }
}
