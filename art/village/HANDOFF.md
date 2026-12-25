# Reprise du village (v4, 24/12/2026)

## Fait
- Rondeurs subdivisées et normales lissées de près (`mesh.segments`), désactivées au loin.
- Patine extérieure (`weather.py`), mêmes couleurs entre niveaux (`lodcolour.py`, `check.py --colour` : pire 0,45 %).
- `placement.json` > `light_sources` (civilisation.md 3.5) ; lampes d'enseigne.
- Moins médiéval (à confirmer par Valentin) : lampadaire et boîte en fonte, banc public, bandeaux de pierre, colombages retirés sauf une maison.
- Refaits après critique : lampadaire, banc, boîte aux lettres, puits, clôture, arbres. Herbe, chaume, mousse photoscannés.
- Une planche par module (`board.py`) ; rendus : Drive `02-art/rendus/village-v4/`.

- Surfaces : plus rien d'uni sur les bâtiments (`check.py --surfaces`, civilisation.md 3.8).
- Format des étages `floors` v1 et contrôle `check.py --floors` (civilisation.md 3.7).

## Reste
- **Prioritaire, pas commencé** : escaliers et étages dans les maisons, concordance fenêtres/niveaux, maisons distinctes, grange, tour et hameaux visitables.
- Voir civilisation.md § 8. En premier : budget de triangles, pavés, poteaux de guirlandes (`build.dressing.pole`, à passer en fonte fine), vitrines.
- Grange sans intérieur ; lignes `interior ... no room for` inchangées.

## Reprendre
- venv : `uv venv -p 3.12 $TMPDIR/v` + `numpy pillow scipy moderngl==5.12.0 glcontext`.
- `fetch_assets.py` (télécharge et construit), `build.py` (2 à 8 min), `check.py --colour` (secondes), `check.py` complet (plus de 25 min), le tout depuis une copie du dossier si l'on édite pendant ce temps.
