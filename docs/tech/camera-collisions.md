# Collisions et caméra (branche `fix/camera-collisions`)

État au 25/12/2026. **Rien n'a été essayé sur iPhone. Les objectifs « zéro traversée » et « zéro blocage » ne sont pas atteints.** Village : art de `main` à la fusion de la 0.12.0, recuit avec ce code. `d08111a` (fenêtres des étages), arrivé ensuite, n'est ni fusionné ni testé.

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

## Critères et nombres
Test : `robot_walks_the_cooked_village` (`core/src/robot.rs`). Il échoue si :
- une mesure de caméra est pire que la caméra de `main` (portée dans `core/src/main_camera.rs`, mêmes lieux, mêmes images, déplacement de la branche) ;
- saut en tournant ou en marchant, recul brusque ou caméra sous le sol : plus de 0 ;
- géométrie, héros masqué, bras < 0,8 m ou vue gênée non découpée dépassent les valeurs atteintes ci-dessous ;
- cellules sans retour, chutes ou pièces manquées : plus de 0 ; héros immobile : plus de 2 ; traversées : plus de 209 à la marche, 736 en saut (**plafonds de non-régression, pas l'objectif**).

Il n'est pas lancé par la CI et se passe en silence sans `NOOLUME_VILLAGE`.

| Zone (vues) | Caméra | Dans la géométrie | Héros masqué | Gêné sans découpe | Bras < 0,8 m | Sauts en tournant | Sauts en marchant |
|---|---|---|---|---|---|---|---|
| Rue (316 368) | main | 11 622 | 23 135 | 27 817 | 87 | 5 502 | 132 |
| Rue | branche | 10 255 | 9 636 | 42 | 9 | 0 | 0 |
| Pièce au rez (10 998) | main | 4 225 | 2 099 | 4 863 | 3 217 | 69 | 44 |
| Pièce au rez | branche | 3 539 | 1 973 | 0 | 3 118 | 0 | 0 |
| Étage (14 508) | main | 4 245 | 1 587 | 4 476 | 14 181 | 0 | 0 |
| Étage | branche | 2 665 | 1 351 | 0 | 10 260 | 0 | 0 |

À lire avec prudence :
- « Géométrie » et « masqué » restent élevés : la caméra tient sa distance et compte sur la découpe, **qui est dans le shader, non compilé**. Sans elle, ces vues sont cassées.
- À l'étage, le bras est sous 0,8 m dans 10 260 vues sur 14 508 (71 %) : mieux que `main`, mais mauvais.
- Les longueurs ont été réglées contre ce robot et ce village.
- Les mesures de la version précédente (696 traversées, 23 334 bras courts) portaient sur un autre village : pas de comparaison directe.

| Déplacement | Branche |
|---|---|
| Pièces atteintes | 33 sur 33 |
| Cellules sans retour (nouvel essai exhaustif, sauts compris) | 0 |
| Héros immobile | 2 |
| Traversées à la marche / en saut | 209 / 736 |
| Chutes | 0 |

Traversées, non résolues : sur un échantillon, presque toutes dans les maisons ou leurs portes, en saut pour la plupart. Essais écartés : sans voxels, 431 / 1 054 ; voxels au sol seulement, 236 / 1 058, 1 cellule sans retour, 1 pièce perdue. Le déplacement de `main` n'a pas été mesuré par ce robot sur ce village.

Dernière exécution, code final : robot réussi ; `cargo test` de `core` hors robot, 78 + 2 réussis ; `core/ffi`, 3 réussis ; 33 pièces atteintes et retour vers la rue (grille 10 cm).

## Coût
- Pas + vue (robot, VPS) : 21,7 µs (27,6 à la version précédente ; 9,7 pour l'ancien code sur l'ancien village). Ordre de grandeur, charges variables.
- Allocations par image : non remesurées depuis la version précédente.
- iPhone et GPU : non mesurés. La découpe ajoute un `discard` sur le village dans les images concernées.

## Non compilé
`app/Sources/GameViewController.swift` (saut), `engine/Sources/NoolumeEngine/Renderer.swift` (champ `jump`, découpe), `engine/Shaders/Scene.metal` (`cut`), `engine/Sources/CNoolumeCore/noolume_core.h` (`NoolumeInput` 48 octets, `NoolumeUniforms.cut`). Aucune CI ; les images de référence seront à revoir.

## Reste
1. Traversées à zéro : faire correspondre les boîtes de collision des maisons à la géométrie dessinée (avec l'art).
2. Les 2 positions où le héros reste immobile.
3. Caméra à l'étage : bras court (pièces basses et étroites).
4. Compiler et essayer sur iPhone ; juger la découpe à l'œil.
5. Non faits de `camera-mouvement.md` : champ variable, inclinaison en pente et en chute, règles de pente, demi-tour, axe des portes, zone morte du manche, secousse, touches prédites, panneau de réglages, cadrage de conversation.
6. Relecture par un autre agent (`regles-moteur.md` §4).

## Reprise
`export RUSTUP_HOME=$HOME/.hermes/mcp/rust/rustup CARGO_HOME=$HOME/.hermes/mcp/rust/cargo`

Art : ne pas écrire dans `art/`. Copier `art/village` et `scripts` dans un dossier temporaire, puis `xvfb-run -a python art/village/fetch_assets.py` (Python 3.12 ; numpy, scipy, pillow, moderngl 5.12, glcontext, meshoptimizer). Environ 20 min.

Cuire : `python scripts/cook_village.py <copie>/art/village/out app/Generated/village.nvil`

Tester : `NOOLUME_VILLAGE=$PWD/app/Generated/village.nvil cargo test --release --manifest-path core/Cargo.toml -- --skip robot`

Robot (environ 5 min) : même commande avec `robot -- --nocapture`. `ROBOT_SPOTS=<fichier>` garde les lieux et saute ensuite l'exploration (et donc les critères de déplacement).
