# Vague de créations (01/01/2027)

Lire `docs/02-feuille-de-route.md` et `docs/tech/brief-agents.md`, puis l'art existant (`art/`, `docs/design/`) pour garder le même style.

- Fais uniquement ton sujet, très soigné, avec toutes ses animations.
- Lecture seule sur `~/lueur` : aucune commande git qui écrit, aucune copie de travail (l'historique est en cours de réécriture). L'intégration au jeu viendra après.
- Livrer dans `~/drive-lueur/08-creations/<ton-sujet>/` : `conception.md` (formes, dimensions à l'échelle de Pompli, animations, logique, budget triangles/mémoire par niveau de détail, plan d'intégration dans le moteur), `sources/` (scripts Blender ou Python qui reconstruisent tout), `apercu.png` (plusieurs angles) et `apercu.mp4` pour ce qui bouge. Déposer tôt, puis améliorer.
- Regarder ses rendus sans complaisance, au moins trois versions, et comparer avec des références réputées (liens vérifiés).
- Contenu original ou sous licence qui autorise l'usage (noter la licence). Aucun personnage ou modèle protégé.
- Machine partagée avec beaucoup d'agents : `nice`, une commande lourde à la fois, aucune compilation du jeu. Rendus lourds sur Colab (un runtime, supprimé à la fin ; s'il est refusé, aperçu local léger). Modal seulement si Colab refuse et pour un rendu indispensable, via `~/.hermes/scripts/modal_gpu.py`, sans toucher au plafond, `--status` avant et après. Aucune dépense, aucun partage public.
- Temporaires dans ton sous-dossier nommé sous `$TMPDIR`, supprimé par son chemin complet. Jamais `rm` sur `$TMPDIR`.
- Réponse finale : 10 lignes au plus, en français, avec les défauts restants.
