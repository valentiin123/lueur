# Intégration 013 : `perf/integration-013`

`release/0.12` (e49ded7) + `perf/memoire-relue` (0bcc4e5) + `perf/pixels-2` (9919f27), fusionnées sans conflit.
**Swift et Metal : non compilés.** Ni CI ni iPhone. Détails : `optim-memoire.md`, `optim-pixels.md`.

## Relecture des plantes (règle 4)
Un dessin va à `plant_solid_fragment` si `lod & 4 == 0` (aucune instance avec `info[2] < 1`) et si le maillage n'a
aucun sommet `extra[3] > 127`. Les deux seuls `discard` de `plant_surface` sont couverts :
- fondu : `dither` est dans [0, 1[, donc un fondu ≥ 1 ne rejette rien ; les fondus négatifs sont < 1, donc marqués ;
- trous : `fray > 0.5` exige un sommet ≥ 128 (127/255 < 0,5), même tableau que celui envoyé au GPU.

Les listes gardées d'une image à l'autre gardent leur bit avec leurs instances ; les ombres ne le portent pas pour
les plantes procédurales. **Aucun défaut trouvé** (lecture du code et tests Rust).

Compté avec la nature scannée (kits d'essai, 8 caps, `cargo test count_solid -- --ignored --nocapture`) :
39 dessins et 808 240 triangles sans `discard`, 40 et 384 208 en fondu, 0 troué. Ce n'est pas une mesure de temps.

## Ajouté ici
- Panneau : bouton « Plantes pleines » (A/B), triangles sans `discard`, pic mémoire, phases de préparation du moteur,
  liste « NON MESURÉ sur iPhone » (panneau et bilan).
- `testSolidPlantsKeepThePicture` : même image avec et sans le pipeline plein. Jamais exécuté.

## Référence des shaders
`shaders-baseline` = `89a1038` (fusion mémoire seule). Les shaders antérieurs ignorent `ormLayers` et liraient de
mauvaises couches orm sur les paquets recuits. Ce commit contient `ormLayers` mais pas `perf/pixels-2` : la
comparaison juge donc encore les optimisations de pixels. Elle **ne juge pas** le changement `ormLayers` ; celui-ci
repose sur l'égalité des données et sur les images de référence.

## Données revérifiées (VPS)
Paquets 0.12 trouvés dans le cache de travail (25/12, 04 h 05), repassés par `pack_assets.py` sur une copie ; pas de
recuisson depuis `art/`.
- `nature.nnat` : 75,9 → 73,9 Mo (brut 119,2 → 111,4) ; `check_layers` réussi ; 1400 morceaux égaux (`scatter check`).
- `village.nvil` : 26,1 → 25,9 Mo ; octets décodés identiques ; 396 morceaux égaux.
- `characters.nchr` : empaqueté depuis 014 (voir plus bas).

## Risques, du plus grave au moins grave
1. Rien de Swift ni de Metal n'est compilé, dont `Cooked.swift` (nouveau) et le chargement par morceaux.
2. Chargement concurrent vers Metal : une texture ou un tampon faux ne se verrait qu'à l'exécution.
3. `ormLayers` côté shader hors de la comparaison d'anciens shaders (voir plus haut).
4. Mémoire, pic, démarrage et chauffe non mesurés sur iPhone ; les gains ne sont pas établis.
5. Plantes pleines : gain en ms non établi. Les dessins pleins et en fondu restent intercalés, ce qui peut réduire
   l'élimination des surfaces cachées. Piste suivante : tous les pleins d'abord, puis les autres (à mesurer avec l'A/B).
6. Le retrait du `discard` dans la variante pleine suppose que le compilateur élimine `cut == false` : à vérifier
   dans une capture GPU Xcode.
7. Icône aux tailles explicites : effet d'`actool` non vérifié.

## 014 : personnages empaquetés, relecture (règle 4)
`perf/integration-014` = `perf/suite-014` (`optim-014.md`) + la relecture ; `release/0.12` (e49ded7) est incluse.
**Swift : toujours non compilé** (relu à la main seulement).

Corrigé :
- `bridge/Cargo.lock` ne listait pas `crc32fast` : `ios.yml` (`--locked`) aurait échoué. Test `core/tests/lockfiles.rs`.
- `noolume_load_characters` acceptait un pointeur nul (tampon vide venu de Swift), comportement indéfini en Rust.
- Ajouté : test de la lecture de l'en-tête seul (`parse_head`), le chemin du moteur.

Vérifié sur le VPS, sur le `characters.nchr` cuit du 25/12 : 20 003 264 -> 9 155 811 octets ; Python et Rust rendent
l'original à l'octet ; repasser le paquet ne change rien ; en-tête de 594 000 octets lu seul (8 modèles, 28 textures).
`cargo check -p crc32fast --target aarch64-apple-ios` réussi ; le cœur entier ne se vérifie pas ici pour iOS (`zstd`
demande `xcrun`). CRC : 0,9 ms par appel, 4 appels au chargement, soit environ 4 ms sur le VPS (non mesuré sur
iPhone) ; laissé tel quel. Clés de cache d'`engine.yml` : suivent `pack_assets.py` et `cook_characters.py`.
`tests/data/pack.npk` diffère de ce que `--sample` écrit ici, avec l'ancien empaqueteur aussi (antérieur à 014).

## Compiler et vérifier l'ensemble (après la 0.12.0)
1. `git fetch`, fusionner `release/0.12` (ou `main`) si elle a avancé.
2. `cargo test --release --workspace` dans `core`, `cargo test --release` dans `core/ffi`, puis
   `cargo metadata --locked --manifest-path bridge/Cargo.toml --format-version 1 >/dev/null`.
3. Lancer `engine.yml` sur la branche (agent qui a la CI) : recuisson des paquets, `check_characters.py` sur le paquet
   empaqueté, compilation Swift et Metal, tests d'image. Lire `BASELINE`, `LOAD`, les images de référence,
   `testSolidPlantsKeepThePicture`, l'IPA et l'icône. La ligne de `pack_assets.py` doit montrer `characters.nchr`.
4. iPhone 13, à froid : démarrage, préparation, pic mémoire ; **voir les 8 modèles et leurs textures** (nouveau
   chargement) ; 0.12.0 contre 014 aux mêmes vues ; A/B « Plantes pleines » immobile ; essai de 10 min.

## Ce qui reste mesurable sans iPhone
Franchement : **côté chargement et taille, plus rien qui rapporte vraiment** sans toucher à la qualité (décodage des
personnages : 24 ms sur le VPS ; gain dans l'IPA du dernier empaquetage : environ 2 Mo).
- Une piste vaut encore d'être regardée : sortir la génération des cellules de plantes du fil principal et ses
  allocations (`optim-suite.md`, piste 7). Mesurable avec `core/examples/bench.rs`. Non remesuré ici.
- Animation des personnages : 12 µs par image sur le VPS (`cast_timing`), rien à gagner.
- La chauffe et le coût GPU, qui comptent le plus, ne se mesurent que sur iPhone. La suite utile est la compilation
  puis une capture, pas une nouvelle passe de lecture.
