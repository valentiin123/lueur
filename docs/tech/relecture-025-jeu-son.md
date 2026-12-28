# Relecture 0.25 : lueurs du soir, musique par zone, GPU 027 (28/12)

Réunion de `feat/jeu-2` f10b808, `feat/musique-zones` 0259510 et `perf/gpu-027` 8ad3c50 avec `main`, sans conflit. Verdict : livrable à la CI.

## Vérifié (Linux)
- `cargo test` core et ffi : tout passe (core lib 144, 1 ignoré ; ffi 5).
- En release, village cuit et personnages du 26/12 (copie 0.19, mêmes sources) : `the_cooked_village` 6/6, `supporting_foot`, robot `ROBOT_MOVES=1`.
- Sons : brouillon de release privé `sounds-cf849fba8177`, 49 empreintes, `check.py` OK. Aucun son dans git ajouté.
- Catégorie audio `.ambient` inchangée.

## Non prouvé
- Swift et Metal : non compilés (CI).
- Aucun rendu Metal ni mesure iPhone des halos, des ombres lointaines ou de l'eau élaguée.
- Quatre flux AAC décodés en continu (plus de silences) : batterie et chauffe non mesurées.

## Réserve
- Tant qu'aucune veilleuse n'est pleine, l'habitant qui montre reste arrêté, sans limite de durée (conforme à `jeu-v2.md`, à juger en jeu).
