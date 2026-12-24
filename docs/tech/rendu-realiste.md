# Rendu réaliste sur iPhone 13 : direction et plan

24/12/2026. Répond aux retours 0.6.0 (cahier des charges, fin). Style : `../design/direction-artistique.md`. Moteur : `moteur-metal.md`. Sources en fin de page.

**Tous les coûts en ms sont des estimations d'ingénierie, non mesurées, fiables au mieux à un facteur 2.** Rien de ce plan n'a été exécuté.

## 1. Point de départ

Mesure rapportée sur iPhone 13 (0.6.0, MetalFX temporel, 1 M de triangles, 3D 1696×782) : GPU 15–17 ms à froid ; chaleur « modérée » dès la 6e minute, puis 20–21 ms et jusqu'à 55,5 i/s. À 60 i/s il n'y a donc **aucune marge** : on est déjà au-dessus du budget à chaud, et au-dessus des 10 ms de `moteur-metal.md`.

Lu dans le code :
- `Scene.metal` applique la courbe tonale dans chaque shader, avant MetalFX : pas d'exposition ni de scintillement lumineux exploitable par un bloom.
- Le soleil est fixe (`core/src/game.rs`) : pas encore de cycle jour/nuit.
- L'ambiance est un dégradé à deux couleurs : ombres plates, aucun rebond. C'est probablement la première cause du manque de réalisme.
- Le sol est calculé par de nombreuses lectures de bruit et une boucle 3×3 pour les pavés : cher, et moins crédible qu'une texture photoscannée.
- L'échantillonneur des textures n'a pas de biais de mip, alors qu'Apple recommande `log2(largeur rendue / affichée) − 1`, ici ≈ −1,6 [S5]. Textures sans doute floues.
- Des seuils fixes coupent les objets (fleurs à 34 m, cailloux à 70 m, herbe à 88 m, `planner.rs`) : disparitions visibles.

## 2. Deux paliers

| | **Beau, 30 i/s** | **Fluide, 60 i/s** |
|---|---|---|
| GPU visé à froid | ≤ 22 ms | ≤ 12 ms |
| Raison | tient encore si +30 % à chaud ; GPU occupé ≈ 660 ms par seconde, contre ≈ 960 aujourd'hui | 12 × 1,3 ≈ 15,6 ms < 16,7 |
| 3D | 1696×782 (0,67) | 1500×690 (0,59) |
| Triangles | ≈ 1 M | ≈ 0,8 M |
| Contenu | identique | identique |

- **À faire valider par Valentin** : proposer « Beau 30 » par défaut. Sans mesure, on ne promet pas l'image complète à 60.
- Les seuils « P » (GPU ≤ 10 ms) restent ceux du palier 60. Pour le palier 30 il faut des seuils propres, à écrire avant la mesure ; `perf.md` n'est pas modifié.
- **La chaleur ne retire jamais de contenu** : elle baisse dans l'ordre la résolution, les filtres (ombres, occlusion, bloom), puis la cadence. Aujourd'hui elle baisse le palier de triangles : à changer.

## 3. Aucune disparition visible (règle transverse)

- Niveaux de détail choisis par **taille à l'écran**, avec hystérésis et fondu tramé dans le temps (≈ 0,3 s).
- Arbres, maisons et rochers : LOD puis imposteurs jusqu'à l'horizon, jamais de coupure.
- Herbe, fleurs, cailloux : s'effacent seulement sous 1–2 pixels, dans une texture de sol qui a déjà leur couleur et leur relief.
- Le tri par champ de vision garde une marge, et les projeteurs d'ombre hors champ restent dessinés.
- Coût : imposteurs et fondus +0,3 à +0,8 ms ; économie au loin −0,5 à −1,5 ms. Les deux paliers.
- Preuve : parcours automatique, images successives à vitesse de marche, différence d'images + vidéo de Valentin.

## 4. Le budget : d'où vient l'argent

Économies (ms par image, estimées) :

| Économie | 60 | 30 |
|---|---|---|
| 3D de 0,67 à 0,59 (−22 % de pixels) | −2 à −3 | non |
| Sol : textures mélangées (4 à 8 lectures) au lieu du procédural | −1 à −2 | −1 à −2 |
| Ciel et nuages en tables au lieu du calcul par pixel | −0,3 à −1 | −0,3 à −1 |
| Ombre lointaine gardée en cache | −0,3 à −0,8 | −0,3 à −0,8 |
| 0,8 M de triangles au lieu de 1 M (LOD par taille écran) | −0,5 à −1,5 | non |
| Cible 3D en `rg11b10Float` au lieu de `rgba16Float` (compatibilité MetalFX à vérifier) | −0,2 à −0,8 | −0,2 à −0,8 |
| **Total** | **−4 à −9** | **−2 à −5** |

Depuis 16 ms : palier 60 = 16 − (4 à 9) + (3 à 5) = **10 à 17 ms** ; palier 30 = 16 − (2 à 5) + (7 à 10) = **18 à 24 ms**. Le 60 i/s réaliste n'est **pas acquis**. Si les économies mesurées sont faibles, les ajouts du palier 60 sont coupés dans l'ordre inverse des étapes.

## 5. Les effets

« — » : absent de ce palier. Coûts en plus du rendu actuel, avant les économies du §4.

### 5.1 Lumière et exposition

| Effet | Remplace | 60 | 30 | Étape |
|---|---|---|---|---|
| HDR linéaire jusqu'à MetalFX (pré-exposition ou `exposureTexture` [S6]) ; courbe et LUT d'étalonnage dans la passe finale | courbe dans chaque shader | +0,3 à +0,8 | idem | 1 |
| Exposition pilotée par le cœur (heure, dehors/dedans), transition lente ; pas d'histogramme | constante | ≈ 0 | ≈ 0 | 1 |
| PBR : GGX, Fresnel, rugosité, soleil et ciel en unités physiques mises à l'échelle [S1] | éclairage « wrap » | +0,8 à +1,5 | idem | 1 |

Comparer sur les mêmes vues la courbe actuelle, AgX (non vérifié ici) et PBR Neutral [S14].

### 5.2 Éclairage global précalculé

| Effet | Remplace | 60 | 30 | Étape |
|---|---|---|---|---|
| Grille de sondes : **visibilité du ciel** en harmoniques L1 (≈ 1 m au village, plus lâche ailleurs), éclairée à l'exécution par le ciel du moment [S9][S10] | dégradé d'ambiance | +0,4 à +0,8 | idem | 3 |
| Rebond du soleil cuit pour ≈ 6 positions, interpolé | vert et bleu fixes | +0,1 | +0,2 | 3 |
| Occlusion cuite par sommet ou lightmap d'AO (bâti, relief) | AO actuelle | ≈ 0 | ≈ 0 | 3 |
| Reflets : cubemap du ciel préfiltrée + quelques cubemaps locales corrigées en parallaxe [S16] | `sky_base` au reflet | +0,2 à +0,4 | +0,4 à +0,6 | 3 |

Cuisson sur Colab. Stocker la visibilité, et non une lumière figée, garde le cycle jour/nuit possible. Risque principal : fuites de lumière à travers les murs (sondes à décaler, à voir sur captures).

### 5.3 Ciel, atmosphère, nuages, brouillard

| Effet | Remplace | 60 | 30 | Étape |
|---|---|---|---|---|
| Atmosphère d'Hillaire : petites tables (transmittance, diffusion multiple, vue du ciel) [S2] | `sky_base` | +0,2 à +0,4 | +0,3 à +0,5 | 2 |
| Perspective aérienne (volume 32×32×16) + brume de hauteur analytique, colorée vers le soleil [S2][S8] | `apply_fog` | +0,1 à +0,3 | idem | 2 |
| Nuages volumétriques **amortis** : lancer de rayons dans une carte du ciel, une petite tranche par image, fondu entre deux cartes ; la même densité donne les ombres de nuages [S3] | 2 couches de bruit 2D | +0,3 à +0,6 | +0,7 à +1,2 | 2 |
| Soleil, lune, étoiles | disque actuel | ≈ 0 | ≈ 0 | 2 |
| Rayons de soleil (flou radial au quart de résolution) | rien | — | +0,4 à +0,8 | 6 |

Hillaire rapporte environ 1 ms de ciel dans Fortnite sur iPhone 6s [S2]. Les nuages de Horizon visent 2 ms sur console [S3] : on ne les reproduit pas tels quels. On ne vole pas dans les nuages.

### 5.4 Ombres et occlusion

| Effet | Remplace | 60 | 30 | Étape |
|---|---|---|---|---|
| Cascades stables, calées au texel (déjà fait), **fondu entre cascades** [S4] | bascule nette | +0,1 à +0,3 | idem | 3 |
| 3 cascades (≈ ±12, ±45, ±250 m), la lointaine en cache et renouvelée par fondu ; au-delà, ombre du relief cuite | 2 cascades (±30, ±190 m) | +0 à +0,5 | +0,5 à +1 | 3 |
| Pénombre plus douce (filtre large, rotation temporelle) | 6 lectures | +0 à +0,3 | +0,5 à +1 | 3 |
| Ombres de contact en espace écran | pastilles | — | +0,6 à +1,2 | 6 |
| GTAO en demi-résolution [S7] | AO cuite seule | — | +1,5 à +2,5 | 6 |

GTAO : 0,5 ms sur console selon l'article, d'où un essai seulement après mesure.

### 5.5 Matériaux et textures CC0 photoscannées

Poly Haven [S17] et ambientCG [S18] sont sous CC0. Chaîne existante : `art/village/fetch_assets.py` + ASTC.

| Effet | Remplace | 60 | 30 | Étape |
|---|---|---|---|---|
| Jeu complet : couleur (6×6), normale (5×5), occlusion-rugosité-hauteur (6×6) | couleur + normale teintées par bruit | +0,2 à +0,5 | idem | 1 |
| Biais de mip ≈ −1 à −1,6, réglé par matière [S5] | aucun biais | +0,1 à +0,4 | idem | 0 |
| Mélange du sol par hauteur, décalques (usure, coulures, mousse, feuilles) | taches procédurales | inclus au §4 | idem | 1 |
| Parallax occlusion sur pavés et murs proches | normale seule | — | +0,5 à +1 | 6 |

Mémoire (calcul) : ≈ 2,1 Mo par matière en 1024², ≈ 8,5 Mo en 2048². Viser 40 matières en 1024 (≈ 85 Mo) et 8 en 2048 (≈ +50 Mo). Densité ≥ 256 px/m près, 512 sur sol et murs.

### 5.6 Végétation

| Effet | Remplace | 60 | 30 | Étape |
|---|---|---|---|---|
| Feuilles et herbes d'atlas photoscannés, normales, transmission à contre-jour [S12] | cartes et couleurs procédurales | +0,3 à +1 | +0,5 à +1,5 | 4 |
| Vent hiérarchique (tronc, branche, feuille) avec vecteurs de mouvement [S12] | balancement actuel | +0,1 | +0,2 | 4 |
| Imposteurs octaédriques à l'horizon (`moteur-metal.md`) | disparition | compté au §3 | idem | 4 |

Le coût réel est le recouvrement des feuilles ajourées : découper les cartes au plus près.

### 5.7 Eau

| Effet | Remplace | 60 | 30 | Étape |
|---|---|---|---|---|
| Petites vagues de Gerstner près, normales à plusieurs échelles [S11], absorption selon la profondeur, rive mouillée | normales de bruit | +0,2 à +0,4 | idem | 4 |
| Reflet : ciel + cubemap locale [S16] | ligne d'arbres simulée | compté en 5.2 | idem | 4 |
| Reflet en espace écran sur eau proche (depuis l'image précédente) | — | — | +0,8 à +1,5 | 6 |

### 5.8 Intérieurs

- De vraies pièces modélisées, chacune différente, où l'on entre ; porte sans chargement.
- Dedans : on ne dessine dehors que ce qu'on voit par les ouvertures. Dehors : on ne dessine que les pièces visibles par une porte ou une fenêtre proche.
- De loin : cubemap **rendue hors ligne depuis la vraie pièce**, fondu vers la géométrie à l'approche. L'« interior mapping » générique [S13] montrerait une autre pièce que la vraie : écarté.
- Lumière : sondes et lightmaps propres à la pièce, lumière des fenêtres selon l'heure, 1 à 3 lampes sans ombre ; exposition adaptée en ≈ 1 s.
- Coût (étape 5) : dehors +0,3 à +0,8 ms aux deux paliers ; dedans, total visé inférieur à celui de l'extérieur. Mémoire : charger les maisons proches, à mesurer.
- Remplace les « pièces » peintes derrière les vitres.

### 5.9 Post-traitement et ambiance

| Effet | Remplace | 60 | 30 | Étape |
|---|---|---|---|---|
| Bloom en chaîne de réductions, discret [S15] | rien | +0,4 à +0,7 | +0,7 à +1,2 | 6 |
| Étalonnage par heure (LUT 3D dans la passe finale) | saturation fixe | ≈ +0,1 | idem | 1 |
| Lanternes et fenêtres la nuit : ≤ 4 lampes à 60, ≤ 8 à 30, sans ombre | émissifs | +0,2 à +0,5 | +0,4 à +0,9 | 6 |
| Pollen, lucioles, poussière dans les rayons, fumée éclairée | fumée | +0,1 à +0,2 | +0,2 à +0,4 | 6 |

Écartés : flou de mouvement, profondeur de champ en jeu, grain, aberration chromatique, halos d'objectif.

## 6. Ce qui n'est pas atteignable

- **L'image d'un AAA sur console ou PC** : ni la puissance, ni surtout le volume de contenu fait main. On peut viser un très beau jeu mobile, crédible en lumière et en matières.
- **Tout à la fois à 60 i/s** sur iPhone 13 sans chauffe.
- Illumination globale dynamique, ombres ou reflets par lancer de rayons, géométrie virtuelle type Nanite : écartés (chauffe, effort).
- Nuages traversables calculés par pixel, brouillard volumétrique complet, reflets parfaits partout, herbe et poils simulés brin par brin.
- Aucune transition **perceptible** est l'objectif ; on ne garantit pas l'absence de tout artefact de mise à l'échelle temporelle (traînées, scintillement des feuilles) : à juger sur appareil.

## 7. Étapes et critères sur capture

Vues fixes de `Renderer.views` (`start`, `village`, `square`, `bridge`, `lake`, `meadow`, `hills`), avant/après, mêmes heure et caméra. La CI n'a ni MetalFX temporel ni temps fiables [`build-ios.md`] : les captures et mesures qui comptent viennent de l'iPhone. Une étape est acceptée si ses critères passent **et** si le banc de 10 min tient la cible GPU du palier sans dépasser « modéré ».

| Étape | Contenu | Critères jugeables |
|---|---|---|
| **0. Mesurer et libérer** | coût par passe (bilan qui coupe un élément à la fois), économies du §4, règle chaleur du §2, seuils du §3, biais de mip | tableau des ms avant/après ; 60 : ≤ 12 ms à froid sur les vues ; textures visiblement plus nettes sans moiré ; vidéo de 2 min sans apparition ni disparition vue |
| **1. Lumière physique et matières** | HDR, exposition, PBR, textures, sol | sur `square` : on nomme pierre, bois, enduit, métal sans hésiter ; reflet rasant sur pavés ; aucune zone brûlée ni noire ; pas de motif répété visible à 5 m |
| **2. Ciel** | atmosphère, perspective aérienne, nuages, cycle | 4 captures (aube, midi, soir, nuit) reconnaissables sans légende ; relief lointain qui bleuit par plans ; nuages avec face éclairée et base sombre ; aucune bande ni saut |
| **3. Lumière indirecte et ombres** | sondes, AO, cascades | sous un auvent et dans une ruelle : plus sombre qu'en plein champ, teinté par le voisinage ; aucune fuite à travers un mur ; aucune limite de cascade visible en marchant |
| **4. Végétation et eau** | atlas, vent, imposteurs, eau | feuilles lumineuses à contre-jour ; lisière et horizon pleins ; fond visible au bord, reflet rasant, rive mouillée |
| **5. Intérieurs** | pièces, portails, lumière | on entre dans chaque maison ; aucune pièce identique ; pièce vue par la fenêtre = pièce visitée ; passage de porte sans saut de lumière |
| **6. Finitions** | bloom, nuit, rayons, particules, effets du palier 30 | chaque effet accepté seul, sur paire de captures avec/sans, avec son coût mesuré ; refusé s'il ne se voit pas |

L'étape 5 (intérieurs, demande explicite) peut avancer en parallèle pour la modélisation.

## 8. Sources ouvertes et consultées le 24/12/2026

Ouvertes en partie (résumé ou extraits), pas lues intégralement.

- [S1] Filament, rendu physique : https://google.github.io/filament/Filament.md.html
- [S2] Hillaire, ciel et atmosphère, EGSR 2020 : https://sebh.github.io/publications/egsr2020.pdf
- [S3] Schneider, nuages de Horizon Zero Dawn : https://d3d3g8mu99pzk9.cloudfront.net/AndrewSchneider/The-Real-time-Volumetric-Cloudscapes-of-Horizon-Zero-Dawn.pdf
- [S4] Microsoft, cartes d'ombre : https://learn.microsoft.com/en-us/windows/win32/dxtecharts/common-techniques-to-improve-shadow-depth-maps
- [S5] Apple, MetalFX (WWDC22) : https://developer.apple.com/videos/play/wwdc2022/10103/
- [S6] Apple, `exposureTexture` : https://developer.apple.com/documentation/metalfx/mtlfxtemporalscalerbase/exposuretexture
- [S7] Jimenez et al., GTAO : https://www.activision.com/cdn/research/Practical_Real_Time_Strategies_for_Accurate_Indirect_Occlusion_NEW%20VERSION_COLOR.pdf
- [S8] Quilez, brouillard : https://iquilezles.org/articles/fog/
- [S9] Ramamoorthi et Hanrahan, irradiance en harmoniques sphériques : https://cseweb.ucsd.edu/~ravir/papers/envmap/envmap.pdf
- [S10] Sloan, harmoniques sphériques : https://www.ppsloan.org/publications/StupidSH36.pdf
- [S11] GPU Gems 1, eau : https://developer.nvidia.com/gpugems/gpugems/part-i-natural-effects/chapter-1-effective-water-simulation-physical-models
- [S12] GPU Gems 3, végétation de Crysis : https://developer.nvidia.com/gpugems/gpugems3/part-iii-rendering/chapter-16-vegetation-procedural-animation-and-shading-crysis
- [S13] van Dongen, interior mapping : https://proun-game.com/Oogst3D/CODING/InteriorMapping/InteriorMapping.pdf
- [S14] Khronos PBR Neutral : https://github.com/KhronosGroup/ToneMapping/blob/main/PBR_Neutral/README.md
- [S15] Jimenez, post-traitement de CoD AW : https://www.iryoku.com/next-generation-post-processing-in-call-of-duty-advanced-warfare
- [S16] Lagarde, cubemaps corrigées en parallaxe : https://seblagarde.wordpress.com/2012/09/29/image-based-lighting-approaches-and-parallax-corrected-cubemap/
- [S17] https://polyhaven.com/license
- [S18] https://docs.ambientcg.com/license/
