# Pompli v6 : forme, fourrure et technique proposée pour le moteur

Scripts : `pompli_v6_shape.py` (forme), `pompli_v6.py` (poil, rendus, vent, aperçu), `pompli_v6_boards.py` (planches). Rien n'est modifié dans `engine/`, rien n'est mesuré sur un iPhone.

## Ce qui fait la mignonnerie (parti pris)

- Une seule masse ronde, un peu plus large que haute, lourde en bas : pas de tête séparée.
- Deux appuis très courts, simples creux dans la masse : il se tient debout sans « pieds ».
- Petits yeux brillants, écartés, sous la mi-hauteur : grand front, visage de bébé.
- Joues à peine teintées dans le poil, pas de bouche, aucun accessoire.
- Contour flou et aérien, mais forme lisible en petit.

## Pourquoi les versions précédentes ont été refusées

v1 lisait comme un chat ; v3 n'avait pas le petit bonhomme debout ; v4 avait des poils trop longs et un blanc trop terne ; v5 avait des pattes posées sous le corps comme deux pièces, un corps trop petit pour elles et un poil trop court et trop sage.

## Forme

Un champ de distance unique (super-œuf posé au sol, moins une arche douce) maillé en une surface fermée. Il n'y a pas de patte à raccorder : densité, longueur, couleur et direction du poil sont des champs continus sur cette surface.

## Technique temps réel proposée

**Géométrie.** Corps décimé à environ 5 000 triangles, plus 22 811 mèches en rubans : 3 points (racine, milieu, pointe), 5 sommets, 3 triangles, largeur 1,4 mm à la racine, pointe fermée. 68 433 triangles de poil, 73 433 avec le corps (yeux à part : 3 424 dans l'aperçu, à réduire sous 500), environ 114 000 sommets de poil.

**Données par mèche** (tampon statique, instancié, ordre de grandeur 24 octets) : position racine, normale compactée, vecteurs vers le milieu et la pointe en demi-flottants, teinte, phase. Le ruban est élargi dans le vertex shader par `normalize(cross(tangente, vue))`. Aucune texture, aucune transparence : tout est opaque, avec test de profondeur.

**Ordre de dessin.** Yeux puis corps puis mèches, triées une fois de l'extérieur vers l'intérieur par secteur pour limiter le sur-dessin. Prévoir le MSAA 4x (natif et peu coûteux sur GPU à tuiles) avec alpha-to-coverage pour amincir les pointes sans crénelage.

**Vent.** Dans le vertex shader, racines fixes, déplacement proportionnel à `t^1,7` et à la longueur : rafale qui traverse le corps (`sin(wt - k·p)`), frémissement à 3w et 5w déphasé par mèche, puis remise à la longueur du segment pour que le poil pivote sans s'étirer ni se coucher.

**Saut.** Un seul ressort amorti pour tout le corps (environ 3,2 Hz, amortissement 0,22), calculé sur CPU à partir de l'accélération du corps ; le décalage est envoyé en uniforme et appliqué avec `t^1,6`, borné à 60 % de la longueur. Les amplitudes des vidéos viennent du script, à régler dans le moteur.

**Ombrage** (par sommet) : lumière enveloppante sur la normale de la racine, ciel du dessus, léger assombrissement à la racine, lumière traversante `(1 - N·V)² · f(N·contre-jour) · t` sur les pointes du contour. Teintes chaudes et blanches, jamais grises ni vertes. Ombre de contact au sol à part.

**LOD.** Réduire le nombre de mèches et les élargir avec la distance, sans changement brusque (fondu par largeur).

## Écarts connus avec le concept

Le concept compte environ 92 000 poils courbes à 7 points, éclairés par tracé de chemins (ombrage propre et diffusion entre poils). L'aperçu a quatre fois moins de mèches, 3 points, pas d'ombrage propre : poil plus rêche et plus plat, mèches lisibles une à une, moins de douceur au contour. À essayer dans le moteur avant tout jugement : MSAA, mèches plus nombreuses et plus fines (budget GPU à mesurer), occlusion précalculée par mèche.

## Non fait

Pas de rig, pas d'export, pas d'ombre propre de la fourrure en temps réel, aucune mesure de coût ni de chauffe.


---

# Pompli v7 (24-25/12) : œuf, bras, bouche, lumière intérieure

Scripts : `pompli_v7_shape.py` (forme, bras, bouches), `pompli_v7.py` (poil, lumière, rendus Cycles), `pompli_v7_anim.py` (os, formes clés, clips), `pompli_v7_phone.py` (aperçu temps réel), `pompli_v7_boards.py`, `pompli_v7_video.py`. Rien dans `engine/`, rien mesuré sur un iPhone. Ce qui suit est une proposition pour le moteur.

## Forme
Même champ de distance que la Boule v6 : largeur 0,410 m, hauteur 0,482 m (v6 : 0,403 × 0,409). Yeux à 0,205 m sous le sommet, comme en v6, donc à 57 % de la hauteur au lieu de 50 %. Pattes : la même surface que le corps.

## Os et poids (aucune texture de poids : ce sont des fonctions de la position au repos)
| os | poids | mouvement |
|---|---|---|
| `root` | 1 | saut (`hop`), roulis (`roll`) |
| `top` | (z/H)², borné | penché avant et côté (`lean_x`, `lean_y`) |
| `foot_l`, `foot_r` | smooth((0,145−z)/0,135) · smooth((∓x+0,012)/0,065) | pas (dy, dz) |
| `arm_l`, `arm_r` | rigide, une articulation à l'épaule (±0,200 ; 0 ; 0,213) | écart, avancée, rotation autour de l'axe |

Repos des bras : écart 27°, avancée 18°. Longueurs : 0,086 / 0,102 / 0,118 m (variantes 2 / 1 / 3).

**Étirement et écrasement** (`sq`, 0,72 à 1,22) : `z' = z·sq`, `xy' = xy · sq^-0,5 · (1 + 0,45·(1−sq)·(sin(π·z/H) − 0,66))`. Le volume est à peu près conservé (le second facteur fait gonfler le milieu à l'écrasement). Les yeux, la bouche, le centre lumineux et les racines des mèches passent par la même fonction.

## Formes clés
- Bouche : un seul patch 25 × 6 (lèvres) plus la langue, 9 formes mélangées par poids : `sourire, rieuse, chaton, o, grand, triste, dodo, effort, joie`, drapées sur la face.
- Yeux : `blink` (aplatit à 14 %), `lid_curve` (arc heureux > 0, triste ou endormi < 0), `eye_size` (surprise 1,2). Reflets cachés au-delà de blink 0,45.

## Lumière intérieure
Par sommet, sans source de lumière ni rebond. `c` = (0 ; 0 ; 0,285) m, déformé avec le corps ; `r = X − c` ; `V` vers la caméra :

    b²   = |r|² − (r·V)²                      (distance du rayon de vue au centre)
    core = exp(−b²/0,155²)        fall = exp(−|r|²/0,30²)
    E    = I · (0,12 + 0,58·core + 0,32·fall) · (0,80 + 0,55·t)      t : 0 racine, 1 pointe
    teinte = mix(bord (1 ; 0,915 ; 0,93), cœur (1 ; 0,82 ; 0,54), core)
    couleur = albédo · (lumière de la scène + E·teinte)

`I` = force de la variante (0,60 / 0,74 / 0,50), ×1,62 au crépuscule. Coût par sommet : 2 `exp`, 1 `mix`, une vingtaine d'opérations flottantes ; rien par pixel.

Autour du personnage (crépuscule), trois éléments peu coûteux : un quad additif derrière lui (`0,40·exp(−(b/0,245)²)`, orangé), une tache chaude au sol, un flou quart de résolution des zones claires (bloom ; il coûte par pixel et peut être coupé). Ombre de contact : un décalque, qui s'efface quand il saute.

| état | intensité | hauteur du centre | taille | teinte du cœur | pulsation (profondeur, Hz) |
|---|---|---|---|---|---|
| calme | 1,00 | 0 | 1,00 | chaude | 6 %, 0,33 |
| joie | 1,08 | +12 mm | 1,10 | dorée | 12 %, 2 |
| surprise | 1,08 | +25 mm | 1,18 | blanche | aucune |
| triste | 0,55 | −50 mm | 0,85 | bleutée | 5 %, 0,2 |
| sommeil | 0,45 | −30 mm | 0,95 | ambrée | 28 %, 0,22 |
| effort | 1,08 | −12 mm | 0,80 | orangée | 14 %, 5 |

## Poil, vent, inertie
Mèches couchées : direction = 0,95 · tangente d'un flux (vers le bas, loin du visage, avec un tour autour du corps) + 0,31 · normale + 0,23 · hasard par touffe + 0,10 · tourbillon. Longueur 52 mm (v6 : 64).

Vent dans le vertex shader, racines fixes : `décalage = vent · (0,55 + 0,45·sin(2πt/2 − 0,55·k·p)) · L · u^1,6`, avec k = (26 ; 9 ; 11), `u` de 0 à 1 le long de la mèche, plus un frémissement à 2,5 Hz déphasé par mèche, puis remise à la longueur du segment. Saut : un ressort amorti (3,2 Hz, amortissement 0,22) sur CPU, envoyé en uniforme.

## Triangles (aperçu `iphone`)
Corps 5 000, peau des bras 920, 21 000 mèches du corps et 2 400 des bras (70 200), yeux 576, bouche 480 : **77 176**.

## Clips (24 i/s)
`attente` 3 s, `marche` 1,8 s (cycle 0,9), `course` 1 s (cycle 0,5), `saut` 2,25 s, `joie` 1,25 s, `surprise` 1,7 s, `triste` 2,4 s, `sommeil` 3 s, `effort` 1,5 s, `bras` 4,25 s, `lumiere` 6 s, `bouches` 3,8 s. Les courbes sont dans `pompli_v7_anim.py`. Les clips attente, marche et course bouclent ; les autres sont des démonstrations à découper.

## Écarts connus
L'aperçu n'a ni ombrage entre poils, ni reflet de fibre, ni diffusion : poil plus plat et plus rêche que la référence. Les halos et le bloom ne sont pas reproduits dans l'aperçu. Le velours autour des yeux et de la bouche (14 000 poils courts en référence) n'existe pas en temps réel : prévoir une variation de couleur ou de longueur dans la peau.

## Pompli v8 (25/12) : retour sur la v7

Fichiers : `pompli_v8.py` (rendu), `pompli_v8_shape.py` (forme), `pompli_v8_anim.py` (rig, élasticité, réactions, clips), `pompli_v8_phone.py` (aperçu), `pompli_v8_boards.py`, `pompli_v8_video.py`. Rendus : `02-art/rendus/pompli-v8/` sur le Drive.

### Ce qui change
- **Jambes** : œuf coupé par le sol là où il est encore large, section carrée arrondie vers le bas (`square` 0,4, `sole_square` 0,55, congé `sole` 15 mm). Deux semelles d'environ 11 × 28 cm (à l'échelle du modèle).
- **Bras** : pilule de rayon constant 32 mm, longueur 140 mm, une seule épaule. Variante 1 : demi-épaisseur 0,58 côté corps et 0,80 dehors ; variante 2 : ronde (1,0 / 1,0). C'est la seule différence.
- **Lumière** : boule au centre (0 ; 0 ; 0,338), profil `exp(−(b/0,110)⁴)`, cœur plus pâle (`exp(−(b/0,048)²)`), contour translucide (ci-dessous), lumière de face réduite, halo et flaque au sol renforcés.
- **Poil** : longueur et teinte variées par touffe (`len_var` 0,27, `hue_var` 0,045, ondes `patch` 0,20), dégradé de 0,73 (bas, un peu chaud) à 0,975 (haut).
- **Bouche** : « sourire » au repos, 13 formes. Yeux : clignement, courbe, inclinaison, regard, taille, asymétrie, chevrons « > < » (effort, maillage séparé). Goutte de sueur (effort). Rose des joues variable.

### Lumière, formule par sommet (remplace la v7)
`b` distance du centre au rayon de vue, `d` distance au centre, `N` normale de la peau (portée par chaque mèche), `V` vers la caméra :

    core = exp(−(b/0,110)⁴)        fall = exp(−(d/0,24)²)
    rim  = (1 − |N·V|)^2,2 · exp(−(d/0,25)⁴)
    E    = I · (0,02 + 0,84·core + 0,20·fall + 0,85·rim) · (0,80 + 0,55·t)
    teinte = mix(bord, cœur_émotion, core), puis mix vers (1 ; 0,66 ; 0,34) par min(2·rim, 1),
             puis vers (1 ; 0,90 ; 0,66) par 0,8·exp(−(b/0,048)²)

`I` = 0,98 (× 1,08 au crépuscule). L'exposant 4 coûte un `pow` de plus qu'en v7.

### Élasticité (paramètres moteur, `ELASTIC`)
Pas fixe 1/480 s, Euler semi-implicite, `x'' = ω²(cible − x) − 2ζω x' − gain·a_verticale`, `ω = 2π·f`, accélération du saut lissée sur 50 ms.

| ressort | f (Hz) | ζ | gain | effet |
|---|---|---|---|---|
| corps `sq` | 3,0 | 0,30 | 3,0 | écrasement / étirement, borné 0,72 à 1,22 |
| bras (angle « écart ») | 2,4 | 0,34 | 520 °/(m/s²) | retard, borné −22° à +62° |
| pointes du poil | 3,2 | 0,22 | 0,40 | décalage × u^1,6 |
| pose des bras | 4,2 | 0,62 | 0 | léger dépassement |

Volume : `largeur(z) = (1 + k·(cloche(z) − m)) / √(sq·(1 + k²·var))`, `k = 0,45·(1 − sq)`, `cloche = sin(πz/H)`, `m` et `var` moyenne et variance de la cloche pondérées par l'aire des sections (précalculées une fois). Volume calculé sur les sections : écart inférieur à 0,01 % de sq 0,72 à 1,22.

### Aperçu « iPhone »
77 376 triangles (corps 5 000, peau des bras 1 120, mèches 70 200, yeux 576, bouche 480). Écart avec la référence : poil plus rêche, sans ombrage entre mèches ni reflet de fibre, pas de halo ni de bloom, quasi-blanc 1,55 % de jour contre 0,14 %.

### Ce qui reste faible
- La lumière se lit mieux comme intérieure mais encore en partie comme une tache chaude sur le front.
- Semelles arrondies aux bords, moins « carrées » de trois quarts ; épaules un peu rapportées.
- Effort, curiosité, fierté et sommeil sont les réactions les moins nettes.
- Fine bande horizontale dans le ciel du décor de rendu.
- Course : les deux pieds se confondent (pas alternés dans les paramètres, peu lisibles à l'image).
- Variantes de bras 1 et 2 presque indiscernables à l'écran.
- Aperçu : rose des joues nettement plus pâle que la référence.

### Clips et coût
16 clips et planches dans `pompli-v8/animations/` (marche : levée de pied portée à 70 mm, roulis 0,105). Modal : 1,29 $ (registre 4,08 → 5,37 $).

## Pompli v9 (25/12) : retour sur la v8

Fichiers : `pompli_v9.py`, `pompli_v9_shape.py`, `pompli_v9_anim.py`, `pompli_v9_boards.py`, `pompli_v9_check.py` (silhouettes, largeurs, rebond, sans rendu), `pompli_v9_video.py`. Rendus : `02-art/rendus/pompli-v9/` sur le Drive. Une seule variante de bras (ronde). Le fichier `pompli_v9_phone.py` est une copie non revérifiée de l'aperçu v8.

### Forme : profil seul
Profondeur multipliée par `depth(z)` (linéaire puis lissée sur 5 cm) : z = 0 ; 0,045 ; 0,095 ; 0,145 ; 0,20 ; 0,27 ; 0,34 ; 0,41 ; 0,482 m, k = 0,828 ; 0,866 ; 0,898 ; 0,884 ; 0,860 ; 0,870 ; 0,910 ; 0,950 ; 0,970. La largeur de face n'est pas touchée (14 pixels d'écart sur 366 000, largeurs identiques à 0,1 mm).

| hauteur (mm) | 8 | 20 | 40 | 70 | 100 | 140 | 180 | 220 | 270 | 320 | 370 | 420 | 460 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| profil v8 (mm) | 332 | 344 | 354 | 364 | 375 | 377 | 378 | 376 | 364 | 338 | 294 | 232 | 145 |
| profil v9 (mm) | 279 | 292 | 305 | 322 | 334 | 334 | 328 | 325 | 317 | 302 | 272 | 218 | 138 |

### Bras
Rayon 29,5 mm (0,82 x à l'épaule), longueur 140 mm, ronds. Racine fondue : sur les 80 premiers mm, les points sont ramenés vers la peau du corps (second poids de peau dans le moteur). Même pelage que le corps (rayons, touffes, teinte, dégradé), 32 mm, couché dans l'axe sans vrille. Lumière des bras x 1,45.

### Lumière (remplace la formule v8)
Centre (0 ; 0 ; 0,232). `rel' = rel * (1 ; 1 ; 1/1,45)`, `b'` distance au rayon de vue dans cet espace : `core = exp(-(b'/0,170)^2)`, `fall = exp(-(d/0,27)^2)`, `E = I (0,13 + 0,44 core + 0,20 fall + 0,70 rim)`, `I` = 1,13, cœur pâle `0,22 exp(-(b/0,150)^2)`, bord chaud (1 ; 0,80 ; 0,62), cœur (1 ; 0,68 ; 0,32). Poils courts du visage : lumière x (1 - 0,30 poids_visage).

### Poil
`stand` 0,375 (v8 0,31), `comb` 0,86 (0,95), `wild` 0,16 (0,21), `len_var` 0,23 (0,27), bas du dégradé 0,69 (0,73).

### Élasticité (moteur, `ELASTIC`)
| ressort | v7 | v8 (f, zeta, gain) | v9 |
|---|---|---|---|
| corps | aucun : clés | 3,0 ; 0,30 ; 3,0 | 3,4 ; 0,41 ; 2,2 |
| bras | aucun : clés | 2,4 ; 0,34 ; 520 (-22 à +62°) | 2,8 ; 0,46 ; 360 (-17 à +46°) |
| pointes | 3,2 ; 0,22 ; 2,8 (saut seul) | 3,2 ; 0,22 ; 0,40 | 3,3 ; 0,30 ; 0,33 |
| pose des bras | aucune | 4,2 ; 0,62 | 4,5 ; 0,70 |

Clés d'écrasement du saut (temps s, sq) :
- v7 : (0,30 1) (0,68 0,72) (0,82 1,22) (1,05 1,11) (1,25 1,02) (1,45 1,10) (1,58 0,72) (1,78 1,12) (2,00 0,95) (2,20 1)
- v8 : (0,30 1) (0,62 0,74) (0,76 1,18) (1,05 1,04) (1,40 1,08) (1,50 0,82) (1,66 1)
- v9 : (0,30 1) (0,62 0,745) (0,76 1,19) (1,05 1,06) (1,40 1,085) (1,50 0,80) (1,66 1,02) (1,80 1)

| mesure sur le saut | v7 | v8 | v9 |
|---|---|---|---|
| rebond après réception (sq - 1) | 0,12 | 0,104 | 0,076 |
| retour au calme (s) | 0,57 | 0,46 | 0,39 |

Sur cette mesure la v9 est sous la v7 aussi, pas entre les deux : les clés v7 rebondissaient plus que la v8, dont la mollesse venait des ressorts peu amortis.

### Réactions et course
Effort : corps plus écrasé avec poussée, bras et pieds plus engagés, 3 gouttes en éventail depuis la tempe, pointe vers la tête, avec reflet. Fierté : torse étiré et penché en arrière, bras en arrière, trois étoiles. Sommeil : affaissement, respiration ample, « Z » montants. Course : pieds alternés, roulis 0,095, vue presque de face.

## Pompli v10 (25/12) : moins « squishy »

Seul le mouvement change (`pompli_v10_anim.py`) ; forme, poil, lumière, couleurs, bras et jeu des réactions sont ceux de la v9. Autres fichiers : `pompli_v10.py`, `pompli_v10_video.py`, `pompli_v10_check.py`.

### Paramètres moteur (`ELASTIC`, pas 1/480 s, même équation qu'en v8)
| paramètre | v9 | v10 |
|---|---|---|
| squash | 1.0 | 0.45 |
| sq_min | 0.72 | 0.88 |
| sq_max | 1.22 | 1.09 |
| bulge | 0.45 | 0.2 |
| body | freq 3.4 ; zeta 0.41 ; gain 2.2 | freq 4.3 ; zeta 0.62 ; gain 0.8 |
| arms | freq 2.8 ; zeta 0.46 ; gain 360.0 ; lo -17.0 ; hi 46.0 | freq 3.7 ; zeta 0.66 ; gain 130.0 ; lo -7.0 ; hi 16.0 |
| tips | freq 3.3 ; zeta 0.3 ; gain 0.33 | freq 4.1 ; zeta 0.62 ; gain 0.14 |
| pose | freq 4.5 ; zeta 0.7 | freq 4.8 ; zeta 0.82 |

`squash` s'applique à chaque cible d'écrasement avant le ressort : `sq = 1 + (sq - 1) * 0,45`.
Cibles modifiées en plus : balancement du poil à la marche 0,06 → 0,022 ; penché latéral à l'attente 0,004 → 0,002 ; rebonds de joie et de rire réduits ; tremblements d'effort et de peur amortis (constante 0,18 s) ; respiration de marche `sq = 1 + 0,022 cos(2w)` avant `squash`. Nouveau clip `depart-arret`.

### Mesures par clip (v9 → v10)
Hauteur et largeur : écart extrême dû au seul écrasement/étirement, en % du repos (sans penché, roulis ni pas). Stabilisation : la pose la plus déformée est tenue 1 s puis relâchée ; temps jusqu'à rester sous 0,5 % de hauteur et 3° de bras. Allers-retours : changements de signe au-delà de 0,5 %.

| clip | hauteur % v9 | v10 | largeur % v9 | v10 | stabilisation s v9 | v10 | allers-retours v9 | v10 |
|---|---|---|---|---|---|---|---|---|
| attente | -2.9 / +2.8 | -1.3 / +1.2 | -1.6 / +1.7 | -0.7 / +0.7 | 0.19 | 0.05 | 1 | 0 |
| marche | -1.2 / +0.6 | -1.3 / +1.1 | -0.4 / +0.7 | -0.6 / +0.7 | 0.06 | 0.05 | 0 | 0 |
| course | -7.1 / +6.2 | -2.2 / +1.7 | -3.3 / +4.5 | -0.9 / +1.2 | 0.23 | 0.07 | 1 | 0 |
| saut | -27.0 / +22.0 | -11.4 / +9.0 | -8.5 / +20.4 | -4.6 / +6.8 | 0.39 | 0.19 | 2 | 1 |
| elastique | -28.1 / +6.0 | -12.1 / +0.8 | -3.3 / +21.5 | -0.5 / +7.2 | 0.39 | 0.19 | 2 | 1 |
| joie | -8.7 / +11.1 | -1.9 / +2.3 | -5.2 / +5.6 | -1.3 / +1.0 | 0.35 | 0.12 | 2 | 0 |
| rire | -4.5 / 0.0 | -2.8 / 0.0 | +0.0 / +2.8 | +0.0 / +1.5 | 0.22 | 0.07 | 1 | 0 |
| surprise | -12.9 / +22.0 | -5.3 / +8.1 | -8.5 / +8.6 | -4.1 / +3.0 | 0.38 | 0.17 | 2 | 1 |
| triste | -9.7 / 0.0 | -4.3 / 0.0 | +0.0 / +6.3 | +0.0 / +2.4 | 0.34 | 0.08 | 2 | 0 |
| sommeil | -23.6 / -10.5 | -10.6 / -4.8 | +6.9 / +17.3 | +2.7 / +6.3 | 0.38 | 0.18 | 2 | 1 |
| effort | -24.7 / 0.0 | -10.4 / 0.0 | +0.0 / +18.2 | +0.0 / +6.1 | 0.38 | 0.18 | 2 | 1 |
| peur | -16.4 / 0.0 | -6.5 / 0.0 | +0.0 / +11.3 | +0.0 / +3.7 | 0.37 | 0.09 | 2 | 0 |
| curiosite | 0.0 / +4.7 | 0.0 / +2.0 | -2.6 / +0.0 | -1.1 / +0.0 | 0.22 | 0.07 | 1 | 0 |
| fierte | 0.0 / +18.2 | 0.0 / +7.7 | -7.5 / +0.0 | -4.0 / +0.0 | 0.38 | 0.17 | 2 | 1 |
| gene | -6.9 / 0.0 | -3.0 / 0.0 | +0.0 / +4.3 | +0.0 / +1.7 | 0.23 | 0.09 | 1 | 0 |
| depart-arret | -10.5 / +1.6 | -4.1 / +0.1 | -1.0 / +6.8 | -0.1 / +2.3 | 0.35 | 0.08 | 2 | 0 |
