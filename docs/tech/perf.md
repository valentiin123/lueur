# Performance : la scène de charge tranche-t-elle pour Godot ?

Seuils écrits le 24/12/2026, **avant toute mesure**. Ne pas les assouplir après lecture des résultats.

## Question
Godot 4.8 (renderer Mobile, Metal) tient-il 60 i/s stables sur iPhone 13, sans surchauffe, avec une charge proche des budgets de `docs/design/direction-artistique.md` §9 ?

## Conditions d'un essai valable
- iPhone 13, mode économie d'énergie **désactivé**, **hors charge**, luminosité 50 %, pièce à 20–25 °C.
- Téléphone froid au départ (état « nominal »), autres apps fermées, sans coque.
- Palier **Réf** (celui du lancement), 10 minutes sans toucher l'écran ni quitter l'app.

## Seuils (palier Réf, 10 minutes, les 10 premières secondes exclues)
| Mesure | Réussite | Échec |
|---|---|---|
| FPS moyen de chaque minute | ≥ 59,0 | < 57,0 sur une minute |
| Images de plus de 20 ms (rendez-vous 60 Hz manqué) | ≤ 1 % de chaque minute | > 5 % sur une minute |
| Pire image | ≤ 33,4 ms | > 100 ms |
| Temps GPU moyen | ≤ 10 ms | > 14 ms |
| Temps CPU de rendu + scripts moyen | ≤ 6 ms | > 12 ms |
| État thermique iOS | « nominal » ou « fair » jusqu'au bout | « serious » ou « critical » |
| FPS minute 10 − minute 1 | ≥ −1 | < −3 |

Entre les deux colonnes : **zone grise**. On optimise et on remesure ; on ne conclut pas.

- Si le temps GPU n'est pas donné par Godot, lire celui de l'affichage Metal d'Apple (en haut à droite).
- La charge doit être représentative, sinon l'essai ne vaut rien : 180 000 à 250 000 triangles par image (ombres et fourrure comprises), au plus 130 appels de dessin, 3D à l'échelle 0,70, MSAA 2×.
- Mémoire ≤ 700 Mo : suivie, mais la scène n'a pas le volume de contenu du jeu, donc elle ne prouve rien.
- Batterie (≤ 12 % pour 30 min) : non couverte par un essai de 10 minutes.

## Lire le verdict
- **Réussite** : Godot reste le moteur. Cela ne prouve pas que le jeu fini tiendra : garder une marge et remesurer à chaque tuile de monde.
- **Échec** : lancer « Bilan » (coût de chaque élément). Si un seul élément explique l'écart et a un repli connu (fourrure en moins de couches, herbe, échelle 3D), corriger et remesurer. Si le GPU reste au-delà de 14 ms avec la scène allégée, ou si le CPU dépasse ses seuils à cause du moteur, rouvrir D2.
- Une scène de charge ne compare pas Godot à un autre moteur : elle dit seulement si Godot suffit.

## Non représenté par la scène
Physique et collisions, IA, son, chargement de ressources depuis le disque, textures en volume réel, LightmapGI, interface du jeu.

## Faire l'essai
1. Installer l'IPA signée, lancer : la scène et l'essai de 10 minutes démarrent seuls (10 s de chauffe des shaders non comptées). Ne rien toucher.
2. À la fin, le verdict s'affiche en bas à gauche et le tableau minute par minute en bas à droite : **une capture d'écran suffit**.
3. En cas d'échec ou de zone grise, toucher « Bilan 2 min » et capturer le tableau (coût de chaque élément retiré).
4. « Palier » passe à Éco (30 i/s), Réf, Haut, Max et relance l'essai. Seul Réf donne un verdict.

Le HUD Metal d'Apple est activé (`MetalHudEnabled`) : il donne le temps GPU si Godot affiche « n/d ». Le tableau est aussi écrit en CSV dans le dossier de l'app (app Fichiers).

## Ce que contient la scène (palier Réf)
Terrain de 320 m en tuiles à 2 niveaux, herbe en `MultiMesh` chargée par tuiles de 10 m avec vent, arbres à 2 niveaux, lac avec ReflectionProbe, soleil avec ombres 2 splits 2048 jusqu'à 25 m, brouillard, 4 lumières omni, 600 particules, héros de substitution skinné (37 os, fourrure 8 coques) et 6 créatures skinnées, Rust appelé à chaque image. Boucle automatique de 60 s.

Compté sur le VPS (rendu logiciel, donc les temps n'ont aucune valeur) : environ 220 000 à 250 000 triangles et 70 à 80 appels de dessin, ombres comprises.

Écarts avec la cible : géométrie et textures sont procédurales et plus simples que le futur contenu (peu de variété de matériaux, peu de mémoire texture), d'où moins d'appels de dessin que le budget de 130. Une réussite ici laisse donc une marge à vérifier, pas acquise.

## Résultats

### iPhone 13, scène de charge, IPA 0.2.0, palier Max (24/12/2026)
Source : captures d'écran de l'utilisateur.

| Mesure | Valeur |
|---|---|
| 3D | 2532×1170 (native) |
| FPS moyen / 1 % bas | 59,6 / 48 |
| Pire image | 153,4 ms (un seul à-coup, cause inconnue, hors des 3 minutes complètes) |
| GPU / CPU | 13,9 à 14,4 ms / 1,2 à 1,5 ms |
| Appels de dessin | 68, dont 11 pour les ombres |
| Triangles | 398 000 |
| Chaleur / mémoire | nominale / 940 Mo |
| Durée | interrompu à 3 min 24 sur 10 |

Ce n'est pas un verdict (palier Max, essai interrompu). La ligne `Rust (ios-aarch64)` s'affiche : gdext se charge sur l'appareil.

Conséquence : environ 2 ms de marge GPU en natif (16,7 ms par image) sur une scène pauvre. Le monde détaillé rend donc la 3D en résolution réduite puis l'agrandit, et la mémoire est à surveiller (4 Go).

## Moteur Metal, IPA 0.4.0 sur iPhone (24/12/2026)
Source : capture d'écran de l'utilisateur. Première mesure du moteur Metal sur appareil.

| Mesure | Valeur |
|---|---|
| FPS | 59 |
| Pire image | 50,2 ms : **au-dessus du seuil de 33,4 ms**, cause et moment inconnus |
| GPU | 8,94 ms |
| 3D | 2532×1170 (native) |
| Triangles | 221 042 |
| Chaleur | nominale |
| Démarrage | 1156 ms |

La durée de l'essai n'est pas connue : **la chauffe longue n'est pas mesurée**, et ce n'est pas un verdict. À partir de la 0.5.0, la pire image est datée (démarrage : les 10 premières secondes ; ou en jeu) et chaque image de plus de 33,4 ms est journalisée avec les temps GPU/CPU et le nombre de cellules créées.

## Moteur Metal, IPA 0.6.0 sur iPhone 13, iOS 27.3 (essai de Valentin, 24/12/2026) : ÉCHEC

Temporel, palier 1 M, 3D 67 % (1696×782), 451 Mo. Chiffres relevés sur sa capture.

| | Minutes 1 à 5 | À partir de la minute 6 |
|---|---|---|
| Images par seconde | 59,4 à 59,9 | jusqu'à 55,5 |
| Temps GPU | 15 à 17 ms | 20 à 21 ms |
| Chaleur | nominale | « modéré » |
| Images lentes | | 7,3 % |
| Pire image | | 64,5 ms |

Démarrage : 3 447 ms, jugé assez rapide par Valentin. Une « pire image » de 274 926 ms à 390 s ressemble à une mise en veille (hypothèse) : depuis la 0.7.0, rien n'est dessiné ni mesuré en arrière-plan et un intervalle d'une seconde ou plus est ignoré.

## Cadence et chaleur (0.7.0, décision de Valentin du 24/12/2026, écrite avant mesure)

Toujours la qualité « beau » : la chaleur ne baisse que la cadence, jamais la résolution, les effets ni le contenu. Ceci remplace, sur ce point, le §2 de `rendu-realiste.md`.

| | Règle (`Governor`, `core/src/trial.rs`) |
|---|---|
| Par défaut | 60 i/s |
| Passage à 30 | état « élevé » ou « critique » : aussitôt. État « modéré » : seulement si plus de 5 % des images dépassent 20 ms sur deux fenêtres de 10 s de suite |
| Retour à 60 | 60 s d'affilée en « nominal », ou 180 s sans repasser en « élevé » |
| Panneau | cadence active et raison ; le bouton « Auto / 30 / 60 » force la cadence pour comparer (60 forcé ignore la chaleur) |

L'essai de 10 minutes en automatique est jugé aux seuils 60 i/s et indique quand il est passé à 30. En 30 forcé, il est jugé aux seuils ci-dessous.

## Seuils du mode 30 i/s (écrits avant toute mesure de la 0.7.0)

Ceux du tableau principal restent ceux de 60 i/s. Le bilan de l'essai applique ceux de la cadence choisie (`core/src/trial.rs`).

| Critère à 30 i/s | Réussite | Échec |
|---|---|---|
| Images par seconde de chaque minute | ≥ 29,5 | < 28,5 sur une minute |
| Images de plus de 40 ms | ≤ 1 % de chaque minute | > 5 % sur une minute |
| Pire image | ≤ 66,7 ms | > 100 ms |
| Temps GPU moyen | ≤ 22 ms | > 26 ms |
| Temps CPU moyen | ≤ 10 ms | > 20 ms |
| Images par seconde, minute 10 − minute 1 | ≥ −0,5 | < −1,5 |
| Chaleur | « modéré » au plus | « élevé » ou « critique » |

Depuis `perf/cpu-swift`, le temps CPU mesuré (« CPU sans attente ») exclut l'attente du GPU et celle de l'écran. Les seuils CPU sont inchangés ; les chiffres antérieurs, attente GPU comprise, ne se comparent pas tels quels (`optim-swift.md`).

## Coût de la 0.7.0 : non mesuré

La 0.6.0 était déjà à 15 à 17 ms de GPU. La 0.7.0 ajoute du contenu dessiné (plus de coupure par distance, village v3, médiane de 326 k triangles contre 256 k pour le village seul) et des détails dans les shaders, et ne retire aucune passe. **Le temps GPU n'a pas été profilé et a probablement augmenté.** À vérifier avec l'essai de 10 minutes sur iPhone 13.

## Coût de la 0.8.0 : ni profilé ni mesuré

Retiré par pixel : bruit du ciel et des nuages (une lecture de panorama), détail de paille au loin, feuillage caché mieux rejeté (opaques tirés d'abord). Ajouté : volume de lumière, carte ORM, reflet spéculaire et du ciel, développement d'image sur 5 lectures en passe finale. **Le bilan net est inconnu ; la réduction demandée n'est pas démontrée.** À faire : essai de 10 minutes sur iPhone 13.

## Monde 0.3.0 (`game/world/`) : non mesuré sur appareil

Godot 4.8 sur Metal, renderer Mobile : seul **MetalFX spatial** est disponible (temporel et FSR refusés, voir `moteur.md`). Il est activé si l'appareil le déclare, sinon bilinéaire.

| Palier | Échelle 3D | MSAA | Ombres | Herbe proche | Arbres détaillés / moyens | Reflet | Glow | i/s |
|---|---|---|---|---|---|---|---|---|
| Éco | 0,50 | non | 40 m, 1024 | 12 m | 24 / 56 m | non | non | 30 |
| Fluide | 0,50 | 2× | 45 m, 2048 | 13 m | 26 / 60 m | oui | non | 60 |
| **Équilibré (défaut)** | 0,59 | 2× | 60 m, 2048 | 18 m | 36 / 72 m | oui | non | 60 |
| Beau | 0,67 | 2× | 80 m, 2048 | 20 m | 42 / 90 m | oui | oui | 60 |
| Photo | 1,0 | 4× | 120 m, 4096 | 26 m | 56 / 120 m | oui | oui | 60 |

Le HUD Metal d'Apple (`MetalHudEnabled`) n'est plus activé à partir de la 0.3.0 : les mesures se lisent dans le panneau du jeu.

Le mode automatique descend d'un cran après 5 s sous 52 i/s ou en chaleur « serious », jusqu'à Fluide ; il ne remonte pas. Toucher le point en haut à droite affiche FPS, 1 % bas, à-coups, GPU, CPU, triangles, chaleur et mémoire ; « Qualité » change de palier et coupe l'automatique.

Compté sur le VPS (rendu logiciel, temps sans valeur) : **0,76 à 1,23 million de triangles et 230 à 390 appels de dessin**, ombres comprises, **hors passe de reflet**. C'est très au-dessus des budgets de la direction artistique (250 000 ; 130) et de 2 à 3 fois les triangles de la scène mesurée ci-dessus. **Tenir 60 i/s n'est pas acquis.**

## 0.9.0 : algorithmes et coûts, écrits avant le code

Mesure de départ (Valentin, iPhone 13, 0.8.0, « comparaison des paliers », 30 s par palier, chaleur « élevé », cadence tombée à 30 i/s) : GPU 25,4 / 24,8 / 26,3 ms pour 954 / 1439 / 1717 k triangles ; CPU 8,6 à 9,8 ms ; 3D 1696×782 ; 489 Mo ; démarrage 1451 ms. Les millisecondes sont probablement gonflées par la chaleur et la cadence 30. Le temps bouge à peine avec les triangles : le coût par pixel est la cible.

| Traitement | Algorithme | Coût par image | Écarté |
|---|---|---|---|
| Courbe tonale | table 3D 48³ (`rgb10a2`, 0,4 Mo) calculée **une fois au chargement** sur le processeur, entrée en logarithme ; changer de courbe = changer de table | passe finale (≈ 3 M pixels) : 5 lectures 2D + 1 lecture 3D. Avant : 5 lectures + 5 courbes ACES (2 matrices et une fraction chacune) | courbe calculée par pixel (coût, et plus chère encore pour AgX) ; table 1D par canal (ne rend pas les matrices d'AgX) |
| Netteté | faite en espace compressé `c/(1+max)`, réversible, puis une seule courbe | 5 lectures, quelques opérations | netteté après courbe (5 lectures de table) |
| Brume | sortie immédiate à moins de 25 m, où la formule rendait exactement la couleur d'entrée | économise 1 lecture de panorama, 3 `exp` et 1 `pow` par pixel proche ; image identique | |
| Pièces intérieures | plus d'ombre solaire calculée dedans (elle était ensuite annulée) | économise 7 lectures d'ombre et 2 de bruit par pixel intérieur | |
| Temps par passe | horodatages GPU aux bornes des passes (`MTLCounterSampleBuffer`), lus une image sur 6 | 2 à 4 horodatages par passe, négligeable ; non disponible sur le GPU du runner | un command buffer par passe (perturbe le recouvrement des passes) |

Non retenu pour la 0.9.0, à décider sur la mesure par passe : cible HDR en `rg11b10Float` (moitié de bande passante, risque de bandes dans le ciel), filtre d'ombre, ombre des nuages.

## 0.9.0 : avant / après (IPA 4560a22)

| Ce qui est mesuré | Avant | Après | Où, et limite |
|---|---|---|---|
| Plan du monde sur processeur, en marche (`core/examples/timing`, minimum de 8 passages alternés, même village à 17 intérieurs) | 2,88 ms (ce4601c) | 1,88 ms (4560a22) | VPS chargé : seul le rapport compte |
| Cascade d'ombre proche redessinée, en marche | 240 images sur 240 | 7 sur 240 (mesuré à d78dfd4) | test du cœur ; immobile : 0 |
| Images après tri par cellule et ombres gardées | | identiques aux références d'avant (écart moyen < 0,0003 niveau, 0 pixel changé au seuil du test) | run 51668614693 |
| Village seul, triangles en médiane (marche d'essai) | 486 741 (pièces dessinées à 9 m) | 442 276 (à 6 m) | test du cœur, palier plein |
| Village cuit | 55,6 Mo (3 intérieurs) | 73,8 Mo (17), dont pièces 19,7 Mo et 803 k triangles au total | |
| IPA | 34,8 Mo (0.8.0) | 43,8 Mo | |

**Le temps GPU, la chauffe, la mémoire et le démarrage sur iPhone 13 ne sont pas mesurés.** Le GPU du runner n'a pas d'horodatages par passe et ses durées sont sans valeur. Le gain sur la chauffe est attendu (moins de passes d'ombre, moins de processeur), pas démontré ; les 14 intérieurs ajoutés pèsent dans l'autre sens. La carte d'ombre proche passe de 2048² à 2560² (+9 Mo).

Prochaine capture demandée à Valentin : « Comparer paliers », puis la capture du bilan, qui donne le temps par passe avec le nombre d'images lues.

Couleurs : courbes comparées sur quatre vues (run avant le pied adouci). « neutre » (défaut) monte le 1er centile de luminance de 11–19 à 31–39 et le 99e de 229–231 à 236–239 sur les vues extérieures ; AgX tombait à 205–208 avant le ×1,35. Aucun pixel écrêté. Le jugement se fait sur son écran (bouton « Courbe »). Chaîne sRGB/linéaire : textures d'albédo et écran en sRGB, calcul en linéaire `rgba16Float`, table de courbe suivie de l'encodage de la cible ; P3, True Tone et les intensités de lumière n'ont pas été audités à fond.

## Capture de la 0.10.0 sur iPhone 13 (25/12, iOS 27.3, « Comparer paliers »)

30 i/s à partir de 0 s (automatique : chaleur modérée et saccades). Il dit que l'app chauffe beaucoup plus.

| Palier | i/s | images >20 % | pire ms | GPU ms | CPU ms | k triangles | chaleur |
|---|---|---|---|---|---|---|---|
| sobre | 30,0 | 100,0 | 33,6 | 25,0 | 8,4 | 1188 | nominal |
| moyen | 35,8 | 67,2 | 47,9 | 24,5 | 8,4 | 1557 | nominal |
| riche | 43,8 | 36,6 | 48,1 | 28,2 | 8,1 | 1853 | nominal |

Pire au démarrage 129,0 ms à 0,8 s ; pire en jeu 216,9 ms à 122,5 s. Mémoire 666 Mo, 3D 1696×782. Démarrage : application 812, vue 840, bibliothèque 841, moteur 1222, monde 1856, image 2029 ms. Végétation : 226 k triangles, 1129 k sommets.
Passes (ms) : MetalFX et attente 9,37 ; finale 1,87 ; scène sommets 9,47, pixels 4,88 ; ombre proche 2,44 + 1,49 (93 images sur 589) ; ombre lointaine 2,88 + 1,17 (99 sur 589).

**À-coup de 217 ms : cause non établie.** Le bilan attribuait à une image longue le processeur et les cellules de l'image suivante : « 0 cell. » ne prouve donc rien. Corrigé en 0.11.0 ; le bilan donne aussi le temps processeur de l'image fautive. Petit (< 30 ms) : attente ou système ; grand : l'application.
**Chauffe : aucun gain ajouté en 0.11.0** au-delà des optimisations `perf/cpu` et `perf/gpu` déjà dans main, non mesurées sur appareil.

## Capture de la 0.14.0 sur iPhone 13 (25/12, iOS 27.3)

Comparer paliers (38 s par essai, 30 mesurées). « 30 i/s à partir de 56 s (chaleur modérée et saccades) » compte en secondes **d'essai** : sobre à 60, moyen coupé en cours de mesure, riche à 30.

| palier | i/s | >20 ms % | pire ms | GPU ms | CPU ms | k tri | chaleur |
|---|---|---|---|---|---|---|---|
| sobre | 59,6 | 0,6 | 47,6 | 18,1 | 3,1 | 842 | modéré |
| moyen | 36,9 | 62,3 | 47,6 | 25,0 | 6,8 | 1242 | modéré |
| riche | 30,0 | 99,9 | 49,0 | 25,1 | 9,3 | 1489 | modéré |

Comparer modes, lancé ensuite (30 i/s dès 0 s, chaleur élevée partout) :

| mode | i/s | pire ms | GPU ms | CPU ms | k tri |
|---|---|---|---|---|---|
| temporel | 30,0 | 34,6 | 23,2 | 8,2 | 1225 |
| MSAA | 30,0 | 33,6 | 20,9 | 8,4 | 1225 |
| spatial | 30,0 | 33,8 | 22,5 | 8,9 | 1225 |

Aucune des deux tables ne départage proprement : cadences et fréquences GPU différentes, chaleur cumulée.

Pire au démarrage 157,7 ms à 0,5 s (attente GPU 141,2). Pire en jeu 316,9 ms à 128,2 s (attente écran 302,5, attente GPU 0, cœur 0,3, cibles 0, sol 0,04, herbe 0,29). Démarrage 1489 ms. Mémoire 615 à 732 Mo, pic 745 (Metal 501 à 617). 3D 1696×782.

GPU par passe, ms quand la passe tourne. **Moyennes d'un essai entier, variantes mélangées**, une image sur 7 ; les passes se recouvrent sur ce GPU, ne pas additionner. MetalFX : hors de la partie photographiée.

| passe | essai paliers (700 mesures) | essai modes (485) |
|---|---|---|
| scène, sommets | 5,28 | 6,75 |
| scène, pixels | 4,52 | 7,54 |
| herbe, calcul | 1,08 | 1,96 |
| finale | 1,40 | 1,40 |
| ombre proche (sommets + pixels), par image | 0,44 | 0,53 |
| ombre lointaine, par image | 0,54 | 0,50 |

(700 × 7 et 485 × 7 images retrouvent la durée des deux essais : l'attribution des deux listes est déduite, les titres n'étant pas visibles.) Les écarts entre colonnes mélangent mode, palier et fréquence du GPU.

## Comparaisons de paliers et de modes (écrit avec le code)

1. Ordre aller-retour a b c c b a, 8 s de chauffe + 15 s mesurées par tranche : toujours 30 s par variante, 138 s au lieu de 114. Une dérive thermique régulière pèse pareil sur chaque variante (pas un saut de fréquence du GPU).
2. Cadence tenue : celle de la première image de l'essai. La règle des saccades ne la change plus en cours d'essai ; la chaleur « élevée » la baisse toujours à 30, et le bilan dit alors NON COMPARABLE.
3. Le bilan donne l'état thermique du début et le plus haut, le temps de jeu depuis l'essai précédent, annulé compris (l'arrière-plan n'est pas compté), et prévient quand les i/s ne départagent rien.
4. Temps par passe séparés par palier et mode (images de chauffe comprises ; non compilé).

Coût : O(1) par image, aucune allocation de plus côté cœur. Écarté : imposer un repos entre essais (l'état thermique n'a que 4 crans, l'attente serait arbitraire) ; forcer 30 i/s (le palier sobre tient 60, la colonne i/s servirait à rien).

## Prochains gains GPU (estimés, non mesurés, non additifs)

| Rang | Passe (0.14.0) | Piste | Estimation | État |
|---|---|---|---|---|
| 1 | scène, sommets 5,3 à 6,8 ms | moins de sommets au loin (release/0.15), maillage du sol (perf/sol) | 1 à 2 ms | chez les autres agents |
| 2 | scène, pixels 4,5 à 7,5 ms | opaque avant `discard` (preuve d'égalités de profondeur à faire) | 0,3 à 1 ms | reporté (`optim-pixels.md`) |
| 3 | herbe, calcul 1,1 à 2,0 ms | rejet des brins hors champ avant toute lecture de texture | 0,2 à 0,7 ms | **codé**, non compilé |
| 4 | ombres, environ 1 ms par image en moyenne | tri plus fin des projeteurs | 0,2 à 0,4 ms | à étudier |
| 5 | finale 1,4 ms | 5 lectures d'accentuation, table, tramage | rien à image identique trouvé | laissé |

### Rejet précoce des brins (`grass_cull`)
Avant : 7 lectures de texture (contact, 2 de stature, 4 de vent) puis `blade_out`. Le genou et la pointe restent à moins de `reach = h·1,68·√(1+0,5625·l²)·1,01` de la racine (h avant stature, 1,68 = 1,40 × 1,20, `l = bend + 0,95·vent`). Si la racine dépasse un plan de plus de `reach` + le plus grand rayon possible, les trois points sont dehors : `blade_out` aurait rejeté. Liste dessinée identique. Coût ajouté aux brins gardés : jusqu'à 6 plans (produit scalaire et longueur) et la transposée ; gain selon la part des brins hors champ, non mesurée. L'équivalence est relative à `blade_out`, avec la même matrice (gigue comprise) ; l'herbe n'a pas de passe d'ombre, et les positions de l'image précédente ne servent qu'au mouvement des brins gardés. `core/tests/grass_cull_bound.rs` relit les constantes du shader et échoue si la marge ne couvre plus le brin le plus haut et le plus couché (il ne lance pas le GPU). Image à confirmer par `testSameAsBaselineShaders`.

## Capture de la 0.20.0 sur iPhone 13 (iOS 27.3) : modes, et coût de MetalFX temporel

« Comparaison des modes », 30 s chacun, premier essai de la séance, chaleur nominale puis modérée (l'app écrit PRUDENCE : la chaleur a monté pendant l'essai).

| mode | i/s | images >20 % | pire ms | GPU ms | CPU ms | k tri |
|---|---|---|---|---|---|---|
| temporel | 40,3 | 46,6 % | 47,9 | 31,2 | 5,8 | 1369 |
| MSAA | 56,0 | 6,7 % | 48,0 | 21,7 | 5,6 | 1368 |
| spatial | 47,7 | 24,7 % | 47,9 | 29,8 | 6,1 | 1369 |

Par passe : MetalFX temporel 8,5 à 9,9 ms, spatial 5,3 ms ; « attente avant MetalFX » 0,02 à 0,05 ms. 3D 1696×782, écran 2532×1170. Mémoire 718 Mo, pic 731 (Metal 573). Les passes se recouvrent : ne pas les additionner. L'écart de GPU temporel − MSAA (9,5 ms) est du même ordre que la passe MetalFX ; cadences et fréquences du GPU peuvent différer, ce n'est pas une preuve.

### Ce que fait le temporel (lu dans le code ; rien compilé, rien mesuré ici)

Algorithme, par image : la scène est tirée à 1 échantillon avec décalage de Halton (18 positions à 0,67), écrit couleur, mouvement et profondeur ; MetalFX (boîte fermée d'Apple) combine ces entrées avec son historique et écrit 2,96 M pixels à partir de 1,32 M. Coût fixe par image, indépendant des triangles.

| Réglage (`Targets.swift`) | État | Verdict |
|---|---|---|
| Couleur et sortie `rgba16Float` (environ 10,6 et 23,7 Mo) | HDR linéaire, courbe en passe finale | un format plus étroit change l'image |
| Profondeur `depth32Float`, mouvement `rg16Float` (5,3 Mo chacun) | gardés (`.store`) en temporel seulement | nécessaires |
| Usages des textures | ceux que le scaler demande, plus rendu et lecture | rien à retirer |
| Masque réactif | non activé (défaut) | rien à économiser |
| Exposition automatique | activée | la remplacer par `exposureTexture` change possiblement l'image ; gain inconnu : non fait |
| Taille de sortie | taille de l'écran | la réduire baisse la résolution : écarté |
| Résolution dynamique | non activée | rien à économiser |
| `fence` | nil hors mesure (1 image sur 7 en a une, pour chronométrer) | pas d'attente notable |
| Création du scaler | seulement si mode ou taille change | pas de coût par image (CPU MetalFX 0,11 ms) |
| `requiresSynchronousInitialization` | défaut (faux) | ne concerne que les premiers instants après la création |

Conclusion : **aucun changement de code**. Je n'ai trouvé aucun réglage qui réduise le coût de la passe à image identique ; les 8,5 à 9,9 ms sont le travail interne de MetalFX à cette taille. Gain : 0 ms.

Documentation Apple lue (developer.apple.com/documentation/metalfx/, pages `mtlfxtemporalscalerdescriptor/isautoexposureenabled`, `…/requiressynchronousinitialization`, `mtlfxtemporalscalerbase/exposuretexture`, `…/reactivemasktexture`, `…/fence`, `…/outputtextureusage`) : elle ne chiffre aucun coût.

### Comparer temporel et MSAA sur l'iPhone (le défaut reste temporel)

Bouton « Mode » : temporel → MSAA → spatial. Même lieu, même heure de jeu, téléphone refroidi ; regarder en marchant puis à l'arrêt, et filmer l'écran si un défaut apparaît.

Différences attendues d'après le code (à confirmer à l'œil) :
- MSAA 4× puis agrandissement bilinéaire avec netteté 0,18 ; temporel : netteté 0,12.
- Textures : le temporel a un biais de mip d'environ −1,1, le MSAA aucun. MSAA probablement plus flou (pavés, murs, bois au loin).
- Fils fins, herbe, toits et feuilles au loin : MSAA peut scintiller davantage en mouvement.
- Fondus de détail (arbres, objets qui changent de niveau, héros près de la caméra) : en MSAA la trame est fixe, donc des points peuvent se voir ; en temporel elle est moyennée.
- Temporel : chercher des traînées derrière le héros, les créatures, l'eau, la fumée, et du tremblement sur les détails fins.
