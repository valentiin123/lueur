# Reprise des intérieurs

## Fait
- Boulangerie, auberge, moulin (`interiors.py`), un Mimo par métier, collisions, `placement.json` > `interiors` (doc : civilisation.md 3.4).

## Reste
- Les autres maisons (liste `SPECS` de `build.py`) : ajouter à `interiors.NAMES`, `BUILDERS`, et à `interior` dans `houses.specs()`, plus une vue dans `render.INSIDE`. Un commit par intérieur.
- Maisons en plusieurs instances : `build.rooms()` suppose une instance par modèle (`instance: 0`) ; à généraliser.
- Rendus sur le Drive, chiffres de coût dans civilisation.md.

## Reprendre
- venv : `uv venv -p 3.12 $TMPDIR/lueur-venv` + `numpy pillow scipy moderngl==5.12.0 glcontext`.
- `python3 art/village/build.py` (~1 min ; textures déjà dans `out/`), `python check.py`, `xvfb-run -a python render.py DOSSIER --views=...`.
- Lancer les enchaînements longs en arrière-plan (l'outil coupe à 4 min).
