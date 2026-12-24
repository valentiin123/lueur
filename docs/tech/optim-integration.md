# Intégration de `perf/cpu` et `perf/gpu` (branche `perf/integration`)

## Fait
- Fusion de `perf/cpu` (77b2e80), `perf/gpu` (b1d2215) et `origin/main` (jusqu'à 0ac8b2e), sans conflit.
- Test `the_cooked_village_loses_nothing_visible_to_the_box_test` : marche, tours sur soi, seuils et intérieurs
  (3660 vues, deux niveaux). Aucun maillage écarté n'a de triangle dans le champ (vent au maximum compris) ;
  listes d'ombre identiques avec et sans le test par boîte. Vérifié qu'il échoue si la marge devient négative.
- `grass_prepare` compilé avec les autres pipelines, hors du fil principal (démarrage).
- Relecture : synchronisation de la passe de calcul, taille de `BladeState` (56 o), clés des listes gardées,
  éviction des cellules, portes.

## Reste
- CI : base `main` (branche temporaire `perf/base`, mode record) contre cette branche, images comparées.

## Comment reprendre
`python3 scripts/ci.py <dossier> record ref=perf/integration`, puis comparer `<dossier>/reference` à celui de la base.
