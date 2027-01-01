# Noolum 0.28 : réunion caméra, collisions, CPU, herbe

Branche `release/028-camera-cpu` : `origin/main` + `code/camera` (148dbac, avec `code/collisions`),
`code/cpu` (8dad89a), `code/herbe` (f14f6cb). Aucun conflit textuel.

## À faire à la réunion avec `code/visibilite` (obligatoire)
`code/visibilite` ajoute à `Site::visible` deux entrées, `Visible::cut` (`[f32; 4]`) et
`Visible::opened` (`[[f32; 4]; 4]`). **Les ajouter à la clé `Rest` de `core/src/village.rs`**
(20 valeurs de plus : `bits` passe de 74 à 94), sinon les listes gardées à l'arrêt restent périmées
quand un mur se découpe ou qu'une pièce s'ouvre. Ajouter le cas à
`village::tests::kept_lists_are_the_recomputed_ones` (il ne fait pas varier ces deux champs).

## Relecture
- `Rest` : complète pour cette branche. Porte, fondus et voiles passent par `moved` ; la découpe
  n'entre pas encore dans les listes (uniforme de shader seulement).
- `blades_from` : le saut `i < from` reste après les deux tirages ; le massif mémorisé par touffe ne
  dépend que de la touffe.

## Non prouvé
Swift et Metal non compilés (relus à la main), rien d'essayé sur iPhone.
