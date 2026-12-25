# Cellules de plantes préparées en avance (branche `perf/cellules`, 25/12/2026)

Point 6 de l'audit. Écrit **avant** le code. Toutes les mesures : **VPS** (Neoverse, chargé), **pas iPhone**.

## Mesure de départ (885e2b1)
`examples/bench.rs`, section `moving` : chaque image garde son meilleur temps sur 5 passes.

| Scénario (cœur seul) | p99 | dans le 1 % le pire : total / dont génération | p99 sans la génération |
|---|---|---|---|
| marche, village (4,2 m/s) | 2,44 ms | 2,73 / 1,12 ms | 2,25 |
| marche, loin | 2,66 ms | 3,05 / 1,22 ms | 2,22 |
| course, loin (9 m/s) | 2,84 ms | 3,15 / 1,36 ms | 2,17 |
| vitesse maximale (20 m/s) | 3,38 ms | 3,63 / 1,80 ms | 2,20 |

La génération fait 40 à 50 % des pires images du cœur : on garde. En valeur absolue, 1 à 2 ms sur VPS,
moins sans doute sur A15 (non mesuré). **Elle n'explique pas l'à-coup de 217 ms.**

## Algorithme
Un seul fil de fond prépare les cellules d'un anneau **au-delà** du rayon de chargement. Le fil principal
ne change pas de règle : une cellule entre dans la vue à la même image qu'avant, dans le même ordre ; elle est
seulement prise toute faite au lieu d'être calculée. Si elle manque (fil en retard, verrou pris, fil mort),
il la calcule lui-même comme avant. La sortie ne dépend donc **jamais** du rythme du fil.

- Anneau : centre de cellule à moins de `rayon + 0,71 × côté + marge`. Marge : arbres 24 m, petites plantes 12 m,
  détails 8 m (au moins 0,4 s à 20 m/s).
- Relevé de l'anneau : quand la caméra a parcouru un quart de la marge, ou que rayon ou recette changent.
  Demandes triées de la plus proche à la plus lointaine.
- « Recette » : graine, espèces, kits, réserves, mode scanné, village installé. Elle change : tout est jeté,
  et un résultat en cours est refusé à la livraison.
- Verrou : dans une image, le fil principal ne fait que `try_lock`, changement de graine compris. Il n'attend
  le verrou qu'au changement de kits ou de nature, à la création du fil et à l'arrêt. Le fil de fond calcule et
  libère hors verrou.
- Priorité : QoS `utility` sur Apple (cœurs économes permis), un seul `unsafe` pour le dire au système.
- Démarrage et téléportation : chargement complet inchangé (fils de portée), sans passer par le fil de fond,
  pour garder le même ordre. L'anneau est demandé à l'image suivante, pour ne rien ajouter au démarrage.
- Demi-tour : les rayons sont des disques autour de la caméra, indépendants du regard ; rien à charger.

## Coût
| | avant | après |
|---|---|---|
| image sans nouvelle cellule, caméra immobile ou peu déplacée | 0 | O(1) |
| relevé de l'anneau (environ 1 fois par seconde en marche) | 0 | O((rayon/côté)²), environ 1 300 cellules testées, sans allocation |
| image avec nouvelle cellule | jusqu'à 2 par couche, calculées (~1 à 2 ms) | jusqu'à 2 par couche, déplacées (O(1) par cellule) |
| mémoire | | 101 cellules d'avance, 0,76 Mo au plus sur le trajet des tests ; borne 512 cellules (environ 20 Mo si toutes avaient la taille de la plus grosse, 38 Ko) |
| travail total (chauffe) | | même calcul sur un autre cœur, plus l'anneau jamais atteint |

Aucune allocation ajoutée sur le fil principal par image : file et magasin réservés à la création. La
génération (30 à 50 allocations par cellule) passe sur le fil de fond. La recette n'est copiée qu'à son changement.

## Variantes écartées
- Canaux `mpsc` : allouent à l'envoi.
- Montrer les cellules dès qu'elles sont prêtes (sans le plafond de 2) : change ce qui apparaît et quand.
- Fils de portée dans l'image (`thread::scope`) : le fil principal attend toujours, et crée des fils par image.
- Découper une cellule sur plusieurs images : même coût sur le fil principal, plus de retard.
- Réserve de fils : un seul suffit (quelques ms de travail par seconde).

## Après (VPS, pas iPhone)
Même banc, même machine, avant et après enchaînés (5 passes, 2 ms de pause entre les images, donc le fil a
moins de temps que sur un téléphone à 60 i/s).

| Scénario | p99 | pire image | cellules faites dans l'image |
|---|---|---|---|
| marche, village | 2,47 → 2,20 ms | 3,61 → 2,26 ms | 1 |
| marche, loin | 2,67 → 2,25 ms | 3,50 → 2,33 ms | 0 |
| course, loin | 2,89 → 2,32 ms | 3,64 → 2,41 ms | 0 |
| vitesse maximale | 3,41 → 2,28 ms | 4,42 → 2,37 ms | 0 |
| course et demi-tours | 2,47 → 2,28 ms | 4,28 → 2,35 ms | 0 |

Sortie : les 710 lignes d'empreintes du banc (5 scènes, village et kits réels) sont identiques à 885e2b1.

## Preuves
- Mêmes plantes, même ordre : `cells_made_ahead_are_the_ones_the_frame_made` (contre un planificateur sans fil,
  fil libre de gagner ou perdre, puis attendu ; bascules de nature en cours de route).
- Prêtes avant d'être visibles : `cells_are_ready_before_they_can_be_seen` (départ, course, demi-tours,
  téléportation). Vérifié qu'il échoue avec `MARGIN` à zéro (237 cellules en retard) et avec un rayon de
  chargement sous la portée visible.
- Allocations : `tests/cells_alloc.rs`, zéro sur les images sans nouvelle cellule, relevés de l'anneau compris.
  Une image **avec** nouvelle cellule peut encore allouer (liste des manquantes, table des cellules), comme avant,
  mais ne génère plus.
- Courses : tout l'état partagé sous un seul `Mutex`.
- Arrière-plan : aucun code propre. La file (environ 100 cellules) se vide, le fil dort, iOS suspend le tout.

## Limites
- Rien mesuré ni compilé pour iOS. La déclaration QoS passe seule le contrôle de types pour
  `aarch64-apple-ios` ; son effet (chaleur, retards sur cœur économe, mode économie d'énergie) n'est pas mesuré.
- Le test `the_thread_runs_below_the_frame` ne tourne que sur une cible Apple : jamais exécuté.
- Héritage de priorité du `Mutex` sur iOS : supposé (pthread), non vérifié.
- Aucune image rendue. Aucun fichier Swift touché.
- Relecture par un autre agent (règle 4) : faite (branche `perf/cellules-relue`). Corrigés : priorité non
  réglée, cellule d'une autre graine prise à l'image du changement, cellules faites par l'image refaites ou
  gardées en double, anneau de l'ancien lieu calculé pendant une téléportation, `settle` sans fin si le fil
  est mort, libérations sous verrou (sans test).
- L'à-coup de 217 ms reste inexpliqué.
- Vu dans le code, inchangé : si le palier monte, le rayon grandit d'un coup et les cellules arrivent
  2 par couche et par image (effet visuel non vérifié).
