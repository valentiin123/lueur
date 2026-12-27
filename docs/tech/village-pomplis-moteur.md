# Le village de Pomplis dans le moteur

Données : `docs/design/village-pomplis.json` (noms, métiers, couleurs), reprises dans
`core/src/villagers.rs` et comparées par `core/tests/villagers.rs`. **Swift et Metal : non compilés.**

## Algorithme (par image, O(9), aucune allocation)

1. Chaque habitant avance sur sa routine cuite (`routines.rs`, inchangé), vu ou non.
2. Hors champ : ni pose ni dessin. En vue : un `Pompli` du héros en mode `script` (cap donné
   par la routine, geste du métier au poste, pas d'humeurs). Les pieds s'ancrent au sol et la
   phase avance avec la distance, y compris en tournant sur place.
3. Niveau de détail par instance, continu : part de fourrure `(1,8 / d)^1,6` (plancher 4 %),
   somme des neuf ramenée à 0,7 fourrure complète ; peau repliée selon `d × 1,5 / taille`.
4. Du plus proche au plus lointain. Un maillage, une fourrure (`pompli.npom`, ceux du héros) ;
   par habitant, deux poses de 336 octets avec `coat` (le héros : blanc). Lueur à 55 %.

Coût GPU par habitant en vue : peau, visage, mèches instanciées, puis ombre, halo et lueur au
sol (3 quads mélangés). Par sommet : une multiplication de plus (`coat`).

Écartés : un maillage ou une fourrure par couleur (mémoire) ; les neuf au détail du héros
(environ 700 000 triangles) ; un seul tirage instancié pour tous (tous les shaders à réindexer).

## Compté (sol plat, caméras de `core/examples/village_cost.rs`, VPS ARM ; iPhone non mesuré)

| vue (habitants) | créatures : triangles / appels | Pomplis : triangles / appels |
|---|---|---|
| départ (8) | 35 625 / 32 | 52 684 / 47 |
| place (3) | 15 495 / 12 | 19 788 / 18 |
| ruelle (2) | 13 225 / 8 | 17 353 / 14 |
| rive (3) | 23 466 / 13 | 28 188 / 18 |
| de haut (8) | 21 163 / 30 | 47 224 / 47 |
| de près (2) | 25 168 / 10 | 35 585 / 12 |

- Triangles et appels **montent**. Le remplissage des halos n'est pas mesuré.
- CPU : 46,6 µs (ancienne troupe) contre 7,8 µs (héros provisoire, animaux) + 8,9 à 18,3 µs (village, selon la charge du VPS).
- `characters.nchr` : 3 240 005 -> 1 043 955 octets ; géométrie 7,7 -> 3,2 Mo. `pompli.npom` inchangé.

## Reste

- Accessoires, journée par phases et sorties hors village (dans le design) : non faits.
- Trajets calculés pour les rayons des anciennes créatures (0,22 à 0,28 m) : deux Pomplis, plus
  larges, pourraient se frôler.
- Aperçu : `village_cost old.nchr pompli.npom poses.bin` puis `scripts/preview_pompli.py`.
- À faire relire (règle 4) : `villagers.rs`, `Pompli.swift`, `Scene.metal`.

## Conflits avec `perf/pompli-foule` (lu non commité le 27/12)

Mêmes endroits : `Pompli.swift` (`bind`, `draw`, `drawGlow`), `core/ffi/src/pompli.rs`,
`noolume_core.h`, `Scene.metal` (albédo des mèches), `preview_pompli.py` ; `seen` rendu
`pub(crate)` des deux côtés (identique). Fusion proposée : garder ses `draw`/`quads` par paire
de poses et son `pompli_crowd::prepare` (élimination, mèches, `lod.z`) sur les poses de
`Crowd::update`, retirer alors `wanted`/`shares` d'ici ; garder `coat`, `script` et les gestes.
