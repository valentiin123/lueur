# Reprise du village (v5, 25/12/2026)

## Fait
- Étages et escaliers (floors v1, civilisation.md 3.7) : 19 bâtiments visitables, 14 à étage. `upstairs.py`.
- Maisons distinctes : dimensions, avancées, toits, matières et couleurs ; plus de façades rose ou lilas.
- Triangles : `hidden.py` (jamais vus), `simplify.py` (meshoptimizer, 2 mm de près), horizon en 16 parts, pièces dessinées si une ouverture est à l'écran.
- Surfaces coplanaires découpées à la source (`coplanar.py`, feuilles décalées de 0,4 à 1,4 mm) ; `check.py --coplanar`.
- Objets sans appui retirés (`support.py` pour les pièces, `unfloat.py` pour les feuilles).
- Taches d'enduit, pavés, poteaux de guirlandes, rondeurs (2 mm).

- Étages agrandis (`art/etages`) : clés `upper` (hauteur d'étage) et `cap` (comble ouvert) par maison dans `houses.py`, `vault()` dans `upstairs.py`. `was` rejoue l'ancien tirage des plantes : le garder. Bras court à l'étage 71 → 55 % (`docs/tech/camera-collisions.md`).

- Habillage intérieur (`joinery.py`, civilisation.md 3.9) : finitions et objets par métier.

## Reste
- Passages de 0,90 m non tenus dans 11 pièces sur 19 (déjà le cas avant `joinery.py`) : revoir le placement des meubles (`homes.py`, `interiors.py`).
- Budget de 250 000 triangles non tenu (voir civilisation.md § 6). Pistes : sol, horizon, grappes, ombres ; imposteurs et occlusion côté moteur.
- Ailes annexes (auberge, boulangerie, `h_ell`, `h_stone`) pleines, sans accès ; hameaux lointains = décor hors de la zone jouable (±32 m).
- Moteur : lire `levels` et `stairs`. Caméra non jugée à l'étage.
- Rien mesuré sur appareil.

## Reprendre
- venv : `uv venv -p 3.12 $TMPDIR/v` + `numpy pillow scipy moderngl==5.12.0 glcontext meshoptimizer`.
- `xvfb-run -a` pour `build.py` (environ 10 min sur 4 CPU, voir `docs/tech/optim-cuisson.md`) ; il lance `unfloat.py`. Rien changé depuis la dernière construction : 1 s (`stamp.py`, `VILLAGE_NOCACHE=1` pour forcer).
- `check.py --floors|--coplanar|--colour|--surfaces` ; complet plus de 25 min.
- **La CI (`engine.yml`, `ios.yml`) lance `fetch_assets.py`, donc `build.py` : elle doit installer `meshoptimizer`, fournir un écran OpenGL (difficile sur macOS) et a une limite de 45 à 60 min.**
