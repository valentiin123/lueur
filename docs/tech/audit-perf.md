# Audit des performances du moteur (relecture, 24/12/2026)

Lecture seule du code au commit `d303d03` (les numéros de ligne s'y rapportent ; le travail 0.9.0 en cours peut les décaler).

## Ce qui est mesuré, ce qui ne l'est pas
- **iPhone 13, 0.8.0, à chaud, 30 i/s** (Valentin) : GPU 24,8 à 26,3 ms, CPU 8,6 à 9,8 ms, 954 à 1717 k triangles, 3D 1696×782, 489 Mo.
- **CPU du cœur, mesuré sur le VPS** (Neoverse, pas un iPhone ; machine chargée, on retient le minimum de 1500 images à l'arrêt, au départ, avec un `village.nvil` trouvé dans le scratch) : 3,29 ms, dont **plantes 2,29**, village 0,70, herbe 0,19, terrain 0,07. Seules les proportions comptent.
- **Comptes à cette vue** : 68 068 plantes parcourues pour 5 546 visibles, 66 en ombre proche, 6 919 en ombre lointaine ; 566 cellules. Triangles : plantes 412 k, village 366 k, herbe 230 k ; ombre lointaine des plantes 361 k (hors sol et village).
- **GPU par passe : rien de mesuré.** Tous les gains GPU ci-dessous sont **estimés** et ne s'additionnent pas.

## Avant tout : fiabiliser la mesure
`PassTimer` (nouveau dans `d303d03`) est la bonne base, avec un biais : il lit une image sur 6 (`Renderer.swift`, `frameNumber % 6`) et l'ombre lointaine est redessinée une image sur 6 (`core/src/game.rs:300`). Les deux compteurs avancent ensemble : on mesure toujours, ou jamais, les images avec ombre lointaine. **Lire une image sur 7**, afficher le nombre d'échantillons, et diviser l'ombre lointaine par 6 pour son coût moyen. Les étages sommets et pixels se recouvrent : leur somme n'est pas le temps de l'image.

Méthode pour chaque point : même lieu, même cadence, téléphone au même état thermique, 30 s avant et après, temps par passe + CPU ; et comparaison d'images sur les vues de `Renderer.views` (identiques au pixel, ou écart expliqué).

## Plan priorisé

### 1. Plantes : culling par cellule, liste lointaine seulement quand elle sert
- Où : `core/src/planner.rs:258-325`.
- Coût : chaque image, les 68 k plantes passent par `sqrt`, `hypot` et jusqu'à 3 tests de volume ; 132 `Vec` créés ; la liste lointaine (6 919 instances de 64 o) est reconstruite et copiée vers le GPU alors qu'elle n'est dessinée qu'une image sur 6. Environ 70 % du CPU du cœur (mesuré VPS) ; **estimé** 4 à 6 ms sur l'iPhone chaud.
- Correction : boîte englobante par cellule, calculée à la génération ; cellule hors vue et hors ombre : sautée ; entièrement dedans : pas de test par plante. Taille, centre et rayon calculés une fois. Listes construites pour l'ombre lointaine seulement si `update_far` ; listes réutilisées (`clear`, pas `Vec::new`). Garder le dernier total lointain pour le budget d'herbe (`planner.rs:365`), sinon l'herbe change.
- Gain **estimé** : CPU du cœur −40 à −60 %. Image : identique (culling conservateur). Test : mêmes listes qu'avant sur une marche enregistrée ; temps « plan ».

### 2. Ombres : ne redessiner que ce qui a changé
- Où : `engine/.../Renderer.swift:454-456`, `core/src/game.rs:128-137` et `296-303`.
- Constat : les ombres n'ont **aucune animation** (`plant_shadow_vertex` et `village_shadow_vertex` n'appliquent ni vent ni balancement ; seules les portes bougent). Le soleil est fixe. Pourtant la cascade proche (2048²) est redessinée à chaque image, la lointaine toutes les 6 images, même immobile. La lointaine coûte **estimé** 0,6 à 0,9 M triangles à chaque fois (pics).
- Correction, étape 1 : sauter la passe si matrice et liste des projeteurs sont identiques (immobile : coût nul). Étape 2 : carte un peu plus grande à **taille de texel égale** (ex. 2560² au lieu de 2048² pour la proche), centre accroché à une grille grossière, redessin quand la marge est consommée ou les projeteurs changent. Il faut aussi accrocher la profondeur (`game.rs:134`, `dot(focus, sun)` ne l'est pas) et calculer le fondu des cascades autour du foyer courant dans le shader. Lointaine : de préférence étalée sur plusieurs images dans une seconde texture, puis échange.
- Gain **estimé** : GPU 2 à 5 ms en marchant, plus à l'arrêt ; moins de chauffe. Mémoire : +9 Mo (proche en 2560²). Image : identique à texel et biais égaux. Test : captures immobile et en marche, `ombre proche` / `ombre lointaine`.

### 3. Plantes opaques hors du shader à `discard`
- Où : `Scene.metal:551` (`plant_fragment`, `discard` lignes 554 et 578), `Renderer.swift:509-510`.
- Coût : troncs, rochers et plantes non frangées passent par le même pipeline que le feuillage découpé, ce qui réduit l'élimination des surfaces cachées. **Estimé** 1 à 3 ms en forêt.
- Correction : deux pipelines (constante de fonction) ; au chargement, séparer les indices de chaque maillage en « plein » et « frangé » ; tirer d'abord tout le plein (hors fondu), puis le découpé. Ordre Apple : opaque, puis `discard`/alpha test, puis transparent (WWDC20 10632). Une pré-passe de profondeur n'est pas conseillée pour cela par la même session.
- Image : identique. Test : `scène (pixels)` en forêt.

### 4. Herbe : sortir des sommets et des pixels ce qui est fixe par brin
- Où : `Scene.metal:380-381`, `446` (3 lectures de bruit fixes, refaites à chacun des 3 à 7 sommets) ; `Scene.metal:462-475` (`meadow_color`, 5 lectures par pixel, + 2 pour les nuages).
- Coût **estimé** : environ 1 M de lectures par image côté sommets ; 5 à 10 M côté pixels.
- Correction : stature, largeur de plage et teinte cuites dans `Blade` au semis (`meadow::blades`, avec le même bruit) ; couleur de prairie à la racine du brin cuite de même (la part dépendant de la distance, les points de fleurs, reste calculée). Vent : 4 lectures par sommet (2 instants) ; celui de l'image précédente ne sert qu'en temporel.
- Gain **estimé** : 1 à 2 ms. Image : le grain `p/1,9` devient constant par brin : **à valider par comparaison** ; sinon l'interpoler par sommet. 4 o de plus par brin.

### 5. Élimination des faces arrière
- Où : aucun `setCullMode` dans le moteur : les deux faces de tout sont traitées (scène et ombres).
- Correction : `.back` pour le terrain et les maillages fermés (après vérification du sens), `.none` pour brins, feuilles, tissus, eau. Il faut un drapeau par maillage posé au cook.
- Gain **estimé** : 0,5 à 2 ms (tuilage, et pixels de troncs dans le pipeline à `discard`). Image : identique seulement si les maillages sont fermés : comparer toutes les vues, ombres comprises.

### 6. Génération des cellules hors du fil principal
- Où : `planner.rs:185-216` (`cells` génère en synchrone dans l'image), `generate` ligne 79.
- Coût (VPS) : 9,8 ms pour une cellule d'arbres, jusqu'à 2 par couche et par image ; pire image de 65 ms sur la marche de `core/examples/timing.rs` (machine chargée). Ce sont des à-coups, pas la moyenne.
- Correction : file de fond comme l'herbe (`Caches.swift`), avec marge de chargement pour que la cellule soit prête avant d'être vue ; chargement complet inchangé au démarrage.
- Gain : à-coups. Image : identique si la marge suffit (test : aucune cellule visible en attente sur marche rapide).

### 7. Précision `half` dans les shaders
- Où : `Scene.metal` entier : aucun `half`.
- Correction : couleurs, normales, poids et échantillons en `half`, littéraux en `h` ; positions, UV monde et temps restent en `float`. Commencer par `ground_fragment`, `village_surface`, `screen_fragment`. Apple : « Apple GPUs are optimized for 16-bit data types » (WWDC20 10632).
- Gain **estimé** : 5 à 15 % du temps pixel s'il est limité par le calcul. Image : écart à mesurer (≤ 1/255), attention aux accumulations HDR et au bruit/hachage.

### 8. Sol : lectures et calculs à poids nul
- Où : `Scene.metal:62` et `219` (même lecture `noise(p/13)` faite deux fois) ; `255-270` (forêt, sable, roche, neige calculés même quand leur poids est nul) ; `ground_fragment` environ 20 à 28 lectures, ombre comprise.
- Correction : passer `mid` à `meadow_color` ; brancher sur les poids (lectures avec gradients explicites dans les branches). À terme : composantes fixes du sol cuites par tuile (à n'envisager que si la mesure montre que le sol domine).
- Gain **estimé** : 0,3 à 1 ms. Image : identique.

### 9. Village CPU
- Où : `core/src/village.rs:569-604` et `608-823`.
- Coût : 0,70 ms VPS. Listes `Vec<Vec>` allouées chaque image (`625-627`) ; `hidden` teste les pièces pour chaque occulteur (`576`) ; `special.contains` et `forced_far.contains` linéaires ; instances recopiées même inchangées.
- Correction : drapeaux précalculés au chargement, listes réutilisées, liste lointaine seulement à la mise à jour, grappes hors volumes rejetées d'un bloc.
- Gain **estimé** : 0,5 à 1 ms sur iPhone. Image : identique.

### 10. Petits travaux refaits à chaque image
- `world.height` (≈ 2 µs VPS) pour chaque nœud et cellule d'herbe (`planner.rs:242`, `347`) : mettre en cache par clé. **Estimé** < 0,5 ms.
- `Caches.swift:77` alloue un tableau à chaque `find` ; `104-105` deux tableaux par image.
- `Scene.metal:528-529` : `sway` calculé deux fois même à poids nul (troncs, rochers) ; `535` : `pow(…, 2.2)` par sommet, à cuire dans la couleur.
- Nuages : 2 lectures par pixel (`cloud_shade`) ; par sommet pour l'herbe, à comparer.

### 11. À essayer, non démontré
- `Targets.swift:70`, `isAutoExposureEnabled` : MetalFX calcule une exposition à chaque image (documentation Apple) alors que la scène n'en change pas. Essayer une `exposureTexture` 1×1 ; coût et effet sur la rémanence **inconnus**.
- Sorties MetalFX et scène en `rgba16Float` (sortie 2532×1170 ≈ 24 Mo écrits puis relus par image). Un format 32 bits réduirait la bande passante, mais la prise en charge par MetalFX et le risque de bandes ne sont pas vérifiés.

## Déjà correct, ne pas y toucher
- Actions load/store de la passe scène et des ombres ; MSAA en `memoryless`.
- Ciel cuit en panorama ; courbe tonale en table, brouillard coupé sous 25 m et ombre sautée en intérieur (`d303d03`).
- Opaques du village avant les découpés ; drawable demandé tard ; 3 images en vol.
- Ordre des indices du village : ACMR 1,11 (cache de 32, minimum 1,02) : inutile de le réoptimiser.

## Sources Apple consultées
- WWDC20 10632, « Optimize Metal Performance for Apple silicon Macs » : https://developer.apple.com/videos/play/wwdc2020/10632/ (ordre de tirage, pré-passe, load/store, 16 bits).
- `isAutoExposureEnabled` : https://developer.apple.com/documentation/metalfx/mtlfxtemporalscalerdescriptor/isautoexposureenabled
