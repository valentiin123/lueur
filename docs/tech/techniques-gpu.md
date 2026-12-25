# Techniques GPU : ce qu'on fait et ce que l'A15 permet (25/12/2026)

Cible : iPhone 13 (A15, famille Apple8). Lecture du code à `90c641b`. **Tous les gains sont estimés, rien n'est mesuré sur appareil.**
Seule mesure (0.10.0, avant les optimisations fusionnées depuis) : GPU 24,5 à 28,2 ms, scène sommets 9,47 ms, MetalFX et attente 9,37 ms, scène pixels 4,88 ms.

## Sources ouvertes le 25/12
- [T] Metal Feature Set Tables (éd. 23/10/2026) : https://developer.apple.com/metal/Metal-Feature-Set-Tables.pdf
- [O] WWDC20 10632 : https://developer.apple.com/videos/play/wwdc2020/10632/
- [H] WWDC20 10602 : https://developer.apple.com/videos/play/wwdc2020/10602/
- [C] WWDC20 10603 : https://developer.apple.com/videos/play/wwdc2020/10603/
- [L] WWDC22 10104 : https://developer.apple.com/videos/play/wwdc2022/10104/
- [M] WWDC20 10602 : https://developer.apple.com/videos/play/wwdc2020/10602/

A15 [T] : ICB de rendu et compute (Apple3+), tile shaders (Apple4+), mesh shaders (Apple7+), archives binaires (Apple3+). **Pas** d'arguments indirects ni d'ICB pour les tirages mesh (Apple9+).

## Tableau

| Technique | Ce qu'on fait | Le plus performant sur A15 | Gain estimé | Effort | Verdict |
|---|---|---|---|---|---|
| Élimination et dessins sur GPU (ICB) | CPU seul : `core/src/planner.rs:243`, `577-656` ; ICB seulement dans `Probe.swift:152` | Compute + ICB indexés [T] | CPU : une part des 8 ms. Sommets : nul à grain égal | L | Plus tard. Ne réduit les sommets que si le grain devient plus fin (grappes). Mesurer d'abord le CPU après `perf/cpu` |
| Occlusion | Village : occulteurs sur CPU (`core/src/village.rs:104`, `234`). Plantes et nature : aucune | Occlusion par le GPU avec l'image précédente ([M]) ; le matériel retire déjà les pixels cachés des opaques [H] | Inconnu : dépend de la part cachée en forêt et au village | L | Compter d'abord les instances cachées |
| Meshlets | Aucun (test seul, `Probe.swift:192`) | Sans indirect mesh, le CPU ou un compute choisit ; des tirages indexés par grappes suffisent | Sommets, inconnu | L | Non maintenant |
| Niveaux de détail | Discrets, choisis par le CPU (`lod` des plantes et de la nature, imposteurs) | Idem + hiérarchie de grappes à terme | Sommets | L | Garder ; grappes = chantier `core/` + cuisson |
| Format de sommet | Nature et village : quantifié entrelacé (`Scene.metal:864`). Plantes : 32 o (`Scene.metal:11`). Sorties : `VillageOut` avec `world`, `rest`, `current`, `previous` en `float3` | Sorties petites et en 16 bits : elles vont dans le Tiled Vertex Buffer [H], 16 bits recommandés [O] | `current` recalculable au pixel : −12 o par sommet de scène, < 0,5 ms | M | À faire après `feat/eau` (voir plus bas) |
| Index | Nature : 16 ou 32 bits (`Nature.swift`). Plantes : 32 bits toujours | 16 bits quand le maillage tient (deux fois moins d'octets ; arithmétique, pas de source ouverte) | Très faible | S | **Fait (branche, non compilé)** |
| Ordre des index | Nature : `meshopt_optimizeVertexCache` ; village ACMR 1,11 (`audit-perf.md`) | Déjà bon | 0 | — | Rien |
| Faces arrière | Scène : nature pleine et opaque fondue seulement (`Renderer.swift:573`). Ombres : aucune | `.back` sur tout maillage fermé ; le reste demande un drapeau posé à la cuisson | Ombres nature : faible, seulement aux images de redessin | S | **Ombres nature : fait (branche, non compilé)**. Village et sol : drapeau de cuisson d'abord (jupes du sol comprises) |
| GPU à tuiles | `memoryless` pour profondeur et MSAA (`Targets.swift:42`, `123-125`) ; opaques avant découpés ; load/store corrects | Idem [H][O]. Pas de `shaderWrite` inutile, qui coupe la compression sans perte [C] | 0 | — | Déjà bon. En capture Xcode, vérifier « Partial Render » [H] : non vérifiable ici |
| Précision | `half` présent (84 occurrences) | 16 bits partout où possible [O] | Pixels, faible | M | Poursuivre au fil de l'eau |
| Tas mémoire (`MTLHeap`) | Aucun | Utile contre les allocations fréquentes ou pour réutiliser des cibles ; nos tampons sont presque tous créés au chargement | ~0 en cadence | M | Non |
| Pipelines précompilés | Compilés au lancement, en parallèle du village (`Renderer.swift:160-192`) | `MTLBinaryArchive` [T] | Démarrage seulement ; lire la phase « pipelines (en parallèle) » du panneau | S-M | Seulement si cette phase dépasse le chargement du village |
| Chargement | Fichiers projetés en mémoire (`.mappedIfSafe`) puis copiés ; textures ASTC en parallèle (`Nature.swift`, `Village.swift:135`) | MTLIO, chargement rapide Metal 3 [L] ; ASTC [O] | Démarrage, inconnu ; rien en jeu | M | Non : démarrage jugé instantané |
| Cuisson | Ciel, courbe tonale, lumière des lampes, textures, sommets quantifiés | Ombres et occlusion du bâti cuites (soleil fixe) | Pixels, voir `recherche-optimisation.md` §4 | L | Ensuite |

## Ce qui reste le plus gros
Aucune méthode simple ne manque qui expliquerait 9,47 ms de sommets à 1,2-1,85 M de triangles. Le chronomètre « sommets » couvre l'étage sommets et tuilage entier, qui chevauche les pixels : il faut une nouvelle capture après les fusions (triangles par famille) avant d'investir dans les grappes ou l'ICB.

## Algorithmes des changements de la branche (écrits avant le code)

### Index 16 bits des plantes
Au chargement, par maillage : si `vertex_count < 65536`, convertir les index en `UInt16` (O(index), une fois) ; sinon garder 32 bits. Par image : aucun calcul en plus, moitié moins d'octets d'index lus. Image identique. Écarté : découper les gros maillages (plus de tirages).

### Faces arrière des ombres de la nature pleine
Pour les tirages `foliage: false` des cascades : `cull(e, true)` puis `cull(e, false)`. Coût CPU : deux changements d'état par passe. La projection orthographique garde le sens d'enroulement (échelles x et y positives, `core/src/math.rs:58`). Sur un maillage fermé la face avant est toujours la plus proche du soleil : profondeur identique. **Risque** : un maillage scanné ouvert perdrait une ombre ; `testScannedNature` compare avec et sans (même drapeau `cullsBackFaces`), à lancer en CI, à compléter à l'œil sur les rochers. Écarté : feuillage (deux faces), village (pas de drapeau).

## Proposé, non codé : `current` hors des sorties de sommets
La position `current` (sans gigue) se déduit de `in.position.xy` moins la gigue : x = 2(px − jx)/l − 1, y = 1 − 2(py − jy)/h (`core/src/game.rs:344-345`). Mais `u.screen.xy` porte la gigue multipliée par `jitter_sign_*` (`game.rs:427`) : il faut un uniforme de gigue brute dans `core/`. Touche tous les shaders de `Scene.metal` (conflit sûr avec `feat/eau`) et le mouvement n'est comparé par aucun test (CI sans MetalFX temporel) : risque de rémanence non détectée.
