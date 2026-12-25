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

## Reporté (plus gros ou non strictement identique)
1. **Plantes opaques dans un pipeline sans `discard`** (`audit-perf.md` §3) : à trier entre instances en fondu / feuillage découpé et le reste (`Renderer.swift`, `planner.rs`). Probablement le plus gros gain restant côté pixels, non chiffré.
2. **`u.detail.w` (matières scannées) en constante de fonction** : supprimerait la branche morte du sol et du village. Demande du Swift.
3. **Prairie du sol si poids ≥ 0,98** : 4 lectures, mais demande des gradients explicites (LOD pas garanti au bit près).

## Prouver l'image identique
`testSameAsBaselineShaders` (engine.yml) : shaders de la base de fusion contre ceux de la branche, même GPU, même Swift, avec MSAA et chemin temporel. Attendu : écarts au niveau de l'arrondi ; comparer aux chiffres de `optim-gpu.md`. Les vues du test n'incluent pas forcément un intérieur : en ajouter une pour C, sinon le dire. Sur iPhone : capture « scène pixels » avant et après, même lieu, même état thermique.

## Réunion avec release/0.12
Seuls `engine/Shaders/Scene.metal` et ce fichier changent. `git merge perf/pixels` depuis release/0.12 ; en cas de conflit, les retouches sont locales : la fonction `sun_through` après `shadow_at`, ses appels, le bloc `skyline` de `water_fragment`, `bumped`/`lit` de `ground_fragment`, la fin de `village_surface`. Tout nouvel appel `shadow_at(...) * cloud_shade(...)` peut passer par `sun_through`.
