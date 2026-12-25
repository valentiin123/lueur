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
- Verrou : le fil principal ne fait que `try_lock` (jamais d'attente, pas d'inversion de priorité). Le fil de
  fond calcule hors verrou. Aucun `unsafe`.
- Démarrage et téléportation : chargement complet inchangé (fils de portée), sans passer par le fil de fond,
  pour garder le même ordre. L'anneau est demandé juste après.
- Demi-tour : les rayons sont des disques autour de la caméra, indépendants du regard ; rien à charger.

## Coût
| | avant | après |
|---|---|---|
| image sans nouvelle cellule, caméra immobile ou peu déplacée | 0 | O(1) |
| relevé de l'anneau (environ 1 fois par seconde en marche) | 0 | O((rayon/côté)²), environ 1 300 cellules testées, sans allocation |
| image avec nouvelle cellule | jusqu'à 2 par couche, calculées (~1 à 2 ms) | jusqu'à 2 par couche, déplacées (O(1) par cellule) |
| mémoire | | environ 110 cellules d'avance, 512 au plus |
| travail total (chauffe) | | même calcul sur un autre cœur, plus l'anneau jamais atteint |

Aucune allocation ajoutée sur le fil principal par image : file et magasin réservés à la création. La
génération (30 à 50 allocations par cellule) passe sur le fil de fond. La recette n'est copiée qu'à son changement.

## Variantes écartées
- Canaux `mpsc` : allouent à l'envoi.
- Montrer les cellules dès qu'elles sont prêtes (sans le plafond de 2) : change ce qui apparaît et quand.
- Fils de portée dans l'image (`thread::scope`) : le fil principal attend toujours, et crée des fils par image.
- Découper une cellule sur plusieurs images : même coût sur le fil principal, plus de retard.
- Réserve de fils : un seul suffit (quelques ms de travail par seconde).
