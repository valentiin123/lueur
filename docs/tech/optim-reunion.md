# Réunion des optimisations (`perf/reunion`, 25/12)

Relecture par un agent qui n'a écrit aucune des trois branches. VPS seulement, rien sur iPhone.

| Branche | Verdict | Preuve refaite |
|---|---|---|
| plantes CPU (c7fba3d) | gardée | banc avec et sans le changement de `planner.rs` : 710 empreintes identiques ; tests `--lib` (100, 1 ignoré), `cells_alloc`, `grass_cull_bound`, sans LTO |
| pixels (c5b632a) | gardée | lecture seule : profondeur seule, les dessins avancés n'ont pas de fragment, tampons reliés de nouveau ensuite. **Swift non compilé, image non comparée** |
| taille (26585ad) | strip et actool gardés, `WORTH` annulé | voir `optim-taille.md` |

## Après fusion de `main` (0.16.0 livrée, sans conflit)
- Banc du cœur, `origin/main` contre `perf/reunion` : 710 empreintes identiques.
- Tests `--lib` (100, 1 ignoré), `cells_alloc` (1), `grass_cull_bound` (2) réussis, sans LTO.
- Propre à cette branche : `Plant`/portée (`planner.rs`), ordre des ombres (`Renderer.swift`), strip, dSYM, actool.

## Non vérifié, à la prochaine construction
- Compilation Swift et Metal, images de référence.
- `engine.yml` modifié mais non exécuté : présence et UUID du dSYM, artefact `dsym`.
- Tailles de l'exécutable et d'`Assets.car`. `space` (actool) : ni gain, ni pixels identiques, ni effet sur le
  décodage de l'image de lancement vérifiés ; à retirer si l'un d'eux déçoit.
- Démarrage sur iPhone.

## 0.17.0
`ASSETCATALOG_COMPILER_OPTIMIZATION: space` retiré avant livraison : ni gain, ni pixels, ni décodage de l’image de lancement vérifiés.
