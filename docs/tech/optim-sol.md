# Tuiles de sol préparées en avance (branche `perf/sol`, 25/12/2026)

Écrit **avant** le code. Toutes les mesures : **VPS** (4 cœurs Neoverse, très chargé), **pas iPhone**.

## Problème
`NodeCache.update` (Swift) appelle `noolume_node` pour chaque tuile absente et le fil principal attend.
La téléportation (chargement complet, imprévisible) et la marche n'ont pas le même remède.

## Algorithme
- `noolume_node` ne change pas de signature : il copie la tuile si le fil de fond l'a prête, sinon la calcule
  comme avant. Aucun Swift touché.
- Candidates : toutes les feuilles que le quadtree peut avoir pour un œil à moins de `R` = 24 m.
  La règle de découpe (`distance < 0,9 × côté`) porte sur une distance à l'œil, qui varie au plus de `R` :
  un carré est découpé si `d − R < 0,9 c`, et peut être feuille si `c = 32` ou `d + R ≥ 0,9 c`.
  Sur-ensemble exact, sans échantillonner de directions. Indépendant du regard : le demi-tour est couvert.
- On ne prépare pas ce que le moteur tient : le cœur note l'image où chaque tuile était dans `plan.nodes`.
  Le moteur ne libère qu'après 600 images sans usage ; le cœur la redemande dès 300.
- Relevé : tous les 4 m parcourus ou toutes les 60 images. Trié de la plus proche à la plus lointaine.
- Le fil existant (`cells`) fait les cellules d'abord ; une tuile seulement quand aucune cellule n'attend (0.16).
- Verrous : la prise fait `try_read` (les fils de `concurrentPerform` ne se gênent pas), le relevé `try_write` ;
  seul le fil de fond attend. Verrou occupé : la tuile est calculée dans l'image, identique.
- Les bornes (`NODE_BOUNDS`, qui servent au culling) ne sont publiées qu'à la prise, comme avant au maillage :
  le fil de fond ne change donc pas la sortie.

## Coût
| | avant | après |
|---|---|---|
| image courante | 0 | une écriture de table par tuile du plan (~150), sans allocation |
| relevé | | un parcours du quadtree (quelques centaines de carrés), sans allocation |
| tuile qui entre | maillage (0,6 ms de VPS) | copie de 24 Ko |
| mémoire | | les candidates non tenues, 24 Ko chacune, mesurée plus bas |
| travail total | | le même, plus les tuiles jamais vues (chauffe non mesurée) |

## Variantes écartées
- Fonction de prise à part ou poignée du jeu dans la FFI : Swift à changer, non compilable ici.
- Échantillonner 8 directions à `R` : pas de garantie entre les directions.
- Garder aussi les tuiles tenues par le moteur : mémoire double.
- Préparer les destinations de téléportation : inconnues. Le chargement complet reste inchangé.

## Ajusté en codant
- Le moteur prend les tuiles après `plan` : celles de l'image courante sont gardées jusqu'à l'image suivante.
- Une tuile prête qui n'est plus demandée reste 8 relevés.

## Après (VPS, charge 14 à 22, pas iPhone)
`examples/bench.rs`, 2 passes, meilleur temps par image. « Avant » : même banc avec `BEFORE=1` (maillage dans
l'image). Temps CPU additionné sur un seul fil ; le moteur répartit les tuiles sur ses cœurs.

| Scénario | pire maillage par image | pire cœur + sol |
|---|---|---|
| marche, village | 2,17 → 0,02 ms | 3,81 → 2,49 ms |
| marche, loin | 4,62 → 0,03 ms | 6,28 → 2,84 ms |
| course, loin | 4,53 → 0,03 ms | 6,24 → 2,87 ms |
| vitesse maximale | 4,34 → 0,03 ms | 5,96 → 2,85 ms |
| course et demi-tours | 2,52 → 0,02 ms | 4,06 → 3,11 ms |
| téléportation | 68 → 71 ms (inchangé) | 72 → 76 ms (inchangé) |

La pire image reste le chargement complet après une téléportation (102 tuiles d'un coup).
Mémoire : 49 tuiles d'avance au plus sur le trajet du test (environ 1,2 Mo) ; borne 1024 (environ 25 Mo).

## Preuves
- `nodes_are_ready_before_the_engine_asks_and_are_the_same` : marche, arrêt, demi-tour, 20 m/s ; 0 tuile en
  retard, une sur 8 comparée au bit près ; avec la marge à zéro, il y a des retards (le test l'exige).
- `a_node_made_ahead_has_no_box_until_it_is_taken` : bornes publiées à la prise seulement, autre graine refusée.
- Sortie : les 693 lignes d'empreintes des 5 scènes sont identiques à celles de la base, ainsi que les 5 clés finales
  (les deux à 1 passe).
- `cargo test --release` : cœur 92 réussis, 1 ignoré, plus les tests d'intégration ; FFI 4 réussis.

## Limites
- Aucun Swift touché, rien compilé ni mesuré pour iOS. Aucune image rendue.
- Relecture par un autre agent (règle 4) : non faite.
- La prise ne fait aucune attente, mais `publish_bounds` garde le verrou de `NODE_BOUNDS`, comme le maillage avant.
- Le fil libère et alloue les tuiles hors de l'image ; le fil principal libère (sans allouer) celles qu'il jette.
- Le fil fait aussi les tuiles : des cellules de plantes peuvent arriver plus souvent en retard (course loin,
  4 sur la passe la pire contre 0 à la base ; demi-tours, 7 contre 0 ; 2 ms entre les images au lieu de 16,7). Elles sont alors faites dans
  l'image, identiques. À surveiller sur iPhone.
- Chauffe : les tuiles préparées et jamais vues sont du travail en plus, non compté.

## Autre dépense du cœur
En marche, `plants()` fait environ 1,2 à 1,5 ms sur 1,6 à 1,7 ms d'image (village 0,07 à 0,17 ; herbe 0,04 ;
clé d'ombre 0,05). La recopie des listes dans `plan.instances` ne pèse que 0,05 à 0,07 ms ; le reste est la
boucle par plante, dont les tests de sphère sont déjà en SIMD. **Aucun changement retenu.**
Piste non essayée : calculer à la création de la cellule ce qui ne dépend pas de la caméra (plante remplacée,
taille d'extinction des pierres, droit à une ombre). Gain non mesuré.

## Relecture et réunion avec la 0.16 (25/12)
Relu par un agent qui ne l'a pas écrit : verrous (seul le fil de fond attend), aucune allocation par image après
le départ, sortie inchangée. Changement : priorité aux cellules. Réuni avec `fix/lointain`, le sommet de sol
fait 32 octets (tuile 35 Ko, pas 24).

Cellules en retard après priorité (VPS, pas iPhone) : course loin 0 (avant 4), demi-tours 0 (avant 7),
vitesse maximale 0, marche loin 0 ; marche village 3, comme la base sans `perf/sol` (3) ; téléportation 1
(scénario absent du banc de base). Tuiles : `nodes_are_ready_before_the_engine_asks_and_are_the_same` passe.
