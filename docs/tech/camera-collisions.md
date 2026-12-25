# Collisions et caméra (branche `fix/camera-collisions`)

État au 25/12/2026, après fusion de `origin/main` (1036594). **Rien n'a été essayé sur iPhone.**

## Fait
- Collisions à plusieurs niveaux (`core/src/walk.rs`, format `floors` v1) : sols, trémies, volées, paliers, murs et garde-corps par étage, plafonds. Glissement le long des murs ; une position n'est prise que si elle est libre.
- Caméra (`core/src/player.rs`, `sight.rs`) : balayage d'une sphère (0,25 m) dans un champ de distance calculé à la cuisson, meubles compris ; elle reste dans la pièce ; recul progressif ; si la place manque, elle monte ou tourne.
- Objets fins (< 0,9 m de large) tramés quand ils cachent le héros (`village.rs`).
- Saut (H 1,1 m, T 0,32 s, coyote 0,12 s, mémoire 0,15 s), sprint automatique, recentrage, anticipation.
- Cuisson (`scripts/cook_village.py`, demande scipy) : sections `LEVL` et `DIST` (4,9 Mo, chargés en mémoire).

## Testé (VPS, village cuit depuis l'art de 1036594, 25/12 à 04:27)
| Contrôle | Résultat |
|---|---|
| `cargo test` de `core` (hors robot), avec `NOOLUME_VILLAGE` | 62 réussis, 0 échec |
| `cargo test` de `core/ffi` | 2 réussis |
| Pièces atteintes à pied depuis la rue (grille 10 cm), test bloquant | 33 sur 33 |
| États sans retour vers la rue, même test | 0 |
| `floors.check` (côté art) | tout atteint |
| Robot complet (`core/src/robot.rs`) | exécuté en entier |

Le robot affiche des nombres et **n'échoue sur aucun seuil**.

### Robot, avant et après
« Avant » = ancien code sur l'ancien village (17 pièces, sans étage) : comparaison indicative seulement.

| Mesure | Avant | Après |
|---|---|---|
| Cellules explorées / pièces atteintes | 63 725 / 17 sur 17 | 61 615 / 33 sur 33 |
| Héros qui ne bouge pas | 1 | 0 |
| Cellules sans retour | 5 | **14** |
| Pas traversant un triangle (marche + saut) | 776 (pas de saut) | 324 + 372 |
| Chutes sous le sol | 0 | 0 |
| Vues : caméra à moins de 0,12 m d'un triangle | 10 348 / 238 086 | 2 188 / 237 762 |
| Vues : héros masqué | 20 063 | 186 |
| Vues : caméra sous le sol | 0 | 0 |
| Vues : bras < 0,8 m | 1 933 | **23 334, dont 13 260 à l'intérieur** |
| Sauts de l'œil > 0,6 m en une image, en tournant | 5 462 | **10 272** (sur 1 651 125) |
| Sauts > 0,5 m par rapport au héros, en marchant | 142 | **2 266** (sur 1 039 108) |
| Recul du bras > 0,5 m en une image | non mesuré | 0 |

## Comparaison à lieux égaux (même village, mêmes 4 403 endroits, mêmes images)
Caméra de `main` portée telle quelle dans `core/src/main_camera.rs` ; le déplacement est celui de la branche pour les deux. Avant correction :

| Zone | Caméra | Dans la géométrie | Héros masqué | Bras < 0,8 m | Sauts en tournant | Sauts en marchant |
|---|---|---|---|---|---|---|
| Rue (319 332 vues) | main | 13 089 | 24 156 | 1 641 | 5 564 | 126 |
| Rue | branche | 1 331 | 119 | 11 858 | 10 136 | 1 913 |
| Pièce au rez (11 700) | main | 4 703 | 2 300 | 3 575 | 78 | 44 |
| Pièce au rez | branche | 463 | 5 | 6 921 | 92 | 207 |
| Étage (12 402) | main | 3 553 | 1 788 | 12 084 | 3 | 2 |
| Étage | branche | 1 447 | 132 | 10 810 | 44 | 146 |

Lecture : les reculs viennent de la caméra, pas des étages. `main` garde un bras long parce qu'elle traverse les obstacles.

## Algorithme de la correction (écrit avant de coder)
La caméra ne fuit plus les obstacles : elle garde sa distance et l'obstacle devient tramé.
1. Longueur voulue = balayage unique dans le champ, bornée à [1,3 m ; bras nominal] (2,1 m dedans).
2. Raccourcissement lissé (demi-vie 0,1 s), au plus 9 m/s ; allongement après 0,3 s libre et 0,15 m d'écart (hystérésis), demi-vie 0,35 s. Même plafond de vitesse sur le point visé et sur le passage dehors/dedans.
3. Suppression de la recherche montée/écart sur le côté (jusqu'à 30 balayages par pas, cause de sauts).
4. Découpe tramée : quand le balayage dit que la vue est gênée (ou l'œil à moins de 0,15 m), le point visé est publié dans `detail[1..3]` ; le fragment du village est jeté s'il est à moins de 0,5 m de l'œil, ou devant le héros (plus de 0,35 m) à moins de 0,6 m de l'axe œil-héros. Pipeline avec `discard` seulement dans ces images.
Coût par pas : O(1), 2 balayages (4 en marchant), contre une trentaine au pire ; par image découpée : une dizaine d'opérations par fragment du village (GPU non mesuré).
Écartés : bras collé (vue cassée), trame par instance (efface toute la maison), plan proche avancé (coupe le sol).

## Coût
- Pas + vue (robot) : 9,7 µs avant, 27,6 µs après. Charges de machine différentes : ordre de grandeur seulement.
- `examples/bench` (25/12 à 02:27, avant les derniers correctifs de marche et les derniers arts), avant → après : village immobile 214 → 221 µs, rotation 1328 → 1221 µs, marche 1254 → 1252 µs. Allocations par image : 0 → 0, 45 → 46, 38 → 45 ; l'écart en marche n'a pas été expliqué.
- L'absence d'allocation dans le pas et la vue vient de la lecture du code, pas d'une mesure dédiée.
- iPhone et GPU : non mesurés.
- Algorithme : le balayage lit le champ (8 octets par échantillon) le long du bras, pour quelques directions par pas ; la marche parcourt linéairement les formes proches. Écarté : marche de rayon contre les seules boîtes (ignore toits, plafonds, meubles). Rédigé après le code, contrairement à `regles-moteur.md` §1.

## Non compilé
- `app/Sources/GameViewController.swift` (geste de saut), `engine/Sources/NoolumeEngine/Renderer.swift` (champ `jump`), `engine/Sources/CNoolumeCore/noolume_core.h` (`NoolumeInput` : 44 → 48 octets).
- Aucune CI lancée (quota épuisé). Les tests de rendu Swift n'ont pas tourné ; le cadrage a changé, les images de référence seront probablement à réenregistrer.

## Reste
1. Sauts de caméra et bras courts (lignes en gras), à l'intérieur en particulier.
2. Traversées de triangles : surtout les instances #2704, #2703, #3 et #2698 (autour de (9,5 ; 3,6), (10,6 ; −3,2), (3,6 ; 14,4)) ; vérifier si la faute est à la collision ou au juge du robot.
3. Cellules sans retour (6 affichées sur 14) : trois à l'étage vers (4,85 ; 15,5 ; y 1,78), deux vers (−11,9 ; 10,5 ; y −0,22), une en (−8,71 ; 3,37). Le test par maison ne les voit pas.
4. Murs non tramés quand la caméra ne peut pas reculer ; héros non effacé sous 0,8 m.
5. Non faits de `camera-mouvement.md` : champ variable, inclinaison automatique (pente, chute), règles de pente, demi-tour et rotation du corps, axe des portes, zone morte et courbe du manche, secousse, touches prédites, panneau de réglages, cadrage de conversation. Amortisseurs à demi-vie au lieu de ressorts critiques ; pas de simulation ≤ 1/60 s sans interpolation ; sprint à 1,45 × la vitesse réglée.
6. Relecture par un autre agent (`regles-moteur.md` §4) : non faite.
7. Essai sur iPhone (critères §8).

## Reprise
`export RUSTUP_HOME=$HOME/.hermes/mcp/rust/rustup CARGO_HOME=$HOME/.hermes/mcp/rust/cargo`

Art : ne pas écrire dans `art/`. Copier `art/village` et `scripts` dans un dossier temporaire, puis `xvfb-run -a python art/village/fetch_assets.py` (Python 3.12 ; numpy, scipy, pillow, moderngl 5.12, glcontext, meshoptimizer). Environ 17 min.

Cuire : `python scripts/cook_village.py <copie>/art/village/out app/Generated/village.nvil`

Tester : `NOOLUME_VILLAGE=$PWD/app/Generated/village.nvil cargo test --release --manifest-path core/Cargo.toml -- --skip robot`

Robot (environ 5 min, machine libre) : même commande avec `robot -- --nocapture` au lieu de `-- --skip robot`.
