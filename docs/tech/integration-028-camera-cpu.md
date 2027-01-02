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

## Vérification (02/01, village cuit avec le `build.py` de la branche)
- `core` hors robot avec le village et `core/ffi` : réussis. Caméra intérieure : jambes masquées 133 / 2 470,
  même mesure sur `origin/main` (133). Aucun plafond existant modifié.
- Robot complet en échec avant correctif (comme `origin/main` sur le même village) : 1 héros immobile
  (-10,90 ; -5,39), 30 pièces sur 33, 1 saut de caméra dehors en tournant. Commit d'origine non recherché.

## Correctif du héros coincé (`fix/robot-028`, relu le 02/01)
Un héros au sol qui pousse et ne bouge pas du tout, dans une encoche (moins de 3 places libres sur 8
à 6 cm), marche à 4 m/s vers la place ouverte la plus proche (0,9 m au plus, `Site::out_of_wedge`),
parfois à rebours de la poussée. La ligne droite est contrôlée tous les 2 cm : le centre n'entre dans
aucune forme ni dans l'eau, et le sol ne descend pas de plus de 0,24 m.
- Relecture : une clôture mince était traversée (test `a_wedged_walker_is_not_slid_through_a_fence`,
  en échec avant la correction) ; la sortie d'encoche pouvait annuler la sortie de fente à l'atterrissage.
- `a_walker_wedged_between_shapes_is_let_out` échoue si la détection d'encoche est neutralisée.
- Balayage du village au sol (pas de 4 cm) : 215 départs glissés sur 2 091 700, 0 centre dans une forme.
  Le **bord** du corps peut mordre un obstacle pendant le trajet (21 cas de plus de 3 cm).
- Coût (ARM du VPS, pas iPhone) : seulement à l'arrêt forcé ; 220 µs au pire sur la grille de 16 cm, 45 µs
  au pire parmi les appels lents sans sortie (refait à chaque image tant qu'on pousse).
- Vérification : `core` en entier avec le village (212 réussis, 1 ignoré, robot compris : 33/33 pièces,
  0 immobile, 0 saut de caméra dehors en tournant) et `core/ffi` réussis. Aucun seuil modifié.
- Non essayé à l'écran ni sur iPhone.
