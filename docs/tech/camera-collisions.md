# Collisions et caméra (branche `fix/camera-2`)

État au 25/12/2026. **Rien n'a été essayé sur iPhone. « Zéro traversée » et « zéro blocage » ne sont pas atteints** (9 traversées à la marche, 44 en saut, 1 position bloquée à la marche). Village : art avec `d08111a`, `origin/main` et `release/0.13` fusionnés.

## Fait
- Collisions à plusieurs niveaux (`core/src/walk.rs`, format `floors` v1), linteaux de porte, voxels de la géométrie construite hors des maisons (section `SOLV`).
- Caméra (`core/src/player.rs`, `sight.rs`) : distance tenue, vue découpée jusqu'au héros, bras et œil limités en vitesse.
- Héros effacé en trame de 0,8 à 0,35 m (`core/src/character.rs`).
- Cuisson (`scripts/cook_village.py`, scipy) : `LEVL`, `DIST` (4,9 Mo), `SOLV` (2,5 Mo), chargées en mémoire.

## Algorithme de la caméra
La première version a été écrite avant le code de la correction ; les longueurs ont ensuite été réglées avec le robot. Version finale :
1. Point visé à 1,15 m au-dessus des pieds, avec anticipation ; sa distance à la tête est limitée par un balayage.
2. Un balayage dans le champ de distance vers l'arrière (bras 4,6 à 5,6 m, 2,1 m dedans, borné à la pièce). Le bras n'est jamais plus court que : 1,02 m dehors, 0,81 m dans une pièce, 0,55 m dos à un meuble, 0,22 m à l'étage (distances à la tête).
3. Raccourcissement demi-vie 0,005 s, 15 m/s au plus ; allongement après 0,3 s libre et 0,15 m d'écart, demi-vie 0,35 s, 9 m/s au plus. L'œil ne tourne pas autour de la tête à plus de 21 m/s. Sous un plafond, l'inclinaison est réduite.
4. Vue gênée : `Uniforms.cut` porte le point visé ; le shader jette le village à moins de 0,5 m de l'œil, ou à moins de 0,6 m de l'axe œil-héros devant le héros.
Coût par pas : O(1) en balayages (2, 4 en marchant). Écartés : bras collé, trame par maison, plan proche avancé, recherche d'un angle libre (jusqu'à 30 balayages par pas, sauts).

## Découpe en fondu tramé (fix/camera-3)
Écrit avant le code.
1. CPU : `cut.w` devient une force de 0 à 1. La vue est **gênée** selon les mêmes seuils qu'avant. Hystérésis : une fois ouverte, elle reste tenue tant qu'un test plus large gêne (œil à moins de 0,4 m de la géométrie, axe à moins de 0,25 m), puis 0,25 s. La force monte en 0,15 s, redescend en 0,35 s ; 1 d'emblée après un saut de lieu.
2. Shader (village seul) : un fragment est jeté si `force × couverture > bruit`. Couverture : 1 à moins de 0,4 m de l'œil, 0 à 0,6 ; 1 à moins de 0,45 m de l'axe, 0 à 0,75 ; fondue de 0,6 à 0,35 m avant le héros. Bruit : gradient entrelacé fixe à l'écran, décalé de celui des niveaux de détail.
Coût. CPU : au plus une marche de plus (quelques lectures du champ), seulement pendant qu'une vue ouverte n'est plus gênée. GPU : découpe inactive, une comparaison ; active, deux racines, trois lissages et un bruit par fragment de village, sans texture. Le test de profondeur anticipé reste perdu tant que la force est positive (donc un peu plus longtemps qu'avant). Non mesuré sur iPhone.
Écartés : transparence par mélange (tri, profondeur), transparence par maison, bruit changeant à chaque image (scintille), disque à l'écran.

## Découpe ouverte à l'avance (fix/camera-4)
Écrit avant le code.
1. À la fin de chaque pas, garder la tête et le cap. Leur différence au pas suivant donne la vitesse `v` du héros et la vitesse de rotation `ω` de la caméra (commande du pouce et rotations automatiques confondues).
2. Si la vue n'est pas gênée maintenant, n'est pas déjà grande ouverte (ou que sa tenue finit à ce pas, sinon elle retomberait une image avant de se rouvrir) et que `v` ou `ω` n'est pas nulle : pour quelques horizons `τ` jusqu'à un peu plus que la durée d'ouverture, poser la tête en `tête + vτ`, tourner le bras de `ωτ` autour d'elle, et appliquer le même test de gêne (œil près de la géométrie, axe tête-œil). Au premier qui gêne, la vue s'ouvre comme si elle l'était : même rampe (0,15 s), même tenue (0,25 s), donc ni saut ni clignotement.
3. Après un saut de lieu (aucune vitesse connue) : règle inchangée, à revoir selon la mesure.
Coût par pas, CPU : au repos, ou vue déjà ouverte, ou déjà gênée : rien. Sinon au plus `K` marches dans le champ de distance (K = nombre d'horizons), sans allocation. GPU : rien de plus par fragment ; la découpe est active plus souvent (test de profondeur anticipé perdu plus longtemps), non mesuré sur iPhone.
Écartés : avancer une copie du joueur de N pas (N fois le coût du pas complet) ; raccourcir la rampe (ouverture brutale) ; élargir la marge (essayé : 709 → 541 seulement, découpe ouverte pour rien).

## Traversées et fentes (fix/camera-4)
1. Voxels échantillonnés à 3 cm au lieu de 6 (cuisson seule, même taille de fichier).
2. `landing` : en descente, si l'arrivée entre dans la géométrie ou tombe de plus de 4 cm, chercher une arrivée libre 0,2 à 0,4 m plus loin (au plus 64 essais, seulement à ces pas-là).
3. `walk` : un héros à peine dans une forme en sort par le plus court (`pushed`) avant de chercher loin.
4. Fentes (entre deux formes, où seul un saut fait entrer) : à l'atterrissage seulement, parcours des cases de 0,1 m libres (441 au plus, sans allocation). Si aucune ne mène à 1 m, le héros **marche** à 4 m/s vers la place ouverte la plus proche (0,9 m au plus), de préférence sans rien traverser. Jamais de téléportation.

## Reste à faire : état final de fix/camera-4, 0.15 fusionnée (25/12)
Mesuré sur le village reconstruit après la fusion (`7a5ec93`). **Ces nombres remplacent ceux de la section suivante**, mesurés avant la 0.15. Rien n'a été essayé sur iPhone.

- **Traversées** : 18 à la marche, 35 en saut (plafonds du test 6 / 23, dépassés et non relevés). À la marche : 8 sur la pièce #2765 en (12,3 ; 15,6), 8 sur #2755 en (9,5 ; 3,6), 2 sur #2752 en (-4,0 ; 4,7). Objectif zéro non atteint.
- **Blocages** : 0 immobile, 0 piégé, 0 chute, 33/33 pièces. L'exploration change fortement avec le moindre changement d'art : ce n'est pas une preuve qu'il n'existe aucune poche.
- **Découpe** : 15 vues gênées (ouverte à moins de la moitié), toutes dehors ; objectif de 45 ou moins atteint. Ouverture et clignotement non jugés à l'œil, coût GPU non mesuré.
- **Caméra** : plafonds encore dépassés (géométrie, héros masqué, bras court : dehors 9880 / 9156 / 37, pièces 3891 / 2417 / 3445, étage géométrie 1616).
- **Tests** : 96 réussis, 1 échec (le robot, pour les plafonds ci-dessus), 1 ignoré ; les autres binaires de test passent.
- **`check.py --all`** : réussi avant la fusion de la 0.15, **non relancé après**.
- **Non compilé** : tout le Swift et le Metal, dont le bouton de saut (`GameViewController.swift`), la découpe (`Renderer.swift`, `Scene.metal`) et les fusions de ces fichiers. Aucune CI lancée.
- **Non fait** : mezzanine de la grange ; refonte de la physique et du saut, reprise par un autre agent à partir de cette branche.

## Résultats de fix/camera-4 (25/12)
Objectif zéro traversée **non atteint**. Le test robot **échoue encore** sur trois plafonds de caméra, laissés tels quels.

| Mesure | départ (fusion) | fix/camera-4 |
|---|---|---|
| Vues gênées, découpe ouverte à moins de la moitié | 699 | 26 (rez et étage : 0) |
| Traversées marche / saut | 18 / 41 | 6 / 23 |
| Héros immobile / pièces | 2 / 32 sur 33 | 0 / 33 sur 33 |
| Vues dehors dans la géométrie / héros masqué / bras < 0,8 m (plafonds 9704 / 9150 / 11) | 10158 / 9239 / 95 | 9937 / 9286 / 52 |

- Les 23 traversées en saut viennent toutes de la sortie de fente, quand aucune marche libre n'existe (repli). Sans repli : 4 / 4 mais 31 pièces sur 33.
- Sans sortie de fente : 2 / 0 et 33 pièces sur l'ancien village, mais 30 pièces, 2 immobiles, 1 piège après la reconstruction (157 voxels changés par la guirlande). L'exploration est très sensible à l'art.
- Restent à la marche : 4 sur la pièce #2097 en (8,3 ; -12,2), 2 sur #2742 en (-7,4 ; 2,9).
- Grange : mezzanine non approfondie.
- Test `turning_and_walking...` : cause prouvée (village installé en cours de test : échec aux images 1, 2, 5). Le robot tourne dans son propre processus.
- Découpe à l'œil (ouverture, clignotement) et coût : non mesurés sur iPhone. Swift et Metal non compilés.

## Résultats de fix/camera-3 (25/12)
Objectif zéro **non atteint** : 9 traversées à la marche, 44 en saut, 1 immobile, 33/33 pièces (inchangé, `walk.rs` est celui de fix/camera-2). Essais, exploration complète (marche / saut / immobile / pièges / pièces) :

| Essai | Résultat | Verdict |
|---|---|---|
| chute gênée glissée hors du rebord | 9 / 3 / 2 / 0 / 32 | perd une pièce |
| idem, sans poche à l'arrivée | 9 / 1 / 1 / 0 / 31 | perd deux pièces |
| idem + voxels échantillonnés à 3 cm | 0 / 3 / 1 / 0 / 31 | perd deux pièces |
| idem 2e ligne, sans sortie de poche à la marche | 9 / 5 / 1 / 0 / 32 | la sortie de poche **a** un effet |
| fix/camera-2 sans contrôle à mi-saut | 9 / 53 / 1 / 2 / 33 | contrôle gardé |

Piste : les voxels à 3 cm suppriment les traversées à la marche ; trouver pourquoi la pièce à étage en (-4,0 ; 4,7) se ferme alors.

Découpe, lieux de fix/camera-2 : les vues gênées sans découpe (ouverte à moins de la moitié) passent de 45 à 709 sur 341 796 (main : 36 924), à cause des 0,15 s d'ouverture ; plafond du test relevé en conséquence. Ouvrir plus tôt (marge 0,4 m) donnait 541 : non retenu. Autres mesures de caméra inchangées.
Découpe non étendue : le sol ne s'interpose dans aucune vue mesurée. La nature n'est **pas mesurée** (arbres et rochers sauvages possibles seulement dans les 6 509 vues où l'œil est à plus de 2,5 m du village ; détails plantés dans le village non comptés).

## Traversées : le centre du héros n'entre jamais dans un voxel (fix/camera-2)
Écrit avant le code. Mesure de départ : 945 traversées (209 à la marche, 736 en saut), sur 288 lieux : les boîtes des maisons ne suivent pas la géométrie dessinée, et les voxels `SOLV` y étaient ignorés.
1. Partout, maisons comprises, un déplacement est refusé si le centre (pieds + 0,55 m, le point que suit le robot) passe d'un voxel vide à un voxel plein. Un héros déjà dans un voxel reste libre d'en sortir : la règle ne crée pas de position interdite.
2. À la marche, le refus entre dans les essais tournés existants : on glisse le long de l'obstacle.
3. Après la hauteur (`Site::landing`), si l'arrivée entre dans un voxel **ou n'est plus libre** (sinon le pas suivant la « libère » en la projetant jusqu'à 6 m, à travers un mur) : ancienne place à la nouvelle hauteur ; sinon repoussée hors des boîtes (0,2 m au plus) ; sinon glissée de 0,08 puis 0,15 m dans 8 directions (« coin au plafond ou rebord » de `camera-mouvement.md`) ; sinon, en montée, rester ; en descente, laisser tomber (jamais de héros suspendu). La recherche de place libre préfère une place atteinte sans rien traverser.
4. Contre les poches : si aucune ligne droite de 0,4 m ne sort d'ici sous la règle 1, elle est levée à la marche (un mur traversé vaut mieux qu'un héros enfermé). Calculé seulement quand un essai est refusé par la règle.
Coût : un bit lu par essai, sans allocation ; image GPU inchangée. Écartés : les trois hauteurs de `BODY` dans les maisons (ferment pièces et portes) ; des triangles en mémoire (exact, mais plusieurs Mo et un balayage par pas).

## Caméra à l'étage (fix/camera-2) : essais mesurés, non retenus
Algorithmes essayés, mêmes lieux (bras < 0,8 m / dans la géométrie / héros masqué, sur 14 508 vues ; départ 10 248 / 2 667 / 1 209) :
- bras minimal de 0,81 m comme au rez : 8 / 4 378 / 3 774, pires que `main` (4 248 / 1 567) ;
- monter jusqu'à 0,81 m de la tête, au plus à plafond − 0,15 (`camera-mouvement.md` 4.4), visée basculée : 10 023 / 3 816 / 1 355. Peu de bras gagné : les combles sont bas.
Le code de départ est gardé. À régler avec l'art (plus de hauteur ou de recul à l'étage), puis à juger à l'œil avec la découpe.

## Étages agrandis (branche `art/etages`)
Cause du bras court, mesurée en retirant une famille de géométrie à la fois (bras < 0,8 m aux mêmes lieux) : actuel 71 % ; sans plafond 48 % ; sans meubles 58 % ; sans murs 66 %.
Fait : étages de 1,50 à 1,80 m selon la maison (avant 1,32), combles ouverts sous le toit, pente un peu réduite (faîtes +0 à +21 cm, tour +48 cm). Grange inchangée (sa mezzanine manque de profondeur ; la voûter ne donnait rien). Les collisions d'étage gardent leur hauteur d'avant (`blocked_to`).

| Étage, mêmes lieux (13 494 vues) | avant | après |
|---|---|---|
| Bras < 0,8 m | 9 527 (71 %) | 7 431 (55 %) |
| Œil dans la géométrie | 2 358 | 1 674 |
| Héros masqué | 941 | 376 |

Exploration complète après : 33/33 pièces, 0 immobile, 0 piégé, 0 chute ; traversées 13 à la marche, 30 en saut. **Le test robot échoue encore** sur ses plafonds : 13 > 9 traversées (12 sur la main courante de la grange, inchangée, déjà traversée 8 fois avant ; 1 à `h_flower_1`, non analysée), et quelques vues de plus dehors et au rez (≤ 180 sur 315 900).

Diagnostic : `ROBOT_UPSTAIRS=1` (une ligne par lieu d'étage), `ROBOT_CLIMB="nom:x z y:hauteur|…"` (un escalier est-il montable).

## Plafonds du robot en 0.19 (fix/camera-5)
### Attribution (mêmes 4 284 lieux, ceux explorés en 0.19 ; code/village)
| Mesure (plafond) | 0.19/0.19 | 0.17/0.17 | 0.19/0.17 | 0.17/0.19 |
|---|---|---|---|---|
| Dehors : bras court (11) | 21 | 19 | 19 | 16 |
| Dehors : saut en tournant (0) | 1 | 1 | 1 | 1 |
| Pièces : géométrie (3660) | 3880 | 3919 | 3953 | 3861 |
| Pièces : bras court (3095) | 3107 | 3099 | 3074 | 3076 |
| Étage : aveugle (0) | 1 | 1 | 2 | 1 |

La 0.17 est aussi au-dessus aux mêmes lieux : les plafonds datent d'un autre village et d'autres lieux. Le découpage des zones change un peu avec le village (11 778 vues en pièce en 0.19, 12 480 en 0.17).
- Bras court dehors : marche qui franchit une porte. Pendant le mélange rue/pièce, le minimum descend vers « dos à un meuble » (0,55 m) : 0,68 à 0,77 m à (-19,5 ; 14,4), (-24 ; 30), (-16 ; 34), (-8 ; 34 et 48). Deux vues à l'escalier (-23,4 ; 30,1), minimum d'étage.
- Saut : un seul, (-0,27 ; 16,07), en tournant au pied d'une terrasse : le plancher « jamais sous le sol » remonte l'œil de 0,67 m en une image.
- Étage aveugle : un seul, (-13,35 ; 12,25 ; 6,0), image 0 après une téléportation.
- Pièces : œil à `least` du héros même si un mur ou un plafond y est.

### Algorithme (écrit avant le code)
1. Minimum « dos à un meuble » appliqué en proportion de `smoothstep(0,75 ; 1 ; inside)` : dans la porte, le minimum reste celui d'une pièce (au moins 0,86 m) ; la découpe ouvre le mur. O(1), aucune lecture de plus.
2. Sol en avance : quand le héros ou le cap bouge, pour les horizons `τ` de la découpe, lire la surface à la place future de l'œil (bras tourné de `ωτ`, héros avancé de `vτ`) ; plancher = surface + 0,2 - 4τ, six horizons jusqu'à 0,3 s (terrasse de 1,2 m). L'œil monte à 4 m/s avant le bord au lieu d'y sauter, et ne redescend pas plus vite (arrêt devant le bord). Au plus 6 lectures de surface par pas.
3. Dégagement de l'œil, dedans seulement : si le champ donne moins de 0,2 m à l'œil, le pousser selon le gradient du champ (2 pas au plus, 0,3 m au plus), sans le rapprocher de la tête sous 0,87 m. Le décalage est lissé (demi-vie 0,06 s, 1,5 m/s au plus) : rien de brusque. Au plus 14 lectures du champ (8 octets chacune), 12 octets d'état, aucune allocation.
4. Après un saut de lieu, l'inclinaison sous plafond est calculée avec le bras obtenu (deux passes, à la téléportation seulement).

GPU inchangé. Écartés : bras minimal plus long partout (œil dans les murs), recherche d'un angle libre (balayages et sauts), rayon de collision changé (traversées), modèles des maisons (la cause n'est pas un modèle).

### Résultats (village cuit 0.19, Linux, mêmes 4 284 lieux)
| Mesure (plafond) | 0.19.0 | fix/camera-5 |
|---|---|---|
| Dehors : bras court (11) | 21 | 4 |
| Dehors : saut en tournant (0) | 1 | 0 |
| Pièces : géométrie (3660) | 3880 | 2603 |
| Pièces : bras court (3095) | 3107 | 2890 |
| Étage : aveugle (0) | 1 | 0 |
| Pas + vue (µs, VPS, charge variable) | 32,6 | 28,8 à 31,2 |

Aucun autre plafond de caméra dépassé ; traversées, immobile, piégé, chute : 0. Plus grand déplacement de l'œil (par rapport à la tête) en une image, marche puis arrêt ou rotation : 0,67 m avant, 0,43 m après.

**Reste** : la marche aléatoire ne voit que 32 pièces sur 33 (n° 3, étage de `h_potion`, escalier de 0,66 m), comme avant ce changement ; le test robot échoue encore sur ce seul point. À pied (`ROBOT_REACH=1`) : 33 / 33. Non essayé sur iPhone, Swift non compilé, pas de relecture par un second agent.

### Relecture (release/0.20, agent distinct de l'auteur)
Code relu, aucune correction. Refait sur le VPS (même village cuit 0.19) : les nombres du tableau sont retrouvés ; 0 traversée, coincé, piégé, chute ; marche au hasard 32 pièces sur 33, comme avant.

Saut de vue en pièce, mesuré image par image (186 278 images, sonde temporaire non commitée), avant → après : direction au plus 3,4° → 3,4° ; déplacement de l'œil par rapport à la tête au plus 0,35 → 0,35 m (la limite `EYE_SPEED`) ; images au-delà de 0,25 m 1 416 → 1 174. Allers-retours de plus de 1 cm : 566 → 943 (plus de 3 cm : 341 → 490 ; plus de 10 cm : 29 → 29), au plus 3 d'affilée (avant : 2). Pas de tremblement soutenu ; non jugé à l'œil sur iPhone.

## Tremblement de l'œil dedans (fix/camera-6)

Aller-retour : deux pas de suite de l'œil, par rapport à la tête, qui se contredisent (produit scalaire négatif), tous deux de plus de 1 cm. Compté par le robot (`Shake`), pièces et étages, village cuit 0.19, mêmes 4 284 lieux.

### Attribution (chaque ajout de la 0.20 coupé seul, > 1 cm pièces + étages)
| Coupé | rien | dégagement de l'œil | sol en avance | descente lente | minimum de porte |
|---|---|---|---|---|---|
| Allers-retours | 977 | **600** | 977 | 977 | 1 026 |

La 0.19.0 en a 627. La cause est le dégagement de l'œil : sa correction, jusqu'à 2,5 cm par image, contredit le mouvement du bras puis le laisse reprendre. Le couper remet la caméra dans la géométrie (2 603 → 3 873, plafond 3 660) : il reste.

### Algorithme (retenu après essais, écrit avant le code final)
1. La cible du dégagement est lissée une première fois (demi-vie 0,02 s) avant le lissage existant (0,06 s) : une cible qui change d'un coup ne donne plus un à-coup.
2. Dedans, si le pas net de l'œil revient sur le pas précédent (`pas · avant < 0`), le dégagement retire cette composante, sans dépasser sa vitesse (1,5 m/s, soit 2,5 cm par image). Il absorbe donc aussi un petit recul venu du bras. Un vrai demi-tour passe à l'image suivante : le pas précédent n'a alors plus de composante qui s'y oppose.

Coût par pas : une vingtaine d'opérations, aucune lecture du champ, aucune allocation, 24 octets d'état (cible lissée, dernier pas). Dehors et GPU : rien.

Écartés : lissage seul plus long (demi-vie 0,15 s : 757, géométrie 3 044) ; jeu mécanique sur la cible (PLAY 6 cm : 820, bras court 3 319, au-dessus du plafond) ; gradient adouci seul (836 à 940) ; ne retirer que la part propre du dégagement (882).

### Résultats (mêmes lieux ; pièces + étages, 186 032 images)
| Mesure (plafond) | 0.19.0 | 0.20.0 | fix/camera-6 |
|---|---|---|---|
| Allers-retours > 1 cm (627) | 627 | 977 | 624 |
| > 3 cm / > 10 cm | 362 / 35 | 503 / 29 | 366 / 28 |
| Au plus d'affilée | 2 | 3 | 3 |
| Retour après un pas immobile (> 1 cm de part et d'autre) | 73 | 89 | 125 |
| Pièces : géométrie (3 660) | 3 880 | 2 603 | 2 704 |
| Pièces : héros masqué (2 200) | 1 942 | 1 834 | 1 864 |
| Pièces : bras court (3 095) | 3 107 | 2 890 | 2 906 |
| Étage : géométrie (1 597) | 626 | 292 | 318 |

Dehors inchangé aux arrondis près (bras court 4, saut 0). Traversées, immobile, piégé, chute : 0 ; le test robot échoue encore sur la seule pièce non atteinte au hasard (32 sur 33, comme avant). Contreparties : un peu plus de vues dans la géométrie qu'en 0.20.0 (+101), et plus de retours séparés par une image immobile. Les comptes diffèrent un peu de la sonde de la 0.20.0 (566 → 943), non commitée. Non jugé à l'œil, non essayé sur iPhone, pas de relecture par un second agent.

### Relecture et correction (0.21)
Relu par un second agent ; nombres refaits : 624, 366, géométrie 2 704 confirmés. Le retrait du recul ne regardait que le dernier pas : après une image immobile, le retour passait (89 → 125). Jugement : un aller-retour isolé de 1 à 3 cm avec une pause se voit peu (environ 0,07 % des images), mais il est corrigé car peu coûteux : la direction du dernier pas est retenue pendant une image immobile (pas ≤ 8 mm), une seule fois. Aucun état en plus, quelques opérations par pas. Essayés (mêmes lieux ; > 1 cm / retours après pause) : 5 mm 627 / 92, 7 mm 627 / 76, 8 mm 626 / 65, 10 mm 628 / 53 (au-dessus du plafond). Plafond ajouté au robot : 73 retours après pause (0.19.0). Limite : une partie des retours est seulement retardée (2 à 3 images immobiles : 539 → 585 avec > 1 cm, sonde temporaire ; au plus 3 images : 998 → 981). Non jugé à l'œil, non essayé sur iPhone.

## Dehors et en pente (code/camera, 01/01/2027)
Algorithme (audit 03, points 1 à 3) :
- La découpe vise le torse (pieds + 0,6 m) partout, et non plus le point visé au-dessus de la tête.
- Dehors, une seconde ligne de vue part de 0,3 m au-dessus des pieds (seuil 5 cm : le sol passe près).
- Arbres et rochers : les formes de `world::solids` ; une ligne qui passe à moins de 1,6 m d'un tronc (houppier) ou près d'un rocher assez haut ouvre la vue. `nature_*`, `impostor` et les plantes passent par `cut_away` ; les tracés sans `discard` sont repris seulement quand la vue n'est pas ouverte.
- Pente : hors village le sol est lu en avance (`CLIMB_AHEAD`) et à 3 points entre torse et œil ; quand le sol remonte l'œil, le regard s'incline d'autant.

Coût : triangles 0 ; mémoire : les carrés de `solids` déjà gardés pour les collisions ; CPU : une marche de champ de plus dehors, un parcours des formes proches, au plus 10 lectures de `world.height` ; GPU : tant que la vue est ouverte, rochers et plantes pleines perdent le test de profondeur anticipé (non mesuré sur iPhone).

Mesures (Linux, village cuit du 01/01, grille `ROBOT_CELL=0.5`, mêmes 3 839 lieux), avant → après :
- Bas du corps masqué sans découpe, dehors : 409 → 301 vues sur 293 514 ; tête : 11 → 11. Pièces et étages : inchangés. Tous les plafonds du robot tenus.
- Derrière 57 troncs et 5 rochers : découpe ouverte sur le torse 0 → 62 sur 62.
- 1 865 pentes de 10 à 35° : pire écart au centre de l'écran 0,95 → 0,56 (1 = bord) ; aucune sortie, ni avant ni après. Pas de pente au-delà de 35° dans les lieux essayés.
- Dedans : tête jamais masquée ; jambes masquées 133 vues sur 2 470, avant comme après (meubles à moins de 0,35 m devant lui). Nouveau plafond : 133.
- Non prouvé : Swift et Metal non compilés, rien vu à l'écran ni chronométré sur iPhone ; habitants et animaux non traités.

## Critères et nombres
Test : `robot_walks_the_cooked_village` (`core/src/robot.rs`). Il échoue si une mesure de caméra est pire que celle de `main` (mêmes lieux, mêmes images), si la caméra saute, recule brusquement ou passe sous le sol, si une valeur atteinte ci-dessous est dépassée, ou si : cellules sans retour, chutes, pièces manquées > 0 ; héros immobile > 0 ; traversées > 6 à la marche, 23 en saut. Il n'est pas lancé par la CI et se passe en silence sans `NOOLUME_VILLAGE`.

| Déplacement | Avant | Après |
|---|---|---|
| Traversées à la marche / en saut | 209 / 736 | 9 / 44 |
| Héros immobile à la marche | 2 | 1 (vers -9,47 9,50 : on en sort en sautant) |
| Cellules sans retour, chutes | 0, 0 | 0, 0 |
| Pièces atteintes | 33 / 33 | 33 / 33 |

Caméra, exploration complète finale (les lieux dépendent du déplacement : ne pas comparer aux nombres d'avant) :

| Zone (vues) | Caméra | Géométrie | Héros masqué | Gêné sans découpe | Bras < 0,8 m |
|---|---|---|---|---|---|
| Rue (316 368) | main | 11 372 | 22 689 | 27 321 | 89 |
| Rue | branche | 9 704 | 9 150 | 45 | 11 |
| Rez (11 934) | main | 4 531 | 2 256 | 5 231 | 3 867 |
| Rez | branche | 3 913 | 2 241 | 0 | 3 281 |
| Étage (13 494) | main | 4 215 | 1 495 | 4 372 | 13 201 |
| Étage | branche | 2 358 | 941 | 0 | 9 527 (71 %) |

À lieux égaux (ceux d'avant les corrections), avant → après : rue géométrie 10 255 → 10 247, masqué 9 636 → 9 631, bras 9 → 7 ; rez 3 529 → 3 533, 1 973 → 1 989, 3 118 → 3 130 ; étage 2 667 → 2 671, 1 209 → 1 196, 10 248 → 10 256. Quelques vues de plus (≤ 16) que la branche d'avant, toujours moins que `main`. Les plafonds du test sont ceux de l'exploration finale.

## Coût
- Pas + vue (robot, VPS, charge variable) : 25 µs avant, 31 µs après, mêmes lieux. `landing` tourne à chaque pas, même à plat (deux `free` de plus). La sauter quand la hauteur ne change pas, avec la levée en poche et le contrôle à mi-chemin retirés, a été essayé : 20 / 32 traversées, 7 immobiles, 3 sans retour. Elle filtre donc aussi la marche.
- iPhone et GPU : non mesurés. Allocations par image : non remesurées.

## Relecture (fix/camera-2)
- Sortie de poche et contrôle à mi-saut : essayés, voir « Résultats de fix/camera-3 ».
- L'accrochage d'un coin par le contrôle à mi-saut reste à essayer au doigt.

## Découpe : relecture à la main de Swift et Metal (non compilés)
Rien d'incohérent vu à la lecture (`cut` présent dans Rust, C, Metal ; `jump` transmis). Sans la découpe, sur 341 796 vues : 15 975 dans la géométrie et 12 332 héros masqué (étage : 17 % et 7 %) sont des vues cassées.
- Elle ne jette que le village (opaque et découpé) : ni sol, ni nature, ni eau, ni fumée.
- Tramée depuis fix/camera-3. Comportement du lissage temporel sur la trame : non vérifié.
- Elle coûte le test de profondeur anticipé du village pendant qu'elle est active.

## Réunion avec `perf/a-coups-relue` (`Renderer.swift`, un conflit)
Garder leur `bound` et notre choix d'état (`cut` est constant sur l'image) :
```swift
if !villageBound { e.setRenderPipelineState(f.uniforms.cut.3 > 0 ? set.villageFade : set.village) }
drawVillage(e, d, bound: &villageBound)
```

## Non compilé
`app/Sources/GameViewController.swift` (saut), `engine/Sources/NoolumeEngine/Renderer.swift` (champ `jump`, découpe), `engine/Shaders/Scene.metal` (`cut`), `engine/Sources/CNoolumeCore/noolume_core.h` (`NoolumeInput` 48 octets, `NoolumeUniforms.cut`). Aucune CI ; les images de référence seront à revoir.

## Reste
1. 9 + 44 traversées et 1 position immobile : faire correspondre boîtes de collision et géométrie (avec l'art).
2. Caméra à l'étage : bras court (combles bas).
3. Compiler et essayer sur iPhone ; juger la découpe à l'œil.
4. Non faits de `camera-mouvement.md` : champ variable, inclinaison en pente et en chute, règles de pente, demi-tour, axe des portes, zone morte du manche, secousse, touches prédites, panneau de réglages, cadrage de conversation.

## Reprise
`export RUSTUP_HOME=$HOME/.hermes/mcp/rust/rustup CARGO_HOME=$HOME/.hermes/mcp/rust/cargo`

Art : ne pas écrire dans `art/`. Copier `art/village` et `scripts` dans un dossier temporaire, puis `xvfb-run -a python art/village/fetch_assets.py` (Python 3.12 ; numpy, scipy, pillow, moderngl 5.12, glcontext, meshoptimizer). Environ 20 min.

Cuire : `python scripts/cook_village.py <copie>/art/village/out app/Generated/village.nvil`

Tester : `NOOLUME_VILLAGE=$PWD/app/Generated/village.nvil cargo test --release --manifest-path core/Cargo.toml -- --skip robot`

Robot (environ 5 min) : même commande avec `robot -- --nocapture`. `ROBOT_SPOTS=<fichier>` garde les lieux et saute ensuite l'exploration (et donc les critères de déplacement).

Diagnostic du robot : `ROBOT_MOVES=1` (déplacement seul), `ROBOT_CROSS=1` (chaque traversée), `ROBOT_PROBE="x z y"` (où mène chaque geste depuis un lieu).

## Tourner à l'intérieur (fix/camera-7)

Retour du 27/12 : la caméra ne se tourne presque pas, et dans un bâtiment le personnage n'est plus visible quand on essaie de tourner. Cause : dedans, le bras était borné à la pièce (œil à environ 0,8 m de Pompli à chaque vue mesurée). Section écrite après le code.

### Algorithme
1. Dedans, le bras est celui de la rue (`c.boom`, donc il suit tout réglage de distance). Le balayage et la borne « rester dans la pièce » s'effacent entre `inside` 0 et 0,5 ; la vue plonge de 30° de plus. Le dégagement de l'œil (fix/camera-5 et 6) est retiré : l'œil est hors de la pièce.
2. `Player::room_cut` donne à `Uniforms.room` (64 octets) la boîte de la pièce et la force de chacun de ses 4 côtés et du plafond, continue selon la position de l'œil et l'entrée dans la maison. D'un étage à l'autre, la boîte glisse (demi-vie 0,15 s).
3. Shader (village seul) : ce qui est sur un côté franchi par le regard, au-delà, ou au plafond, est jeté en trame. La découpe autour de l'axe œil-héros reste ouverte dedans et vise le torse.
4. Dedans, les boîtes des maisons ne cachent plus ce qui est derrière elles (`Site::visit`).

Coût. CPU : quelques dizaines d'opérations par pas, aucune allocation, des balayages en moins dedans. GPU : un test par fragment de village hors pièce ; dedans, une rotation, une longueur et six lissages, sans texture. Dedans, le village perd le test de profondeur anticipé en permanence, et les maisons cachées sont dessinées. **Non mesuré sur iPhone.**

Écartés : raccourcir le bras (c'est le défaut), transparence par mélange (tri), découpe par objet (les murs sont dans un seul modèle).

### Mesure (`core/src/indoor_view.rs`, village cuit 0.19, 19 maisons, 95 places, un tour complet)
| 2 470 vues | main | fix/camera-7 |
|---|---|---|
| Œil à moins de 2,5 m de la tête | 2 470 | 0 |
| Distance moyenne œil-tête | 0,80 m | 4,80 m |
| Œil à plus de 20° du côté demandé par le pouce | 20 | 0 |
| Pompli masqué | 5 (0,2 %) | 0 |
| Sol de la pièce visible à l'écran | 8,1 % | 74,8 % |
| Plus grand pas de l'œil par image, en tournant / à la porte | 0,27 / 0,27 m | 0,19 / 0,26 m |
La visibilité est calculée dans le champ de distance avec une copie de la découpe en Rust, pas sur une image. Seuil du test pour le sol : 70 %.

Robot (mêmes mesures qu'avant, 58 811 lieux) : pièces, œil dans la géométrie 3 991 (main) → 697 ; allers-retours de plus de 1 cm dedans 15 (fix/camera-6 : 624) ; sauts en tournant et en marchant 0. « Héros masqué » dedans compte désormais les murs que le shader efface (11 661 / 11 778) : les deux plafonds dedans sont retirés du robot, `indoor_view` juge la visibilité. La découpe de pièce n'est pas vérifiée contre les triangles. Le robot échoue encore sur la pièce non atteinte au hasard (32 sur 33), déjà notée avant.

Limites : seule la pièce où se tient Pompli s'ouvre (pas tous les étages à la fois) ; au-delà d'un côté ouvert, le village proche (jusqu'à 5 m après la pièce), dehors compris, est effacé aussi. Relecture par un second agent à faire. Avec la distance × 0,87 de la 0.24, le bras intérieur est celui de la rue (4,0 m à l'arrêt).

## Héros masqué dedans rétabli (fix/robot-interieur)

Remplace le retrait des deux plafonds décrit ci-dessus. Le robot compte de nouveau « héros masqué » contre les triangles en pièce et à l'étage, plafonds d'origine (2 200 / 421) et « pas pire que `main` ». Un triangle ne compte pas si, au point traversé, la découpe de pièce (`Player::room_cover`, copie de `cut_room`, seuil 0,5) l'efface. La découpe autour de l'axe œil-héros ne compte pas, comme avant. Le robot vérifie aussi que `Scene.metal` appelle toujours `cut_room`.

| Village cuit 0.19, mêmes 4 284 lieux | pièces | étage |
|---|---|---|
| Héros masqué | 1 589 (plafond 2 200, `main` 1 988) | 119 (plafond 421, `main` 724) |
| Découpe retirée (`room_cut` nul) | 11 652 : échec | 12 204 : échec |

Caméra inchangée. Exploration complète : seul échec, la pièce non atteinte au hasard (32 sur 33). La trame du shader et le Metal ne sont pas vérifiés (non compilé).

## Découpe limitée aux instances qui peuvent gêner (perf/decoupe-029)

Algorithme (écrit avant le code) : découpe active (`cut.w > 0` ou `room[2].z > 0`), chaque instance visible non tramée reçoit un test de sa sphère (rayon de l'élimination hors champ, élargi de 10 % + 0,4 m : vent, pieds enfoncés) contre les deux volumes du shader, majorés : capsule œil → marcheur de rayon 0,75 m ; côtés et plafond ouverts de la pièce. Le bit 8 du niveau marque le lot à découper ; les autres gardent le pipeline plein. Coût : O(instances visibles), quelques dizaines d'opérations chacune, sans allocation après la première image, au plus un dessin de plus par lot ; découpe inactive : un test par lot. GPU : rien de plus par fragment. Écartés : test par fragment ou par sommet (c'est ce que l'on évite) ; test par cellule (trop large) ; test côté Swift (non testable ici). Gain GPU non mesuré (pas d'iPhone).

Mesuré (12 vues, pièce seule, ligne seule, les deux ; somme des instances visibles non tramées, [plein, découpe] ; avant : tout en découpe) : plantes procédurales [5759, 158], niveaux « scannés » [57065, 406] (kits de test synthétiques), triangles [3 411 173, 245 942], dont plantes sans trous [1 208 208, 26 022]. Les totaux scannés comptent aussi feuillages et imposteurs, qui gardent leur discard : borne haute. CPU : environ 23 ns par instance sur le serveur ARM, soit 0,12 ms pour 5 300 instances, découpe active seulement. `nothing_the_cut_reaches_is_drawn_solid` échoue si une instance atteinte est classée pleine (vérifié en forçant `may_cut` à faux). Volumes scannés : fiés au rayon et à la hauteur du kit. Swift non compilé.

### Correctif après relecture (perf/decoupe-029)

- **Portée des kits.** `radius` n'est que la demi-largeur de la boîte : `dead_tree_trunk_02_0` va à 3,64 m pour 2,03 déclaré, et 32 des 87 modèles sortaient de leur sphère. La cuisson calcule `reach` (portée horizontale réelle depuis le pied) ; la sphère de l'élimination hors champ et de la découpe l'utilise. `radius` reste pour le reste (échelle des rochers, cailloux trop petits).
- **Listes gardées à l'arrêt.** La clé ignorait la découpe : une pièce qui s'ouvrait sans mouvement laissait des objets en pipeline plein. La géométrie de la découpe est dans la clé.
- **Coût.** Le tri se fait au rangement, cellule d'abord : plus de sphère recalculée ni de seconde copie. `plan` complet, 12 vues, environ 8 000 instances, serveur ARM : surcoût de 0,09 à 0,14 ms avant, -0,01 à 0,02 ms après (dans le bruit). Ouvrir ou fermer la découpe refait les listes une fois.
- Extrêmes réels : `python3 scripts/nature_extremes.py art/nature/out core/tests/data/nature_extremes.txt`, à relancer si l'art change.

### Relecture (relecture/decoupe-029)

Cuisson réelle (84 kits, `reach` présent, extrêmes identiques au fichier de test). Triangles scannés après 900 images, 8 vues, kits réels, avant (ec83a76) → après : de +0,05 à +2,7 % sauf `loin`, 422 288 → 462 599 avec `nature_k` déjà au plancher 0,6 (+9,6 %, au-dessus des 450 000 prévus pour le kit). Swift non compilé, image non comparée.

### Boîte des kits hors champ (relecture/decoupe-029)

Algorithme : dans une cellule que la vue coupe, un maillage scanné qui passe le test de sphère est aussi testé avec sa boîte orientée (union des boîtes de ses niveaux, lue dans le pack, élargie de 0,2 m pour le vent). Coût : une fois par instance concernée, 5 plans distincts × 3 axes, sans allocation. Les imposteurs et l'ancien rocher de remplacement gardent la sphère, les ombres et la découpe aussi. Écarté : sphère recentrée (toujours vide autour d'un modèle long ou plat).

Vue `loin`, kits réels, 900 images : 422 288 (ec83a76) → 462 599 (sphère agrandie) → **419 326** (boîte), sous les 450 000. Sur les 40 311 triangles de surplus, 40 287 n'avaient aucun triangle dans le champ et 24 étaient à dessiner. Village de mesure : `village-029.nvil` d'un autre agent. Swift non compilé, image non comparée, gain GPU non mesuré.

Relecture : la marge de 0,2 m ne valait que pour `wind = 1` (réglable de 0 à 3, feuilles déplacées jusqu'à 0,51 m) ; elle suit maintenant le réglage (test `a_strong_wind_does_not_lose_a_leaf_at_the_edge`). L'instance « visible » de 2 triangles était un imposteur compté visible sans test : ses quatre coins sont hors du champ, et le code gardait de toute façon les imposteurs à la sphère. Coût CPU, plan complet sur la machine ARM partagée, 8 vues : +0,05 à +0,18 ms sur 1,5 à 1,8 ms (rien quand les listes sont reprises telles quelles).
