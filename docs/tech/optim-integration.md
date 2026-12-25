# Intégration de `perf/cpu` et `perf/gpu` (branche `perf/integration`)

## Fait
- Fusion de `perf/cpu` (77b2e80), `perf/gpu` (b1d2215) et `origin/main` (dernier main refusionné, docs seules après 0ac8b2e), sans conflit.
- Test `the_cooked_village_loses_nothing_visible_to_the_box_test` : marche, tours sur soi, seuils et intérieurs
  (3660 vues, deux niveaux). Aucun maillage écarté n'a de triangle dans le champ (vent au maximum compris) ;
  listes d'ombre identiques avec et sans le test par boîte. Vérifié qu'il échoue si la marge devient négative.
- `grass_prepare` compilé avec les autres pipelines, hors du fil principal (démarrage).
- Relecture : synchronisation de la passe de calcul, taille de `BladeState` (56 o), clés des listes gardées,
  éviction des cellules, portes.


## Vérification CI
- Run 51687618768 (`90957fc`, même code que la tête) : réussi. 10 tests Swift sans échec, IPA non signée,
  simulateurs iPhone et iPad : l'app démarre et affiche le village (0.10.0).
- Base : run 51687579044 (`0ac8b2e`, main), mode record, sans simulateur.
- Images base contre branche (7 vues, mode record des deux côtés) : écart moyen ≤ 0,046/255, au plus 0,015 %
  de pixels à plus de 8 niveaux. `testSameAsBaselineShaders` : 28 comparaisons passées.
- `testReferenceImages` en mode normal n'a pas été lancé : les références (`3aaafae`) précèdent le village
  v4 (`0ac8b2e`) ; iphone, ipad, meadow et square diffèrent déjà sur main. À réenregistrer sur main.

## Non prouvé sur appareil
- Gains CPU et GPU (CPU mesuré sur le VPS seulement), passe de calcul de l'herbe, chronomètre par passe et
  ses fences autour de MetalFX, MetalFX temporel, chauffe, mémoire.
- Aucune comparaison de démarrage avec main au simulateur.

## Reste
- Fusionner dans main ; si main a changé `core/`, `engine/` ou `app/`, refusionner et relancer la CI.
