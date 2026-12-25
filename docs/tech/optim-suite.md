# Optimisation continue : taille, mémoire, CPU (branche `perf/suite`)

## Inventaire de la 0.10.0 (IPA `933777f`, Mo = 10⁶ octets)
| Élément | installé | zlib (IPA) | observation |
|---|---|---|---|
| nature.nnat : textures ASTC | 110,3 | ~72 | blocs presque tous uniques sur le sol ; `cutout_1024_orm` a 9 couches en double (sur 17) |
| nature.nnat : sommets / indices | 7,3 / 1,6 | 4,6 / 0,9 | |
| village.nvil : sommets | 53,9 | 19,3 | position.w, normal.w, tangent.w, extra.w constants (4 o sur 28) ; 28 sommets non référencés |
| village.nvil : indices | 13,7 | 8,3 | |
| village.nvil : textures, lumière, reste | 15,7 | ~10 | |
| Assets.car | 9,5 | 9,5 | non ouvert |

Aucun maillage en double dans le village (37 Ko dans nature) ; sommets identiques < 0,06 %.

## Paquet compressé : algorithme (écrit avant le code)
Cook (`scripts/pack_assets.py`, après la cuisson, même nom de fichier) :
1. Sommets de chaque maillage renumérotés dans l'ordre de première utilisation par les indices. La suite des
   triangles et les 28 octets de chaque coin sont inchangés (les shaders n'utilisent `vertex_id` que pour lire
   le sommet). Localité de lecture des sommets meilleure (effet GPU non mesuré).
2. Filtres réversibles : indices = `suivant − indice` (« suivant » = plus grand indice vu + 1, par maillage),
   puis plans d'octets ; sommets = différence avec le précédent (u16 en zigzag pour position et uv, octet sinon),
   puis 28 plans. Textures : aucun filtre (mesuré sans gain). Blocs ASTC intacts.
3. zstd 19 par segments de 4 Mo au plus, indépendants.

Chargement (`core/src/pack.rs`) : segments décodés en parallèle dans un seul tampon, filtres inversés sur place.
O(octets), une fois ; rien par image. Un fichier sans la signature `NPK1` est lu tel quel.
Coût mémoire : un tampon de la taille du fichier brut pendant le chargement (au lieu de pages mappées).

Écarté : LZMA (décodage lent) ; Apple Compression (non testable ici) ; codecs meshoptimizer (dépendance C++,
le filtre des indices suffit : 13,7 → 0,3 Mo) ; disposition GPU à 24 octets (touche les shaders, voir pistes).
