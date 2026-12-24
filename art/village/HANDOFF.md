# Reprise des intérieurs

## Fait
- Commit 1ac1416 : boulangerie, auberge, moulin (`interiors.py`), collisions, `placement.json` > `interiors` (civilisation.md 3.4).
- En cours, non commité tant que `check.py` n'a pas passé : les autres maisons (`homes.py`), usure, taches et petit désordre (`realism.py`), clôture ouverte devant `h_thatch_a` (`build.py`).

## Reste
- Commiter après `check.py` rc=0 (il prend plus de 12 min depuis l'ajout du désordre).
- Meubles sans place (lignes `interior ... no room for` de la construction) : potion (âtre), flower 1, thatch_a 1, tall, narrow 1 (étagères), stone (tonneau, coffre).
- Photoréalisme demandé par Valentin : textures PBR CC0 supplémentaires, objets et habitants encore stylisés.
- La grange n'a pas d'intérieur (pas de battant).
- Revue visuelle des pièces, rendus sur le Drive (`02-art/rendus/village-interieurs/`), coûts et mémoire dans civilisation.md (maillages 101 -> 141 Mo).

## Reprendre
- venv : `uv venv -p 3.12 $TMPDIR/lueur-venv` + `numpy pillow scipy moderngl==5.12.0 glcontext`.
- `python3 art/village/build.py` (~2 à 4 min), `check.py`, `xvfb-run -a python render.py DOSSIER --views=...`, en arrière-plan.
