# Déplacement, caméra et interactions

24/12/2026. Complète `gdd.md` §3 et §4. **Toutes les valeurs sont des départs, non essayés.** Unités : m, s, degrés, points d'écran (pt). « Demi-vie » (h) = temps pour parcourir la moitié de l'écart.

## 1. État du code (lu dans `core/src/player.rs`, `village.rs`, `GameViewController.swift`)

Vitesse unique 4,2 m/s lissée (h ≈ 0,08 s) ; pas de saut ; `dt` variable ; un mur qui ne se résout pas fige le pas ; bras de caméra 5,2 m dehors et 2,1 m dedans, coupé net par un rayon fin, rallongé en douceur ; pas d'anticipation ni de recentrage ; manche de 55 pt sans zone morte ; regard à 0,0055 rad/pt.

## 2. Lissage et simulation

- Simulation à pas fixe 60 Hz, rendu interpolé [S1].
- Deux outils, jamais de `lerp` à facteur constant par image [S2] :
  - amortisseur : `x += (but − x) · (1 − 2^(−dt/h))` ;
  - ressort critique (position et vitesse, sans dépassement) pour la caméra.
- Profil de saut calculé depuis la hauteur H et le temps de montée T : `g = 2H/T²`, `v0 = 2H/T` [S3].

Coût CPU de tout ce document : ≤ 0,2 ms (estimé) ; GPU : nul.

## 3. Déplacement

| Réglage | Départ |
|---|---|
| Allures (manche 0 → 1, continu) | pas 0,9 ; trot 2,0 ; course 3,8 m/s ; sprint 5,5 après 1,5 s de course droite (virage cumulé < 30°) |
| Accélération | 0 → 3,8 en ≈ 0,25 s (14 m/s² au plus) |
| Freinage | 20 m/s² ; arrêt en < 0,2 s |
| Demi-tour (> 135°, au-delà de 3 m/s) | freinage 25 m/s², pivot, repartir |
| Rotation du corps | 720°/s à l'arrêt, 360°/s en course |
| Inclinaison en virage | jusqu'à 10°, h 0,1 |
| Contrôle en l'air | 50 % de l'accélération, élan conservé |
| Capsule | rayon 0,30, hauteur 0,9 (à ajuster au héros) |
| Marche franchie seule | ≤ 0,30 ; se hisser ≤ 0,9 |
| Saut | H 1,1 ; T 0,32 (g ≈ 21,5 ; v0 ≈ 6,9) |
| Chute | gravité × 1,4 ; vitesse max 15 |
| Sommet | gravité × 0,5 tant que le doigt reste et \|vy\| < 1,0 [S4] |
| Saut court | doigt levé en montée : vy × 0,5 |
| Tolérance après un rebord (coyote) | 0,12 s [S4] |
| Saut mémorisé avant le sol | 0,15 s [S4] |
| Coin au plafond ou rebord | correction latérale jusqu'à 0,15 [S4] |
| Réception | tassement 0,08 s, sans blocage |

**Pentes** (sol lissé sur 3 points sous la capsule)

| Pente | Effet |
|---|---|
| 0 à 15° | vitesse normale, corps aligné à 50 % (h 0,15) |
| 15 à 40° | montée × (1 → 0,6), descente × (1 → 1,15) ; sol « collé » si écart < 0,35 |
| 40 à 48° | montée impossible, on longe |
| > 48° | glisse (sortie sous 42°, hystérésis), jusqu'à 12 m/s ; le saut garde l'élan |

Animation : vitesse des clips réglée sur la distance parcourue ; correction des pieds par cinématique inverse à deux os ; fondus 0,1 à 0,2 s, aucun clip ne bloque la commande.

## 4. Caméra

Principes : on joue sans la toucher ; elle ne surprend pas ; l'horizon reste droit ; le joueur garde la priorité [S5][S6].

### 4.1 Cadrage et ressorts

| Réglage | Départ |
|---|---|
| Distance | 4,6 à l'arrêt ; 5,0 en course ; 5,6 en sprint (h 0,4) |
| Point visé | 1,15 au-dessus des pieds ; héros un peu sous le centre |
| Champ (réglage actuel) | 52 ; +4 en sprint (h 0,3) ; option pour le désactiver |
| Inclinaison automatique | −8° ; −14° en descente ; −4° en montée ; −18° en chute de plus de 0,5 s (h 0,5) |
| Bornes d'inclinaison | −40° à +15° |
| Suivi horizontal (ressort critique) | h 0,08 ; retard maximal 0,6 |
| Suivi vertical au sol | h 0,15 (les marches ne secouent pas) |
| En l'air | hauteur figée à celle de l'appui, fenêtre morte +1,2 / −0,6 ; reprise à la réception [S7] |
| Secousses | aucune à la marche ; réception haute seulement, ≤ 0,05 m, désactivable |

### 4.2 Anticipation et recentrage

| Réglage | Départ |
|---|---|
| Décalage avant | vitesse × 0,25 s, plafond 1,0 m, h 0,35 (dans le plan du sol) |
| Recentrage en lacet | après 1,5 s sans geste caméra, vitesse > 1 m/s |
| Vitesse du recentrage | h 1,2 s, plafonnée à 60°/s ; rien si le manche pointe vers la caméra (± 45°) |
| Course de côté | la caméra tourne d'elle-même, ≤ 35°/s |
| À l'arrêt | ne bouge pas |
| Repère manche | lacet figé au début de la poussée tant que la caméra tourne seule, pour ne pas courber la trajectoire |

### 4.3 Obstacles

1. **Balayage d'une sphère** de rayon 0,25, du point visé vers la caméra, contre boîtes (élargies du rayon) et relief. Remplace les 52 petits pas sur un point ; coût : une douzaine de boîtes, 3 rayons.
2. Rapprochement rapide : h 0,03, et immédiat si le héros serait caché. Éloignement : h 0,35, après 0,2 s de voie libre.
3. **Moustaches** à ± 18° : un côté bientôt bouché fait tourner doucement de l'autre côté (≤ 45°/s), sauf geste du joueur dans la seconde.
4. Distance minimale 1,2 ; en dessous, monter et regarder plus bas. Le héros s'efface en trame sous 0,8.
5. Objets fins (troncs, poteaux, clôtures, herbe) : pas de rapprochement ; s'ils masquent le héros, fondu tramé 0,15 s. PNJ : jamais d'obstacle.
6. Plan proche : ne jamais couper un mur ni passer sous le sol ou l'eau (garde 0,35).

### 4.4 Intérieurs

| Réglage | Départ |
|---|---|
| Détection | volumes de pièce déjà présents ; mélange sur 0,6 m de part et d'autre de la porte, h 0,25 |
| Distance | 2,1 (actuel) ; point visé 0,95 ; inclinaison −16° ; champ +6 |
| Position | gardée dans la pièce une fois le héros à plus de 0,9 m des murs (logique actuelle) |
| Passage de porte | recentrage doux dans l'axe de la porte à moins de 1 m |
| Pièce étroite | monter vers le plafond (moins 0,15) plutôt que coller au dos |
| Recentrage automatique | désactivé dedans |
| Murs gênants restants | fondu tramé 0,15 s |

### 4.5 Cadrages particuliers

Conversation (§7) : transition de 0,5 s vers un trois-quarts à 2,5 m montrant les deux ; vue : sur quelques points hauts, recul à 7 m ; tout geste ou le manche reprend la main.

## 5. Tactile

| Réglage | Départ |
|---|---|
| Manche flottant | moitié gauche ; zone morte 6 pt ; pleine amplitude 55 pt ; courbe `u^1,4` |
| Manche suiveur | au-delà de 70 pt, l'origine suit le doigt |
| Sprint | automatique (course droite) ; aucun bouton |
| Saut | à droite : au relâchement, ou après 80 ms si le doigt a bougé de moins de 12 pt (GDD) |
| Caméra | glisser à droite, horizontal 0,30°/pt (proche de l'actuel) ; réglage 0,5 à 2 |
| Vertical | GDD : automatique. Le code actuel le permet : proposition, 0,15°/pt, retour à l'automatique après 3 s. **À trancher** |
| Filtrage | aucun lissage sur le regard ; au plus h 0,02 |
| Latence | touches regroupées (`coalescedTouches`) pour la courbe du geste, prédites (`predictedTouches`) pour la caméra seulement, jetées à l'événement suivant [S8] ; < 100 ms du doigt au mouvement, mesuré à la vidéo 240 i/s |
| Cibles | ≥ 44 × 44 pt, commandes masquées tant qu'on ne touche pas [S9] ; hors encoche et barre d'accueil |
| Options | gaucher en miroir, inversion, vibrations légères à la réception et à l'interaction |

## 6. Variantes écartées

Caméra fixée rigidement au héros (secousses) ; ressort sous-amorti (dépassements) ; `lerp` par image (dépend de la cadence) ; caméra physique poussée par les collisions (accroche) ; caméra entièrement manuelle (deux pouces occupés) ; rails et caméras placées à la main partout (monde ouvert ; à garder pour quelques lieux) ; bouton de saut fixe (le GDD le veut invisible ; à revoir si les essais de gestes échouent) ; motion matching (pas assez d'animations).

## 7. Interagir avec les habitants et les animaux

- **Cible** : à moins de 2,0 m, score = distance + angle au regard ; une seule à la fois, marquée par la tête qui se tourne et un petit repère. Hystérésis 0,3 m.
- **Geste** : toucher la cible (GDD) ; un toucher sur elle ne saute pas.
- **Déroulé** : le héros se tourne (≤ 0,3 s), l'habitant s'arrête et regarde, cadrage §4.5 ; réaction, geste, son, bulle courte facultative. S'éloigner au manche quitte immédiatement, rien n'est imposé.
- **Activités V1** : saluer, recevoir une direction (l'habitant montre un lieu), rapporter un objet, caresser le chat ou le chien, faire s'envoler les oiseaux.

Comportements et coûts : `../tech/plan-rendu-suivant.md` §5.

## 8. Critères d'acceptation sur iPhone 13

- Valentin fait 5 minutes de village et de pré **sans toucher la caméra** et sans la perdre ni voir à travers un mur.
- Entrer et sortir des 17 maisons : aucune coupe, aucun cadre de porte plein écran, aucun saut de distance.
- 20 sauts au bord : aucun « j'avais appuyé » ; aucun saut déclenché en tournant la caméra, et inversement.
- Parcours rejoué (entrées enregistrées) : jamais de recul de caméra > 0,5 m en une image hors obstruction, identique à 30 et 60 i/s.
- Monter, descendre, glisser : aucun décrochage du sol, aucun tremblement.
- Mesure de latence < 100 ms.

Un panneau de réglages (valeurs ci-dessus, modifiables en jeu, journalisées) fait partie du lot.

## 9. Sources

Ouvertes le 24/12/2026, le plus souvent en partie.

- [S1] Fiedler : https://gafferongames.com/post/fix_your_timestep/
- [S2] Holden, ressorts : https://theorangeduck.com/page/spring-roll-call
- [S3] Pittman, Building a Better Jump (GDC 2016) : https://archive.org/stream/GDC2016Pittman/GDC2016-Pittman_djvu.txt
- [S4] Thorson, Celeste & Forgiveness : https://maddymakesgames.com/articles/celeste_and_forgiveness/
- [S5] Nesky, 50 Camera Mistakes (GDC ; résumé seul lu) : https://gdcvault.com/play/1020460/50-Camera
- [S6] Keren, Scroll Back (caméras 2D, principes transposés) : https://www.gamedeveloper.com/design/scroll-back-the-theory-and-practice-of-cameras-in-side-scrollers
- [S7] même article, « platform-snapping » et fenêtre morte.
- [S8] Apple, touches prédites : https://developer.apple.com/documentation/uikit/minimizing-latency-with-predicted-touches
- [S9] Apple HIG, commandes de jeu : https://developer.apple.com/design/human-interface-guidelines/game-controls
