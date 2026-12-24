# Personnages de Noolum

Héros provisoire, habitants et animaux. Tout est reconstruit par script ; **aucun binaire dans git** (`build/` est ignoré).

```
pip install numpy pillow scipy scikit-image fast-simplification      # aperçus : moderngl==5.12.0 glcontext
python3 art/characters/hero.py                                       # build/hero.glb, build/hero_lod1.glb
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
