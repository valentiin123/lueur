# Civilisation : le premier village

État au 24/12/2026, version 4 des rendus (format `placement.json` 2). Généré par `art/village/`, indépendant du moteur. **Jamais chargé dans le moteur Metal ni mesuré sur appareil.**

## 1. Le lieu
Un bourg habité d'environ 40 × 45 m dans un pays de collines. Entrée au sud (+Z) par une ruelle pavée, pont en arc sur un ruisseau irrégulier, place au vieil arbre à lanternes, terrasse et tourelle à horloge ; moulin à roue, grange, auberge en L, potager, verger, ruches, moutons. Au-delà : champs, bois, hameaux, moulins à vent, routes et source du ruisseau, jusqu'à 224 m du centre.

**Époque (à confirmer par Valentin)** : jugée un peu trop médiévale ; formes, couleurs et charme gardés, et glissement vers un bourg du début du XXe siècle : lampadaires et boîtes aux lettres en fonte, bancs de jardin public, lampes émaillées sur les enseignes, bandeaux de pierre à la place des poutres, colombages retirés sauf sur une maison. Pas de vraies vitrines pour l'instant.

- **18 bâtiments, 15 modèles** : auberge, moulin, grange, chaumières, plans en L, maisons étroites ou longues.
- **Détail près du héros** : tuiles et pierres une à une, briques à nu, chaînes d'angle, gouttières et descentes, seuils usés, volets à lames avec ferrures, fenêtres en retrait avec pièce derrière (étagères, lampe, chat, plantes).
- **Nature mêlée** : feuilles, brins et pétales modelés (plus de cartes planes photo), lierre enraciné, joints herbus, pavés usés sur les passages, galets, berges à rochers, roseaux, nénuphars.
- **Habitants** : les **Mimos**, petits êtres en poire à longues oreilles, écharpe et pousse sur la tête (jamais blancs, couleur réservée au héros) : boulangère, jardinier, marchands, enfant, dormeur. Poses fixes, **sans squelette ni animation**. Chats, oiseaux, canards, poules, moutons, escargots, papillons.
- **Traces de vie** : établi, lessive, outils de jardin, paniers, brouettes, bois, pique-nique, boîtes aux lettres, linge.

## 2. Produire
```sh
df -h /
python3 art/village/fetch_assets.py      # numpy, Pillow ; télécharge, vérifie, construit
xvfb-run -a python3 art/village/render.py DOSSIER [--tier=lean] [--stats]   # moderngl 5.12 (Python 3.12)
```
Une planche par module : `xvfb-run -a python3 art/village/board.py DOSSIER [module ...]`.
Rendus v4 sur le Drive : `02-art/rendus/village-v4/` (vues, `avant/`, `sobre/`, `planches/`).
Sortie dans `art/village/out/` (hors git, environ 170 Mo ; archive sur le Drive, `02-art/village-v2/`). Deux constructions successives sur la même machine donnent des fichiers identiques (somme des maillages, textures et placement comparée). Pas essayé en CI.

| Fichier | Rôle |
|---|---|
| `mesh.py` | primitives, soudure des sommets, AO, écriture glTF |
| `kit.py` | objets, ouvertures, toits, étals, tour |
| `houses.py` | bâtiments, une fiche par maison |
| `flora.py` | végétation modelée |
| `folk.py` | habitants, animaux, objets du quotidien |
| `build.py` | relief, village, horizon, LOD, grappes, `placement.json` |
| `render.py` | implémentation de référence des règles (OpenGL, sans occlusion) |
| `weather.py`, `lodcolour.py`, `board.py` | patine extérieure, couleurs entre niveaux, planches |

## 3. Format

Mètres, Y en haut, repère direct. Un module à `yaw = 0` a sa façade vers +Z ; `yaw` en radians autour de +Y. Faces avant en sens antihoraire.

### 3.1 Maillages (`out/mesh/*.glb`)
Un maillage, une primitive, indices u32. Le plus gros a 115 518 sommets : au cuisinage, garder u32 ou redécouper. `o` = opaque, `f` = feuillage et tissu (double face, alpha test 0,45, alpha-to-coverage).

| Attribut | Opaque | Feuillage |
|---|---|---|
| `POSITION`, `NORMAL` | float3 | float3 |
| `TANGENT` | float4, w = 1 | idem |
| `TEXCOORD_0` | en répétitions de la couche | dans l'atlas |
| `TEXCOORD_1.x` | couche ; 100 = lanterne, 101 = vitre, 102 = pièce derrière une fenêtre | poids du vent |
| `TEXCOORD_1.y` | réservé (0) | réservé (0) |
| `COLOR_0` (unorm16) | rgb = teinte **linéaire**, a = AO cuite | idem |

Aucun matériau glTF. Couleur opaque : `min(texture × teinte × 1,9 ; 0,92)`. Couche 102 : la teinte est la couleur de la pièce, chaude (r > 0,45) = allumée le soir. Normale : `T·n.x − cross(N,T)·n.y + N·n.z`.

### 3.2 Textures (`out/textures/`)
- `albedo.png` (sRGB), `normal.png` : 2048², 4 × 4 couches de 512² : les 13 de la v1, puis 13 herbe, 14 chaume, 15 mousse (photoscans ambientCG).
- `foliage.png` : atlas 4 × 4 ; case 8 = feuille découpée (toute la végétation modelée), case 9 = blanc plein.
- `lightmap.png` : lampes vues de dessus, `uv = xz / 64 + 0,5` ; R à 0,6 m, G à 2,3 m.

### 3.3 `placement.json` (`version` 2)
| Clé | Contenu |
|---|---|
| `kit`, `instances` | par module : niveaux, distances, ombres ; `[x, y, z, yaw, échelle]` |
| `clusters` | par carré de 16 m : `mesh` (niveau lointain fusionné), `members` (instances remplacées), `shadow` (lanceur d'ombre fusionné) |
| `sectors` | `ground_*` (sol, pavés, ouvrages, fils ; 2 niveaux), `horizon_0…7` (parts de relief, champs, bois, hameaux) |
| `water`, `water_level` | ruisseau, de la source à l'horizon |
| `tiers` | `full` et `lean` : facteur de distance LOD, facteur de portée, nombre maximal de maisons détaillées |
| `walks` | parcours proposés pour deux Mimos et les canards |
| `lights`, `halos`, `smoke`, `occluders` | comme en v1 |
| `light_sources` | ajout compatible : une entrée par lampe, même ordre et même nombre que `lights` (§ 3.5) |
| `collision` | cercles, boîtes, terrasse, pont, `ground_height` (grille 1 m) |
| `no_grass_grid` | grille 0,5 m : ni herbe ni terrain du monde |

Le village apporte son propre sol jusqu'à 224 m (l'ancien bloc `far` disparaît) : le monde doit s'y raccorder ou le remplacer au-delà de 32 m. La collision n'a été essayée dans aucun moteur.

### 3.4 Intérieurs (`interiors`, ajout compatible à la version 2)
Une entrée par maison où l'on entre. Coordonnées du monde, sauf `mesh`, dans le repère de la maison.

| Clé | Contenu |
|---|---|
| `name`, `house` | module de la maison et indice de son instance |
| `transform`, `mesh` | `[x, y, z, yaw]` ; maillages `opaque` (et `foliage`) de la pièce. Dans `in_*`, `TEXCOORD_1.y` = lumière des lampes cuite par sommet |
| `room`, `floor_height` | centre, yaw, taille intérieure ; altitude du plancher |
| `portals` | porte (toujours la première) puis fenêtres : centre, yaw, largeur, hauteur |
| `load_distance` (14 m), `draw_distance` (6 m) | distance de chargement du maillage, puis de dessin |
| `door` | module du battant (instance à part), `hinge`, `open_angle`, `closed_box` |
| `backs` | module du décor factice derrière les fenêtres, caché quand la pièce est dessinée |
| `lights` | lampes de la pièce (déjà cuites) |
| `collision` | `boxes_x_z_hx_hz_yaw` : murs et meubles ; `replaces_boxes` : indices de `collision.boxes_*` à retirer |
| `replaces_occluders` | indices d'occulteurs à ignorer (la maison n'est plus pleine) |

Règles : charger à `load_distance` du volume ; dessiner la pièce dès que le héros est dedans, ou que sa boîte est à moins de `draw_distance` et qu'un portail est dans le champ ; la porte s'ouvre à l'approche, donc avant qu'on voie dedans ; ne jamais remplacer `backs` par la pièce tant qu'elle n'est pas chargée. Référence : `render.py`. `check.py` vérifie à pied que chaque pièce est atteignable depuis la rue.

**Coût des pièces (24/12/2026, compté, non mesuré sur appareil)** : 17 pièces, 35 000 à 86 000 triangles chacune (803 000 en tout), 43,7 Mo de maillages (64 o par sommet) ; l'ensemble des maillages du village passe de 101 à 141 Mo tels qu'écrits. Le moteur ne doit charger que les pièces proches. Vues intérieures de l'aperçu : 325 000 à 708 000 triangles, ombres comprises. La grange n'a pas encore d'intérieur.

### 3.5 Lumières (`light_sources`)
| Champ | Sens |
|---|---|
| `position` | `[x, y, z]`, mètres, monde |
| `color` | RVB **linéaire** |
| `intensity` | force relative sans unité (celle de la cuisson), pas des candelas |
| `range` | portée en mètres, atténuation `(1 − d/range)²` |
| `type` | `street_lamp` (8), `lantern` (21), `paper_lantern` (25), `sign_lamp` (6), `window` (130) |
| `module`, `instance` | objet porteur (`dressing` pour le décor unique) |

190 sources. Elles sont destinées à la cuisson (`lightmap.png`, où seules les portées > 3 m comptent en plein) et aux halos, pas à 190 lumières dynamiques. Les surfaces émissives sont les couches 100 (verre des lampes), 101 (vitres chaudes) et 102 (pièces chaudes).

### 3.6 Couleurs entre niveaux
Le niveau lointain reprend la teinte et l'AO du niveau proche, puis sa moyenne pondérée par la surface est recalée (`lodcolour.py`). `check.py --colour` (quelques secondes) compare 106 paires (modules, sols, grappes) et échoue au-delà de 6 % d'écart linéaire sur un canal ; mesuré le 24/12 : médiane 0,00 %, pire 0,45 %. Cela compare des moyennes par objet, pas pixel à pixel.

### 3.7 Étages, escaliers et caméra (format `floors` version 1)
Ajout compatible avec `placement.json` 2 : clé racine `floors` (constantes) et, dans chaque entrée d'`interiors`, `levels` et `stairs`. Les anciennes clés restent valables pour le rez-de-chaussée. Mètres, monde, Y en haut ; un rectangle est `[cx, cz, hx, hz, yaw]` avec la convention de `collision`.

**État au 25/12** : 19 bâtiments visitables (grange et tour comprises), 14 avec un étage et un escalier praticable ; les 5 autres sont de plain-pied (`h_thatch_a` ×2, `h_thatch_b` ×2, `h_ell`). L'exemple à deux niveaux reste `floors.sample()`. L'escalier est choisi par `build.py` parmi ceux qui tiennent (`upstairs.py`), le premier que le parcours à pied accepte.

Pour le moteur et la caméra :
- `levels` et `stairs` ne sont pas encore lus par le moteur (au 25/12) ; les clés du rez-de-chaussée sont inchangées.
- `room` (centre, taille) ne décrit que le **niveau 0** : pour savoir si l'on est à l'étage, utiliser `levels[].rooms[].volume`.
- `portals` contient aussi les fenêtres de l'étage (la porte reste la première). La mansarde de la grange n'en a pas.
- Conseil de dessin (`render.py`) : la pièce si l'on est dedans, ou si une ouverture est à moins de `draw_distance`, vue de son côté extérieur et dans le champ.
- La tour est devenue la maison `h_tower` (plus de module `tower`, plus de cercle de collision) ; la grange a une porte et un intérieur.

| Clé de `levels[]` | Sens |
|---|---|
| `index` | 0 = rez-de-chaussée |
| `floor_height`, `ceiling_height` | Y du sol et du plafond |
| `floors` | rectangles marchables (union) ; au niveau 0, le second est le seuil de la porte |
| `holes` | trémies, retirées des sols |
| `walls` | boîtes pleines (murs, meubles), actives pour qui a les pieds dans `[floor_height − 0,06 ; ceiling_height − 0,06[` |
| `rails` | garde-corps (`rail_height` 0,55 m) : bloquent le héros, **pas la caméra** |
| `rooms` | `name`, `volume` `[cx, cy, cz, hx, hy, hz, yaw]` : boîte où la caméra reste quand le héros est dans la pièce |

| Clé de `stairs[]` | Sens |
|---|---|
| `from`, `to` | indices de niveaux |
| `flights` | rampes `{a: [x,y,z], b: [x,y,z], width}` : axe du bas vers le haut, hauteur linéaire (les marches sont visuelles) |
| `landings` | paliers `{rect, height}`, facultatifs |

**Règle de sol (moteur)** : le sol sous le héros est la surface (rue, `floors` hors `holes`, rampe, palier) la plus haute à au plus `step_max` (0,08 m) au-dessus de ses pieds. Plusieurs surfaces peuvent donc se superposer. La porte et son battant restent ceux de 3.4.

**Depuis le moteur** : les valeurs par pièce ci-dessus sont dérivées de la collision actuelle ; le porteur de cette clé est `build.py` (`floors.ground_level`).

**Constantes** (hypothèses à aligner avec le héros définitif) : rayon 0,2 m, hauteur 0,9 m (hauteur libre minimale), escalier large d'au moins 0,6 m et pentu d'au plus 40°, palier d'arrivée d'au moins 0,6 m de profondeur.

**Contrôle** : `check.py --floors` (quelques secondes, aussi dans le contrôle complet) parcourt à pied depuis la rue chaque pièce de chaque niveau sur une grille de 5 cm, avec murs, trémies et hauteur libre ; le parcours n'a aucun pas à sens unique, donc on peut ressortir. Il refuse aussi les volées trop raides ou trop étroites. Il ne vérifie ni les garde-corps manquants, ni la concordance entre fenêtres et niveaux, ni la caméra.

### 3.8 Aucune surface lisse (retour du 24/12)
- **Textures** : mêmes fichiers, **aucune carte en plus**. `fetch_assets.weather_layers` mêle aux couches presque unies (dont 12, la peinture) un grain (relief du scan CC0 `clay_plaster`), des plaques de teinte et de rugosité ; les moyennes sont conservées.
- **Maillages** : les triangles sans UV utiles (biseaux, peintures) reçoivent une projection plane (`mesh.unwrap`). Aucun triangle en plus, mais des sommets en plus : 152,5 → 178,3 Mo tels qu'écrits (+17 %).
- **Moteur, à faire** : la couche 12 n'est plus unie (lire albédo, normale et ORM comme les autres) ; pour les vitres (101), multiplier la couleur par `clamp(1 + (g/0,49 − 1) × 1,3 ; 0,75 ; 1,25)`, `g` = albédo linéaire de la couche 12 à `((x + z)/0,7 ; y/0,7)` monde (voir `render.py`). Recuire textures et maillages.
- **Contrôle** : `check.py --surfaces` échoue si une couche utilisée par un bâtiment est presque unie (albédo, normale ou rugosité) ou si plus de 1 % de l'aire d'un maillage de bâtiment n'a pas d'UV. Avant correction : 60 fautes ; après : 0. Les vitres, verres de lampe et pièces factices (couches 100 à 102) sont hors de ce contrôle.

**Fenêtres et niveaux** : `check.py --windows` échoue si la pièce mure une fenêtre de façade (portail de `interiors`). Le 25/12, il a révélé que les fenêtres des étages étaient percées à la mauvaise hauteur (corrigé dans `upstairs.py`).

### 3.9 Habillage intérieur (`joinery.py`, retour du 27/12)
Le mur intérieur n'est plus la façade : soubassement par métier (lames, panneaux, carreaux ou pierre), enduit ou toile peinte au-dessus (rayures, semis, frise), corniche, encadrements et appuis de fenêtre, rideaux là où la place existe, entrait et jambes de force, bougies et objets du métier sur les pans libres. Aucune texture en plus, aucune boîte de collision en plus, végétation et instances inchangées (comparé à `main`).

Coût compté le 27/12 (19 pièces, non mesuré sur appareil) : 416 166 → 537 307 triangles (+29 %), 17,8 → 24,0 Mo cuits (+35 %, 28 o par sommet et 12 o par triangle). Pire pièce : auberge, 42 546 → 61 597 triangles, 1,78 → 2,62 Mo. Tout est dans le maillage `in_*` existant, donc chargé à 14 m comme avant.

`check.py` complet le 28/12 : aucune faute. Vues intérieures de l’aperçu : +2,9 % de triangles en moyenne. `houses.py` non modifié. Aperçus avant/après : Drive, `02-art/rendus/interieurs/`.

Pas tenu : à 0,90 m de large, 11 pièces sur 19 n'ont pas de chemin de la porte à leur milieu (identique sur `main`).

## 4. Règles de rendu attendues
1. Grappe dont la boîte est à plus de `cluster_distance` (8 m) : dessiner `mesh`, ne pas dessiner ses `members`.
2. Sinon, par instance : LOD1 au-delà de `lod_distance` (hystérésis 1,5 m), rien au-delà de `max_distance`. Distance au point le plus proche de la boîte.
3. Élimination hors champ par instance, secteur et grappe ; un appel instancié par maillage.
4. Ombres : seulement les `shadow` des grappes à moins de 24 m.
5. Aucune lumière dynamique par lanterne. Fumée et vent coupés au loin.
6. À ajouter dans le moteur : occlusion, fondu tramé entre niveaux, imposteurs pour l'horizon, animation des Mimos, des animaux et de la roue.

## 5. Contenu
2 675 instances, 190 lampes. Triangles par niveau : § 6.

## 6. Coûts mesurés (aperçu OpenGL, 1688 × 780, village seul)
Triangles / appels, ombres comprises, hors halos et fumée. **Comptes de géométrie, aucun temps GPU ni mesure sur téléphone.** « v4 » = valeurs du 24/12 ; « v5 » = build du 25/12 (`full`). `lean` non remesuré.

| Vue | v4 `full` | v5 `full` |
|---|---|---|
| ruelle | 700 k / 160 | 603 k / 161 |
| maison | 658 k / 138 | 498 k / 137 |
| pont | 564 k / 138 | 483 k / 137 |
| marche | 611 k / 97 | 457 k / 93 |
| place | 621 k / 116 | 484 k / 115 |
| soir | 583 k / 131 | 496 k / 134 |
| nuit | 728 k / 154 | 536 k / 153 |

Soit −14 à −26 %. **Le budget (≤ 250 000 triangles, ≤ 110 appels) n'est toujours pas tenu** : environ 2 fois trop de triangles. Les plus gros postes restants sont le sol, l'horizon, les grappes et les ombres ; il faut aussi l'occlusion et les imposteurs côté moteur.

**Mémoire** : maillages 154,7 Mo tels qu'écrits (178 en v4).

## 7. Licences
CC0 1.0, pages de licence lues le 24/12/2026 : <https://polyhaven.com/license>, <https://docs.ambientcg.com/license/>. Sommes SHA-256 dans `art/village/assets.lock.json`.
- Poly Haven (`https://polyhaven.com/a/<nom>`) : painted_plaster_wall, sandstone_cracks, cobblestone_floor_08, clay_plaster, weathered_brown_planks, red_brick_03, rough_linen, rusty_metal_02, brown_mud_leaves_01, stone_tiles_02, bark_brown_02, stone_wall.
- ambientCG (`https://ambientcg.com/a/<nom>`) : LeafSet014, LeafSet023, LeafSet024, Grass004, ThatchedRoof001A, Moss002.

Tous les maillages sont modélisés par script.

## 8. Ce qui reste faible
- Pas une impression de photo : le rendu reste celui d'un jeu stylisé. Il évoque encore un village de conte.
- Budgets dépassés (§ 6) ; rien mesuré sur appareil.
- Pavés répétitifs et trop contrastés ; dominante orange au crépuscule ; flaques de lumière et ombres de contact faibles ; ciel de l'aperçu pauvre (le ciel appartient au moteur).
- Poteaux de guirlandes en bois, massifs au premier plan ; pas de vitrines.
- Feuillages en lames visibles de près, arbres lointains facettés.
- Petits objets non refaits après critique (pots, paniers, outils, animaux, habitants, brouette, tas de bois, table) : planches produites mais non jugées une à une.
- Usure extérieure cuite par sommet, donc grossière ; pas d'enduit écaillé en relief.
- Au-delà de 6 à 8 m, fenêtres en aplats ; changement de niveau sans fondu, jamais jugé en mouvement.
- Habitants et animaux immobiles.
