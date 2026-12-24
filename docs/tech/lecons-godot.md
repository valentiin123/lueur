# Leçons de l'essai Godot (24/12/2026)

Godot est abandonné au profit d'un moteur Metal. Ce document garde ce qui reste utile. « Mesuré » : exécuté. « Supposé » : non prouvé. La 0.4.0 n'a pas été compilée.

## Mesures sur iPhone 13 (Valentin)
- 0.2.0, scène de charge, palier Max, 3D native : 59,6 i/s (1 % bas 48), GPU 13,9 à 14,4 ms, CPU 1,2 à 1,5 ms, 68 appels, 398 k triangles, 940 Mo, chaleur nominale, essai arrêté à 3 min 24. Détail dans `perf.md`.
- 0.2.0 et 0.3.0 : démarrage d'environ 20 à 30 s sur un écran bleu vide.
- 0.3.0 : chauffe nette en se promenant. Aucun chiffre relevé.

## Démarrage par phase (VPS, sans écran, donc sans GPU ni shaders)
Temps cumulés depuis le lancement du moteur, en ms.

| 0.3.0 | | Version retravaillée, non livrée | |
|---|---|---|---|
| moteur | 258 | moteur | 356 |
| bruit | 347 | sol, héros | 646 |
| maillages | 435 | arbres, rochers | 962 |
| eau, héros | 620 | village | 1349 |
| monde chargé | 1684 | jouable / monde complet | 1413 / 2441 |

Sous rendu logiciel (llvmpipe), la 0.3.0 mettait 165 s à charger le monde : sans valeur pour l'iPhone.

**Cause des 20 à 30 s : non prouvée.** Supposée : compilation des shaders et pipelines Metal au lancement (aucune précompilation ; la 0.2.0, au contenu très différent, attendait autant). Lu dans le code de Godot 4.8, non essayé : son « shader baker » ne couvre pas les matériaux créés par script.

## Chauffe
**Supposé**, à partir du code de la 0.3.0 : cadence jusqu'à 60 i/s, 0,76 à 1,23 million de triangles et 230 à 390 appels par image, plus une passe de reflet à chaque image quand l'eau était à portée.

## Coûts (VPS, 844×390, ombres comprises, sans village)
Version retravaillée. Triangles (k) / appels. Les temps GPU et CPU n'ont pas été mesurés.

| Configuration | départ (`start`) | forêt | vallée |
|---|---|---|---|
| base | 641 / 405 | 825 / 197 | 881 / 465 |
| sans niveaux de détail des arbres | 1905 / 387 | 784 / 170 | 1759 / 441 |
| sans ombres | 462 / 361 | 422 / 140 | 530 / 421 |
| sans occlusion | 641 / 405 | 905 / 258 | 884 / 470 |
| sans éclaircissage de l'herbe | 678 / 403 | 839 / 197 | 913 / 465 |
| sans arbres | 537 / 203 | 372 / 137 | 543 / 253 |
| sans terrain | 466 / 304 | 733 / 173 | 649 / 323 |
| passe de reflet, en plus | 373 / 299 | 704 / 287 | 638 / 330 |

Cellules d'arbres de 64 m au lieu de 32 m : départ 827 / 325, vallée 1193 / 372. Les petites cellules retirent 22 à 26 % de triangles et ajoutent environ 25 % d'appels.

## À reprendre dans le moteur Metal
- **Gains mesurés** : niveaux de détail et imposteurs d'arbres (jusqu'à 3 fois moins de triangles) ; blocs plus petits pour le hors-champ ; ombres courtes et peu de projeteurs (elles pèsent 26 à 49 % des triangles).
- **Faible ou variable** : éclaircissage de l'herbe (2 à 6 % des triangles) ; occlusion par le relief (nulle en terrain ouvert, 9 % des triangles et 24 % des appels en forêt).
- **Écrit, gain non mesuré** : reflet une image sur deux et plus petit ; textures et normales du sol coupées au loin ; ciel simplifié pour la carte d'environnement ; lumière du jour recalculée 5 fois par seconde ; fondu des niveaux de détail par trame complémentaire ; 30 i/s par défaut ; qualité plafonnée selon l'état thermique, avec remontée après 60 s ; chargement étalé sur plusieurs images.
- **Streaming** : quadtree de tuiles de 64 m à 4 km avec jupes, parent gardé tant que les quatre enfants ne sont pas prêts ; végétation par cellules à graine fixe ; calcul sur des fils Rust, budget d'intégration par image.
- **Démarrage** (propositions, non essayées) : précompiler les shaders (`metallib`, `MTLBinaryArchive`), préparer textures et maillages à la compilation, garder l'image de lancement jusqu'au sol visible, chronométrer chaque phase sur l'appareil dès la première IPA.
- **Image** : MetalFX temporel, que Godot Mobile refuse (`moteur.md`), devient possible.
- **Rendu** : l'herbe uniforme, les cartes de feuilles plates, les ombres de contact faibles et les rives lisses restaient les principaux défauts visuels.

## Réutilisable
- `core/src/world/` (Rust, sans Godot) : `terrain.rs`, `tile.rs`, `scatter.rs`, `noise.rs`. À adapter : ordre des triangles (sens horaire, convention Godot) et tampon d'instances de 20 flottants (format `MultiMesh`).
- `scripts/fetch_assets.py` et `scripts/assets.lock.json` : assets **CC0** vérifiés par SHA-256, liste et licences dans `assets.md`. Fabrique aussi les grappes de feuilles. La fonction `import_settings` est propre à Godot.
- `game/world/shaders/` : herbe au vent et au passage, eau et écume, ciel et nuages, mélange de sols. À réécrire en MSL, la logique se transpose.
- `game/village/` (autre agent, non évalué ici) : scripts d'assets et de maillages, plan avec collisions.

## Travail non commité
La version retravaillée (optimisations, chargement progressif, emplacement du village, précompilation dans la CI) reste dans la copie de travail `~/lueur`. Elle démarre sans écran sur le VPS ; son image n'a pas été vérifiée et la CI modifiée n'a jamais tourné.
