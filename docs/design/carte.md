# La carte de la zone

Demande de Valentin (27/12) : différentes zones (forêt, etc.) dans la zone définie, toute la carte, des animaux à certains endroits, à terme des monstres la nuit qui attaquent, et d'autres parties plus tard. Précision du même jour : les habitants sont des Pomplis de couleurs différentes, qui sortent parfois du village ; il faudra plus tard des animaux qu'ils montent (chevaux, etc.).

La zone définie est ici un carré de 256 × 256 m autour du village (x de -140 à 116, z de -100 à 156 ; x vers l'est, z vers le sud). Image : `scripts/map_plan.py`, copie sur le Drive `02-art/carte/plan.png`.

## Zones

| # | Zone | Où (x, z) | Ce qu'on y trouve | État |
|---|---|---|---|---|
| 1 | Village | carré de 64 m centré en (-12, 28) | maisons, ruisseau, pont, habitants | existe (autres agents) |
| 2 | Bois de l'Ouest | ovale centré en (-92, 4), 96 × 104 m | arbres, deux clairières (rayons 11 et 8 m), sentier, lapins, chevreuils | **codé** |
| 3 | Lac | centre (30, -48) | eau, roseaux, plages ; canards plus tard | relief existant |
| 4 | Grand Arbre et pré du départ | (-24, -46) | repère visible de loin, clairière | existant |
| 5 | Prés du Sud | x -100 à 20, z 96 à 152 | pâture des futures montures, enclos ouvert, grillons le soir | conception |
| 6 | Vergers de l'Est | x 36 à 112, z 40 à 130 | rangs espacés de 8 m, ruches, hérissons | conception |
| 7 | Bosquet du Nord | x -134 à -44, z -96 à -60 | bois plus sombre, source, renard | conception |
| 8 | Collines du Levant | x 48 à 112, z -90 à -10 | points de vue, rochers, chèvres ; porte vers la suite | conception |

Hors du village, le relief vient de la fonction de hauteur du cœur ; l'eau et les prés des zones 5 à 8 n'ont pas été vérifiés sur place.

## Passages
- Existants : les trois sentiers battus de `core/src/contact.rs` (sud, est, ouest).
- **Codé** : sentier du bois, de (-38, 16) à (-122, -28). Sol battu étroit, couloir de **6 m sans tronc** : deux cavaliers s'y croisent. Des rochers (sans collision) peuvent encore y pousser.
- Prévus, 6 m libres au minimum, pente douce, pas de porte ni de pont de moins de 3 m : village → Prés du Sud ; village → Vergers ; lisière ouest → Bosquet du Nord ; clairière du sud-est du bois → Prés du Sud.
- Clairières et lieux d'arrêt : 16 m de diamètre au minimum (demi-tour d'une monture).

## Animaux
| Espèce | Où | Comportement | État |
|---|---|---|---|
| Lapin (5) | les deux clairières | broute, trotte à 6 m de son coin, regarde à 9 m, fuit à 5 m (4,6 m/s), se calme à 12 m | codé |
| Chevreuil (3) | plus loin dans le bois | idem : 12 m, regarde à 18 m, fuit à 11 m (6,2 m/s), se calme à 24 m | codé |
| Canard, chat, chien | village, ruisseau | existants | existant |
| Hérisson, renard, chèvre, grenouille | zones 6, 7, 8, 3 | à définir | conception |

## Habitants hors du village (conception)
Les habitants deviennent des **Pomplis de couleurs différentes** (le jeu a aujourd'hui neuf créatures distinctes, `habitants.md` ; le changement d'apparence revient aux agents d'art).
- Sorties de jour : au plus 3 à la fois, chacun sa destination (cueillir en clairière, pêcher au lac, mener une monture aux prés), 2 à 5 minutes sur place, retour avant le soir.
- Même mécanique que les routines : trajets précalculés (`scripts/bake_routines.py`) sur les passages ci-dessus, aucune recherche de chemin pendant le jeu. Un habitant avance même hors de vue : il n'apparaît jamais d'un coup.
- Coût visé : routine O(1) par habitant et par image, pose calculée seulement s'il est à l'écran.

## Montures (conception seulement)
- Candidats : un poney trapu (le « cheval » à l'échelle des Pomplis), un cerf sans bois, un gros mouton. Hauteur au garrot 0,6 à 0,8 m.
- Elles vivent aux Prés du Sud ; on les appelle ou on va les chercher. On monte en approchant et en touchant ; descente au même geste.
- Vitesse visée 6 à 8 m/s (course actuelle 4,2 m/s), jamais dans le village au-delà du pas.
- Technique : os « selle » sur la monture, Pompli en pose assise ; collision élargie (rayon 0,6 m) d'où les passages de 6 m.
- Avant de les coder : mesurer le chargement du sol et des arbres à 8 m/s.

## Monstres la nuit (conception seulement)
- Prérequis : un cycle jour/nuit dans le moteur Metal (le soleil ne bouge pas aujourd'hui).
- Ils sortent de quatre lisières (les « N » du plan), loin et hors de vue, en se formant progressivement ; jamais dans le village ni près d'une lanterne.
- Toujours annoncés (yeux, bruit, lumière qui baisse) ; on peut fuir ou rentrer. L'attaque fait perdre quelque chose de récupérable (des lueurs), pas la partie.
- Les habitants rentrent avant la nuit, les animaux sauvages se terrent.
- À décider par Valentin : ce qu'on perd, si on peut se défendre, leur aspect.

## Plus tard
Au-delà des Collines du Levant (et du sentier nord-ouest) : d'autres parties, chacune avec son carré, ses zones et ses passages, reliées par un passage de 6 m.

## Forêt codée : algorithme, coût, budgets
**Arbres** (`core/src/world/forest.rs`). La couverture forestière est une fonction du lieu : ovale à bord bruité (une douzaine de mètres), 0,55 au cœur (choisi pour tenir le budget), 0 sur le sentier et les clairières. Le semis existant plante ensuite les arbres et le sous-bois ; les niveaux de détail et les fondus du planificateur s'appliquent tels quels. Calculé à la construction d'une cellule ou d'un nœud de terrain, rien par image.

**Troncs.** Rassemblés une fois au chargement dans une grille de 4 m ; une requête lit 9 cases. Le héros et les animaux glissent autour. La caméra, elle, les traverse toujours.

**Animaux** (`core/src/wildlife.rs`). 8 animaux à des places fixes, jamais créés ni détruits. O(1) chacun par image (au plus une dizaine de troncs et une dizaine de directions essayées), aucune allocation ; pose calculée s'ils sont à l'écran. Au loin ils se dissolvent en trame (lapins 36 à 46 m, chevreuils 60 à 75 m).

| Modèle (`art/characters/wild.py`) | Triangles près / loin (7 à 10 m) | Os |
|---|---|---|
| Lapin | 6 635 / 2 048 | 23 |
| Chevreuil | 9 561 / 2 828 | 23 |

Pire cas théorique, les 8 au niveau proche : 61 955 triangles, **non comptés** dans les paliers du planificateur (comme les autres personnages).

**Silhouettes (28/12).** Lapin : oreilles en feuille à intérieur rose, croupe ronde, longs pieds, queue en boule. Chevreuil : bois épais à deux pointes (40 triangles près, 24 loin, fondus dans l'appel de dessin de la peau), oreilles larges, pattes plus longues, pelage moins orange, sabots seuls foncés. Coût : à la construction seulement ; rien de plus par image ; triangles, sommets, fichiers, os et clips égaux ou moindres. Broutage du chevreuil : dos penché, un sabot avant reculé (IK à deux os calculée à la construction), museau au sol.

**Triangles du monde** (test `the_west_wood_stays_within_the_budget`, sans village cuit, 3 points du bois, 4 directions) : budget 140 % du palier, soit 1,4 M au palier 1 (pire vu : 1,44 M à une densité de 0,75, donc refusée ; sous 1,4 M à 0,55) et 2,1 M au palier 2. Le palier 0 (choix du panneau) n'est qu'affiché : il dépasse à ces endroits même sans le bois.

**Vu du départ** (`tiers_are_met_in_every_direction`). Le test échouait seul parce que les boîtes réelles des nœuds de terrain (`node_bounds`, publiées quand le moteur maille un nœud) dépendaient des tests lancés avant : il les maille désormais lui-même, comme le moteur. Limites inchangées ; lancé seul, pires vues : palier 0 à 743 000 (limite 775 000), palier 1 à 1,381 M (1,4 M), palier 2 à 1,798 M (2,1 M). Les ombres lointaines du bois ajoutent 14 000 à 18 000 triangles : **non réduites** (écarter les projeteurs dont la boîte sort de la carte lointaine ne rend que 500 à 750 triangles, essai non gardé). Au palier 2 l'herbe leur en cède environ 22 000 (1,6 % du total).

**Écartés** : animaux tirés au hasard autour du joueur (ils apparaîtraient), recherche de chemin (inutile sur ce terrain ouvert), maillages d'arbres propres à la forêt (mémoire).

## Limites
- Rien vu sur iPhone ; Swift et Metal non compilés ; coût non mesuré.
- Modèles des animaux jugés sur un aperçu OpenGL seulement (ni Metal, ni iPhone). Restent faibles : dos voûté au broutage, pli du genou avant du chevreuil vers l’arrière au broutage (visible de profil), broutage du lapin peu lisible.
- Pas de son, pas de collision entre animaux ni avec les rochers.
- Relu le 28/12 par un agent qui n’a pas écrit le code (règle 4).
