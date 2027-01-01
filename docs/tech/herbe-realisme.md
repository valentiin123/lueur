# Herbe plus réaliste sans coût (étude rendu-05, lots 2, 1 et 3)

Écrit avant le code. Metal **non compilé** ici ; GPU et iPhone **non mesurés**.

## Lot 2 : couleur de prairie par brin
- Algorithme : `grass_cull` fait les 5 lectures de `meadow_mix` au pied du brin (`level(0)`, une par brin visible) ; `grass_vertex` mélange, plus au pied (0,65) qu'à la pointe (0,35), moyenne 0,5 comme avant. `grass_fragment` ne lit plus de bruit pour la couleur.
- Sécheresse : celle du sol (`world.cover`), interpolée entre les 4 coins de la cellule, donc continue.
- Coût : O(brins visibles) ; +5 lectures par brin visible, −5 par pixel d'herbe. `BladeState` reste à 56 o (`tint` 4 o échelle 2, prairie 4 o racine carrée).
- Écarté : lecture par sommet (3 à 7 fois plus de lectures) ; octets de plus dans `Blade`.

## Lot 1 : massifs
- Algorithme : Voronoï à points décalés, maille 1,9 m en coordonnées monde. Les points d'une cellule sont tirés une fois par semis ; chaque brin en compare 9. O(brins).
- Un massif partage hauteur (×0,72 à 1,28), teinte, sécheresse, courbure (5 bits hauts de `shape[3]`) et direction (35 % vers la sienne).
- Coût : triangles, mémoire, GPU : 0. Semis CPU : mesuré ci-dessous. Même positions, même nombre de brins.
- Écarté : bruit continu (pas de limite de massif lisible) ; tampon de massifs lu par le GPU (mémoire).

## Lot 3 : silhouettes
- Type dans les 3 bits bas de `shape[3]` : 3 brin cassé (6 %), 4 paille couchée (3 %), 5 rosette basse (3 %), pris sur les brins ordinaires. Pas de cassé ni de paille dans le village.
- Même nombre de segments. Genou et pointe dans `blade_shape`, partagée par le calcul et le sommet ; le brin reste dans l'enveloppe pied, genou, pointe (rejet hors champ inchangé).
- Coût : triangles, mémoire : 0 ; quelques opérations par sommet. Demi-largeur de la rosette bornée à 0,014 m (feuille large : 0,020).

## Mesures
