# Durée de fabrication du village

Contrainte : mêmes octets en sortie (maillages, textures, `placement.json`). Aucune tolérance.

## Mesure de départ

`release/0.13` (7f27563), VPS 4 CPU ARM, OpenGL logiciel (llvmpipe) sous `xvfb-run`.
`build.py` complet : **1 388 s** (CPU 1 680 s, soit 1,2 cœur occupé sur 4 ; 6,7 Go de mémoire au plus).

| Étape (temps propre) | s | Cause (cProfile) |
|---|---|---|
| `unfloat.py` | 511 | environ 165 s par passe : 57 millions de points, `np.unique` + `argsort` sur 16 grilles |
| `hidden.seen` | 467 | 85 maillages × 260 vues ou plus, en série |
| intérieurs (`modules`) | 125 | 22 maisons en série ; `_noise`, `np.unique(axis=0)` |
| `coplanar.clip` | 86 | 235 maillages en série |
| `lodcolour.match` | 72 | `cKDTree.query` sur un cœur |
| occlusion ambiante | 50 | 21 appels `query` par morceau, 1,2 million d'appels |
| horizon, taches | 40 | génération |

## Algorithmes et coûts

N = points, T = triangles, C = pièces connexes, P = 4 processus.

1. **Appui (`support.link`)** : avant, par grille décalée, `unique` avec inverse (tri indirect) puis un
   graphe pièces-cellules. Après : clé entière `cellule·C + pièce`, tri des valeurs seules ; deux voisins
   de même cellule donnent une arête ; composantes connexes sur C nœuds. Même partition, donc même
   réponse. O(N log N) dans les deux cas, sans tri indirect ni inverse ; les grilles en fils parallèles.
2. **Sommets et arêtes uniques** : `np.unique(axis=0)` compare des enregistrements. Une clé entière
   qui garde l'ordre lexicographique donne le même résultat avec un tri d'entiers.
3. **Occlusion** : les 21 directions en un seul tableau, une requête. Les poids (1 ; 0,75 ; 0,5) sont
   exacts en binaire : la somme ne dépend pas de l'ordre.
4. **k plus proches voisins** : `workers=-1`, mêmes voisins.
5. **Écriture des maillages** (`bake`, `lighten`, rendu OpenGL, découpe, export) : chaque maillage est
   indépendant. Liste de tâches, processus `fork`, les plus lourdes d'abord ; résultats rangés dans
   l'ordre d'origine. Coût : environ total / P + le plus gros maillage.
6. **Intérieurs** : une maison par processus (générateur aléatoire propre à chaque pièce).
7. **Cache** : l'empreinte SHA-256 couvre tous les `.py` de `art/village`, les scripts lanceurs, les
   sources téléchargées, les textures, les versions des bibliothèques, Python, l'architecture et le
   pilote OpenGL (ou son absence). Sorties vérifiées fichier par fichier à la reprise. Au moindre écart,
   tout est refait. O(octets lus), quelques secondes.

## Écarté

- Moins de vues, image plus petite, tolérances : changent la sortie.
- Rastériser autrement que par OpenGL : mêmes pixels non garantis.
- Arrêter `unfloat` après une passe : retirer une pièce d'un module la retire de toutes ses
  instances, une deuxième passe peut donc trouver autre chose.
- Extension C ou numba : dépendance de plus, inutile après le point 1.
- Cache par maillage : utile seulement quand on modifie une maison ; l'empreinte devrait couvrir
  chaque entrée de chaque fonction. À faire plus tard si le besoin reste.

## Sans contexte OpenGL

`hidden.strip` garde alors tous les triangles et le dit. La sortie n'est **pas** celle attendue.
Ce comportement est inchangé ; l'empreinte distingue les deux cas, une sortie sans OpenGL ne peut
pas servir une machine qui l'a.

## Résultats (VPS partagé, 4 CPU ARM, llvmpipe)

| | Durée de `build.py` |
|---|---|
| Avant (7f27563, lancé sous le profileur) | 1 388 s |
| Après, trois constructions complètes (charge de la machine 3 à 6) | 579 à 636 s |
| Relance sans changement (empreinte) | 1 s |

Étapes après, première et dernière série complète : intérieurs 34 à 41 s, niveaux 19 s, couleurs 38 à 47 s,
sol 6 s, secteurs 26 à 36 s, écriture des maillages 290 à 360 s, `unfloat` 114 à 126 s.
Les couleurs (93 s en série) ont été ajoutées au parallélisme après la première mesure.
Mémoire : pic de 7,2 Go pour l'ensemble des processus (PSS échantillonné).

**Identité** : les 386 fichiers de `out/` ont le même SHA-256 qu'avant (maillages, textures, `placement.json`).

**Cache** : `scripts/test_village_stamp.py` altère chaque sorte d'entrée, de sortie et de version ;
chaque cas reconstruit. `VILLAGE_NOCACHE=1` force la construction, `VILLAGE_JOBS=1` la met en série.
Une première version n'enregistrait jamais l'empreinte (variable `key` réutilisée par la boucle des
grappes) : le test unitaire ne le voit pas, seule une construction réelle suivie d'une relance le montre.

## En CI

- `out/` n'est pas conservé d'un run à l'autre : l'empreinte n'y fait rien gagner, le gain vient du
  parallélisme. **Non mesuré** sur le runner x86_64 (aucun run lancé).
- macOS reste en série (pas de `fork`).
- Sans contexte OpenGL, rien n'est retiré (vérifié sur `hidden.strip`, construction complète non refaite) ;
  la ligne « no OpenGL context » peut maintenant sortir une fois par processus.
- Fusion de `engine.yml` : une seule ligne ajoutée après `test_flat_uv.py`,
  `$v/python scripts/test_village_stamp.py`.

## Relecture (25/12)

Corrigé, avec tests dans `scripts/test_village_stamp.py` :

- un processus qui perdait OpenGL laissait ses maillages entiers et la construction réussissait :
  elle échoue maintenant (`hidden.required`) ;
- l'empreinte ignorait les variables des pilotes et du calcul (`MESA_*`, `GALLIUM_*`, `LIBGL_*`,
  `NPY_*`, `OPENBLAS_*`…) et un fichier modifié puis remis pendant la construction ;
- une construction tuée pouvait laisser des processus qui écrivaient ensuite dans `out/` ;
- le nombre de processus (`jobs.py`) et de fils de `support.link` suivait les cœurs de la machine,
  pas ceux accordés au processus ni la mémoire.

Mémoire : le pic vient d'**un seul** processus, `unfloat.py` (`support.link`, 4 fils : 6,8 Go, 7,7 Go
avec le parent), pas du nombre de processus (maillages : 1,8 Go à 4). Runner `ubuntu-24.04`
([documentation GitHub](https://docs.github.com/en/actions/reference/runners/github-hosted-runners),
lue le 25/12) : 4 CPU et 16 Go en dépôt public, 2 CPU et 8 Go en privé. Sous une limite de 7 Go,
`unfloat.py` seul descend à 4,2 Go (82 s au lieu de 63 s).

Construction complète vérifiée sous 7 Go et 2 CPU : pic 5,1 Go, 1 109 s (4 CPU sans limite : 955 s,
7,7 Go), mêmes 382 fichiers au SHA-256 près (maillages, `placement.json`, `lightmap.png`), empreinte
enregistrée. Runner x86_64 non mesuré.

## Réunion avec la 0.14.0

La 0.14 contient déjà 1fe843f, sans `village_woods.py`. `git merge perf/cuisson-relue` sur fa354e0 se
fait sans conflit et le test du cache passe sur l'arbre réuni (construction complète de cet arbre non
faite). Le commit temporaire d7000f5 (village de la 0.13 en CI) doit être annulé avant.

## Deuxième passe : `unfloat` (analyse avant code)

Profil de `check.floating` sur une copie de la sortie 0.14 (machine chargée, limite 9 Go) : environ
80 s par passe, dont `support.link` 48 s (deux fois), `build.height` + distance au ruisseau environ
15 s, `samples` 5 s. N = 45,6 millions de points solides (portée 0,05) et 52,6 millions (feuilles,
0,13) ; les couples distincts « demi-cellule, pièce » ne sont que **U = 8,4 et 4,8 millions**.

Algorithme :

1. `h = floor(2·q)` (q = point / portée). Les huit grilles décalées se déduisent exactement de `h` :
   `floor(q) = h >> 1`, `floor(q + 0,5) = (h + 1) >> 1` (q en float32, somme en float64 exacte).
2. Une clé entière `(h, pièce)` par point, triée et dédoublonnée **par paquets** de 2 millions. Les huit
   grilles travaillent ensuite sur les U clés. L'ensemble des couples `(cellule, pièce)` de chaque grille
   est le même, donc les mêmes arêtes et les mêmes composantes.
3. Les points sont produits paquet par paquet et jamais tous gardés : un seul parcours sert aux deux
   portées.
4. Hauteur du terrain : calculée une fois par sommet de maillage (avant indexation) au lieu d'une fois
   par coin de triangle ; distance au ruisseau seulement pour les points sous le niveau de l'eau.
   Fonctions élément par élément, mêmes valeurs.

Coût par passe : avant, 2 × 8 tris de N clés et environ 40 octets par point et par fil ; après, un
tri par paquets de N clés, puis 2 × 8 tris de U clés. Mémoire des points : de O(N) à O(paquet + U).

Écarté : moins de points ou grille plus grosse (résultat différent) ; mise à jour incrémentale entre
passes (les pièces d'un module ne sont pas celles de la scène, preuve d'identité fragile).

## Deuxième passe : écriture des maillages (analyse avant code)

Profil par fonction (20 maillages les plus lourds) : `hidden.seen` fait environ 85 % du temps CPU,
`coplanar.clip` environ 10 %. Par vue (intérieur, 118 000 triangles, 480 vues) : environ 41 ms CPU de
rendu llvmpipe (dont 9 ms de sommets), lecture 0,2 ms, `hit[px] = True` 8 ms (590 000 écritures) pour
27 000 suites de pixels identiques seulement.

Algorithme (mêmes pixels, mêmes résultats) :

1. Marquer un seul pixel par suite de pixels égaux : même ensemble d'indices. O(pixels) comparaisons,
   puis O(suites) écritures.
2. Processus fils avec `LP_NUM_THREADS=0` : llvmpipe rastérise dans le fil appelant, sans passage de
   relais à un second fil que l'appelant attend. Même code de rastérisation.
3. `coplanar._candidates` : une paire de triangles partageant plusieurs cases était testée dans chacune.
   Ne la tester que dans leur première case commune (sur chaque axe, la case est la première de l'un des
   deux). La liste finale était déjà dédoublonnée.

Écarté (mesuré) : ne soumettre que les triangles du champ (11 % gardés, mêmes pixels, mais 10 ms de test
+ 35 ms de dessin contre 41 ms : le remplissage domine). Écarté (changerait ou pourrait changer les
pixels) : moins de vues, image plus petite, plusieurs vues par image, tri des triangles, rendu GPU.

### Résultats de la deuxième passe (25/12, VPS 4 CPU ARM partagé, charge 7 à 12)

| Mesure, mêmes entrées | Avant (1165b6e) | Après |
|---|---|---|
| `unfloat.py` seul (sortie 0.14, rien à retirer) | 68,2 s, 7,70 Go | 21,8 s, 2,37 Go |
| Maillages, un sur huit (48), 2 processus | 133,2 s (CPU 101,6 s) | 100,2 s (CPU 95,1 s) |
| `build.py` complet, pic PSS de l'arbre | 8,17 Go (4 CPU) | 2,86 Go (2 CPU, limite 7 Go) |

Une seule mesure par case, machine chargée. Le gain des maillages (25 %) vient surtout du temps
d'attente, pas du CPU (6 %) : sur une machine libre il peut être plus faible (non mesuré). La durée de
la construction complète sous 2 CPU (1 699 s, maillages 1 151 s) ne se compare à aucune mesure
précédente : autre charge, autre nombre de cœurs. Runner x86_64 non mesuré.

**Identité** : construction complète sous 2 CPU et 7 Go, les 386 fichiers de `out/` ont le même SHA-256
que ceux de 1165b6e (4 CPU sans limite), 24 pièces retirées dans les deux cas. `link` et `_candidates`
rendent aussi les mêmes réponses que l'ancien code sur 300 et 600 scènes aléatoires.

### Réunion avec la release/0.14 (321a9ad)

Elle contient 1165b6e. `git merge perf/cuisson-2` se fait sans conflit ; sur l'arbre réuni,
`test_village_stamp.py` et `test_village_planting.py` passent. Elle remplace `village_woods.py` par
`planting.json` : la construction complète de l'arbre réuni reste à faire et à comparer.

### Relecture et réunion avec origin/main (25/12, e91806d)

Relecture par un agent qui n'a pas écrit la deuxième passe : aucun défaut trouvé. Comparaison avec
1165b6e sur des égalités exactes (sommets sur les bords de cellules, à un ulp près, paquets de 1 à
2 millions de points) : `link` identique sur 1 500 scènes, `_candidates` sur 1 500 scènes (34 027 paires).
Le prédicat de paire n'est pas symétrique (plan du premier triangle), mais l'ordre `i < j` est le même
dans toutes les cases : une seule épreuve suffit. Les réglages nouveaux sont des constantes des sources,
donc couverts par l'empreinte.

Constructions complètes, même venv, 2 cœurs (`taskset -c 0,1`), sans swap, VPS partagé :

| | origin/main | arbre réuni |
|---|---|---|
| Limite mémoire | 10 Go | 7 Go |
| Durée totale | 2 441 s | 1 536 s |
| Maillages | 1 516 s | 1 121 s |
| `unfloat` | 651 s | 122 s |
| Pic PSS de l'arbre | 6,30 Go | 2,83 Go |
| Charge en fin de construction | 22 | 16 |

Les 386 fichiers de `out/` ont le même SHA-256, 24 pièces retirées dans les deux cas. La charge diffère
entre les deux mesures : les durées sont indicatives.
