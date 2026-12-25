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

Segments ordinaires (ajouté après mesure) : 1 Mo, gardés tels quels si zstd gagne moins de 10 % (blocs ASTC denses).
Cela coûte 4,8 Mo sur nature et réduit son décodage de 176 à 107 ms (VPS).

## Décodage des sommets en NEON et indices en segments (écrit avant le code)
- Sommets : blocs de 16. Par colonne, somme préfixe dans un registre (`vext` + addition, 3 ou 4 pas, report de la
  dernière valeur), puis transposition des 28 colonnes en sommets (`zip`, `trn`), écrits en deux fois 16 octets
  (0..16 et 12..28). O(octets), aucune allocation, une fois au chargement. Le reste (< 16) passe par le code
  simple, qui sert de référence aux tests. Écarté : `vld4`/`vst4` (le pas de 28 octets ne s'y prête pas).
- Indices : la section était un seul segment (13,7 Mo dans le village), donc un seul cœur. Le cook la coupe entre
  deux maillages en segments d'environ 1 Mo ; format et décodeur inchangés.
- Contexte zstd : un par fil au lieu d'un par segment.

## Résultats
| | avant | après |
|---|---|---|
| nature.nnat | 119,2 Mo | 75,9 Mo |
| village.nvil | 83,2 Mo | 19,3 Mo |
| installé (calculé, non mesuré sur appareil) | 214 Mo | ≈ 107 Mo |
| IPA (estimée par zlib -6 des deux fichiers) | 126,5 Mo | ≈ 104 Mo |
| allocations par image en mouvement (cœur) | 98 à 132 | 11 à 16 |

Preuves : `check()` de `pack_assets.py` compare les 28 octets de chaque coin de chaque triangle et tous les octets
hors maillages ; le décodeur Rust rend exactement `reorder(original)` sur les deux fichiers de la 0.10.0, avec le
format final. Banc du cœur : 710 empreintes identiques. 59 + 2 tests Rust verts.

Décodage (VPS 4 cœurs chargé, meilleur de 5) : nature 107 puis 243 ms, village 156 puis 207 ms sur deux séries (la charge de la machine varie). L'ancien chargement lisait 200 Mo
depuis la mémoire flash, le nouveau 95 Mo : **effet net sur le démarrage (2029 ms) non mesuré**, à lire sur
l'iPhone dans « démarrage (ms) ».

Allocations : `lists` était tronquée puis réagrandie à chaque image, ce qui libérait la moitié des listes.

## Limites
- Swift **non compilé**, aucun Metal modifié, pas de CI, aucune image rendue.
- Compilation de `zstd-sys` (C) pour iOS et simulateur non vérifiée. Le cook suppose la commande `zstd` sur les
  runners Ubuntu et macOS (non vérifié). Aucun workflow modifié.
- Mémoire : rien de gagné. Pendant le chargement, un tampon de 119 puis 83 Mo est alloué (pic à vérifier).
- Relecture par un autre agent (règle 4) : à faire.
- Branche partie de `e7f5094` ; `main` a avancé depuis (village) : refusionner puis recuire.

## Pistes suivantes, par intérêt
1. CI puis iPhone : compilation, IPA, taille installée, « démarrage (ms) », « mémoire (dont Metal) ».
2. Mémoire et démarrage : décoder chaque section directement dans son `MTLBuffer` (plus de tampon entier ni de
   copie) ; lancer le décodage de nature pendant le reste du chargement.
3. Sommets GPU de 28 à 22 ou 24 o (position.w, normal.w, tangent.w, extra.w constants dans le village ; vérifier
   nature, où tangent.w sert) : ≈ 8 à 12 Mo de mémoire. Demande Metal et comparaison d'images.
4. `cutout_1024_orm` : 9 couches en double ; les ranger en fin de tableau et borner l'indice de couche (≈ 5 Mo GPU).
5. Décodage des sommets en NEON (l'essentiel des 156 ms du village).
6. `Assets.car` (9,5 Mo) : regarder ce que pèse `launch.png`.
7. CPU : les 11 à 16 allocations restantes viennent de la génération de cellules (`generate`) ; la sortir du fil
   principal ; `Caches.find` alloue côté Swift.
