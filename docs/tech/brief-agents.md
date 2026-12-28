# Consignes communes des agents (vague du 27/12)

## Périmètre
Faire uniquement l'objectif reçu. Ne rien étudier ni signaler d'autre.

## À lire
`AGENTS.md`, `SUIVI.md`, la section « Retour du 27/12 » à la fin de `docs/00-cahier-des-charges.md`, `docs/tech/regles-moteur.md`.

## Dépôt PUBLIC (il le reste)
- Jamais de secret, adresse, son, IPA ni binaire imprévu dans git. Le hook pre-push contrôle : ne jamais le contourner.
- Ne jamais changer la visibilité, ne pas lancer `lueur_private.py`, n'armer aucun minuteur.
- Seul l'agent chargé de la livraison lance la CI.
- Si GitHub refuse ou répond « Repository is disabled » : garder les commits locaux, ne pas réessayer, le dire.

## Git
- Sa propre copie (`git -C ~/lueur worktree add ~/lueur-<nom> -b <branche> origin/main`). Aucune autre opération git dans `~/lueur`.
- Chemins explicites, jamais `stash` ni push forcé, commits fréquents, push sur sa branche seulement.

## Machine partagée (4 cœurs, beaucoup d'agents)
- `nice`, `cargo -j2`, commandes longues en arrière-plan et attendues, aucun processus restant à la fin.
- Construction du village : `flock ~/.hermes/cache/village-build.lock <commande>` (une seule à la fois).
- `df -h /` avant gros fichiers ; sous 12 Go libres, ne rien construire et le dire. Supprimer ses propres caches et `target/` à la fin, rien d'autre.
- Rust : `export RUSTUP_HOME=$HOME/.hermes/mcp/rust/rustup CARGO_HOME=$HOME/.hermes/mcp/rust/cargo`.

## Moteur
Algorithme et coût écrits avant de coder ; aucune allocation par image ; rien n'apparaît ni ne change d'un coup ; optimiser sans baisser la qualité. Swift et Metal ne se compilent pas ici : écrire « non compilé ». L'aperçu GLSL n'est pas Metal (couleur et lumière à juger sur les images de la CI). Noter ce qui reste à faire relire (règle 4).

## Coûts
Rien de facturé. 3D : Colab d'abord, sinon Modal par `~/.hermes/scripts/modal_gpu.py`, 1 $ au plus par agent. ElevenLabs : crédits inclus seulement.

## Rendu
Fichiers pour Valentin sur le Drive (`~/drive-lueur/`), sans partage public, liens via `rclone lsjson`. Sorties d'outils de 20 lignes au plus. Réponse finale en français, courte : fait, prouvé, non prouvé, liens.

- Fichiers temporaires : créer son sous-dossier nommé sous `$TMPDIR` et ne supprimer que lui, par son chemin complet écrit en toutes lettres. Jamais `rm` sur `$TMPDIR` lui-même, ni par motif : le dossier est partagé entre tous les agents.
