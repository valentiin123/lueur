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
