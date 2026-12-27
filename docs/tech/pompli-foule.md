# Un village de Pomplis

Écrit avant le code (`regles-moteur.md`). Complète `pompli-moteur.md` ; le héros ne change pas.

## Algorithme (habitants)

Entrée : par habitant, ses deux poses (`Pompli::uniform`, `previous`). O(n) par image, aucune allocation.

1. **Hors champ** : sphère (milieu du corps, 1,2 m : halo et lueur au sol compris) contre les quatre plans latéraux. Hors champ : rien n'est encodé.
2. **Mèches** : part `s = clamp((r0 / r)^k ; plancher ; 1)`, largeur `1 / sqrt(s)`, les dernières du préfixe s'amincissent (mécanisme du héros). Continu.
3. **Ruban aplati** (`lod.z`, au loin) : les deux sommets du milieu glissent sur la corde ; à 1 on n'envoie que 3 sommets (1 triangle), qui dessinent la même surface. Continu.
4. **Plafond** : la somme des mèches voulues par **tous** les habitants (vus ou non, pour rester continue) est ramenée à `BUDGET` par un facteur commun.
5. **Instances** : un tampon de géométrie et des pipelines communs ; mèches déjà instanciées ; par habitant, ses 640 octets de pose puis ses tirages, groupés par partie.

Coût par sommet ajouté : un test sur `lod.z`, et deux `mix` quand il n'est pas nul.

Écartés : un seul tirage instancié pour tous (indexer la pose dans tous les shaders, mêmes sommets au GPU, conflit avec l'agent du village) ; élimination par murs côté CPU (ni la grille de distance ni les voxels ne prouvent qu'un corps est entièrement couvert : disparition possible) ; requêtes d'occlusion (une image de retard : apparition d'un coup) ; animation partagée ou à demi-cadence (CPU négligeable, gestes synchrones ou saccadés) ; imposteurs (saut entre deux représentations).

## Réglages retenus

`r0` 3,2 m, `k` 1,6, plancher 0,06, largeur `s^-0,8` (le héros garde `s^-0,5`), ruban aplati entre 12 et 16 m, plafond 80 000 mèches (`core/src/pompli_crowd.rs`).

## Budget (compté par `cargo run --release --example pompli_crowd` ; rien n'est mesuré sur iPhone)

| scène | triangles, tout détaillé | avec niveaux | mèches |
|---|---|---|---|
| 9, village (2 à 4,6 m, 3 à 7 m, 4 à 12 m) | 701 892 | 190 173 | 52 369 |
| 9, tous à 3 m | 701 892 | 347 256 | 80 004 |
| 20, village (3 à 4,6 m, 5 à 7 m, 6 à 11 m, 6 à 18 m) | 1 559 760 | 299 830 | 80 738 |
| 20, tous à 3 m | 1 559 760 | 478 350 | 80 010 |

Héros non compris (environ 78 000). Anciennes créatures : environ 96 000 à neuf à 3 m ; le village de Pomplis reste **2 à 5 fois plus cher** qu'elles. CPU (VPS chargé, animation de tous comprise) : 0,03 à 0,3 ms par image, mesure instable.

## Aspect (aperçu GLSL, pas Metal)

Écart à une référence suréchantillonnée, à 4,6 / 7 / 10 / 16 / 24 m : la foule reste proche de la loi du héros (flou 4,1 / 5,2 / 5,7 / 6,4 / 6,1 contre 3,7 / 4,7 / 5,5 / 6,6 / 6,0), tout détaillé donnant 2,7 à 5,4. **Pas identique** : sur planche agrandie, frange un peu moins fournie dès 10 m. À 3 m, plafond atteint : 40 % des mèches (9 proches) passe à peu près, 18 % (20 proches) se voit (poil plus rêche). Ruban 3 sommets contre 5 aplatis : 6 pixels à plus de 4/255 à 16 m. Héros : 0 pixel différent sur 15 vues. Mouvement (scintillement) non vu. Swift et Metal **non compilés**. Relecture par un autre agent à faire (règle 4).

## Branchement (à faire avec `feat/village-pomplis`, non fait ici)

Par habitant, un `Pompli` (`update` avec l'œil de la caméra, `room` `[0, 0, 1]`) ; ranger `[uniform, previous]` à la suite ; `noolume_pompli_crowd` ; puis `drawCrowd` après `pompli.draw` et `drawCrowdGlow` après `drawGlow` (`Renderer.swift`). Ne pas passer par `level()` : la foule récrit `turn.w`, `halo.w`, `lod.x`, `lod.z`. Une couleur par habitant doit rester dans la pose.
