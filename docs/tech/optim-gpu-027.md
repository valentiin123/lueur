# GPU par image, à image égale (branche `perf/gpu-027`, 27/12/2026)

Base `af9bad5` (0.23). **Rien n'est mesuré sur iPhone. Swift : non compilé.** Aucun shader Metal modifié.
Les comptes viennent du VPS (village et nature de l'IPA 0.23, palier par défaut). La règle 1 n'a été tenue
qu'en partie : cette note est écrite après le code.

## Codé

### Eau : seulement les quads qui atteignent l'eau
Avant : chaque nœud de sol dont le point le plus bas est sous 5 cm redessinait toute sa grille (2 048
triangles) à la hauteur de l'eau, rive sèche comprise.

Algorithme : à la création du nœud, on garde les quads dont au moins un coin, à l'un des deux bouts de la
transition de niveau, est à moins de 5 cm au-dessus de l'eau. Même ordre et mêmes coins que la grille.
Coût : O(1 024 quads), une fois par nœud ; rien de plus par image. Les indices tiennent dans la place libre des
trois pages de 16 Ko du tampon du nœud (5 040 indices, pas d'allocation en plus) ; au-delà, grille entière.

Image égale : sur un quad écarté, le terrain dessiné est au-dessus du plan d'eau ; vu d'un œil au-dessus du
terrain, le rayon traverse le sol avant d'atteindre l'eau, et le test de profondeur rejetait ces pixels.
**Raisonnement, pas une comparaison d'images.** Suppose que la caméra ne passe jamais sous le sol.

### Ombre lointaine : le sol hors de sa boîte n'est plus soumis
Avant : la cascade lointaine dessinait tous les nœuds du plan, y compris ceux que le GPU rognait en entier.
Algorithme : bit `NODE_FAR`, le même test de boîte que pour l'ombre proche (`in_shadow`). Coût : au plus une
boîte contre 6 plans par nœud et par image, sans allocation. Carte identique : ces triangles sont hors du
volume de découpe.

### Comptes

| Vue | Eau, triangles par image | Nœuds de l'ombre lointaine, par redessin |
|---|---|---|
| départ, village | 51 200 → 8 972 | 95 → 77, 92 → 74 |
| village est, sud | 43 008 → 7 992, 32 768 → 5 012 | 99 → 80, 87 → 72 |
| place | 45 056 → 8 736 | 90 → 76 |
| loin | 45 056 → 15 840 (+ 3 nœuds en grille entière) | 123 → 92 |

Gains **estimés** : eau 0,05 à 0,2 ms par image (environ 20 000 sommets simples et 40 000 triangles de moins) ;
ombre lointaine 0,1 à 0,3 ms aux seules images de redessin. C'est petit devant 22 à 31 ms.

## Étudié, non codé

| Technique | Chiffre | Pourquoi |
|---|---|---|
| Pré-passe de profondeur (feuillages) | environ 335 000 sommets transformés une 2e fois (compte d'`optim-sommets.md`) ; **estimé** +1,5 à +2,5 ms de sommets | le GPU à tuiles retire déjà les pixels cachés des opaques ; gain pixel inconnu |
| Ombrage par tuiles, cibles sans mémoire | 0 ms | couleur, mouvement et profondeur sont relus par MetalFX ; la passe finale vient après lui |
| Lumières par tuiles ou grappes | 0 ms | lampes cuites dans un volume (2 lectures), aucune liste à trier |
| Occlusion par les bâtiments (plantes, nature) | 0 instance cachée sur 8 vues | compté avec `Site::hidden`, comme pour les grappes du village |
| Occlusion par le relief (nature scannée) | 2 à 9 % de ses sommets ; **estimé** ≤ 0,15 ms | test échantillonné, donc sans preuve d'image égale, et du CPU en plus |
| Résolution ou filtre des ombres | — | inchangés (image) ; le cache existe déjà |
| MetalFX temporel, 9 ms | 0 ms | voir `perf.md`, capture 0.20.0 |

## Reste
CI (compilation Swift, images de référence aux vues `lake` et du ruisseau), relecture par un autre agent
(règle 4), capture iPhone : « scène sommets » et « ombre lointaine ».
