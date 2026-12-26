# Physique du héros, saut et animation (0.17.0)

Écrit avant le code.

## Mesures de départ
Héros affiché (`HERO_SCALE` 1,6) : 0,82 m de large, 0,70 m de profond, 0,71 m de haut. Rayon de collision de 0.16/camera-4 : 0,28 m dehors, 0,20 m contre les pièces ; la géométrie cuite hors maisons n'était testée qu'à l'axe. Le corps entrait donc de 13 à 41 cm dans ce qu'on voit.

## Contrôleur
- **Pas fixe** de 1/120 s avec accumulateur ; pieds et vue affichés interpolés entre les deux derniers pas. Au plus 30 pas par image (image de 0,25 s).
- **Corps** : cylindre vertical. Rayon dehors et rayon dedans (les portes font 0,72 m) réglés par le test d'accessibilité : le plus grand qui laisse toutes les pièces atteignables.
- **Obstacles** : boîtes orientées et cercles (contact cercle contre point le plus proche, donc coins arrondis qui guident vers les portes) ; hors des pièces et portes, les voxels `SOLV` sur tout le pourtour, à 0,42 et 0,62 m au-dessus des pieds (les marches restent franchissables) ; habitants (cercles mobiles).
- **Déplacement** : sous-pas de 6 cm au plus ; on vise, on repousse selon les normales (4 passes au plus), on n'accepte qu'une place libre. Sinon on tourne le sous-pas de ±30, ±60, ±80° (longueur × cos). Sinon on reste. Une place acceptée étant toujours libre, on ne s'enfonce pas et le chemin inverse reste ouvert. La vitesse gardée est celle réellement parcourue (glissement).
- **Vertical** : gravité 21,5 m/s², élan 6,9 m/s (1,1 m), intégration trapézoïdale. Relâché après 0,1 s de montée : montée coupée à la moitié (petit saut environ 0,85 m, appui long 1,1 m et plus). Tolérance après le bord 0,12 s, avant réception 0,15 s. Plafonds et linteaux arrêtent la montée. Marches et pentes : le sol le plus haut à une marche près. Les bords de plus de 0,24 m retiennent à la marche. Fentes atteintes par un saut : sortie en marchant (`out_of_slot`).

## Toucher (`core/src/touch.rs`, testé sous Linux)
Gauche (moins de 45 % de la largeur) : joystick. Droite : le premier doigt tourne la caméra ; immobile (moins de 12 pt) pendant 0,18 s, il saute et tient le saut ; relâché avant 0,3 s sans s'être écarté de plus de 18 pt, c'est une tape : saut. Un second doigt à droite saute dès le contact. Un appui est mémorisé jusqu'à l'image suivante, même relâché entre deux images.

## Animation
Ressort amorti vertical (valeurs v10 de Pompli : 4,3 Hz, amortissement 0,62, facteur 0,45, bornes 0,88 à 1,09), pas de 1/240 s. Élan : cible 0,885 pendant 50 ms au décollage (sans retarder le saut). Envol : étirement selon la vitesse verticale, jusqu'à 1,086. Réception : cible 0,91 pendant 70 ms, dosée par la vitesse de chute. Volume à peu près conservé (largeur × sq^-0,5). Les os des pieds ne sont pas déformés : les pieds ne glissent pas. Le clip « jump » reste joué.

## Coût par pas (CPU, sans allocation)
Contact : environ 300 boîtes et cercles (test rapide) + au plus 2 × 81 bits de voxels ; au plus 4 passes et 7 directions par sous-pas, 1 sous-pas à la course. À 60 images/s : 2 pas. GPU : rien. Animation : un ressort et une mise à l'échelle de 7 os. Non mesuré sur iPhone.

## Écartés
Moteur physique externe (poids, rien ne l'exige) ; collision contre les triangles à l'exécution (mémoire et temps) ; champ `DIST` pour les contacts (grille de 20 cm, sols compris) ; rayon plein de 0,41 m (portes fermées) ; rétrécir le héros (son aspect est validé) ; élan qui retarde le saut.

## Mesures (village cuit de fix/camera-4, 0.15, Linux)
Robot (`core/src/robot.rs`) : **12 traversées restantes** (8 à la marche, 4 en saut ; fix/camera-4 : 18 et 35), dans les maisons en (12,3 ; 15,6), (-4,0 ; 4,7) et (3,4 ; 5,2) ; 0 héros immobile, 0 piégé, 0 chute. Accès à pied, sans saut (`ROBOT_REACH=1`) : 33 pièces sur 33 ; l'exploration aléatoire en manque une (n° 24). L'objectif zéro traversée n'est **pas atteint** et les plafonds ne sont pas relevés : le test robot échoue encore (traversées, et plafonds de caméra hérités). En CI il est exécuté et rapporté sans bloquer.
Le chemin d'essai du village contourne désormais le coin d'une maison : avec le corps entier, il y était gêné.

# Physique 2 : traversées et corps dans les murs (fix/physique-2)

Écrit avant le code définitif.

- **Rayon par nature d'obstacle** au lieu de deux rayons : rue et murs des pièces au plus près de la demi-largeur, étages et garde-corps plus étroits, meubles et passage de porte (moins de 0,6 m de la porte) serrés. Valeurs choisies par inondation de tout le village avec `walk` (`ROBOT_FLOOD=1`) : les plus grandes qui gardent 33 pièces sur 33.
- **Corps qui se resserre** : là où la place réelle est moindre que la demi-largeur, l'image du héros est rétrécie en largeur (jamais le joueur arrêté). `Site::fit` (ellipse 0,41 × 0,35 m) : l'image est d'abord décalée à l'écart des formes (au plus 5 passes), puis rétrécie (jamais sous 70 %) seulement entre deux formes ; lissage sur quelques images. La position de collision ne change pas.
- **Traversées** : géométrie mince (lisses, chants de plancher) absente des boîtes et des voxels ; à corriger par la forme en cause, mesurée au robot.
- Coût : même nombre d'opérations par pas ; le placement de l'image ajoute au plus 5 passes (environ 300 formes) par image. Aucune allocation.
- Écartés : un seul rayon de 0,41 m (pièces fermées : 27 sur 33 à 0,41/0,34), grille fine cuite des triangles au chargement (démarrage et mémoire), écriture dans art/.

## Résultats de fix/physique-2 (village cuit 0.17, Linux)

| Mesure | 0.17.0 | fix/physique-2 |
|---|---|---|
| Traversées (marche + saut) | 8 + 4 | 0 + 0 |
| Immobile, piégé, chute | 0 | 0 |
| Corps dessiné dans un mur (lieux) | 3629 / 60373 (sur l'axe) | 685 / 58505 |
| Accès (test du village, retour compris) | 33 / 33 | 33 / 33 |
| Pièces vues par la marche aléatoire | 32 / 33 | 31 / 33 |
| Caméra, pièces : géométrie (plafond 3660) | 4417 | 3674 |
| Caméra, pièces : héros caché (référence `main`) | 2564 (2421) | 1796 (1763) |
| Caméra, dehors : bras court (plafond 11) | 43 | 13 |
| Caméra, étage : aveugle (plafond 0) | non signalé | 2 |

Rayons : rue 0,36 ; murs des pièces 0,34 ; étages 0,26 ; meubles et passage de porte 0,23. En CI, le mouvement (`ROBOT_MOVES=1`) est bloquant ; le robot complet reste un rapport. Portes de 0,72 m pour un corps de 0,82 m : l'image se resserre ; les élargir à 0,90 m au moins (art/, non fait) supprimerait ce resserrement. Coût de `fit` non mesuré sur iPhone ; pas de relecture par un second agent. Non branché sur le rendu de feat/pompli.

## Coût de la place du corps (perf/018-relue, écrit avant le code)

Mesuré (VPS ARM, village cuit) : `Site::fit` 3,1 µs en moyenne sur des places libres de tout le village, 14,4 µs sous un toit ; le reste de Pompli 1,7 µs. Appelé à chaque image, au plus 5 passes sur les formes.

1. **À l'arrêt, ne rien refaire.** `fit` ne dépend que de `(x, z, pieds, cap)` et le village installé ne change pas : mêmes bits en entrée, réponse gardée. O(1), 16 octets comparés, aucune allocation.
2. **En marche, rejet avant `hypot`.** Une forme, une pièce ou un cercle dont un seul écart d'axe atteint déjà le rayon est écarté sans racine (`hypot(a, b) >= max(|a|, |b|)`). Même complexité, résultat identique au bit (vérifié par empreinte sur 40 000 places). Profite aussi au pas du marcheur.

Écartés : appeler `fit` à basse fréquence (retard visible dans les portes), grille de voisinage (mémoire et code pour quelques µs).

# Portes élargies (fix/portes)

Portes courantes 0,92 m (avant 0,72), escaliers 0,90 m là où ils tiennent (0,66 m gardé dans `h_potion`, `h_flower`, `h_flower_1`, `h_tower`), couloirs de meubles et linteaux élargis. Rayon au passage d'une porte : 0,34 (avant 0,23) ; rue 0,36, murs 0,34, étages 0,26, meubles 0,23 inchangés.

| Mesure (village cuit, Linux) | avant | après |
|---|---|---|
| Portes traversées dans l'axe avec image resserrée (19) | 17 (à 0,88) | 0 |
| Lieux à image resserrée (marche du robot) | 338 / 58505 | 285 / 58568 |
| Dans les embrasures | 170 / 759 | 133 / 781 |
| Pièces vues par la marche aléatoire | 31 / 33 | 32 / 33 |
| Caméra à l'étage, aveugle | 2 | 0 |
| Traversées, immobile, piégé, chute | 0 | 0 |
| Accès à pied | 33 / 33 | 33 / 33 |
| Meubles sans place à la cuisson | 28 | 37 |

Essayés : 0,23 au passage (31 pièces, 1 immobile, 2 traversées) ; 0,36/0,30 (31 pièces, 71 piégés) ; étages 0,30 et meubles 0,26 (2 immobiles, 71 piégés).

Le robot complet échoue encore sur la caméra (plafonds non relevés) : bras court dehors 24 (main 18, plafond 11), saut en tournant dehors 1 (0), pièces : géométrie 3950 (main 3902, plafond 3660), héros caché 2049 (main 2039). Les lieux visités changent avec le village : les nombres ne sont pas à lieux égaux. Swift et Metal non compilés, rien mesuré sur iPhone.

## Relecture (fix/portes-relue, 26/12)

Caméra aux mêmes 4238 lieux (ceux de `fix/physique-2`), physique-2 → fix/portes → relue :

| Mesure | physique-2 | portes | relue |
|---|---|---|---|
| Dehors : bras court (plafond 11) | 13 | 16 | 16 |
| Saut en tournant | 0 | 0 | 0 |
| Pièces : géométrie (plafond 3660) | 3674 | 3779 | 3748 |
| Pièces : héros caché | 1796 | 1834 | 1823 |
| Pièces : bras court | 3033 | 3112 | 3156 |
| Étage : géométrie / caché / aveugle | 466 / 93 / 2 | 375 / 41 / 2 | 424 / 55 / 2 |

Les plafonds restent dépassés (non relevés). La hausse au rez vient de l'art (escaliers, meubles) ; ramener le linteau caméra à 0,45 m ne change aucun nombre.

Mouvement (exploration) : 0 traversée, coincé, piégé, chute ; 31 / 33 pièces vues (31 aussi pour physique-2, autres lieux). Accès à pied (`ROBOT_REACH=1`) : 33 / 33.

Végétation : 52 modules hors maisons aux mêmes places, grille d'herbe et grappes égales, 54 fichiers de feuillage de modèles identiques à l'octet, géométrie du feuillage du sol identique. Seule `cluster_1_2` diffère (grappe qui contient le feuillage de la boulangerie, dont l'escalier a bougé).

Meubles sans place : 28 (physique-2), 37 (portes), 32 (relue) : h_potion mimo, 2 étagères ; h_flower mimo, 3 plantes, étagère, tonneau, panier ; h_flower_1 mimo, chevalet, établi, étagère, coffre, plante ; h_thatch_a étagère ; h_narrow mimo, tonneau ; h_narrow_1 mimo, étagère ; h_long coffre, table ; h_stone mimo, lit, 2 paniers, table, tonneau, coffre ; h_tower mimo, tonneau. L'excès sur 28 vient de l'escalier de 0,90 m dans h_stone (+3) et h_narrow (+1).

Escaliers gardés à 0,66 m : 0,90 m n'entre nulle part dans h_potion, h_flower, h_tower. Au maximum possible : h_potion (0,88) fait traverser le plancher de l'étage (5 traversées) et perd l'âtre ; h_flower (0,86) perd un lit à l'étage ; h_tower (0,86) charge la caméra de la pièce (+79 géométrie, +82 bras court par rapport à physique-2).

