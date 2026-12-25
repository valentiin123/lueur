# Collisions et caméra (branche `fix/camera-collisions`)

## Fait
- Robot de test `core/src/robot.rs` : parcourt le village cuit, juge contre les triangles réels.
- Collisions à plusieurs niveaux `core/src/walk.rs` (format `floors` v1) ; caméra balayée sur un champ de distance `core/src/sight.rs` ; saut, ressorts et voiles tramés (`player.rs`, `village.rs`).
- Cuisson : sections `LEVL` (niveaux) et `DIST` (champ de 4,9 Mo).
- Swift et `noolume_core.h` modifiés (bouton de saut, champ `jump`) : **non compilés**.

## Robot avant correction
63 725 cellules, 17 pièces sur 17 atteintes.

| Mesure | Avant |
|---|---|
| Cellules où le héros ne bouge pas | 1 |
| Cellules sans retour | 5 |
| Pas qui traversent un triangle | 776 |
| Vues : caméra dans la géométrie | 10 348 / 238 086 |
| Vues : héros masqué | 20 063 |
| Vues : bras < 0,8 m | 1 933 |
| Sauts de caméra en tournant | 5 462 / 1 653 375 |
| Sauts de caméra en marchant | 142 / 1 040 524 |
| Coût pas + vue (VPS) | 9,7 µs |

## Reprise
`export RUSTUP_HOME=$HOME/.hermes/mcp/rust/rustup CARGO_HOME=$HOME/.hermes/mcp/rust/cargo`
Cuire : `python scripts/cook_village.py ~/lueur/art/village/out app/Generated/village.nvil` (venv avec numpy, scipy, pillow).
Robot : `NOOLUME_VILLAGE=$PWD/app/Generated/village.nvil cargo test --release --manifest-path core/Cargo.toml robot -- --nocapture`
