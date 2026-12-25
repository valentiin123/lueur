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

## Résultats (main `09c5dfd` fusionné, paquets recuits le 25/12, Mo = 10⁶ octets)
| | brut | paquet |
|---|---|---|
| nature.nnat | 119,2 Mo | 75,7 Mo |
| village.nvil (grossi avec `main` : 83,2 avant) | 91,0 Mo | 22,4 Mo |
| les deux, installés (calculé, non mesuré sur appareil) | 210,2 Mo | 98,1 Mo |
| les deux, dans l'IPA (estimé par zlib -6) | 119,0 Mo | 96,4 Mo |

Allocations par image en mouvement (cœur, mesure de la première passe, non refaite) : 98 à 132 → 11 à 16.

Preuves : sur les deux paquets recuits, `check()` compare les 28 octets de chaque coin de chaque triangle et tous les
octets hors maillages ; le décodeur Rust rend exactement `reorder(brut)`, comme le décodeur Python. 60 + 2 tests
Rust verts, dont les tests du village sur le paquet recuit ; NEON comparé au code simple (0 à 69, 1000, 4097 sommets).

Décodage (VPS, charge 13 à 14 sur 4 cœurs, meilleur de 5, trois séries alternées), ancien → NEON + segments :
village 170–193 → 145–157 ms, nature 143–151 → 104–120 ms. **Effet sur le démarrage de l'iPhone non mesuré.**

Allocations : `lists` était tronquée puis réagrandie à chaque image, ce qui libérait la moitié des listes.

## Relecture (règle 4, agent distinct de l'auteur)
- Corrigé : pointeur nul (fichier vide) passé à `from_raw_parts` par le bord C ; commentaire de
  `noolume_load_village` déplacé sur la mauvaise fonction ; tampon demandé avant validation de la table ; un
  contexte zstd par segment ; indices sur un seul cœur ; clé du cache CI `nature` sans l'empaqueteur.
- Fichiers tronqués : refusés à toute longueur (test). Un octet altéré dans une trame peut passer sans erreur
  (pas de somme de contrôle) ; les fichiers sont dans l'application signée.
- Swift relu seulement (**non compilé**).
- **Pic mémoire au chargement, en hausse par rapport à la 0.10.0** : le fichier décodé est de la mémoire « sale »
  (avant : pages mappées, récupérables). Jusqu'à 119 Mo pendant la copie des textures de nature (≈ 117 Mo côté GPU
  en même temps), 91 Mo pour le village, plus jusqu'à 4 Mo de tampon par fil. Non mesuré sur appareil. Voir piste 2.

## Limites
- Swift **non compilé**, aucun Metal modifié, pas de CI, aucune image rendue.
- iOS : `cargo check --target aarch64-apple-ios` passe pour le code Rust (gcc substitué au compilateur C, objets
  jetés). La compilation C de `zstd-sys` avec le SDK iOS et l'édition de liens restent **non vérifiées** : sans
  `clang` ni `xcrun` ici, `cargo build` échoue sur ce point.
- `zstd` 1.6.0 est dans les images `ubuntu-24.04` et `macos-26` (listes `actions/runner-images`, lues le 25/12) ;
  aucune étape d'installation nécessaire. Workflow non exécuté.

## Pistes suivantes, par intérêt
1. CI puis iPhone : compilation, IPA, taille installée, « démarrage (ms) », « mémoire (dont Metal) ».
2. Mémoire et démarrage : décoder chaque section directement dans son `MTLBuffer` (plus de tampon entier ni de
   copie) ; lancer le décodage de nature pendant le reste du chargement.
3. Sommets GPU de 28 à 22 ou 24 o (position.w, normal.w, tangent.w, extra.w constants dans le village ; vérifier
   nature, où tangent.w sert) : ≈ 8 à 12 Mo de mémoire. Demande Metal et comparaison d'images.
4. Couches de texture en double (12, dont 9 dans `cutout_1024_orm`) : 7,8 Mo en mémoire GPU, au plus 1,9 Mo sur
   disque (segment « copie » dans le paquet). La mémoire demande un indice de couche indirect (Metal).
5. (fait) Décodage des sommets en NEON.
6. `Assets.car` (IPA 0.10.0) : `launch.png` 4,6 Mo et l'icône **deux fois** 2,4 Mo. Essayer
   `ASSETCATALOG_COMPILER_OPTIMIZATION: space` et comparer (demande actool, donc la CI).
7. CPU : les 11 à 16 allocations restantes viennent de la génération de cellules (`generate`) ; la sortir du fil
   principal ; `Caches.find` alloue côté Swift.
