# Coût CPU des plantes (`Planner::plants`)

Écrit **avant** le code. Mesures : **VPS** (Neoverse, très chargé), **pas iPhone**.

## Départ
Compteurs temporaires (retirés), banc `ONLY=moving` :

| Par image | marche, loin | marche, village |
|---|---|---|
| plantes parcourues | 33 137 | 31 583 |
| dans la vue | 19 013 | 18 484 |
| instances écrites | 8 634 | 8 040 |
| au-delà de leur dernier niveau | 7 152 | 6 614 |
| dont sans ombre (rien à écrire) | 6 024 | 5 234 |

La boucle des cellules fait l'essentiel (2,5 à 3,3 ms avec compteurs), la recopie des listes environ 0,1 ms.

## Algorithme
O(plantes des cellules non rejetées), inchangé. On baisse le coût par plante.

À la création de la cellule, chaque `Plant` retient ce qui ne dépend ni de la caméra ni du palier :
espèce, espèce remplacée (ombres), plus petit palier qui la garde (fleurs), « roche », « jamais d'ombre ».
Le centre contient déjà x et z. La boucle ne lit alors plus le `Prop` (64 octets) d'une plante qui ne dessine rien.

Par image, une fois par espèce : la **portée**, distance à partir de laquelle aucun niveau ne sort
(celle de l'espèce et, pour un kit, celle de la plante remplacée). Une plante sans ombre au-delà de sa
portée est quittée après la seule distance : ni plans de vue, ni niveaux, ni ombres.

Sortie identique : `levels` rend vide dès que d atteint le plus grand bout de bande, et la distance
vue (`seen_at`) n'est jamais plus petite que d. L'ordre des plantes et des sommes ne change pas.

## Coût
- Par image : 84 + espèces procédurales portées calculées ; aucune allocation.
- Par plante créée : quelques comparaisons. Mémoire : `Plant` passe de 20 à 24 octets.

## Écarté
- Trier les plantes d'une cellule par espèce ou par portée : change l'ordre des listes.
- Garder les niveaux d'une image à l'autre : la distance change à chaque pas.
- Fil de fond ou priorité des cellules : traité par l'agent de la 0.16.

## Vérification
Banc `examples/bench.rs` avant/après : empreintes `kept`, `key` et par image identiques ; `tests/cells_alloc.rs`.

## Résultat
Image du cœur entière (`moving`, meilleur temps sur 5 passes), charge VPS d'environ 20, **pas iPhone** :

| | avant | après |
|---|---|---|
| marche, village (3 et 2 séries) | 1,63 à 1,65 ms | 1,53 à 1,55 ms |
| marche, loin (2 séries) | 1,69 à 1,81 ms | 1,60 ms |

Gain modeste, environ 0,1 ms (5 à 10 %). Course non mesurée.
Sortie : 698 lignes d'empreintes des scènes identiques à la base. Tests `--lib` (98, 1 ignoré) et
`cells_alloc` réussis, sans LTO. Relecture par un autre agent : pas faite.

## Pistes suivantes (non essayées)
1. Rejet par cellule : si la distance au carré de terrain dépasse toutes les portées et qu'aucune
   plante ne porte d'ombre, sauter la cellule (détails surtout).
2. `fit` des ombres de kits calculé à la création de la cellule (deux divisions par ombre et par image).
3. Distance et plans de vue par paquets de 4 (NEON), tableaux séparés dans la cellule.
4. Ombres : 8 800 plantes à portée avec ombre par image ; retenir par cellule la classe des boîtes
   de lumière tant qu'elles ne bougent pas.
5. Répartir les cellules sur plusieurs fils en gardant l'ordre : à mesurer sur iPhone (chaleur).

## Suite (perf/plantes-cpu2) : cellules sans ombre à cette image

Profil (`perf`, marche au village) : la boucle de `plants` reste en tête de `plan` ; les points chauds sont la
lecture de la plante et le test de distance. Compteurs temporaires (retirés) : environ 92 plantes par cellule
non rejetée, 30 % dans des cellules hors de la vue (gardées pour leurs ombres), 70 % sans ombre propre ;
rejet par distance d'une cellule entière : 5 à 7 % des plantes seulement.

Algorithme (écrit avant le code), une fois par cellule : `shadowless` = boîtes proche, intérieure et lointaine
toutes OUT (la lointaine vaut OUT les images où elle n'est pas refaite). Alors aucune plante de la cellule
n'écrit d'ombre ni ne compte de triangles d'ombre : elle est traitée comme « sans ombre ». Et une plante sans
ombre dans une cellule hors de la vue n'a rien à faire : on la quitte avant la distance.
Sortie identique : les deux tests retirés rendaient déjà faux (`meets` sur une classe OUT).
Coût : trois comparaisons par cellule, une par plante ; aucune mémoire, aucune allocation. Toujours
O(plantes des cellules non rejetées).

### Résultat
Image du cœur entière (`moving`, moyenne, meilleur temps par image sur 5 passes), VPS, charge 10 à 35, **pas iPhone** :

| | avant | après |
|---|---|---|
| marche, village | 1,61 / 1,57 ms | 1,50 / 1,43 ms |
| marche, loin | 1,76 / 1,64 ms | 1,62 / 1,53 ms |
| course, loin | 1,67 / 1,59 ms | 1,52 / 1,48 ms |
| course, demi-tours (1 série) | 1,79 ms | 1,64 ms |

Gain : 0,11 à 0,15 ms (7 à 9 %).
Sortie identique : 698 lignes d'empreintes des scènes, et les 8100 images en mouvement (instances, listes de
dessin, deux ombres, triangles ; instrumentation temporaire du banc, retirée). `cargo test --release` :
`--lib` (98, 1 ignoré) et `cells_alloc` réussis. Relecture par un autre agent : pas faite.

### Pistes restantes : faible rendement attendu (estimations, non mesurées)
- Rejet de cellule par distance : ne concernerait que 5 à 7 % des plantes (compté).
- `fit` précalculé : deux divisions par ombre de kit écrite.
- NEON par 4 : demande des tableaux séparés par cellule, réécriture de la boucle pour un test de distance déjà court.
La micro-optimisation de cette boucle est à peu près épuisée ; un gain net demanderait de la répartir sur
plusieurs fils, à juger sur iPhone (chaleur).

## Relecture de perf/plantes-cpu2 (autre agent, 25/12), réunie dans perf/reunion-2

Aucun défaut trouvé. `meets` rend faux sur une classe OUT : sauter la cellule n'ajoute aucune marge ni
approximation. La seule marge est la sphère de la cellule. Rien n'est retenu d'une image à l'autre
(caméra rapide) ; la cascade lointaine n'est écrite que les images où elle est refaite, et y compte.

Identité refaite, base 61afcbc contre réunion (VPS, sans LTO, instrumentation temporaire) : 693 lignes
d'empreintes des scènes et 8100 images en mouvement (instances, listes, ombres, triangles) identiques.

Deux tests ajoutés (sphère de cellule ; petites boîtes, grands demi-tours, cascade en retard). Fautes
injectées, toutes détectées : rayon de cellule à 90 % et 60 %, CUT pris pour OUT (vu seulement par le
nouveau test), boîte lointaine ou proche oubliée, plante quittée dès que sa cellule n'est pas IN.
