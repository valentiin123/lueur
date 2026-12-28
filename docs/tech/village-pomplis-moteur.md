# Le village de Pomplis dans le moteur

Données : `docs/design/village-pomplis.json` (noms, métiers, couleurs), reprises dans
`core/src/villagers.rs` et comparées par `core/tests/villagers.rs`. **Swift et Metal : non compilés.**

## Algorithme (par image, O(9), aucune allocation)

1. Chaque habitant avance sur sa routine cuite (`routines.rs`, inchangé), vu ou non.
2. Hors champ : ni pose ni dessin. En vue : un `Pompli` du héros en mode `script` (cap donné
   par la routine, geste du métier au poste, pas d'humeurs). Les pieds s'ancrent au sol et la
   phase avance avec la distance, y compris en tournant sur place.
3. Niveaux par instance, continus, à la distance apparente `d × 1,5 / taille` : part de mèches
   `(3,2 / d)^1,6` (plancher 6 %), élargies de `part^-0,8` au loin ; la somme des neuf est ramenée
   à 45 000 mèches par un facteur commun sur ce qui dépasse le plancher (les mèches retirées par ce
   plafond n'élargissent les autres que de la racine) ; ruban aplati en un triangle (`lod.z`) entre
   12 et 16 m ; peau repliée. Sphère d'élimination de 1,2 m (halo et lueur au sol compris).
4. Du plus proche au plus lointain. Un maillage, une fourrure (`pompli.npom`, ceux du héros) ;
   par habitant, deux poses de 336 octets avec `coat` (le héros : blanc). Lueur à 55 %, halo et sol
   en blanc tiède (`coat.w` = 1).

Coût GPU par habitant en vue : peau, visage, mèches instanciées, puis ombre, halo et lueur au
sol (3 quads mélangés). Par sommet : une multiplication de plus (`coat`).

Écartés : un maillage ou une fourrure par couleur (mémoire) ; les neuf au détail du héros
(environ 700 000 triangles) ; un seul tirage instancié pour tous (tous les shaders à réindexer).

## Plafond de mèches (aperçu GLSL à 3 m, pas Metal)

| neuf à 3 m | part par habitant | sommets de mèches | triangles de mèches | aspect |
|---|---|---|---|---|
| 15 417 (ancien) | 8 % | 77 085 | 46 251 | rêche, contour en piques |
| 30 000 | 15 % | 150 000 | 90 000 | limite |
| **45 000 (retenu)** | 23 % | 225 000 | 135 000 | proche, un peu plus fibreux que plein |
| 60 000 | 30 % | 300 000 | 180 000 | très proche |

Le coût GPU **monte** près des habitants (téléphone qui chauffe : à mesurer sur iPhone). Pour le
baisser : `BUDGET` dans `villagers.rs`.

## Compté (sol plat, caméras de `core/examples/village_cost.rs`, VPS ARM ; iPhone non mesuré)

| vue | habitants | sommets de mèches | triangles | appels |
|---|---|---|---|---|
| départ | 8 → 8 | 44 340 → 77 716 | 52 684 → 66 364 | 47 → 47 |
| place | 3 → 3 | 16 450 → 29 751 | 19 788 → 26 711 | 18 → 18 |
| ruelle | 2 → 3 | 16 675 → 50 010 | 17 353 → 41 028 | 14 → 21 |
| rive | 3 → 3 | 30 450 → 56 770 | 28 188 → 43 980 | 18 → 18 |
| de haut | 8 → 9 | 35 240 → 35 694 | 47 224 → 41 652 | 47 → 54 |
| de près | 2 → 2 | 33 325 → 86 035 | 35 585 → 67 211 | 12 → 12 |

- Un habitant de plus en vue dans deux cas : son halo et sa lueur au sol ne sont plus coupés au bord.
- Mémoire : inchangée (même maillage, même fourrure, deux poses de 336 octets par habitant).
- CPU : `Crowd::update` 8 à 17 µs selon la charge du VPS (14 µs avant) ; aucune allocation.
- Le remplissage (halos, mèches élargies) n'est pas mesuré.

## Trajets

Rayons des neuf portés à la demi-largeur du Pompli, bras compris (0,32 à 0,36 m) : deux trajets
restent distants de la somme des rayons, ils ne se traversent pas. Contre les murs, le trajet garde
l'ancienne marge (`WALL`, `bake_routines.py`) : là, il rentre les bras.

## Accessoires (0.25.x)

Ils n'existaient pas dans le moteur. Ce sont ceux des planches : `scripts/cook_accessories.py`
exécute les fonctions `skin` et `acc_*` d'`art/blender/village_pomplis.py` (numpy seul, ses propres
primitives à moins de segments) et écrit `core/src/accessories_data.rs`, indexé (`--check`
compare). Un tirage opaque par habitant en vue (sans ombre portée), déformé avec le corps, même
fragment que Pompli ; l'alpha de la couleur est leur lumière propre. Aucune allocation ni CPU par
image. Les neuf : 2 340 sommets et 4 134 triangles **en plus** du reste, non mesurés sur iPhone.

Écarts aux planches : pince remontée de 2,8 cm, lunettes à 3,6 cm de l'œil au lieu de 4,6, bouts
de la sangle et du foulard enfoncés dans le pelage, foulard un peu plus court ; bulles de savon
absentes (translucides). Faibles aussi sur les planches, non corrigés : pince peu lisible, sangle
et foulard sur le devant seulement (un tour complet traverserait les bras), pousse et épi minces
de profil.

## Pelage court : mesuré (aperçu GLSL, pas Metal)

Même distance, loi de niveau du jeu (hors plafond des 45 000 mèches), frange hors de la peau :

| distance | héros | habitant (Timbrelin), tout le pelage | habitant, jeu |
|---|---|---|---|
| 4,6 m | 2,53 % de sa hauteur | 2,59 % | 2,28 % |
| 7 m | 2,16 % | 2,41 % | 1,98 % |

- Surtout la taille : 1,12 contre 1,5. À 4,6 m, la frange d'un habitant fait à l'écran environ un
  tiers de moins que celle du héros, dont 25 points viennent de la taille (voulue par le dessin,
  1,1 à 1,25) et le reste du niveau de détail (part 35 % contre 62 %, mèches 2,3 fois plus larges
  contre 1,3).
- La loi du héros appliquée à l'habitant ne rend pas la frange (2,37 % et 1,89 %). Non corrigé.
- Rouge d'aspect lisse : non reproduit par la mesure du grain. Hypothèse, au jugé : une frange sombre
  sur fond sombre se voit moins. À juger sur des images Metal.

## Reste

- Journée par phases et sorties hors village (dans le design) : non faits.
- Aperçu : `village_cost poses.bin` puis `scripts/preview_pompli.py`.
- `perf/pompli-foule` est reprise ici (plafond, élargissement, triangle unique, élimination) : ne
  pas la fusionner.
- À faire relire (règle 4) : les changements de cette fusion (`villagers.rs`, `Pompli.swift`,
  `Scene.metal`). **Swift et Metal : non compilés.**
