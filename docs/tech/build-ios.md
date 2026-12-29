# Compiler l'IPA iOS

État au 24/12/2026. L'IPA Metal 0.4.0 a tourné sur un iPhone (capture de Valentin, chiffres dans `perf.md`) ; **rien n'a été vérifié sur iPad**.

## Moteur Metal (`.github/workflows/engine.yml`)

Tout vient de fichiers texte, sans Xcode à la main : Rust (`core/ffi`, bibliothèque statique), Swift et MSL (`engine/`, `app/`), projet Xcode généré par XcodeGen 2.49.1 (SHA-256 vérifié) depuis `app/project.yml`. L'icône et l'image de lancement sont rendues par le moteur à chaque build (`scripts/make_app_assets.py`).

### Livré : 0.8.0
`lueur:04-builds/noolume-0.8.0-eb962a1-unsigned.ipa` (34 811 827 octets ; SHA-256 `3f256262fded329bd9e02d002ad5f1f0f6eb46b287e0c3158d01630b0887c866`), run 51659489755, sans `record`, avec simulateurs : 6 tests, 0 échec. Vérifié : arm64, `com.valentiin.noolume` 0.8.0 (8), iOS 16, iPhone et iPad, ni signature ni profil. Dépôt privé (vérifié).

- Lumière indirecte cuite au village (`scripts/bake_light.py`, volume 128×16×128), sauf herbe et plantes du monde.
- HDR linéaire jusqu'à MetalFX (exposition automatique), courbe tonale dans la passe finale.
- Carte `orm.png` lue : rugosité, occlusion, reflet du soleil et du ciel.
- Ciel : atmosphère et nuages calculés une fois au chargement, perspective aérienne.
- Couleurs moins saturées.

**Pas fait** : photoréalisme demandé (le rendu reste dessin animé), matières photoscannées, `art/nature/`, végétation en cartes, facettes, détails au sol, nouvelles ombres de contact, intérieurs.

**Non prouvé sur appareil : tout**, dont temps GPU, chauffe, coût du ciel au démarrage, MetalFX temporel en HDR (jamais exécuté).

### Livré : 0.7.0
`lueur:04-builds/noolume-0.7.0-7172e29-unsigned.ipa` (32 048 510 octets ; SHA-256 `08eb07acc5b0ce57ce68dbe0f349948192df6ad7bc3d8ac0ec4def52ccf939f9`), run [51655474129](https://github.com/valentiin123/noolum/actions/runs/51655474129), sans `record` : 6 tests hors écran, 6 références (écart nul, sauf 0,0002 sur `meadow`). Vérifié dans l'IPA : arm64, `com.valentiin.noolume` 0.7.0 (7), iOS 16, iPhone et iPad, ni signature ni profil. Dépôt resté privé.

- **Démarrage** (simulateur) : chargement hors du fil principal, pipelines compilés en parallèle de la lecture du village. Dernier run : image à 2,2 s (iPhone) et 2,8 s (iPad). Runs 0.7.0 : de 1,5 à 2,8 s, la compilation des pipelines variant de 0,6 à 1,35 s d'un runner à l'autre. **La cible de 2 s n'est pas tenue de façon sûre.**
- **Disparitions** : plus de coupure nette par distance ; ombres triées depuis le soleil, cascades fondues ; tests Rust qui tournent et avancent la caméra (plantes et village ; ni relief ni herbe). Restent des amincissements tramés au loin (derniers arbres, petites plantes, cailloux de moins d'environ 1,5 pixel), l'herbe qui se fond dans le sol à 88 m, et l'absence d'ombres au-delà de la cascade lointaine. Pas d'imposteurs.
- **Village** : v3 commitée (`76e6790`) intégrée ; sa carte `orm.png` n'est pas lue par le moteur.
- **Cadence** : voir `perf.md`.

**Non prouvé sur appareil pour la 0.7.0 : tout**, dont démarrage, temps GPU, chauffe sur 10 minutes, bascule 30 / 60, MetalFX temporel avec le biais de mip (flou corrigé ou scintillement), apparitions en mouvement, iPad.

### Livré : 0.5.0 (J1a)
**0.6.0** : `lueur:04-builds/noolume-0.6.0-37f2271-unsigned.ipa` (33 402 343 octets), village v2 dans le moteur, run 51641456527. Vérifié dans l'IPA : `com.valentiin.noolume` 0.6.0 (6), iOS 16, iPhone et iPad, aucune signature ni profil. Village cuit : 61,9 Mo ; village seul en palier full : 256 k triangles en médiane (354 k au pire), 78 appels de dessin (133 au pire). Simulateur : image à 5,5 s (iPhone) et 2,5 s (iPad), surtout dans la phase « moteur » (+4,3 s et +1,0 s), au-dessus de la cible de 2 s ; cause non cherchée. **Rien de la 0.6.0 n'est prouvé sur appareil.**

Version précédente : `lueur:04-builds/noolume-0.5.0-c77a627-unsigned.ipa` (9 894 257 octets ; SHA-256 `42364b74d7c21a90eb6b86a33971aab8ccc638e63d74d047276aa56632e7d1f3`), run [51630395759](https://github.com/valentiin123/noolum/actions/runs/51630395759). Vérifié : arm64, ni signature ni profil, `com.valentiin.noolume` 0.5.0 (5), iPhone et iPad, iOS 16.0 ; 6 tests hors écran, 4 références identiques (écart 0), lancement dans les simulateurs iPhone et iPad. Dépôt resté privé.

En jeu : moitié gauche = marcher, moitié droite = regarder. Le point en haut à droite ouvre le panneau : Mode (temporel / MSAA / spatial), Palier (0,5 / 1 / 1,5 M), Essai 10 min, Comparer modes, Comparer paliers. Le bilan tient sur une capture. Dans l'app Fichiers : `reglages.txt`, `journal.txt`, `bilan-*.txt`, `mesure-*.csv`. Si MetalFX temporel plante avant la première image, le lancement suivant passe en MSAA (`temporel-echec.txt`, à effacer pour réessayer).

**Non prouvé sur appareil pour la 0.5.0 : tout.** En particulier MetalFX temporel (jamais exécuté : absent du runner et du simulateur ; seuls vecteurs de mouvement et jitter sont testés, par reprojection), le temps GPU à 1 M de triangles (la 0.4.0 prenait 8,94 ms pour 221 k en natif), le démarrage en 2 s (simulateur : 1,26 à 2,0 s, sans valeur pour l'iPhone), les 10 minutes sans chauffe, la mémoire, le toucher, l'iPad.

Écarts avec `moteur-metal.md` : `MTKView` et non `CAMetalDisplayLink` ; tri des instances sur CPU (pas d'ICB) ; relief, herbe et plantes générés à l'exécution (pas de paquets) ; pas de `MTLBinaryArchive` ni de simulation à pas fixe ; gestes à deux zones en Swift ; pas de son ; iOS 16 conservé.

### Précédent : 0.4.0
`lueur:04-builds/noolume-0.4.0-41e4e3d-unsigned.ipa` (742 385 octets ; SHA-256 `7424b23c43f0db60795c40c71c3e364180bd3c75cb250d9d2d58dbc2eb6817ab`), run [51624034165](https://github.com/valentiin123/noolum/actions/runs/51624034165). Vérifié : arm64, ni `LC_CODE_SIGNATURE` ni `_CodeSignature` ni profil, `com.valentiin.noolume` 0.4.0 (4), iPhone et iPad, iOS 16.0, paysage.

L'app : relief, eau, arbres de `core/`, boule blanche à la place du héros (silhouette non validée), ombres. Un toucher affiche FPS, pire image, temps GPU, résolution, état thermique, temps de démarrage, triangles.

### Lancer
```sh
scripts/ci.py <dossier>                  # compare aux références, construit l'IPA, simulateur
scripts/ci.py <dossier> no-simulator     # environ 1 min au lieu de 4
scripts/ci.py <dossier> record           # réécrit les références (artefact `reference/`)
```
Après `record` : **regarder** les images, les copier dans `engine/Tests/reference/`, commiter, relancer sans `record`.

Coût mesuré (durée des jobs, arrondie à la minute) : run 51623129949 (avec simulateur) 4 min, run 51624034165 (sans) 2 min. Dépôt resté privé.

### Ce que la CI vérifie
- Tests Rust de `core/` et `core/ffi`.
- 4 tests XCTest hors écran, validation de l'API Metal activée : 3 images de référence (seuil : écart moyen < 1/255 et < 0,5 % de pixels à plus de 8), rendu répétable, la comparaison échoue bien si la caméra bouge, aller-retour PNG. Les deux runs, sur deux VM, donnent des images identiques (écart 0).
- Sondes GPU (`noolume-probe`, un processus par fonction) et lancement de l'app dans les simulateurs iPhone et iPad (capture et journal).

### Le GPU du runner `macos-26`
« Apple Paravirtual device », VM `VirtualMac2,1`, macOS 26.7.3, Xcode 26.6. Familles annoncées : apple1–5, mac2, common1–3.

| Fonction | Runner (hors écran) | Simulateur iOS | iPhone 13 (attendu, non vérifié) |
|---|---|---|---|
| Rendu, compute avec mémoire de groupe, ASTC 4×4 | OK | OK | oui |
| MSAA 4× `memoryless` | OK | OK | oui |
| ICB (tirage encodé côté CPU) | OK | non | oui |
| Tile shaders | OK | non | oui |
| MetalFX spatial | OK (image unie) | absent du SDK | oui |
| MetalFX temporel | **non** (`supportsDevice` faux) | absent du SDK | oui |
| Mesh shaders | **plantage** (code 139) malgré `mac2` | non | oui |
| Ray tracing | **non** | non | oui |
| Compteurs GPU (`counterSets`) | **vide** | vide | non vérifié |

Non testables en CI : ce qui est marqué « non » ou « plantage », les familles Apple6 et plus, tout temps (première image 111 à 183 ms de GPU, les suivantes 2 à 4 ms : sans valeur), la chauffe, la batterie, la mémoire réelle. ICB encodé par le GPU et arguments indirects : non sondés.

### Vérifiable sur le VPS (arm64, sans GPU)
- `cargo test` de `core/` et `core/ffi` (scène, caméra, statistiques).
- `cargo build --release --target aarch64-apple-ios` produit la `.a` sous Linux (sans édition de liens).
- Contenu de l'IPA (architecture, signature, `Info.plist`) et images de la CI.
- **Pas** de compilation Swift ni MSL, pas de rendu.

### Non prouvé sur appareil
Vu sur iPhone (0.4.0) : lancement après signature, rendu, 59 i/s, GPU 8,94 ms, démarrage 1156 ms, chaleur nominale. Toujours non prouvé : tout sur iPad, chauffe longue, batterie, absence d'écran vide au lancement, zone sûre, rotation, fenêtrage iPadOS 26.

Défauts vus sur les images : rivage en dents de scie, fines traînées d'ombre au loin, brume qui délave le fond.

## Ancienne chaîne Godot (`ios.yml`)

État au 24/12/2026. **Rien n'a été lancé sur un iPhone ou un iPad.** L'IPA est compilée et inspectée, pas testée.

### Résultat
- `lueur:04-builds/noolume-0.3.0-45ba040-unsigned.ipa` (49,7 Mo ; SHA-256 `d67299581296d29102cdd13f57b85c11b0078849b96fc19440902ab5e942a5e9`) : **monde** (`monde.md`), run [51615151241](https://github.com/valentiin123/noolum/actions/runs/51615151241), commit `45ba040`, 2 min 08. Vérifié : arm64 (app et extension), ni signature ni profil, `com.valentiin.noolume` 0.3.0 (3), iOS 16.0, monde et assets dans le `.pck`. Pas lancée sur appareil.
- La CI télécharge les assets CC0 (`scripts/fetch_assets.py`) avant l'export.
- `lueur:04-builds/lueur-0.2.0-3583725-unsigned.ipa` (Drive, 26,6 Mo ; SHA-256 `01cf3103b81aed356dfe2aee1b152746bf546bd8aa4acff24d1eb1832de86d16`) : **scène de charge**, mode d'emploi dans `docs/tech/perf.md`.
- Run [51599923722](https://github.com/valentiin123/noolum/actions/runs/51599923722), commit `3583725`, 1 min 55 ; dépôt resté privé.
- Vérifié : arm64 (app et extension), ni `_CodeSignature` ni profil, iOS 16.0, `MetalHudEnabled`, partage de fichiers activé, scène présente dans le `.pck`.
- Précédente (preuve de chaîne) : `lueur-0.1.0-d0c1170-unsigned.ipa`.

### Contenu vérifié (0.1.0, toujours valable)
- `Payload/Lueur.app/Lueur` : Mach-O arm64.
- `Frameworks/liblueur_bridge.framework/liblueur_bridge` : dylib arm64, `_gdext_rust_init` exporté, liée à l'app via `@rpath`.
- Universelle : `UIDeviceFamily` = 1 (iPhone) et 2 (iPad). Paysage seulement.
- Non signée : ni `_CodeSignature`, ni profil, ni `LC_CODE_SIGNATURE` dans ces deux binaires. Aucun secret dans le workflow.

### Lancer un build
Manuel uniquement (`workflow_dispatch`) : onglet Actions > `ios-unsigned-ipa` > Run workflow, ou
`POST /repos/valentiin123/noolum/actions/workflows/ios.yml/dispatches` avec `{"ref":"main"}`.
Juste après un push, vérifier le `head_sha` du run : un déclenchement immédiat a pris l'ancien commit.
L'artefact `lueur-ipa` est gardé 3 jours.

Étapes (`.github/workflows/ios.yml`) : restauration des caches (Godot + `ios.zip` extrait seul de l'archive des templates ; cargo), `cargo test` du cœur, compilation de l'extension pour macOS (l'éditeur en a besoin) et `aarch64-apple-ios`, export du projet Xcode, `xcodebuild` avec `CODE_SIGNING_ALLOWED=NO`, zip de `Payload/`.

**Piège :** sur le runner, `godot --headless --import` termine son travail puis plante à la sortie (signal 11, code 134). Le workflow ignore ce code et vérifie les fichiers produits. Cause non identifiée.

### Valider sur le VPS avant de dépenser des minutes
```sh
export RUSTUP_HOME=$HOME/.hermes/mcp/rust/rustup CARGO_HOME=$HOME/.hermes/mcp/rust/cargo
(cd core && cargo test)
(cd bridge && cargo build) && mkdir -p game/bin && cp bridge/target/debug/liblueur_bridge.so game/bin/
G=~/.cache/lueur/Godot_v4.8-stable_linux.arm64
$G --headless --path game --import
$G --headless --path game --quit-after 30   # attendu : LUEUR_PROOF rust=OK
```
L'export iOS génère aussi le projet Xcode sous Linux (avec `ios.zip` installé), ce qui valide le preset ; l'IPA exige macOS.

### Signer
Valentin signe lui-même avec son certificat et son profil (outil de re-signature au choix ; signer le framework puis l'app). Identifiant actuel : `com.valentiin.noolume`. Procédure non testée ici.

### Appareils
- Minimum réglé : **iOS/iPadOS 16.0, puce A12** (iPhone XR/XS). La [documentation Godot 4.8](https://docs.godotengine.org/en/4.8/about/system_requirements.html) donne iOS 16 et A12 comme minimum pour Mobile/Metal ; l'export ajoute `iphone-ipad-minimum-performance-a12`. Plus ancien : seulement avec un autre renderer, non essayé.
- Références visées : iPhone 13, iPad sous iPadOS 26.
- Le texte à l'écran suit la zone sûre, relue à chaque image (`load/meter.gd`).
- `UIRequiresFullScreen` est mis par Godot. Son effet sur le fenêtrage d'iPadOS 26 n'est pas vérifié.

### Durées et coût
| Run | Résultat | Durée | Cause |
|---|---|---|---|
| 51588421087 | échec | 6 s | nom d'archive Godot inexistant |
| 51588550503 | échec | 8 s | même (ancien commit) |
| 51588668532 | échec | 3 min 51 | plantage de `--import` à la sortie |
| 51589476605 | IPA produite | 2 min 30 | étape simulateur en échec |
| 51590053086 | IPA livrée | 2 min 13 | étape simulateur en échec |
| 51599923722 | IPA 0.2.0 livrée | 1 min 55 | scène de charge |

Total arrondi à la minute par job : **14 minutes macOS**, 0 $ facturé à ce jour (relevé GitHub non relu depuis le dernier run). Avec caches, compter environ 2 à 3 min par run.

### Ce qui n'est pas prouvé
- **Le chargement de gdext sur iOS à l'exécution.** Compilation, liaison et symbole d'entrée sont vérifiés ; l'exécution ne l'est pas. Seul le lancement sur appareil le dira : l'écran doit afficher `Rust (ios-aarch64) : …` et non `Rust : ABSENT`.
- Le rendu Metal, les FPS, la zone sûre, la rotation, l'iPad, la chauffe et la batterie.
- **Simulateur :** essayé deux fois, sans succès. La bibliothèque moteur « simulator » release du template officiel 4.8 ne contient que des objets x86_64, d'où l'échec de l'édition de liens en arm64 (`_main` introuvable). Une variante x86_64 sous Rosetta n'a pas été essayée. L'étape a été retirée du workflow ; cette version allégée du workflow n'a pas été relancée.

## IPA 0.9.0 (moteur Metal)
`noolume-0.9.0-4560a22-unsigned.ipa`, 43 808 679 octets, SHA-256 `23a080f48053c50ccd1adf993c409ca3ed1ca651e7b50c11dbdc93afb06678f7`, run 51670413628 (arm64, sans signature, `com.valentiin.noolume`, version 0.9.0 (9)). Limites : `HANDOFF.md`.
