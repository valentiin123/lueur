# Compiler l'IPA iOS

État au 24/12/2026. **Rien n'a été lancé sur un iPhone ou un iPad.** L'IPA est compilée et inspectée, pas testée.

## Résultat
- `lueur:04-builds/noolume-0.3.0-45ba040-unsigned.ipa` (49,7 Mo ; SHA-256 `d67299581296d29102cdd13f57b85c11b0078849b96fc19440902ab5e942a5e9`) : **monde** (`monde.md`), run [51615151241](https://github.com/valentiin123/lueur/actions/runs/51615151241), commit `45ba040`, 2 min 08. Vérifié : arm64 (app et extension), ni signature ni profil, `com.valentiin.noolume` 0.3.0 (3), iOS 16.0, monde et assets dans le `.pck`. Pas lancée sur appareil.
- La CI télécharge les assets CC0 (`scripts/fetch_assets.py`) avant l'export.
- `lueur:04-builds/lueur-0.2.0-3583725-unsigned.ipa` (Drive, 26,6 Mo ; SHA-256 `01cf3103b81aed356dfe2aee1b152746bf546bd8aa4acff24d1eb1832de86d16`) : **scène de charge**, mode d'emploi dans `docs/tech/perf.md`.
- Run [51599923722](https://github.com/valentiin123/lueur/actions/runs/51599923722), commit `3583725`, 1 min 55 ; dépôt resté privé.
- Vérifié : arm64 (app et extension), ni `_CodeSignature` ni profil, iOS 16.0, `MetalHudEnabled`, partage de fichiers activé, scène présente dans le `.pck`.
- Précédente (preuve de chaîne) : `lueur-0.1.0-d0c1170-unsigned.ipa`.

## Contenu vérifié (0.1.0, toujours valable)
- `Payload/Lueur.app/Lueur` : Mach-O arm64.
- `Frameworks/liblueur_bridge.framework/liblueur_bridge` : dylib arm64, `_gdext_rust_init` exporté, liée à l'app via `@rpath`.
- Universelle : `UIDeviceFamily` = 1 (iPhone) et 2 (iPad). Paysage seulement.
- Non signée : ni `_CodeSignature`, ni profil, ni `LC_CODE_SIGNATURE` dans ces deux binaires. Aucun secret dans le workflow.

## Lancer un build
Manuel uniquement (`workflow_dispatch`) : onglet Actions > `ios-unsigned-ipa` > Run workflow, ou
`POST /repos/valentiin123/lueur/actions/workflows/ios.yml/dispatches` avec `{"ref":"main"}`.
Juste après un push, vérifier le `head_sha` du run : un déclenchement immédiat a pris l'ancien commit.
L'artefact `lueur-ipa` est gardé 3 jours.

Étapes (`.github/workflows/ios.yml`) : restauration des caches (Godot + `ios.zip` extrait seul de l'archive des templates ; cargo), `cargo test` du cœur, compilation de l'extension pour macOS (l'éditeur en a besoin) et `aarch64-apple-ios`, export du projet Xcode, `xcodebuild` avec `CODE_SIGNING_ALLOWED=NO`, zip de `Payload/`.

**Piège :** sur le runner, `godot --headless --import` termine son travail puis plante à la sortie (signal 11, code 134). Le workflow ignore ce code et vérifie les fichiers produits. Cause non identifiée.

## Valider sur le VPS avant de dépenser des minutes
```sh
export RUSTUP_HOME=$HOME/.hermes/mcp/rust/rustup CARGO_HOME=$HOME/.hermes/mcp/rust/cargo
(cd core && cargo test)
(cd bridge && cargo build) && mkdir -p game/bin && cp bridge/target/debug/liblueur_bridge.so game/bin/
G=~/.cache/lueur/Godot_v4.8-stable_linux.arm64
$G --headless --path game --import
$G --headless --path game --quit-after 30   # attendu : LUEUR_PROOF rust=OK
```
L'export iOS génère aussi le projet Xcode sous Linux (avec `ios.zip` installé), ce qui valide le preset ; l'IPA exige macOS.

## Signer
Valentin signe lui-même avec son certificat et son profil (outil de re-signature au choix ; signer le framework puis l'app). Identifiant actuel : `com.valentiin.noolume`. Procédure non testée ici.

## Appareils
- Minimum réglé : **iOS/iPadOS 16.0, puce A12** (iPhone XR/XS). La [documentation Godot 4.8](https://docs.godotengine.org/en/4.8/about/system_requirements.html) donne iOS 16 et A12 comme minimum pour Mobile/Metal ; l'export ajoute `iphone-ipad-minimum-performance-a12`. Plus ancien : seulement avec un autre renderer, non essayé.
- Références visées : iPhone 13, iPad sous iPadOS 26.
- Le texte à l'écran suit la zone sûre, relue à chaque image (`load/meter.gd`).
- `UIRequiresFullScreen` est mis par Godot. Son effet sur le fenêtrage d'iPadOS 26 n'est pas vérifié.

## Durées et coût
| Run | Résultat | Durée | Cause |
|---|---|---|---|
| 51588421087 | échec | 6 s | nom d'archive Godot inexistant |
| 51588550503 | échec | 8 s | même (ancien commit) |
| 51588668532 | échec | 3 min 51 | plantage de `--import` à la sortie |
| 51589476605 | IPA produite | 2 min 30 | étape simulateur en échec |
| 51590053086 | IPA livrée | 2 min 13 | étape simulateur en échec |
| 51599923722 | IPA 0.2.0 livrée | 1 min 55 | scène de charge |

Total arrondi à la minute par job : **14 minutes macOS**, 0 $ facturé à ce jour (relevé GitHub non relu depuis le dernier run). Avec caches, compter environ 2 à 3 min par run.

## Ce qui n'est pas prouvé
- **Le chargement de gdext sur iOS à l'exécution.** Compilation, liaison et symbole d'entrée sont vérifiés ; l'exécution ne l'est pas. Seul le lancement sur appareil le dira : l'écran doit afficher `Rust (ios-aarch64) : …` et non `Rust : ABSENT`.
- Le rendu Metal, les FPS, la zone sûre, la rotation, l'iPad, la chauffe et la batterie.
- **Simulateur :** essayé deux fois, sans succès. La bibliothèque moteur « simulator » release du template officiel 4.8 ne contient que des objets x86_64, d'où l'échec de l'édition de liens en arm64 (`_main` introuvable). Une variante x86_64 sous Rosetta n'a pas été essayée. L'étape a été retirée du workflow ; cette version allégée du workflow n'a pas été relancée.
