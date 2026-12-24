# Civilisation : le premier village

État au 24/12/2026, version 2. Généré par `art/village/`, indépendant du moteur. **Jamais chargé dans le moteur Metal ni mesuré sur appareil.**

## 1. Le lieu
Un bourg habité d'environ 40 × 45 m dans un pays de collines. Entrée au sud (+Z) par une ruelle pavée, pont en arc sur un ruisseau irrégulier, place au vieil arbre à lanternes, terrasse et tourelle à horloge ; moulin à roue, grange, auberge en L, potager, verger, ruches, moutons. Au-delà : champs, bois, hameaux, moulins à vent, routes et source du ruisseau, jusqu'à 224 m du centre.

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
Sortie dans `art/village/out/` (hors git, 131 Mo ; archive sur le Drive, `02-art/village-v2/`). Deux constructions successives sur la même machine donnent des fichiers identiques (somme des maillages, textures et placement comparée). Pas essayé en CI.

| Fichier | Rôle |
|---|---|
| `mesh.py` | primitives, soudure des sommets, AO, écriture glTF |
| `kit.py` | objets, ouvertures, toits, étals, tour |
| `houses.py` | bâtiments, une fiche par maison |
| `flora.py` | végétation modelée |
| `folk.py` | habitants, animaux, objets du quotidien |
| `build.py` | relief, village, horizon, LOD, grappes, `placement.json` |
| `render.py` | implémentation de référence des règles (OpenGL, sans occlusion) |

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
- `albedo.png` (sRGB), `normal.png` : 2048², 4 × 4 couches de 512² : les 13 de la v1, puis 13 herbe, 14 chaume, 15 mousse (peintes par script).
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

## 4. Règles de rendu attendues
1. Grappe dont la boîte est à plus de `cluster_distance` (8 m) : dessiner `mesh`, ne pas dessiner ses `members`.
2. Sinon, par instance : LOD1 au-delà de `lod_distance` (hystérésis 1,5 m), rien au-delà de `max_distance`. Distance au point le plus proche de la boîte.
3. Élimination hors champ par instance, secteur et grappe ; un appel instancié par maillage.
4. Ombres : seulement les `shadow` des grappes à moins de 24 m.
5. Aucune lumière dynamique par lanterne. Fumée et vent coupés au loin.
6. À ajouter dans le moteur : occlusion, fondu tramé entre niveaux, imposteurs pour l'horizon, animation des Mimos, des animaux et de la roue.

## 5. Contenu
2 679 instances, 163 lampes, 295 maillages. Maisons : 14 000 à 73 000 triangles au niveau proche, 900 à 4 200 au lointain. Arbres : 4 100 à 9 700 / 340 à 1 250. Mimos : 1 300 à 2 100, un seul niveau. Sol (tous secteurs, niveau proche) : 178 000 ; horizon : 64 000.

## 6. Coûts mesurés (aperçu OpenGL, 1688 × 780, village seul)
Triangles / appels, ombres comprises, hors halos et fumée. Comptes de géométrie seulement : aucun temps GPU. `full` = rendus livrés, `lean` = palier sobre.

| Vue | `full` | `lean` |
|---|---|---|
| ruelle | 446 k / 143 | 301 k / 127 |
| maison | 347 k / 124 | 281 k / 115 |
| pont | 367 k / 123 | 280 k / 112 |
| place | 360 k / 101 | 271 k / 98 |
| marche | 360 k / 84 | 247 k / 81 |
| terrasse | 282 k / 83 | 203 k / 76 |
| soir | 337 k / 114 | 314 k / 110 |
| nuit | 407 k / 138 | 258 k / 126 |
| ensemble | 241 k / 70 | 239 k / 70 |
| heros | 324 k / 117 | 296 k / 111 |
| sol | 346 k / 108 | 318 k / 105 |
| berge | 271 k / 80 | 216 k / 81 |
| horizon | 299 k / 128 | 216 k / 112 |
| champs | 104 k / 34 | 88 k / 30 |

Ruelle sans LOD, hors-champ ni distances : 2 535 k / 178.

**Le budget de la v1 (≤ 250 000 triangles, ≤ 110 appels) n'est pas tenu.** En `full` : 104 à 446 k et 34 à 143 appels ; en `lean` : 88 à 318 k et 30 à 126 appels. Le saut de détail demandé coûte environ deux fois la v1 (51 à 219 k). Appels par rapport au total proche, grâce aux grappes et à une ombre fusionnée : 10 à 15 appels d'ombre. Pistes : Hi-Z, maisons détaillées découpées par façade, tampons de commandes indirects.

**Mémoire (calculée, non mesurée)** : 1,65 M de sommets, 106 Mo tels qu'écrits (64 o), 53 Mo en 32 o, plus environ 13 Mo d'indices u32 et 14 Mo de textures ASTC. **L'ancienne cible de 35 Mo est dépassée** (environ 80 Mo).

## 7. Licences
CC0 1.0, pages de licence lues le 24/12/2026 : <https://polyhaven.com/license>, <https://docs.ambientcg.com/license/>. Sommes SHA-256 dans `art/village/assets.lock.json`.
- Poly Haven (`https://polyhaven.com/a/<nom>`) : painted_plaster_wall, sandstone_cracks, cobblestone_floor_08, clay_plaster, weathered_brown_planks, red_brick_03, rough_linen, rusty_metal_02, brown_mud_leaves_01, stone_tiles_02, bark_brown_02, stone_wall.
- ambientCG (`https://ambientcg.com/a/<nom>`) : LeafSet014, LeafSet023, LeafSet024.

Tous les maillages sont modélisés par script.

## 8. Ce qui reste faible
- Budgets de triangles, d'appels et de mémoire dépassés (§ 6) ; rien mesuré sur appareil.
- Au-delà de 6 à 8 m, les fenêtres sont des aplats ; changement de niveau sans fondu, jamais jugé en mouvement.
- Arbres et collines lointains très simples, visibles depuis la terrasse ou les champs.
- Feuilles encore régulières de près, certaines semblent flotter ; descentes de gouttière raides ; quelques toits se croisent mal (annexe de la boulangerie).
- Pavés encore assez semblables ; la v1 avait une rosace plus forte autour de l'arbre et des guirlandes plus festives.
- Habitants et animaux immobiles, sans squelette ; pas de personnages validés par Valentin.
