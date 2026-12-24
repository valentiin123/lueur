# Personnages de Noolum

Héros provisoire, habitants et animaux. Tout est reconstruit par script ; **aucun binaire dans git** (`build/` est ignoré).

```
pip install numpy pillow scipy scikit-image fast-simplification      # aperçus : moderngl==5.12.0 glcontext
python3 art/characters/hero.py                                       # build/hero.glb, build/hero_lod1.glb
python3 art/characters/fetch.py                                      # sources tierces (~290 Mo), SHA-256 vérifiés
python3 art/characters/humans.py                                     # build/villager_*.glb
python3 art/characters/animals.py                                    # build/animal_*.glb
xvfb-run -a python3 art/characters/preview.py out.png hero.glb:idle:0:30
```

## Format (indépendant du moteur) : glTF 2.0 binaire

- Mètres, +Y vers le haut, le personnage regarde +Z, pieds à y = 0. Triangles indexés.
- Un squelette par fichier, parents avant enfants. **Tous les os ont une rotation de repos identité** ; la matrice inverse de liaison est une pure translation.
- `JOINTS_0` (u16) et `WEIGHTS_0` (f32), 4 influences de somme 1.
- `COLOR_0` (RGBA8 normalisé, **linéaire**) multiplie `baseColorFactor` et la texture éventuelle. Textures PNG/JPEG embarquées (sRGB), découpe `alphaMode: MASK`.
- Clips = `animations` glTF : rotations locales (quaternions xyzw) et translations, interpolation linéaire, 30 clés/s. Les clips cycliques bouclent (dernière clé = première).
- `asset.extras` : taille, vitesses de référence des clips de marche et de course (cadence = vitesse réelle / vitesse de référence).

## Héros provisoire (`hero.py`)

Mascotte blanche debout d'environ 0,43 m ; les pattes et le corps sont une seule surface. En attendant le Pompli définitif (l'idée de forme vient de `art/blender/pompli_v6_shape.py`).

- Os : `root`, `body`, `head`, `leg.L`, `foot.L`, `leg.R`, `foot.R`. Clips : `idle` 3 s, `walk` 0,72 s, `run` 0,46 s, `jump` 1 s. La hauteur du saut est portée par `root` : le moteur peut l'ignorer et piloter sa propre trajectoire.
- Fourrure : **mèches opaques en triangles** (5 sommets, 3 triangles, sans texture ni alpha, donc sans surcoût de recouvrement transparent). Matériau double face, normale = celle de la peau. `TEXCOORD_0.u` = 0 à la racine, 1 à la pointe (poids du vent dans le vertex shader), `.v` = phase aléatoire. Le vent n'est pas cuit dans les clips.
- Budget : `hero.glb` 48 182 triangles (peau 4 200, environ 14 300 mèches, yeux) ; `hero_lod1.glb` 12 001 triangles. Coût sur iPhone **non mesuré**.
- Nœud `glints` : reflets des yeux, à rendre sans éclairage.

## Habitants (`humans.py`)

`awa` (1,79 m), `marcel` (1,70 m), `kenji` (1,68 m), `odette` (1,49 m) : 28 700 à 34 700 triangles, 31 os (squelette CMU de MPFB), poids de MakeHuman, textures de 1024 px embarquées. Pas de LOD.

- Clips : `walk`, `run` (cycles sur place, vitesse de référence dans `asset.extras`), `idle` 4 s, `talk` 6 s, `wave` 2,67 s (à jouer une fois). Le bouclage est forcé par un fondu sur la fin.
- Primitives par vêtement, cheveux, sourcils, cils, yeux ; la peau cachée sous les vêtements est supprimée. Les logos imprimés des deux t-shirts sont effacés par recopie de tissu.
- Pas de doigts animés, pas de visage animé, pas de clignement.

## Animaux (`animals.py`)

Modélisés et animés par code (aucune source tierce). Chat (26 500 triangles) et chien (32 100) : 23 os, `idle`, `walk`, `run`, `sit` (1,2 s, à jouer une fois puis tenir). Canard colvert (16 000) : 11 os, `idle`, `walk`, `peck`. Pelage en mèches comme le héros ; `fur_whiskers` = moustaches.

## Sources et licences (pages lues le 2026-12-24)

| Source | Usage | Licence |
|---|---|---|
| [MPFB2](https://github.com/makehumancommunity/mpfb2/blob/master/LICENSE.md), `LICENSE.md` section C | maillage de base, morphologies, squelette, poids | CC0 1.0 (le code GPL de MPFB n'est ni copié ni exécuté) |
| [MakeHuman system assets](https://static.makehumancommunity.org/assets/assetpacks/makehuman_system_assets.html) | peaux, vêtements, cheveux, yeux | CC0 |
| [CMU mocap, conversion BVH cgspeed](https://github.com/una-dinosauria/cmu-mocap/blob/master/READMEFIRST.txt) | 08_11 marche, 09_01 course, 137_28 attente, 18_08 conversation, 111_37 salut | usage libre, commercial compris ; remerciement demandé ci-dessous |

« The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF EIA-0196217. » À mettre dans les crédits du jeu. La page mocap.cs.cmu.edu n'a pas répondu depuis le VPS : la citation vient du READMEFIRST ; la relire avant publication.

## Réalisme atteint et atteignable

Aujourd'hui : silhouettes et mouvements humains crédibles à quelques mètres, **pas photoréalistes** de près (peau sans relief ni diffusion sous la surface, cheveux en plaques, visages figés, vêtements plaqués). Atteignable avec ces bases : cartes de normales, shader de peau, cheveux en cartes plus denses, visage et doigts animés, plus de variété. Un niveau AAA de près demande des scans et un travail d'artiste par personnage. Animaux : niveau jeu stylisé, sous les humains.

Les rendus d'aperçu viennent de `preview.py` (OpenGL logiciel, éclairage approché), pas du moteur Metal. Rien n'a été mesuré ni chargé sur iPhone : le moteur n'a pas encore de lecteur de ces `.glb` ni de skinning.
