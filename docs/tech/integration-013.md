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

## Compiler et vérifier (après la 0.12.0)
1. Refusionner `release/0.12` (ou `main`) si elle a avancé ; `cargo test --release --workspace` dans `core`, et
   `cargo test --release` dans `core/ffi`.
2. Lancer `engine.yml` sur la branche (par l'agent qui a la CI). Il recuit les paquets (les clés de cache suivent
   `pack_assets.py`), compile Swift et Metal, lance les tests d'image.
3. Lire les lignes `BASELINE` et `LOAD`, les images de référence, `testSolidPlantsKeepThePicture`, l'IPA et l'icône.
4. Sur iPhone 13, à froid : démarrage, préparation, pic mémoire, puis 0.12.0 contre 013 aux mêmes vues. A/B
   « Plantes pleines » immobile, même vue, en comparant « scène (pixels) » ; puis essai de 10 min.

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
- `characters.nchr` : non repassé (`pack_assets.py` refuse ce format).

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
