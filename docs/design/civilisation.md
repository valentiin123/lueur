# Civilisation : le premier village

État au 24/12/2026. Généré par `art/village/`, indépendant du moteur. **Jamais chargé dans le moteur Metal ni mesuré sur appareil.**

## 1. Le lieu
Un bourg d'environ 40 × 40 m, habité, doux, sans rien de guerrier. Entrée au sud (+Z) par une ruelle pavée bordée de maisons et d'échoppes (boulangerie, potions, thé), un pont en arc sur un ruisseau, la place au grand arbre à lanternes avec puits, bancs et marché, puis un escalier vers une terrasse dominée par une tourelle à horloge (le repère vu de loin).

- **Détail à hauteur du héros** : tuiles modelées une à une, pierres, encadrements, linteaux, colombages, volets à lattes, rideaux, enseignes, étals garnis.
- **Nature mêlée** : lierre enraciné, touffes et fleurs au pied des murs et entre les pavés, champignons, mousse sur les toits, arbres entre les maisons.
- **Vie** : fumée, linge, fanions, chats, oiseaux, fenêtres et lanternes allumées le soir.

## 2. Produire
```sh
df -h /
python3 art/village/fetch_assets.py      # numpy, Pillow ; télécharge, vérifie, construit
xvfb-run -a python3 art/village/render.py DOSSIER --stats   # moderngl 5.12 (Python 3.12), aperçu
```
Sortie dans `art/village/out/` (hors git, 49 Mo ; archive sur le Drive, `02-art/village-v1/`). Deux constructions successives sur la même machine donnent des fichiers identiques. Pas essayé en CI.

| Fichier | Rôle |
|---|---|
| `mesh.py` | primitives, AO, écriture glTF |
| `kit.py` | modules (maisons, tour, étals, objets, végétation) |
| `build.py` | plan du village, LOD, `placement.json`, carte des lampes |
| `render.py` | implémentation de référence des règles ci-dessous (OpenGL, sans occlusion) |

## 3. Format

Mètres, Y en haut, repère direct. Un module à `yaw = 0` a sa façade vers +Z ; `yaw` en radians autour de +Y. Faces avant en sens antihoraire.

### 3.1 Maillages (`out/mesh/*.glb`)
Un maillage, une primitive, indices u32 (le plus gros a 48 515 sommets : u16 suffit au cuisinage). Nom : `<module>_lod<n>_<o|f>.glb`, `o` = opaque, `f` = feuillage et tissu (double face, alpha test 0,45, alpha-to-coverage).

| Attribut | Opaque | Feuillage |
|---|---|---|
| `POSITION`, `NORMAL` | float3 | float3 |
| `TANGENT` | float4, w = 1 | idem |
| `TEXCOORD_0` | en répétitions de la couche | dans l'atlas |
| `TEXCOORD_1.x` | couche de texture ; 100 = lanterne ou bocal émissif ; 101 = vitre | poids du vent (0 = fixe) |
| `TEXCOORD_1.y` | réservé (0) | réservé (0) |
| `COLOR_0` (unorm16) | rgb = teinte **linéaire**, a = AO cuite | idem |

Aucun matériau glTF. Couleur opaque : `min(texture × teinte × 1,9 ; 0,92)`. Normale : `T·n.x − cross(N,T)·n.y + N·n.z` (cartes en convention OpenGL).

### 3.2 Textures (`out/textures/`)
- `albedo.png` (sRGB) et `normal.png` : 2048², grille 4 × 4 à découper en tableau de 16 couches de 512², ligne par ligne depuis le haut à gauche.
- Couches : 0 enduit, 1 pierre, 2 pavés, 3 terre cuite, 4 planches, 5 brique, 6 lin, 7 métal, 8 terre, 9 dalles, 10 écorce, 11 moellons, 12 blanc uni.
- `foliage.png` (RGBA, sRGB) : atlas 4 × 4 de feuilles, fleurs, herbe et linge.
- `lightmap.png` : lumière des lampes vue de dessus, `uv = xz / 48 + 0,5` ; R à 0,6 m, G à 2,3 m. À ajouter en émissif au soir.

### 3.3 `placement.json`
| Clé | Contenu |
|---|---|
| `kit` | par module : `lods[n].opaque/foliage` = {`file`, `triangles`, `vertices`, `min`, `max`}, `lod_distance`, `max_distance`, `cast_shadow` |
| `instances` | par module : `[x, y, z, yaw, échelle]` |
| `sectors` | géométrie unique découpée en carrés de 16 m (sol, ponts, murets ; fils tendus), mêmes champs, en coordonnées du village |
| `far`, `water` | bloc lointain (1 022 triangles) ; ruisseau (matériau d'eau du moteur) |
| `lights` | {`position`, `radius`, `power`}, déjà cuites dans `lightmap.png` |
| `halos` | `[x, y, z, taille]` : cartes additives au soir |
| `smoke` | `[x, y, z]` des cheminées |
| `occluders` | boîtes {`center`, `size`, `yaw`} un peu à l'intérieur des maisons |
| `collision` | cercles, boîtes, terrasse et escalier, pont |
| `no_grass_grid` | grille de 0,5 m, `1` = ni herbe ni terrain du monde (pavé, bâti, eau) |

Le village se pose sur un sol plat à y = 0 (le ruisseau est à y = 0,05 : creuser son lit est à la charge du monde). Les collisions n'ont été essayées dans aucun moteur.

## 4. Règles de rendu attendues
1. Au-delà de `far_lod_distance` (62 m, caméra → centre du village) : seul `far`, 1 appel.
2. Distances mesurées au **point le plus proche de la boîte englobante** : LOD1 au-delà de `lod_distance` (hystérésis 1,5 m), rien au-delà de `max_distance` (touffes 22 m, fils 38 m).
3. Élimination hors champ par instance et par secteur ; un appel instancié par maillage et par LOD.
4. Ombres : seulement `cast_shadow`, à moins de 24 m, avec le **dernier LOD** du module.
5. Fumée et animation du vent coupées au loin (indicatif : 30 à 40 m, vent 24 m).
6. Aucune lumière dynamique par lanterne : carte des lampes, émissifs, halos.
7. À ajouter dans le moteur : occlusion (boîtes fournies, ou Hi-Z), fondu tramé entre LOD, imposteurs.

## 5. Modules
| Module | Instances | Triangles LOD0 | LOD1 | LOD1 dès (m) | Coupé à (m) |
|---|---|---|---|---|---|
| `h_bakery` | 2 | 24994 | 1538 | 10 | — |
| `h_potion` | 3 | 23084 | 1448 | 10 | — |
| `h_tea` | 2 | 24149 | 1625 | 10 | — |
| `h_flower` | 3 | 22338 | 1360 | 10 | — |
| `h_tall` | 2 | 26774 | 1842 | 10 | — |
| `h_cottage` | 4 | 16160 | 876 | 10 | — |
| `stall_fruit` | 1 | 4638 | 798 | 9 | 40 |
| `stall_veg` | 1 | 4638 | 798 | 9 | 40 |
| `stall_potion` | 1 | 3042 | 1434 | 9 | 40 |
| `tower` | 1 | 5908 | 760 | 10 | — |
| `lamp` | 10 | 314 | 150 | 9 | 40 |
| `well` | 1 | 3118 | 448 | 9 | 40 |
| `bench` | 5 | 288 | 72 | 9 | 30 |
| `tea` | 2 | 684 | 518 | 9 | 30 |
| `clutter_a` | 10 | 1710 | 338 | 9 | 34 |
| `clutter_b` | 6 | 1698 | 334 | 9 | 34 |
| `pots_a` | 8 | 462 | — | 9 | 22 |
| `pots_b` | 10 | 438 | — | 9 | 22 |
| `tuft_a` | 356 | 14 | — | 9 | 22.0 |
| `tuft_b` | 405 | 10 | — | 9 | 22.0 |
| `shroom` | 10 | 498 | — | 9 | 18 |
| `fence` | 19 | 514 | 72 | 9 | 36 |
| `bush_a` | 22 | 18 | 6 | 9 | — |
| `bush_b` | 16 | 28 | 10 | 9 | — |
| `tree_square` | 1 | 2424 | 1470 | 13 | — |
| `tree_blossom` | 6 | 762 | 184 | 13 | — |
| `tree_green` | 8 | 862 | 222 | 13 | — |

Sol et géométrie de sol : 99 063 triangles en LOD0, 5 893 en LOD1.

## 6. Coûts mesurés (aperçu OpenGL, 1688 × 780, village seul)
Comptes de géométrie, ombres comprises ; hors halos et fumée (2 appels, moins de 500 triangles), hors pré du monde. « Sans » = tout en LOD0, sans distance ni hors-champ. Aucun temps GPU n'a de sens ici.

| Vue | Avec : triangles / appels | Sans : triangles / appels |
|---|---|---|
| Ruelle | 165 872 / 98 | 951 129 / 88 |
| Gros plan maison | 126 449 / 88 | idem |
| Pont | 219 484 / 91 | idem |
| Place | 157 989 / 76 | idem |
| Marché | 182 109 / 66 | idem |
| Soir | 207 212 / 88 | idem |
| Nuit | 173 025 / 103 | idem |
| Vue d'ensemble | 51 519 / 55 | idem |
| De loin | 1 022 / 1 | idem |

Les LOD divisent les triangles par 4 à 18 mais n'économisent pas d'appels de près (un par maillage et par niveau) : fusionner les modules uniques par secteur, ou utiliser des tampons de commandes indirects.

**Mémoire (calculée, non mesurée)** : 487 424 sommets pour 107 maillages, 35 Mo tels qu'écrits (64 o par sommet), environ 17 Mo en 32 o et indices u16 ; textures environ 14 Mo en ASTC avec mips. Total visé : **≤ 35 Mo**.

**Budget proposé pour le village dans une vue** : ≤ 250 000 triangles et ≤ 110 appels, ombres comprises. Il consomme à lui seul l'essentiel des anciens budgets de la DA §9 (250 000 ; 130) : à revoir avec les paliers de J1a (`tech/moteur-metal.md`).

## 7. Licences
CC0 1.0, pages de licence lues le 24/12/2026 : <https://polyhaven.com/license>, <https://docs.ambientcg.com/license/>. Sommes SHA-256 dans `art/village/assets.lock.json`.
- Poly Haven (`https://polyhaven.com/a/<nom>`) : painted_plaster_wall, sandstone_cracks, cobblestone_floor_08, clay_plaster, weathered_brown_planks, red_brick_03, rough_linen, rusty_metal_02, brown_mud_leaves_01, stone_tiles_02, bark_brown_02, stone_wall.
- ambientCG (`https://ambientcg.com/a/<nom>`) : LeafSet014, LeafSet023, LeafSet024.

Tous les maillages sont modélisés par script.

## 8. Ce qui reste faible
- Feuillage et lierre en cartes plates, visibles de près.
- Vitres sans profondeur ni intérieur ; enduits et pavés trop réguliers, peu d'usure.
- Six modèles de maisons pour seize placements ; arbres trop semblables ; chats et oiseaux sommaires, pas d'habitants.
- Rien au-delà du village : horizon nu dans l'aperçu, à habiller par le monde.
- Cadrages gênés par des lampadaires ou un mur proche (terrasse surtout) : la caméra du jeu devra les effacer.
- Changement de LOD sans fondu, jamais jugé en mouvement.
