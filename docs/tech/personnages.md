# Personnages dans le moteur Metal

Branche `feat/personnages`. Sources : `art/characters/` (glTF). Ce document fixe l'algorithme et le coût **avant** le code (`regles-moteur.md`).

## 1. Algorithme

**Cuisson** (`scripts/cook_characters.py` → `app/Generated/characters.nchr`, hors git).
- Sommet de 24 octets : position 3×u16 (boîte du modèle), normale octaédrique 2×i8, os 4×u8, poids 4×u8, couleur 4×u8 (racine carrée), uv 2×u16.
- Clips : rotations en 4×i16 par os et par clé (30 clés/s), translations seulement pour les os qui bougent.
- Textures des habitants : ASTC 6×6 sRGB avec mips, taille d'origine.
- Noms d'os et de clips conservés tels quels. Contrat avec le futur Pompli : mêmes noms, rotation de repos identité.

**Pose** (`core/src/character.rs`, CPU). Un poids par clip, qui rejoint sa cible en 0,15 s (interruptible, sans saut). Mélange des clips de poids non nul, hiérarchie, matrices 3×4 déjà placées dans le monde. La palette de l'image précédente est gardée pour les vecteurs de mouvement. Tableaux fixes, aucune allocation par image.

**Dessin** (GPU). Skinning à 4 os dans le vertex shader, une seule passe. Héros : `hero_lod1` au-delà de 3,5 m de la caméra (retour sous 3,0 m), bascule tramée de 0,25 s (les deux niveaux se complètent pixel à pixel). Élimination par sphère hors champ.

**Ombre** : pastille douce multipliée sur le sol (un quad par personnage). Les personnages reçoivent les ombres du village mais n'en projettent pas dans les cartes d'ombre.

## 2. Coût par image (estimé, rien n'est mesuré sur iPhone)

| Poste | Travail | Estimation |
|---|---|---|
| Pose CPU | 8 personnages, ≤ 31 os, ≤ 3 clips | < 0,05 ms |
| Palette envoyée | 2 × os × 48 octets, ≤ 24 Ko | négligeable |
| Sommets, cas courant | héros allégé + 2 habitants, ≈ 55 k | ≈ 0,4 à 0,8 ms GPU |
| Sommets, pire cas | tous visibles, ≈ 190 k | 1 à 2 ms GPU |
| Pixels | < 5 % de l'écran en général | ≈ 0,2 ms |
| Pastilles | 8 quads | négligeable |
| Mémoire | géométrie ≈ 10 Mo, textures ≈ 17 Mo | une fois |

Le pire cas est significatif pour un téléphone qui chauffe. Premier levier ensuite : niveaux de détail des habitants et animaux (ils n'en ont pas).

## 3. Variantes écartées
- Skinning CPU : jusqu'à 190 k sommets transformés par le CPU à chaque image.
- Pré-skinning en compute : utile avec plusieurs passes ; il n'y en a qu'une.
- Personnages dans les cartes d'ombre : la carte proche est mise en cache ; il faudrait la redessiner à chaque image.
- Pose à fréquence réduite au loin : gain < 0,05 ms, saccade visible.
- Textures PNG décodées au lancement : démarrage plus lent, 6× plus de mémoire.

## 4. État et reprise (25/12)

**Fait et vérifié sur le VPS**
- Cuisson : `characters.nchr` 20,0 Mo (géométrie 8,0 Mo, 28 textures).
- `scripts/check_characters.py` : poses du jeu contre le glTF, tous les clips à 0 ; 0,21 et 0,4 s, écart maximal 1,0 mm.
- Tests Rust : fondus, salut unique, niveaux de détail, hors champ, aucune allocation par image (`core/tests/cast.rs`).
- Pose CPU des 8 personnages : 50 µs par image sur le VPS ARM (`core/examples/cast_timing.rs`).

**Non compilé, jamais vu à l'écran** : `Characters.swift`, les ajouts de `Renderer.swift` et la fin de `Scene.metal`. Coût GPU **non mesuré** (inclus dans la passe de scène ; triangles comptés avec le village).

**Réglages** : héros à l'échelle 1,6 (≈ 0,7 m), cadence de marche/course plafonnée à 2,2× / 2× : à 4,2 m/s les pieds glissent. `core/src/character.rs` : `PLACES`, `HERO_SCALE`.

**Pour l'agent qui tient la CI** (rien n'est changé ici ; sans ces étapes l'application n'a pas de personnages et se comporte comme avant)
1. Avant XcodeGen : `art/characters/{hero,fetch,humans,animals}.py` puis `python3 scripts/cook_characters.py`.
2. Dans `app/project.yml`, après `nature.nnat` : `- path: Generated/characters.nchr` avec `buildPhase: resources` (seulement avec l'étape 1, sinon la construction échoue).
3. Les images de référence des tests changeront si `characters.nchr` est à côté de `village.nvil`.
4. Crédits du jeu : citation CMU (voir `art/characters/README.md`).

**Manque**
- Saut : clip et fondu prêts, mais pas de saut sur `main`. À la fusion de `fix/camera-collisions` : `Player::airborne` devient `!self.grounded`.
- Aucune collision avec les habitants et animaux ; ils ne se déplacent pas ; `talk`, `walk` et `run` inutilisés pour eux.
- Pas de niveaux de détail pour les habitants et animaux.
- Vent des poils : formule simple, à juger sur l'appareil.
- Relecture par un autre agent (règle 4) : à faire avant livraison.

**Fusions** (essayées le 25/12, `cargo check` du cœur et de la FFI) : aucune erreur avec `fix/0.11`, `feat/eau`, `perf/suite`, `perf/vertices`, `fix/camera-collisions`, prises une à une. Le Swift et le Metal fusionnés ne sont pas vérifiés.

```
python3 scripts/cook_characters.py ~/lueur/art/characters/build
python3 scripts/check_characters.py ~/lueur/art/characters/build
```
