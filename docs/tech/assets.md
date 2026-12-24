# Assets du monde

Uniquement des assets **CC0 1.0**. Licences lues le 24/12/2026 :
- Poly Haven : <https://polyhaven.com/license> (usage commercial et redistribution autorisés, crédit facultatif).
- ambientCG : <https://docs.ambientcg.com/license/> (idem, fichiers bruts utilisables dans un jeu).

## Récupérer
```sh
df -h /
python3 scripts/fetch_assets.py      # Python 3 + Pillow
```
Les fichiers vont dans `game/assets/world/` (hors git) ; le cache de téléchargement dans `build/asset-cache/`. Chaque fichier est vérifié par SHA-256 (`scripts/assets.lock.json`). `--update` refait le verrou après un changement de liste. La CI exécute le même script.

Le script fabrique aussi les cartes de feuillage (grappes composées à partir des feuilles des atlas) et les réglages d'import (compression GPU, mipmaps).

| Asset | Source | Usage | Fichiers | Mo |
|---|---|---|---|---|
| [bark_brown_02](https://polyhaven.com/a/bark_brown_02) | Poly Haven | écorce (chêne, bouleau) | 2 | 1.7 |
| [brown_mud_leaves_01](https://polyhaven.com/a/brown_mud_leaves_01) | Poly Haven | sol forestier, mousse | 2 | 2.7 |
| [coast_sand_01](https://polyhaven.com/a/coast_sand_01) | Poly Haven | rives | 2 | 2.1 |
| [fern_02](https://polyhaven.com/a/fern_02) | Poly Haven | fougère | 7 | 1.7 |
| [namaqualand_boulder_03](https://polyhaven.com/a/namaqualand_boulder_03) | Poly Haven | bloc | 5 | 3.8 |
| [pine_bark](https://polyhaven.com/a/pine_bark) | Poly Haven | écorce (sapin) | 2 | 2.0 |
| [rock_07](https://polyhaven.com/a/rock_07) | Poly Haven | rocher, galets | 5 | 2.2 |
| [rock_09](https://polyhaven.com/a/rock_09) | Poly Haven | rocher | 5 | 2.0 |
| [rock_face_03](https://polyhaven.com/a/rock_face_03) | Poly Haven | falaises | 2 | 2.1 |
| [snow_02](https://polyhaven.com/a/snow_02) | Poly Haven | neige | 2 | 1.4 |
| [sparse_grass](https://polyhaven.com/a/sparse_grass) | Poly Haven | sol de prairie | 2 | 2.4 |
| [LeafSet014](https://ambientcg.com/a/LeafSet014) | ambientCG | feuillage (chêne) | 1 | 3.9 |
| [LeafSet019](https://ambientcg.com/a/LeafSet019) | ambientCG | rameaux de conifère | 1 | 5.5 |
| [LeafSet023](https://ambientcg.com/a/LeafSet023) | ambientCG | buissons | 1 | 5.7 |
| [LeafSet024](https://ambientcg.com/a/LeafSet024) | ambientCG | feuillage (bouleau, feuilles qui tombent) | 1 | 4.7 |

Tout le reste (herbe, fleurs, troncs et houppiers, ciel, nuages, eau, héros de substitution) est généré par le code.
