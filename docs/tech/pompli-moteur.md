# Pompli v10 dans le moteur

Écrit avant le code (`regles-moteur.md`). Sources : `art/blender/pompli_v10*.py`, `POMPLI-FOURRURE.md`.

## 1. Fourrure : techniques comparées (A15, rendu par tuiles)

| technique | coût | aspect | choix |
|---|---|---|---|
| coques (N peaux avec découpe) | N fois le surdessin, `discard` qui coupe l'élimination des faces cachées | velours ras, pas de mèches libres | écartée |
| cartes / ailettes texturées | transparence ou `discard`, tri | plaques visibles de près | écartée |
| mèches courbes en géométrie opaque, **une instance par mèche** | 5 sommets, 3 triangles ; chaque pixel ombré une fois ; aucune texture | celui des rendus validés | **retenue** |

Une mèche = 32 octets (racine, milieu, pointe, normale, couleur, rayon, phase). Le shader de sommets développe une bande de 5 sommets face à la caméra. Aucun tampon de sommets par mèche, aucun travail CPU par mèche.

## 2. Maillage et mouvement

Pas de squelette : le rig de la v10 est une **fonction de la position au repos** (`pompli_v10_anim.deform`), évaluée dans le shader de sommets pour la peau, les mèches et le visage, avec une quinzaine de nombres par image (écrasement, penché, roulis, saut, pieds, bras). Bras : rotation rigide à l'épaule ; la racine est fondue sur le corps à la pose de repos seulement (`melt` à la cuisson), pas recalculée à chaque pose. Visage : bouches en formes clés (13, deux actives au plus en pratique), yeux (clignement, courbe, inclinaison, taille) calculés au sommet.

CPU (`core/src/pompli.rs`) : courbes des clips portées en Rust, trois ressorts `ELASTIC` de la v10 (pas 1/480 s, soit 8 pas par image à 60 i/s, 9 canaux), pas, matrices des bras. Aucune allocation par image.

**Pas** : chaque pied en appui garde une ancre dans le monde ; son décalage dans le corps est recalculé depuis l'ancre, donc il ne glisse ni en ligne droite ni en virage. La phase avance de `distance / longueur de cycle`, jamais avec le temps. L'appui occupe une part `d` du cycle qui diminue avec la vitesse (vol entre les appuis), ce qui garde une cadence plausible malgré des jambes très courtes.

**Saut** : la physique est celle de `player.rs` (non modifiée). Pompli n'en lit que `airborne()` et la position : accélération verticale vers les ressorts, bras levés en vol, écrasement à la réception selon la vitesse de chute.

## 3. Niveaux de détail, sans saut

Les mèches sont mélangées au hasard à la cuisson. À la distance `r`, on dessine les `n(r)` premières, `n` continu : `n = N · clamp((r0 / r)^1,3 ; 0,12 ; 1)` avec `r0` = 3,2 m. La largeur est multipliée par `sqrt(N / n)` (couverture constante). Les 12 % dernières mèches du préfixe s'amincissent jusqu'à zéro : aucune n'apparaît d'un coup. La peau a la même teinte que les mèches, donc leur raréfaction ne change pas la couleur. Peau et dômes des yeux : niveau continu (§5 bis).

## 4. Lumière intérieure et halo

Formule v9 par sommet, rien par pixel pour elle. Le soleil, son ombre, le ciel et les lampes sont calculés par pixel visible, comme pour les autres personnages, sur la moitié de l'albédo (sinon le poil blanc sature). Halo : un quad additif derrière le corps, gaussienne par pixel, sans écriture de profondeur. Lueur au sol : un quad additif. Ombre de contact : un quad multiplicatif, qui rétrécit et pâlit avec la hauteur. **Aucun flou plein écran** (bloom écarté : passe par pixel sur tout l'écran pour un seul personnage).

## 5. Coût par image (compté à la cuisson ; rien n'est mesuré sur iPhone)

| poste | avant (héros provisoire) | Pompli à 3,2 m ou moins | Pompli à 6 m |
|---|---|---|---|
| triangles | 48 182 (12 001 au-delà d'environ 3,7 m) | 78 823 | 41 932 |
| sommets transformés | jusqu'à 74 000 | environ 123 000 (22 024 mèches × 5) | environ 62 000 |
| CPU (VPS ARM) | pose d'un squelette | 1,7 µs | idem |
| pixels | < 5 % de l'écran | idem, plus halo et lueur au sol | moins |
| mémoire GPU | héros dans `characters.nchr` | + 0,98 Mo | idem |

Avant les allègements (§5 bis), Pompli coûtait **plus** que le provisoire, surtout au loin (42 000 contre 12 000 triangles). Le provisoire reste chargé (même fichier que les habitants) mais n'est plus posé ni dessiné. Premier levier après mesure : `r0` et le plancher de `level()`.

Variantes écartées aussi : déformation en compute (une seule passe de géométrie) ; simulation par mèche (CPU et mémoire sans gain visible à cette taille) ; transparence pour les pointes (tri et surdessin).

## 5 bis. Allègements (écrits avant le code)

1. **Peau et dômes des yeux, niveau continu.** À la cuisson, contraction de demi-arêtes (erreur quadrique, sans retourner de face, point ôté à 0,8 mm au plus, teinte et rougeur à 6/255 au plus) : chaque sommet reçoit la cible sur laquelle il se replie (16 bits dans `info.zw`, déjà vides). Le shader mélange sommet et cible par `m(d)`, continu ; à `m = 1` on dessine l'index réduit, qui donne les mêmes triangles (les autres sont dégénérés). Coût : une lecture de sommet de plus par sommet, seulement quand `m > 0` ; index réduit dans le fichier. `m` commence là où l'écart maximal entre les deux maillages passe sous 0,5 pixel (iPhone 13, champ 52°), et vaut 1 à 1,5 fois cette distance (2,9 m et 4,4 m, écart de 0,8 mm : la caméra qui suit est à 4,6 m ou plus). Écartés : bascule sèche (saut), fondu tramé entre deux maillages (les deux sont payés).
2. **Accessoires cachés non envoyés.** Sueur, étoiles, « Z », chevrons, yeux fermés par les chevrons : index rangés par groupe, plages choisies sur le CPU par les conditions exactes du shader. O(1) par image.
3. **Visage non envoyé vu de dos** : quand l'œil de la caméra est derrière la tête au-delà d'un seuil vérifié par rendus (aucun pixel différent).
4. **Habitant provisoire du héros** : ses maillages ne sont pas chargés quand Pompli l'est.

Écartés, mesurés ou jugés : élimination des faces arrière de la peau (132 pixels différents sur 135 vues, gain non mesurable sans iPhone) ; mèches tournées à l'opposé de l'œil (des pointes restent visibles par-delà la silhouette : 13 % de mèches ôtées coûtent encore des pixels) ; mèches à 1 triangle au loin (perd la courbure et le dégradé) ; CPU de Pompli (1,7 µs).

### Résultat (compté ; rien n'est mesuré sur iPhone)

| poste | avant | après |
|---|---|---|
| triangles de près, de face, au repos | 78 823 | 77 988 (76 228 vu de dos) |
| triangles à 6 m, de face | 41 932 | 32 855 (31 751 vu de dos) |
| dont peau à 6 m | 10 156 (5084 sommets) | 2570 (1291 sommets) |
| héros provisoire en mémoire (géométrie) | 2,54 Mo | 0 (os et clips gardés) |
| `pompli.npom` | 984 576 octets | 1 002 336 octets |
| CPU | 1,7 µs | inchangé à la mesure près |

Rendus comparés (`scripts/check_pompli_lod.py`, shaders de l'aperçu, 1170 px, pas le Metal) : accessoires et visage de dos non envoyés, **0 pixel différent**. Le niveau continu **n'est pas identique au pixel** : sur les pixels du héros, à 4,6 m 1,37 % s'écartent de plus de 4/255 (0,13 % de plus de 24/255), à 6 m 1,47 % (0,16 %). Repère, maillage complet et caméra reculée de 1 mm : 3,48 % à 4,6 m, 2,16 % à 6 m ; l'écart moyen à 6 m dépasse un peu ce repère (0,65 contre 0,57/255). Le gain de chauffe n'est pas mesuré.

## 6. Vérifier

```
python3 scripts/cook_pompli.py
cd core && cargo test --release --test pompli
cargo run --release --example pompli_poses -- poses.bin
xvfb-run -a python scripts/check_pompli_lod.py poses.bin
xvfb-run -a python scripts/preview_pompli.py poses.bin vues attente --az=0
```

L'aperçu traduit en GLSL le code de sommets de `Scene.metal` (mêmes formules, même fichier cuit). La lumière de scène et la courbe de ton y sont approchées. **Swift et Metal : non compilés.**

## 7. Écarts connus avec les rendus validés

- Poil : 22 000 mèches plates au lieu de 95 000 ; plus rêche, sans ombrage entre mèches ni reflet de fibre ; bords en aiguilles.
- Sous les pieds, le poil est court et la peau lisse se voit, avec quelques éclats au ras du sol.
- Racine des bras : par moments posée sur le corps plutôt que fondue (bras très levés).
- Pas de flou de halo (bloom) ; pas de velours dédié autour du visage (2 200 poils courts).
- Marche et course : les appuis ne glissent pas, mais l'appui est court (jambes très courtes) et les deux pieds se lisent mal de face comme de côté.
- Au repos, il réagit seul (curiosité, joie, gêne, rire, fierté, sommeil après 45 s) ; effort contre un mur, surprise après une grosse chute.
- Peur et tristesse sont prêtes mais rien ne les déclenche encore.
- Largeur avec les bras environ 0,75 m pour un rayon de collision de 0,28 m (`village.rs`) : les bras peuvent entrer dans un mur.

## 8. Rapprochement de la v10 (écrit avant le code, 26/12)

Constat : la caméra qui suit est à 4,6 m ou plus, donc `level()` ne garde que 62 % des mèches (élargies de 1,27) et une mèche fait environ 1 pixel : c'est le poil « rêche et clairsemé ». Aucune mèche ni aucun sommet n'est ajouté (le téléphone chauffe).

| écart | algorithme | coût ajouté par image | écarté |
|---|---|---|---|
| poil | mèche 1,3 fois plus large, pointe moins en aiguille (effilement 0,9 à 0,65) ; normale latérale 0,35 à 0,12 ; écart de teinte et de lumière entre mèches réduit de moitié | pixels de mèches seulement ; 0 sommet | plus de mèches (sommets), coques (surdessin), alpha-to-coverage (coupe l'élimination des faces cachées) |
| halo de jour | le même quad passe d'additif à « par-dessus » prémultiplié : il teinte un ciel clair au lieu de s'y saturer | 0 (même quad, même gaussienne) | bloom (passe plein écran) |
| lumière | cœur plus chaud et plus contrasté, part de la scène 0,34 à 0,28 | 0 | monter l'intensité seule (brûle) |
| bras | ombre de contact sur le corps et dessous du bras assombris à la cuisson ; lumière du bras 1,45 à 1,2 | 0 | ombres portées |
| jambes | entrejambe assombri à la cuisson ; mèches raccourcies au ras du sol | 0 | semelles en plus |
| pas | une ombre de contact par pied (2 quads d'environ 0,2 m de rayon) qui pâlit quand le pied se lève ; levée 0,070 à 0,095 | 8 sommets, 2 petits quads mélangés | allonger l'appui (glissement) |

Niveaux de détail inchangés : `n(r)` reste continu.

### Résultat (compté ou rendu par l'aperçu GLSL, pas le Metal ; rien n'est mesuré sur iPhone)

Réglages retenus après rendus, là où ils s'écartent du tableau : largeur de mèche × 1,45 (0,0029), bras au repos 37° (au lieu de 30), halo en « par-dessus » fondu sur les 30 premiers cm au-dessus du sol, ombre de contact du corps 0,44.

| poste | avant | après |
|---|---|---|
| triangles de près, de face | 77 988 | 77 992 (+4 : deux ombres de pied) |
| triangles à 4,6 m (calculé) | environ 44 900 | environ 45 000 (+80, dont peau lointaine +76) |
| pixels couverts par le héros, 4,6 m, hauteur 1170 px | 29 358 | 29 967 (+2,1 %) |
| idem à 2,2 m | 132 846 | 135 540 (+2,0 %) |
| `pompli.npom` | 1 002 336 octets | 1 002 800 octets |

Le halo garde le même quad. Les ombres de pied ajoutent environ 3 000 pixels mélangés à 4,6 m (estimation géométrique). Surdessin et temps GPU : non mesurés. `check_pompli_lod.py` : accessoires et dos 0 pixel différent ; niveau continu à 4,6 m : 1,44 % des pixels à plus de 4/255.

Écarts restants vus sur la planche : poil encore plus grenu que la référence, flancs et dos plus gris et moins lumineux, halo faible sur ciel clair et posé derrière lui plutôt que dans le poil, deux pieds encore peu lisibles de profil et en course. Relecture par un agent tiers : non faite.

## 9. Seconde passe (écrit avant le code, 26/12)

| point | algorithme | coût ajouté |
|---|---|---|
| ombres ivoire | `pompli_ivory` par pixel visible du héros : la lumière de scène est ramenée vers l'ivoire à luminance égale, plus un appoint chaud du côté opposé au soleil (nul face au soleil) | environ 10 opérations par pixel du héros, aucune lecture de texture |
| brins moins contrastés, bord en nuage | cuisson : couleur de mèche ramenée vers le dégradé ; sommet : moins d'écart racine/pointe, pointes du contour couchées vers la peau (ne l'élargit pas) | quelques opérations par sommet de mèche |
| lumière à travers le poil | contre-jour par sommet sur les pointes du contour ; halo de fond réduit dehors | idem ; même quad |
| racine des bras | cuisson : même teinte et normale fondue vers celle du corps à l'épaule, ombre seulement loin de la racine | 0 |

Retour aux facteurs 0,34 (part de scène) et 0,72 (dehors), `arms[0].w` inchangé, bras au repos à 30° (pas d'élargissement).

### Résultat de la seconde passe (aperçu GLSL, pas le Metal ; fond de la référence v9)

Moyennes RVB sur les quatre vues (crâne et flancs : rectangles relatifs à la silhouette) :

| zone | référence v9 jour | 0.18.0 | après |
|---|---|---|---|
| crâne | 240,222,200 | 213,190,177 | 230,211,189 |
| flanc gauche | 212,187,164 | 207,178,155 | 221,199,175 |
| flanc droit | 213,187,164 | 184,161,145 | 207,186,162 |
| bas | 220,193,164 | 204,177,152 | 217,193,167 |
| contour | 199,185,171 | 219,190,169 | 229,210,186 |
| grain (écart-type passe-haut) | 4,8 | 7,1 | 4,8 |

Au « crépuscule » (inventé par l'aperçu) : flanc gauche 196,163,136 / 175,149,125 / 192,172,148 ; le vert y reste trop haut (moins rosé). Pixels quasi blancs de jour : 0,0 % (référence 0,3 %). Largeur × hauteur dessinée à 420 px : 331×307 avant, 328×299 après (référence 350×317).

`arms[0].w`, la part de scène 0,34 et le facteur dehors 0,72 sont ceux de la 0.18.0 ; bras au repos revenus à 30°. Halo de fond de jour : force 0,30 (0,75 à la première passe).

Restent : poil court et lisse, sans longues mèches libres ni ombrage entre brins (aspect feutre) ; lueur centrale plus faible ; bras encore lisibles comme pièces à part ; ombre au sol trop claire. Pas, coût GPU et chauffe : non mesurés. Relecture par un agent tiers : non faite.

## 10. Fourrure en nuage : comparaison (écrit avant le code, 26/12)

Constat (mesuré sur `pompli.npom`) : longueur médiane d'une mèche 16 mm pour 481 mm de haut (3 %), la référence montre 6 à 10 % ; au contour, le shader couche en plus les pointes vers la peau. Tout est opaque, à bord net.

Alpha-to-coverage écarté : avec MetalFX temporel (iPhone 13) la scène n'a qu'**un** échantillon (`Renderer.swift`), ce serait un test alpha dur.

`N` = 22 024 mèches, `n(r)` = préfixe dessiné à la distance r (continu, inchangé).

| technique | algorithme | coût par image (estimé) |
|---|---|---|
| A. mèches plus longues | mêmes mèches ; longueur × jusqu'à 1,7, plus de couchage au contour | 0 triangle, 0 sommet ; un peu plus de pixels opaques |
| B. coques | 12 peaux décalées le long de la normale, `discard` par bruit de cellule 3D | +12 × 10 156 = 122 k triangles, +60 k sommets ; environ 12 fragments par pixel du héros, sans élimination des faces cachées |
| C. deux couches | A, puis les `n/k` premières mèches **redessinées** en touffes translucides : ruban plus long et plus large, 2 à 3 fibres tracées par l'alpha (`fract` en travers), « par-dessus » prémultiplié, test de profondeur sans écriture, sans tri (teintes voisines) ; contre-jour ajouté au bord | +3 `n/k` triangles, +5 `n/k` sommets ; fragments mélangés : à mesurer ; 0 octet (même tampon) ; O(n) sommets, rien sur le CPU |

Jugées sur images par l'aperçu GLSL (pas le Metal). Risque propre à C : sans vecteur de mouvement, MetalFX peut traîner sur les touffes (non mesurable ici).

### Résultat (aperçu GLSL, pas le Metal ; rien n'est mesuré sur iPhone ; Metal et Swift non compilés)

Retenu : C. Longueurs, mèches groupées et bouclées, teintes par touffe à la cuisson ; voile = la moitié du préfixe redessinée après ciel et eau. B écartée (visage enfoui, 1,9 M fragments à 1000 px). A seule : aiguilles.

| face, au repos | passe 2 | après |
|---|---|---|
| triangles de près | ~78 000 | ~111 000 (+33 036) |
| triangles à 4,6 m (calculé) | ~45 000 | ~65 600 (+20 600) |
| pixels couverts, 4,6 m, 1170 px | 29 151 | 29 539, plus 40 640 fragments mélangés |
| idem 2,2 m | 131 638 | 133 774, plus 223 363 fragments mélangés |

Chaque fragment du voile repasse tout l'éclairage (`pompli_surface`, ombre comprise) : environ 2,4 fois (4,6 m) à 2,7 fois (2,2 m) plus de pixels ombrés pour le héros. **Sur un téléphone qui chauffe, c'est cher pour le gain obtenu.** Premier levier si on le garde : éclairer le voile au sommet.

Jugement à l'image (un rendu à la fois, sans référence) : nuage 5/10 pour la référence, 4 pour la 0.18.0, 4,5 après. L'objectif n'est **pas atteint** : toujours feutré ou paille, liseré de lumière faible, dessous des pieds lisse.

Ce qu'il faudrait : un essai à 81 830 mèches (245 490 triangles de poil, fichier 2,9 Mo) reste feutré, donc la densité seule ne suffit pas. Pistes **non essayées, coût non mesuré** : ombre des mèches entre elles, lumière transmise vue du soleil, mèches plus fines avec plusieurs échantillons (absents avec MetalFX temporel).

Relevé à la relecture : le halo de la passe 2 était dessiné avant le ciel, qui le recouvrait ; il passe après (`Renderer.swift`). Le code de cette section n'a pas été relu par un tiers.

`check_pompli_lod.py` (sans le voile) : niveau continu à 4,6 m, 1,43 % des pixels à plus de 4/255 ; à 6 m, 1,49 %.

## 11. Trois pistes restantes (écrit avant le code, 26/12)

### Aperçu GLSL contre rendu Metal (0.18.0, artefact `engine` du run 51895862079, `render/pompli`)

Même forme, visage et proportions. Lumière et teinte **non fidèles** : RVB crâne / flanc gauche / flanc droit, Metal 247,207,169 / 213,177,144 / 215,179,148 ; aperçu 227,193,164 / 205,172,146 / 184,155,133 ; référence v9 238,219,194 / 208,184,163 / 203,181,163. Le Metal est plus chaud et plus clair, crâne brûlé (grain 1,0 contre 3,1), flanc droit bien moins ombré, sans halo visible ; l'aperçu a un poil plus piquant. Décor, caméra et taille du héros diffèrent aussi (MSAA dans les deux cas, pas MetalFX). L'aperçu juge donc la **forme** du poil, pas la couleur ni la lueur finales.

### Algorithmes et coûts (N = 22 024 mèches de 3 triangles ; base = §10, voile compris)

| piste | algorithme | coût ajouté par image (estimé) |
|---|---|---|
| 1. ombre entre mèches | carte de profondeur 384² du héros vue du soleil (peau + mèches opaques, sans pixel shader) ; au sommet, 4 lectures, T = exp(-80 · épaisseur en m) ; T ne multiplie que le soleil | +1 passe : ~76 k triangles, ~170 k sommets, 0,1 à 0,3 M fragments de profondeur ; 4 lectures × ~165 k sommets ; 295 Ko ; 0 pixel ombré de plus ; O(sommets) |
| 2. lumière transmise | même carte ; au sommet, lueur = albédo · soleil · exp(-35 · épaisseur) · (0,35 + 0,65 · max(0, -V·L)⁴) · bord | la passe de 1 (partagée) + environ 10 opérations par sommet ; 0 pixel de plus |
| 3a. lissées | ruban de 9 sommets (7 triangles) au lieu de 5 | triangles de poil × 2,33 ; sommets × 1,8 ; O(N) |
| 3b. fines | 3 N mèches, largeur × 0,45 | triangles × 3, sommets × 3, +1,8 Mo ; plus de pixels de bord |
| 3c. fines et lissées | 3a + 3b | triangles × 7 (~460 k au lieu de 66 k) |

Écartés : cartes d'opacité profondes (plusieurs passes ou cibles) ; ombre par pixel (lectures multipliées par le surdessin) ; mèches transparentes triées (tri par image). Limite de 3 : MetalFX temporel n'a qu'un échantillon par pixel ; à l'arrêt son accumulation approche le suréchantillonnage de l'aperçu (4×), en mouvement non.

### Résultat (aperçu GLSL, `scripts/try_fur.py` ; aucun code Metal ni Swift changé ; rien mesuré sur iPhone)

Vue de face, 1000 px, fond et sol de la référence v9. Base = §10 (442d5be). Triangles estimés avec ~12 k de peau et visage.

| essai | triangles | pixels couverts + fragments du voile | pixels changés (> 8/255) | à l'œil |
|---|---|---|---|---|
| base | 111 k | 421 k + 696 k | - | feutre |
| 1. ombre (exp -250/m) | 111 k + passe ~76 k | inchangés | 8 % à -80/m | plus de relief et de brins, un peu sale |
| 2. transmise (gain 3) | 111 k + même passe | inchangés | 2 % au gain 1 | liseré plus chaud, surtout de dos ; intérieur inchangé |
| 3a. lissées | ~243 k | 424 k + 817 k | 7 % | indiscernable |
| 3b. fines ×3 | ~309 k | 429 k + 793 k | 13 % | contour plus fin, brins en pointillés |
| 3c. fines et lissées | ~706 k | 433 k + 946 k | 14 % | comme 3b |
| tout (ombre -150/m, gain 3) | ~706 k + passe ~470 k | 433 k + 946 k | non comparé à la base | le plus proche, loin de la référence |

Notes d'un modèle de vision, image seule (bruitées, ± 1 ; pas comparables à celles du §10) : référence 7, base 5,5, ombre 6, transmise 6, fines-lissées 6. **Aucune piste n'approche la référence.** Rien n'est porté dans le moteur. 3b est émulée par des jumelles décalées des mèches cuites, pas par une nouvelle cuisson ; son rendu en mouvement sous MetalFX n'est pas jugé.

### Options restantes (coûts estimés, non mesurés)

| option | gain attendu | coût estimé |
|---|---|---|
| garder le rendu actuel, ou retirer le voile (0.18.0 : note 4 contre 4,5 au §10) | aucun / légère perte | 0 / environ 2,4 à 2,7 fois moins de pixels ombrés pour le héros |
| porter 1 + 2 (sans le voile, ou voile éclairé au sommet) | faible : relief et liseré | 0,5 à 1,5 ms GPU |
| halo dans le poil en espace écran (flou du contour, demi-résolution) | liseré lumineux de la référence, pas les brins | 0,5 à 1 ms |
| imposteur précalculé au lancer de rayons (atlas angles × poses) | proche de la référence à pose fixe | très peu de GPU ; dizaines à centaines de Mo ; animations et lumière de scène fortement limitées |
