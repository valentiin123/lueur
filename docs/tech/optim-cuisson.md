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

## Pistes restantes

Écriture des maillages (rendu OpenGL logiciel et `coplanar.clip`), puis `unfloat` (passes en série).
