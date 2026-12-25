//! The iOS builds use `--locked`: every lock file that holds `lueur-core` must
//! already list its dependencies.

#[test]
fn every_lock_file_lists_the_dependencies_of_the_core() {
    let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"));
    let manifest = std::fs::read_to_string(root.join("Cargo.toml")).unwrap();
    let names: Vec<&str> = manifest
        .lines()
        .skip_while(|l| *l != "[dependencies]")
        .skip(1)
        .take_while(|l| !l.starts_with('['))
        .filter_map(|l| l.split_once('=').map(|(name, _)| name.trim()))
        .collect();
    assert!(!names.is_empty());
    for lock in ["Cargo.lock", "ffi/Cargo.lock", "../bridge/Cargo.lock"] {
        let text = std::fs::read_to_string(root.join(lock)).unwrap();
        let core = text.split("[[package]]").find(|p| p.contains("name = \"lueur-core\"")).unwrap();
        for name in &names {
            assert!(core.contains(&format!("\"{name}\"")), "{lock}: {name} missing from lueur-core");
        }
    }
}
