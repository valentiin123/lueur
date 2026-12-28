# Décor 0.26 : allègement à rendu identique (cuisson seule)

## Algorithme, écrit avant le code (règle 1)
`cook_village.slim(v, indices)`, sur les enregistrements cuits (ceux que lit la carte), hors eau :

1. retirer tout triangle dont deux coins ont la même position quantifiée **et** les mêmes octets
   `extra` (poids de vent) : les deux sommets sortent au même point, aire nulle, aucun pixel, ni à
   l'image ni dans les ombres ;
2. souder les enregistrements de 28 octets identiques et retirer ceux que plus rien n'appelle ;
3. garder l'ordre des triangles et des sommets restants (même gagnant à profondeur égale).

Village : passe faite **après** `add_parts`, quand l'ordre de dessin est fixé (faite avant, elle
changeait l'ordre choisi par l'optimiseur de cache) ; les plages `PART` sont raccourcies d'autant.

Arbres et plantes procéduraux (`flora::mesh`, image et ombre lointaine) : même règle 1 aux pôles
des boules de feuillage (position, normale, couleur et `extra` identiques), une fois par maillage.
Les budgets continuent de compter les triangles modelés (`Mesh::modelled`) : mêmes distances.

Coût : O(n log n) à la cuisson ; rien par image, rien au chargement. Format inchangé.

Écarté : réordonner pour le cache de sommets (change le gagnant à profondeur égale) ; retirer les
triangles colinéaires à trois points distincts (raccords en T) ; découper en indices 16 bits
(au plus 0,36 Mo sur les intérieurs, plus d'appels de dessin) ; nouveau format de sommet.

## Mesuré (compté, pas de temps GPU : pas d'iPhone)

Village construit de `release/025-decor` (`e47b10f`), recuit avant/après :

| | avant | après |
|---|---|---|
| Triangles des intérieurs | 533 628 | 515 009 (−3,5 %) |
| Intérieurs, sommets + indices | 20,99 Mo | 20,28 Mo |
| Triangles du village cuit | 1 614 117 | 1 541 499 (−4,5 %) |
| `VERT` + `INDX` | 66,43 Mo | 64,26 Mo (−2,16 Mo) |
| Fichier emballé (`--fast`) | 27 248 870 o | 27 029 113 o |

Procédural (triangles sans aire / modelés) : feuillus niveau 2 : 49/748, bouleau 52/748, grand
arbre 129/3410, niveau 3 : 6/42 ; rocher 22/704 à 5/30 ; fleurs 25/168.

Nature scannée (`cook_nature.py`, sources de `main`) : 266 413 → 262 421 triangles (−3 992), sommets
−0,11 Mo, indices −24 ko ; 207 maillages identiques hors triangles sans aire, `closed` et les comptes
des kits (budgets) inchangés.

Non fait : GPU non mesuré, Swift et Metal non compilés (inchangés), relecture indépendante à faire.

**Forêt : pas de gain sur son ombre lointaine.** Le bois est planté de sapins (espèce 1), dont les
maillages n'ont aucun triangle sans aire : les 14 000 à 18 000 triangles ajoutés restent.

## Preuve d'identité
`scripts/check_slim.py avant.nvil après.nvil` : 359 maillages, 1 541 499 triangles, mêmes
enregistrements dans le même ordre ; toutes les autres sections (sauf `PART`) identiques à l'octet.

Tests du cœur (village avant puis après) : 164 réussis, `robot_walks_the_cooked_village` échoue
dans les deux cas avec le même rapport (« out blind: 27 > 26 », défaut déjà noté sur
`release/025-decor`) ; sans village, 165 réussis.
