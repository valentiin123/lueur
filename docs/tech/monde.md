# Le monde (`game/world/`, 0.3.0)

Scène de démarrage : `world/world.tscn`. `game/load/` (scène de charge) reste dans le dépôt mais n'est plus exporté.

## Qui fait quoi
| Fichier | Rôle |
|---|---|
| `core/src/world/terrain.rs` | fonction de hauteur et couverture du sol, déterministe, sans borne |
| `core/src/world/tile.rs` | maillages de terrain et d'eau d'une tuile |
| `core/src/world/scatter.rs` | herbe, fleurs, arbres, rochers, sous-bois par cellule |
| `bridge/src/worldgen.rs` | fils Rust ; le script dépose des demandes et relève les résultats |
| `stream.gd` | quadtree de 64 m à 4 km (vue d'environ 12 km), cellules de végétation |
| `flora.gd` | herbe, fleurs, arbres, imposteurs, rochers importés |
| `daylight.gd`, `ambience.gd` | cycle de 24 min, brouillard, particules, rayons, reflet |
| `hero.gd`, `controls.gd` | héros de substitution, manche flottant, caméra, bond |
| `world.gd`, `hud.gd` | assemblage, paliers, mesures |

## Commandes
Pouce gauche : manche flottant. Droite : toucher bref = bond, maintenir en l'air = freiner la chute, tirer de côté = caméra.

## Captures sur le VPS
```sh
xvfb-run -a ~/.cache/lueur/Godot_v4.8-stable_linux.arm64 --path game --rendering-driver vulkan \
  --rendering-method mobile --audio-driver Dummy --resolution 1688x780 -- --shots=DOSSIER --views=depart,rive
```
Vues : `VIEWS` dans `world.gd`. `--breakdown` donne le coût de chaque couche.

## Limites connues
- Pas de collision avec les rochers ; troncs seulement. L'eau profonde repousse.
- Le reflet ne montre ni l'herbe ni le héros.
- Pas d'occlusion culling, pas de tri GPU de la végétation, pas d'éclairage précuit.
- Pas de son.
- Les maillages de végétation sont bâtis au démarrage (voile sombre pendant ce temps).
