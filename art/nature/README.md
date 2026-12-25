# Nature : premier lot photoscanné (CC0)

Végétation, rochers, bois mort, petits détails et matières de sol pour le moteur Metal.
Même famille de sortie que `art/village/` : des GLB, des PNG et un catalogue JSON. **Rien n'est
encore branché dans le moteur, et rien n'est mesuré sur appareil.**

## Construire

    python3 art/nature/fetch_assets.py          # ~330 Mo dans .cache/, SHA-256 vérifiés
    xvfb-run -a python3 art/nature/build.py     # out/ (~15 min sur le VPS)
    python3 art/nature/check.py                 # contrôles et budgets
    python3 art/nature/cook_astc.py             # out/astc/
    xvfb-run -a python3 art/nature/render.py DOSSIER   # aperçus OpenGL

Python 3.12 avec `numpy scipy pillow moderngl==5.12.0 glcontext`, et un compilateur C++
(meshoptimizer 0.22, MIT, compilé dans `tools/`). Sur macOS, sans `xvfb-run` (non essayé, CI non
branchée). `.cache/`, `out/`, `tools/` ne sont pas versionnés.
`fetch_assets.py --update` réinterroge les API et réécrit `assets.lock.json`.
`cook_astc.py` réutilise `scripts/cook_village.py` (encodeur astcenc et mipmaps).

## Sortie

    out/catalog.json
    out/mesh/<kit>_lod<N>_<o|f>.glb      o = opaque, f = feuillage découpé (deux faces)
    out/textures/<tableau>/<matière>_{albedo,normal,orm}.png
    out/textures/impostor_<taille>/<kit>_{albedo,normal}.png

Mètres, Y vers le haut, origine au pied de l'objet.

### catalog.json (`format: noolume-nature`, `version: 1`)

| Clé | Contenu |
|---|---|
| `arrays` | `{tableau: [{name, albedo, normal, orm}]}` ; l'indice est la couche. Tableaux `opaque_1024`, `opaque_512`, `cutout_1024`, `cutout_512`, `ground_1024` |
| `kit.<nom>` | `category`, `source`, `lods`, `lod_distances` (m), `lod_distance` (le premier, comme le village), `max_distance` (`null` = jamais retiré), `cast_shadow`, `height`, `radius`, `scale_range`, `impostor` éventuel |
| `lods[i]` | `{opaque?, foliage?}` : `file`, `triangles`, `vertices`, `min`, `max`, `array` |
| `lod_hysteresis`, `fade_seconds` | 1,5 m et 0,3 s (fondu tramé, à faire dans le moteur) |

Le catalogue ne place rien : le semis est au moteur.

### Sommets (mêmes attributs que le village)

`POSITION`, `NORMAL`, `TANGENT` (w = sens), `TEXCOORD_0`, `TEXCOORD_1`, `COLOR_0` (u16 normalisé),
indices u32. **UV2 : opaque = (couche, 0) ; feuillage = (poids de vent 0..1, couche).**
`COLOR_0.rgb` = teinte (blanc : la varier par instance), `a` = occlusion.

Textures : albédo sRGB (alpha = découpe), normale OpenGL (+Y), ORM = occlusion, rugosité, métal
(objets) ; **pour `ground_1024`, le bleu est la hauteur** (mélange des sols). UV répétées.

### Règles de rendu

- Découpe : seuil alpha 0,45 ; mipmaps à **couverture conservée** (`cook_astc.py` le fait).
- Cartes de feuillage : normales déjà bombées vers l'extérieur de la couronne, **ne pas les
  retourner** sur la face arrière. Herbes et plantes (géométrie) : éclairage enveloppant plus
  transmission à contre-jour.
- Imposteur (au-delà de `lod_distances[-1]`) : hémi-octaèdre, 8×8 vues. Direction objet `d`
  (y ≥ 0) → `o = d.xz / (|x|+|y|+|z|)`, `(u, v) = (o.x+o.y, o.x−o.y)` dans [−1, 1], vue
  `round((uv·0,5+0,5)·7)`. Quad de demi-côté `radius` centré sur `centre`, orienté comme à la
  cuisson. Normales en repère objet. Référence : `FAR_VS` de `render.py` (vue la plus proche,
  sans mélange).
- Sans imposteur (herbes, cailloux, feuilles) : au-delà de `max_distance`, la matière de sol doit
  porter la couleur ; fondre, ne pas couper.

## Budgets (iPhone 13)

`check.py` donne les chiffres de la construction courante.

| Catégorie | L0 | L1 | L2 |
|---|---|---|---|
| arbre | ≤ 14 000 | ≤ 3 600 | imposteur |
| buisson | ≤ 3 500 | ≤ 900 | imposteur |
| herbe (touffe) | ≤ 650 | ≤ 220 | |
| plante | ≤ 1 600 | ≤ 380 | |
| mousse (plaque) | ≤ 1 000 | ≤ 240 | |
| rocher | ≤ 5 100 | ≤ 1 300 | ≤ 260 |
| bois mort | ≤ 6 100 | ≤ 1 500 | ≤ 320 |
| feuilles mortes (plaque) | ≤ 420 | ≤ 70 | |

Mémoire : textures ASTC avec mips ≤ 150 Mo (tout chargé), géométrie ≤ 30 Mo en sommets de 28 o.
Densité conseillée près du joueur (le reste dans la matière de sol) : 3 touffes/m² jusqu'à 9 m puis
1,5/m² ; cailloux et feuilles par plaques le long des chemins ; 1 arbre pour 40 à 80 m² en bois.
La nature doit viser **≤ 450 000 triangles dans le champ** ; l'aperçu `forest`, plus dense, la dépasse.

## Licences

CC0 1.0. Pages de licence lues le 24/12/2026 : <https://polyhaven.com/license> (« All assets… are
licensed as CC0 ») et <https://docs.ambientcg.com/license/>. CGU de l'API Poly Haven lues le même
jour (usage libre, identifiant d'agent demandé ; les constructions normales n'appellent pas l'API).
URL, tailles et SHA-256 : `assets.lock.json`.

- Poly Haven, modèles (`https://polyhaven.com/a/<nom>`) : tree_small_02, fir_sapling_medium,
  pine_sapling_small, shrub_01, shrub_02, shrub_04, grass_medium_01, grass_medium_02, fern_02,
  nettle_plant, dandelion_01, celandine_01, shrub_sorrel_01, moss_01, rock_moss_set_01,
  rock_moss_set_02, boulder_01, rock_09, stone_01, tree_stump_01, tree_stump_02, dead_tree_trunk,
  dead_tree_trunk_02, dry_branches_medium_01, pine_roots, bark_debris_01.
- Poly Haven, matières : forrest_ground_01, forest_leaves_02, leaves_forest_ground, rocky_trail,
  brown_mud_03, gravel_ground_01, mossy_rock, leafy_grass, bark_brown_02.
- ambientCG (`https://ambientcg.com/a/<nom>`) : LeafSet008, LeafSet011, LeafSet012, LeafSet030.

`broadleaf_large` est **dérivé** de tree_small_02 (tronc agrandi 2,1 fois, houppier triplé) : ce
n'est ni un chêne ni un hêtre scanné.

## Demandes au moteur (plantes, 25/12/2026)

Fonctions citées : `engine/Shaders/Scene.metal`. Non fait ici, coûts non mesurés.

1. **Translucidité** (`nature_leaf_fragment`, `village_leaf_fragment`). Aujourd'hui
   `dot(-view, sun) * 0.5 + 0.5` éclaire autant une face tournée vers le soleil qu'un contre-jour.
   Remplacer le terme ajouté par
   `back = pow(saturate(dot(-view, sun)), 4) * (0.35 + 0.65 * saturate(-dot(n, sun)))`, puis
   `color += base * float3(1.3, 1.25, 0.35) * sunColour * back * lit * thin`, avec `thin = in.color.a`
   (bord de touffe fin, cœur opaque). Quelques opérations par pixel de feuille.
2. **Normales** : `normalize(n + (0, 0.6, 0))` aplatit le volume. Les normales cuites de `art/nature`
   sont désormais déjà relevées (+0,5 en Y) : utiliser `n` seule dans `nature_leaf_fragment`.
3. **Teinte par instance** (`nature_vertex`) : elle ne dépend que de `info.y` pour les sommets à vent ;
   les pieds (poids 0) restent blancs, d'où une base d'une autre teinte que le haut. Appliquer la teinte
   à tout le feuillage (le fragment opaque n'est pas concerné), et ajouter ±8 % de luminosité.
4. **Contact au sol** : assombrir le terrain sous chaque buisson, fougère et arbre (carte de contact,
   rayon = 0,8 × `radius` × échelle, opacité 0,45), et semer au pied la matière de sol du lieu. L'occlusion
   des sommets ne peut pas assombrir le sol.
5. **Herbe du village** : les brins n'ont que 3 triangles ; la courbure vient de la géométrie. Un reflet
   rasant (`pow(1 - |dot(n, view)|, 4)`, poids 0,08) éviterait l'aplat.
6. **Imposteurs** : ils ne portent pas les nouvelles teintes par sommet (mêmes moyennes à 10 % près,
   non mesuré à l'écran). Les recuire avec `COLOR_0` si un changement de ton se voit.

## Ce qui reste faible

- Pas de chêne, hêtre ni frêne adultes : `broadleaf_large` est un petit arbre agrandi.
  `pine_sapling_small` et `fir_sapling_medium` sont de jeunes résineux.
- Cartes de feuillage encore plates et uniformes, amas parfois détachés ; pas de carte de
  translucidité.
- Imposteurs plus plats et plus pâles que le maillage (fragments noirs sur le sapin), sans
  mélange entre vues. `shrub_01` change nettement d'aspect d'un niveau à l'autre.
- Herbes : le niveau 1 perd visiblement des brins. Aucun fondu, rien jugé en mouvement.
- Peu de fleurs ; une variante de pissenlit est écartée (invisible une fois décimée).
- Ancrage au sol (ombres de contact, enfoncement, débris au pied) : à faire dans le moteur.
- L'aperçu `forest` dépasse le budget : environ 1,2 M de triangles dans le champ pour 450 000 visés.
- Construction longue (15 à 20 min, puis environ 10 min d'ASTC), non branchée à la CI.
