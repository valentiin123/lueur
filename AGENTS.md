# Règles pour tout agent travaillant sur Lueur

Lire d'abord `docs/00-cahier-des-charges.md`, puis `docs/01-decisions.md`, puis le document de ton domaine. Documents en français, code et identifiants en anglais.

## Graine du concept (à critiquer et améliorer, pas à recopier)
Monde ouvert où le savoir est lumière. Le héros, **Nouk**, petit nounours fantastique. Chaque cours importé devient une région ; chaque notion, un être ou un lieu du monde dont la lumière suit sa probabilité de rappel (répétition espacée, FSRS). Oublier assombrit, se souvenir rallume. Le savoir n'est pas une question posée sur le côté : c'est la mécanique elle-même (intégration intrinsèque). Sans cours, le monde reste un jeu complet.

## Honnêteté
- On n'apprend pas inconsciemment au sens strict. L'objectif est d'apprendre **sans avoir l'impression de réviser** : rappel actif déguisé en jeu. Ne rien promettre que la recherche ne soutient pas.
- Toute source citée doit avoir été ouverte et vérifiée. Sinon écrire « non vérifié ».
- Ne jamais dire qu'une chose marche sans l'avoir exécutée.

## Sécurité
- Aucun secret affiché, commité ou écrit dans un fichier du projet. Vérifier la présence seulement.
- Ne pas rendre le dépôt public sans que la tâche le demande explicitement.
- Aucun message ni publication vers l'extérieur.

## Ressources
- VPS : 4 CPU ARM, disque partagé et serré. `df -h /` avant tout téléchargement lourd, nettoyer ses caches. Rien de lourd en calcul ici : Colab (skill `colab-gpu`), runtime supprimé à la fin.
- Rust : `export RUSTUP_HOME=$HOME/.hermes/mcp/rust/rustup CARGO_HOME=$HOME/.hermes/mcp/rust/cargo`.

## Git
- Commits petits, limités à ses chemins : `git add <chemins> && git commit -m ... -- <chemins>`, puis `git push`. Le clone `~/lueur` est partagé entre agents : ne toucher qu'à ses fichiers ; `git pull --rebase` seulement si le push est refusé. Jamais `git stash`, jamais de force push.
