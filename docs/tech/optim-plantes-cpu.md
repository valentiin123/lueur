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
`cells_alloc` réussis, sans LTO. Relecture par un autre agent (26/12, arbre réuni avec `release/0.23` et `main`) : corps de la boucle identique ligne
à ligne (hors `sums.` et `continue` de cellule devenu `return`). Identité refaite avec `planner.rs` avant/après : 8100 images
en mouvement et 710 autres lignes d'empreintes identiques (14 kits synthétiques repris des tests, `nature.nnat` absent ;
sans LTO). `cargo test --release` du cœur réussi. Gain non remesuré.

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
`--lib` (98, 1 ignoré) et `cells_alloc` réussis. Relecture par un autre agent (26/12, arbre réuni avec `release/0.23` et `main`) : corps de la boucle identique ligne
à ligne (hors `sums.` et `continue` de cellule devenu `return`). Identité refaite avec `planner.rs` avant/après : 8100 images
en mouvement et 710 autres lignes d'empreintes identiques (14 kits synthétiques repris des tests, `nature.nnat` absent ;
sans LTO). `cargo test --release` du cœur réussi. Gain non remesuré.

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

## Essai (perf/plantes-fils) : répartir `plants` sur plusieurs fils

Écrit **avant** le code.

### Algorithme
1. Fil d'image seul : règles par espèce, puis classement de chaque cellule (vue, trois boîtes) ; les cellules
   retenues vont dans une liste réutilisée, avec leur nombre de plantes.
2. La liste est coupée en N tranches **contiguës** de nombres de plantes voisins. La tranche 0 reste sur le fil
   d'image, les autres vont à N-1 fils créés une seule fois, endormis entre deux images (condvar, pas d'attente
   active : elle chaufferait). Chaque tranche écrit dans ses propres listes, gardées d'une image à l'autre.
3. Le fil d'image attend, puis recopie dans `plan.instances`, case par case, tranche 0, 1, ... : même ordre
   qu'aujourd'hui, et pas de copie en plus (la recopie existe déjà).
4. Sommes : entiers par tranche, additionnés. `added_vertices`/`added_triangles` étaient des `f32` sommés un à
   un ; en entiers puis convertis, ils sont identiques tant que les sommes restent sous 2^24.

### Coût
O(plantes retenues / N) en temps mur, plus un réveil et une attente par fil (quelques dizaines de µs chacun),
plus le classement, les règles et la recopie, qui restent en série. Temps processeur total : le même travail
**plus** réveils, endormissements et défauts de cache ; il ne peut pas baisser. Aucun fil ni allocation par
image (après chauffe). Mémoire : N jeux de listes.

### Écarté
- Vol de travail ou `rayon` : tranches variables, capacités instables, injection de travail qui alloue, attente active.
- Attente active des fils entre les images : chaleur.

### Critère
Gardé seulement si le temps mur de l'image du cœur baisse nettement **et** si le temps processeur total ne
monte pas nettement.

### Résultat : code non gardé
Image du cœur entière (`moving`, moyenne de 2 passes, 16 ms de pause entre images), VPS 4 cœurs, `nice`,
charge 1,3 à 3,6, **pas iPhone**. Temps mur / temps processeur du processus pendant `frame`, en ms.

| | base | nouveau code, 1 fil | 2 fils | 3 fils |
|---|---|---|---|---|
| marche, village | 1,76 / 1,76 | 1,65 / 1,65 | 1,33 / 1,78 | 1,27 / 1,89 |
| marche, loin | 1,81 / 1,86 | 1,67 / 1,72 | 1,26 / 1,83 | 1,28 / 1,90 |

À code égal, 2 fils : temps mur -19 à -25 %, temps processeur **+6 à +8 %** ; 3 fils : +11 à +15 %.
Contre la base, 2 fils : mur -23 à -30 %, processeur à peu près égal, seulement parce que le code remanié est
moins cher même sur un fil (-6 à -7 %, cause non établie).

Verdict : la répartition ne vaut pas la chaleur. Elle finit le même travail plus tôt avec un second cœur
réveillé à chaque image, sur une image du cœur déjà très sous les 16,7 ms. Effet réel sur l'énergie, les
réveils et les cœurs de l'A15 : non mesuré.

Identité de l'essai (1 à 4 fils) : 698 lignes d'empreintes des scènes et empreintes des 8100 images en
mouvement identiques à la base ; `--lib` (125, 1 ignoré) et `cells_alloc` réussis, sans LTO. Allocations en
mouvement (tous fils, cellules construites comprises) pas plus nombreuses qu'à la base.

Piste séparée, non retenue ici : le remaniement sur un fil (une fonction par cellule, sommes entières,
recopie case par case), environ 0,1 ms. Sa cause est à isoler avant de le garder.

## Essai (perf/plantes-un) : le gain du remaniement sur un fil

Écrit **avant** le code.

Profil (`perf`, profil de l'appareil : LTO, 1 unité de code) : `plants` est fondue dans `plan` (56 % des cycles) ;
20 % des échantillons de `plan` tombent sur des instructions qui lisent ou écrivent la pile. Hypothèse : la boucle
par plante, fondue dans une très grande fonction, manque de registres. Elle reste à prouver.

Algorithme : inchangé, O(plantes des cellules non rejetées), même ordre, mêmes listes.
- A : le corps d'une cellule devient une fonction non fondue. Coût ajouté : un appel par cellule retenue.
- B : A, et les sommes « sommets et triangles ajoutés » en entiers, converties une fois (identiques sous 2^24).
Aucune mémoire ni allocation de plus. Écarté : fils (déjà rejetés), `unsafe`, réordonner les plantes.

Critère : gardé seulement si le temps processeur baisse sur des passes alternées répétées, avec le profil de
l'appareil.

### Résultat : A gardé, B écarté
`cull_cell` (A). VPS 4 cœurs, `nice`, charge 1,8 à 8,5, profil de l'appareil (LTO, 1 unité), **pas iPhone**.
Temps processeur de l'image du cœur, médiane de 6 paires alternées (meilleur temps par image sur 3 passes) :

| | avant | après |
|---|---|---|
| marche, village | 1,36 ms | 1,31 ms (6 paires sur 6) |
| marche, loin | 1,38 ms | 1,31 ms (6 paires sur 6) |

Gain : environ 0,07 ms (5 %). Instructions exécutées (processus entier) : -5 à -6 %.

Cause : la boucle fondue dans `plan`. La même fonction marquée `#[inline(always)]` perd le gain
(village 43,6 G d'instructions et 1,37 ms, contre 41,8 G et 1,28 ms ; base 44,1 G et 1,35 ms).
Le détail côté compilateur (registres) n'est pas établi : la part d'accès à la pile change peu.
B (sommes entières) : pas de gain en plus (instructions en légère hausse).

Identité : 698 lignes d'empreintes des scènes et 8100 images en mouvement (instances, listes, ombres, nœuds,
triangles ; instrumentation temporaire du banc, retirée) identiques. `--lib` (125, 1 ignoré) et `cells_alloc`
réussis, sans LTO. Aucune allocation ajoutée dans le code. Relecture par un autre agent (26/12, arbre réuni avec `release/0.23` et `main`) : corps de la boucle identique ligne
à ligne (hors `sums.` et `continue` de cellule devenu `return`). Identité refaite avec `planner.rs` avant/après : 8100 images
en mouvement et 710 autres lignes d'empreintes identiques (14 kits synthétiques repris des tests, `nature.nnat` absent ;
sans LTO). `cargo test --release` du cœur réussi. Gain non remesuré.
