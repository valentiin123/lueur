# Relecture de `perf/decor-026` (f251a5c), 28/12

Verdict : **livrable**. Aucun défaut de rendu trouvé ; aucun seuil, plafond ni image de référence
touché.

Village et nature reconstruits depuis les sources de `356f8ab`, cuits avant (`356f8ab`) et après
(`f251a5c`) à partir des mêmes fichiers `art/*/out`.

| Village | avant | après |
|---|---|---|
| Triangles | 1 614 045 | 1 541 526 (−4,5 %) |
| `VERT` + `INDX` (octets) | 66 424 540 | 64 260 316 (−2 164 224) |
| Fichier emballé (octets) | 27 670 139 | 27 451 789 |
| Plages `PART` | 4 361 | 4 361 |

Nature : 266 413 → 262 421 triangles ; sommets 7 255 752 → 7 149 016 octets, indices
1 598 568 → 1 574 600.

- `check_slim.py` : 359 maillages identiques ; `art/village/check.py` : passe.
- Cœur, village installé : avant 164 réussis, après 165 (le test ajouté), 1 ignoré des deux côtés,
  aucun échec. Robot caméra, `ROBOT_MOVES=1` compris : passe. L'échec « out blind » décrit dans
  `optim-decor-026.md` ne se produit plus sur `356f8ab`.
- Un seul chiffre du robot change : « geom » 7664 → 7663. En retirant les triangles sans aire du
  seul oracle du test, l'ancien code donne aussi 7663 : la vue comptée l'était à cause d'un triangle
  sans aire.

## Images avant/après, identiques au bit

`xvfb-run -a python scripts/check_pixels.py avant après` (`.nvil` ou `.nnat`, `--drop-one` pour le
témoin) : 8 directions, profondeur `<` et `<=`, avec et sans décalage de vent, profondeur et
attributs de chaque pixel.

| | maillages | paires | différentes | témoin (un triangle retiré) |
|---|---|---|---|---|
| Village (et plages `PART`) | 359 | 8 616 | 0 | 24 différentes |
| Nature | 207 | 4 968 | 0 | 24 différentes |
| Plantes procédurales | 44 | 1 056 | 0 | 713 différentes |

Procédural : 672 triangles retirés sur 99 378, sommets inchangés, vérifié par un export temporaire
de `flora::mesh` (non conservé).

Ombres : la position d'un sommet ne dépend que de `position`, `extra` et de l'instance, et les
triangles retirés ont deux coins égaux sur ces champs.

## Effet non signalé par l'auteur

Le budget d'herbe compte les triangles du village : moins de triangles peut laisser un peu plus
d'herbe. Mesuré sur 96 points de vue par palier : paliers 0 et 1 inchangés ; palier 2, 9 points
changent, au plus +0,48 %. Rien n'est retiré.

## Non prouvé

Rendu Metal et temps GPU (pas d'iPhone) ; les images sont en GLSL sur CPU, maillage par maillage,
pas la scène composée. Aucune CI. La fusion avec la 0.26 n'est pas testée en exécution.
