# Vague de code (01/01/2027)

Lire `docs/02-feuille-de-route.md`, `docs/tech/brief-agents.md`, `regles-moteur.md`, et l'étude ou l'audit cité dans la mission (`~/drive-lueur/07-etudes/`).

- L'historique a été réécrit le 01/01 : `git fetch --prune`, partir du nouvel `origin/main`, ne jamais pousser ni fusionner une ancienne branche (l'adresse personnelle reviendrait).
- Faire uniquement sa mission. Sa propre copie de travail et sa propre branche. Pas de CI, pas de fusion dans `main` : un seul responsable intégrera.
- Aucun seuil, plafond ni image de référence assoupli. Qualité jamais réduite.
- Algorithme et coût écrits avant de coder, mesure avant/après.
- `python3 ~/.hermes/scripts/lueur_public.py --check` avant tout push. Commit et push après chaque étape.
- Machine partagée avec beaucoup d'agents : `nice -n 19`, `-j1`, une commande lourde à la fois, tests longs en arrière-plan. `df -h /` avant un build ; supprimer ses `target/` à la fin.
- Temporaires dans son sous-dossier nommé sous `$TMPDIR`, supprimé par son chemin complet. Jamais `rm` sur `$TMPDIR`.
- Environ 80 appels d'outils au plus, sorties de 20 lignes.
- Rapport final en français, 10 lignes au plus : fait, prouvé, non prouvé. Un aperçu avant/après pour tout changement visible (Drive, sans partage public).
