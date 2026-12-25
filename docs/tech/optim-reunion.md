# Réunion des optimisations (`perf/reunion`, 25/12)

Relecture par un agent qui n'a écrit aucune des trois branches. VPS seulement, rien sur iPhone.

| Branche | Verdict | Preuve refaite |
|---|---|---|
| plantes CPU (c7fba3d) | gardée | banc avec et sans le changement de `planner.rs` : 710 empreintes identiques ; tests `--lib` (100, 1 ignoré), `cells_alloc`, `grass_cull_bound`, sans LTO |
| pixels (c5b632a) | gardée | lecture seule : profondeur seule, les dessins avancés n'ont pas de fragment, tampons reliés de nouveau ensuite. **Swift non compilé, image non comparée** |
| taille (26585ad) | strip et actool gardés, `WORTH` annulé | voir `optim-taille.md` |

## Avant livraison
- `perf/reunion` contient des commits de `fix/lointain` qui sont dans `release/0.16` mais pas encore dans `main` : livrer la 0.16 d'abord.
- Fusion d'essai avec `release/0.16` : aucun conflit.
- À la prochaine construction : compilation Swift et Metal, images de référence, artefact `dsym`, tailles, démarrage.
