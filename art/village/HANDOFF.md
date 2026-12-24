# Reprise des intérieurs

## Fait (commits 1ac1416 et 82064c3, check.py rc=0)
- 17 pièces accessibles : toutes les maisons sauf la grange (`interiors.py` : boulangerie, auberge, moulin ; `homes.py` : les 14 autres).
- Usure, taches, petit désordre (`realism.py`) ; collisions ; `placement.json` > `interiors` (civilisation.md 3.4).
- Mousse plaquée sur le chaume, contrôlée par `check.lifted_moss` ; rayures des vitres retirées et éclat ombré dans `render.py`.
- Rendus : Drive `02-art/rendus/village-interieurs/` (20 vues).

## Reste
- Meubles sans place (lignes `interior ... no room for`) : potion (âtre), flower 1, thatch_a 1, tall, narrow 1 (étagères), stone (tonneau, coffre).
- Grange sans intérieur (pas de battant).
- Défauts vus sur les rendus : battants et lanternes qui masquent les vues ; contour noir sur un mur chez le berger et triangle gris au plafond de la cuisine (`h_ell`), non diagnostiqués.
- Photoréalisme demandé : habitants, poteries, tapis, tableaux et vues par les fenêtres encore stylisés ; pas de nouvelles textures PBR ajoutées.
- defauts-visuels.md : vitres (n° 9) à reporter dans le shader du moteur ; personnages flottants (n° 10, ombre de contact) côté moteur.
- check.py prend plus de 25 min (VPS chargé) depuis la subdivision de `realism.py`.

## Reprendre
- venv : `uv venv -p 3.12 $TMPDIR/lueur-venv` + `numpy pillow scipy moderngl==5.12.0 glcontext`.
- `python3 art/village/build.py` (2 à 5 min), `check.py`, `xvfb-run -a python render.py DOSSIER --views=...`, en arrière-plan.
