# Coût par pixel (branche perf/pixels, base 5a37e25, 25/12/2026)

Règle : sortie identique. **Rien ici n'est mesuré sur appareil ni compilé** ; tous les gains sont estimés.
Repères (captures iPhone 13 antérieures) : scène pixels 3,82 à 4,88 ms, passe finale 2,24 ms, « MetalFX et attente » 8,56 à 9,37 ms (attente comprise).

## Par passe (lectures de texture par pixel, d'après `Scene.metal`)

| Passe | Lectures | Calculs notables | Redondant ou précalculable |
|---|---|---|---|
| Ombres (lecture) | 5 comparaisons (proche), 1 (lointaine), 6 dans le fondu | 1 à 2 matrices | nuage (2 lectures) lu même à l'ombre totale → **point A** |
| Sol | contact 1, bruit 4, prairie 4, terre 1, matières 3 à 6, lointain 0/3, roche 0/2, caustiques 0/2, ombre, nuage 2, volumes 0 à 3, ciel 0 à 2 | 4 à 5 `normalize` | dos au soleil : ombre inutile → **A'** ; prairie inutile si poids de matière ≥ 0,98 (reporté) |
| Herbe | ombre, bruit 5, brume 0/1 | 2 `pow` | rien d'identique trouvé (nuage et lampes déjà au sommet) |
| Plantes | bruit 0 à 7, ombre, nuage 2, lampes 0 à 2, brume 0/1 | `discard` | A ; `discard` coupe l'élimination des pixels cachés (reporté) |
| Village | matières 3, bruit 0 à 9, ombre, nuage 2, volumes 1 à 3, ciel 1 à 2 | reflet GGX | intérieur : volume de rebond et ciel multipliés par 0 → **C** ; A |
| Nature, imposteurs | 3 (2), ombre, nuage 2, volumes 0 à 3, brume 0/1 | `pow` | A |
| Eau | bruit 7 à 8, ciel 1, ombre, nuage 2, brume 0/1 | 6 lampes (`exp`), 16 ronds | ligne d'arbres (2 lectures) sans effet quand le reflet monte → **B** ; A |
| Ciel | 1 | `atan2` | rien (rayon déjà au sommet, panorama précuit, dessiné après les opaques) |
| Finale | 5 (netteté) + LUT 3D 1 | `log2` | rien d'identique : `gather` ne rend qu'un canal |
| MetalFX | boîte fermée | | rien sans changer la sortie (exposition automatique comprise) |

## Sources ouvertes et lues le 25/12
- [A] WWDC16 606, *Advanced Metal Shader Optimization* : https://developer.apple.com/videos/play/wwdc2016/606/ (`half` moins cher en énergie ; réduire les lectures par pixel ; `discard` et élimination des pixels cachés).
- [B] WWDC20 10632 : https://developer.apple.com/videos/play/wwdc2020/10632/ (les fragments avec `discard` réduisent l'élimination des pixels cachés).
- [C] WWDC20 10602 : https://developer.apple.com/videos/play/wwdc2020/10602/ (même point).

Ces sources ne chiffrent aucun des points ci-dessous.

## Algorithmes codés (écrits avant le code)

Aucune lecture à dérivées implicites n'entre dans une branche : `level(...)` explicite, ou carte d'ombre à un seul niveau (déjà lue en branche).

**A. `sun_through`** : `s = shadow_at(...)` ; si `s > 0`, `s *= cloud_shade(...)`. Le nuage est fini, dans [0,45 ; 1], donc `0 × nuage = 0`. Économie : 2 lectures par pixel à l'ombre totale. Neuf appels.

**A'. Sol dos au soleil** : ne chercher le soleil que si `half(dot(bumped, sun)) + 0,12 > 0`, l'expression de `light_in` ; sinon `wrap = 0` et `lit` n'a pas d'autre usage. Économie : 3 à 8 lectures sur ces pixels.

**B. Eau** : `skyline` ≤ 0,035 + 0,09 + 0,025 = 0,150, donc `smoothstep(skyline − 0,035, skyline + 0,045, r.y) = 1` dès `r.y ≥ 0,196`. Alors le mélange rend le ciel : sauter les 2 lectures de bruit et `bank`. Écart possible : arrondi de `mix(a, b, 1)`.

**C. Village, intérieurs** (`indoor > 0.5`) : `gi.a = 0` et `lit = 0`. Ne lire `indirect` que dehors ; sauter le reflet du ciel dedans ; sauter le reflet du soleil si `lit = 0`. Termes ajoutés nuls : identique. Économie : 1 lecture 3D, 1 lecture de panorama.

## Gains estimés (non mesurés, non additifs)

| Point | Où ça compte | Estimation |
|---|---|---|
| A | ombres longues du crépuscule | 0,1 à 0,3 ms |
| A' | versants dos au soleil | < 0,1 ms |
| B | vues du lac | 0,1 à 0,2 ms |
| C | dans les maisons | 0,1 à 0,3 ms |

Ce sont de petits gains. Aucun ne suffit à changer la chauffe de façon perceptible à lui seul.

## Relecture des points A à C (perf/pixels-2, règle 4)
Les quatre sont confirmés par lecture du code : aucun changement.
- A : `shadow_at` rend [0 ; 1], `cloud_shade` est fini et lit à `level(0)` ; sauter le produit quand l'ombre vaut 0 ne change rien.
- A' : la condition est l'expression même de `wrap` dans `light_in` ; `lit` n'a pas d'autre usage dans `ground_fragment`.
- B : `noise.g` ≤ 1 donc `skyline` ≤ 0,150 ; au-dessus de 0,196 le `smoothstep` vaut 1. Écart possible : un arrondi. À `r.xz = 0` (normalisation indéfinie) la branche n'est pas prise.
- C : dedans, `lit = 0` et `gi.a = 0`, et `gi` n'est lu que par les termes sautés. `indirect` et `sky_at` lisent à un niveau explicite.
- Vue d'intérieur : elle existe déjà. `testSameAsBaselineShaders` parcourt tout `Renderer.views`, et `inn`, `bakery`, `mill` placent le héros dans les pièces 6, 0 et 16 du village cuit.

## D. Plantes procédurales opaques sans `discard` (écrit avant le code)

Règle Apple, WWDC20 10602 (lue le 25/12, [C]) : dessiner d'abord l'opaque, ensuite les fragments avec `discard`, enfin le transparent ; l'élimination des pixels cachés (HSR) de l'opaque ne dépend pas de l'ordre, un `discard` l'oblige à traiter les pixels qu'il couvre.

`plant_fragment` jette un pixel dans deux cas seulement : fondu (`fade` < 1, par instance, `[[flat]]`, `dither` < 1) et trou de feuillage (`fray` > 0,5, attribut de sommet valant 0 ou 1).

Algorithme. Un dessin (espèce, niveau) prend `plant_solid_fragment` (même code, sans `discard`) si son maillage n'a aucun sommet à `fray` et si toutes ses instances ont `fade` ≥ 1. Sinon `plant_fragment`.
- Maillage : un balayage des sommets au chargement (44 maillages), un booléen.
- Instances : le planificateur compare `info[2]` en remplissant les listes (bit 2 de `lod`, déjà utilisé pour la nature scannée). O(instances procédurales), seulement quand les listes sont refaites ; aucune allocation.
- Par image : au plus un changement de pipeline par dessin (≤ 44, en pratique quelques-uns).

Ordre : **inchangé**. Mêmes dessins, mêmes instances, même ordre ; seul le pipeline change. Le test de profondeur (`.greater`) départage donc les égalités comme avant.

Image : pour un dessin classé solide, aucun `discard` n'était pris auparavant ; même sommet, mêmes calculs. Écart possible : arrondi entre deux compilations.

Écarté : trier l'opaque avant les `discard` (change quel fragment gagne à profondeur égale) ; découper le grand arbre en tronc et feuillage (maillage à réindexer).

Compté (`cargo test count_solid -- --ignored --nocapture`, 8 caps depuis le seul point des tests du planificateur, palier 2, kits d'essai, listes principales cumulées) avec la nature scannée : 39 dessins et 808 240 triangles procéduraux deviennent solides, 40 dessins et 384 208 triangles restent en fondu, aucun maillage troué. Sans nature scannée : 84 / 1,54 M solides, 94 / 2,88 M troués, 76 / 0,60 M en fondu. Ce sont des triangles soumis, pas des pixels.

Gain : **non établi en millisecondes**. Le mécanisme l'est ; la part d'écran couverte par ces plantes (fleurs, roseaux, grand arbre) n'est pas mesurée, et l'ordre conservé laisse des dessins en fondu intercalés, ce qu'Apple déconseille. À mesurer sur iPhone : « scène pixels » avant et après.

Non compilé : Swift et Metal. D n'a pas encore été relu par un autre agent.

## Reporté (plus gros ou non strictement identique)
1. **Regrouper tout l'opaque avant les `discard`** (plantes solides, puis fondus) : demande de prouver qu'aucune égalité de profondeur ne change de gagnant.
2. **`u.detail.w` (matières scannées) en constante de fonction** : supprimerait la branche morte du sol et du village. Demande du Swift.
3. **Prairie du sol si poids ≥ 0,98** : 4 lectures, mais demande des gradients explicites (LOD pas garanti au bit près).

## Prouver l'image identique
`testSameAsBaselineShaders` (engine.yml) : shaders de la base de fusion contre ceux de la branche, même GPU, même Swift, avec MSAA et chemin temporel. Attendu : écarts au niveau de l'arrondi ; comparer aux chiffres de `optim-gpu.md`. Les vues `inn`, `bakery` et `mill` sont des intérieurs. La bibliothèque de base n'a pas `plant_solid_fragment` : le moteur y prend `plant_fragment`, le test compare donc aussi D. Sur iPhone : capture « scène pixels » avant et après, même lieu, même état thermique.

## Réunion avec release/0.12 et perf/memoire-relue
`git merge perf/pixels-2`. Touchés : `Scene.metal` (`sun_through` et ses appels, eau, fin de `village_surface`, `plant_surface` / `plant_fragment` / `plant_solid_fragment`), `Renderer.swift` (`Pipelines.plantSolid`, `drawPlants`, l'appel de la passe de scène), `Caches.swift` (`Plants.Mesh.holes`), `planner.rs` (bit 2 de `lod` et deux tests). En cas de conflit : garder `plants.mesh(d.species, d.lod & 3)` partout, et un changement de pipeline par dessin là où était `setRenderPipelineState(set.plant)`.

## E et F. Ombres à image identique (écrit avant le code, branche perf/pixels)

**E. Projeteurs du village : boîte en plus de la sphère. Essayé, mesuré, retiré.** Compté sur le VPS (175 à 180 positions de `village_path`, demi-largeur proche 27,5 m, trois villages cuits présents dans le cache) : triangles soumis à la cascade proche −0,04 %, −0,03 % et −0,8 %. Trop peu pour le code et le test CPU ajoutés.

**F. Passes d'ombre : village plein avant tout `discard`.** Passes en profondeur seule, test `.less` : le résultat est le minimum des fragments non jetés, quel que soit l'ordre (une égalité écrit la même valeur). Le village plein (`flags & 3 == 0`, sans fragment) passe avant les plantes et la nature en fondu. Même nombre de dessins, au plus un changement de pipeline de plus par passe. Gain non mesuré, attendu très petit. Codé, Swift non compilé.

**Non fait : plantes pleines avant les fondus dans la scène.** Une égalité exacte de profondeur entre une plante pleine et une plante en fondu ou trouée dessinée avant elle changerait de gagnant. Je ne sais pas la prouver impossible (deux plantes qui se traversent), et forcer le départage demanderait un tri par recouvrement des sphères à chaque liste. Le gain réel est aussi plus petit que l'estimation de 0,3 à 1 ms : après D, tous les autres opaques (village, nature scannée, herbe, sol) précèdent déjà les fondus ; ne restent que les pixels de plantes en fondu recouverts par des plantes pleines.

**Ombres, ordre de grandeur** (capture 0.14.0) : proche 0,44 à 0,53 ms et lointaine 0,50 à 0,54 ms **quand la passe tourne** (la lointaine au plus 1 image sur 6). La piste « 0,2 à 0,4 ms par image » est donc surestimée.

## G. Nouvelle relecture des fragments de scène (branche perf/pixels-scene, 26/12) : rien de codé

Capture 0.14.0 : scène pixels 4,5 à 7,5 ms. Lecture de `Scene.metal` seulement : **ni compilé ni mesuré**, les portées ci-dessous sont des jugements, pas des mesures.

| Piste | Économie par pixel concerné | Pourquoi écartée |
|---|---|---|
| Sol scanné, poids de matière ≥ 0,98 : ne pas calculer la prairie (`share` vaut 1) | 4 lectures de bruit | dérivées implicites : la branche impose des gradients explicites, LOD non garanti au bit près (déjà reporté) |
| `meadow_mix` (herbe et sol) : `dots` sans effet si `drifts.g` ≤ 0,62 | 1 lecture de bruit | même obstacle |
| Sol scanné au-delà de 30 m : `grain` sans effet | 1 lecture de bruit | même obstacle |
| Village, relief dos au soleil (`dot(bump, sun)` ≤ −0,12) : pas d'ombre | 5 comparaisons, 2 lectures | identique, mais limité aux faces que la normale géométrique ne rejette pas déjà : portée attendue très petite |
| Écorce et pierre (translucidité nulle) dos au soleil : pas d'ombre | 5 comparaisons, 2 lectures | identique, portée attendue très petite (comme A', estimé < 0,1 ms) |
| Personnages, Pompli : même test | 5 comparaisons, 2 lectures | ne reste que la tranche −0,2 < dot ≤ −0,12 |
| Calculs par sommet (prairie, nuage, reflet du contre-jour) | plusieurs lectures ou `pow` | non linéaires en position : image différente |
| `float` → `half` | ALU | change les arrondis, donc l'image |

Rien trouvé d'exact qui se calcule une fois par image et pèse sur le coût.

