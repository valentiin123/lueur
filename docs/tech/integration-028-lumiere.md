# release/028-lumiere : notes pour l'intégrateur

- `code/jour-nuit` (2f74592), `relecture/hdr-p3` (e3b0d03) et `code/ombres` (dfb4dd6) réunis.
- Une fois `code/sans-objectifs` réuni : dans `core/ffi/src/sound.rs`, garder leur version et passer `night: game.night(),`.
- Corrigé à la relecture : une accolade dans un commentaire (`SkyCycle.swift`), l'argument `u` manquant
  d'`indoor_light` (personnages dedans), les ombres des mobiles et leur pose hors champ qui restaient
  sur le soleil du crépuscule (`mobile_box`, `shadow_seen`).
- Swift : syntaxe seule vérifiée (`swiftc -parse`, Linux). Types Swift et Metal **non compilés**.
- HDR : seuils inchangés. Estimation : le pic d'une surface claire au soleil ne dépasse à aucun moment
  celui du crépuscule (2,5 en lumière de scène, soit environ ×1,8 à marge 3, déjà vrai avant le cycle).

## Verdict : non livrable en l'état

- core : tout passe sauf `shadows_are_drawn_again_only_when_something_moved` (immobile : (2, 2) redessins au lieu de (0, 0)).
  Cause : le soleil de `jour-nuit` avance chaque minute de jeu, donc chaque seconde. Avec `day_minutes = 0`
  (essai non commité), le test passe. Le test n'a pas été modifié : à décider par Valentin (ombres redessinées
  une fois par seconde à l'arrêt, ou autre cadence).
- ffi : passe, après correction d'un emprunt refusé à la compilation (`core/ffi/src/cast.rs`).
- Restent : compilation Swift et Metal, images de référence, mesures sur iPhone.

## Test d'ombre à l'arrêt : cause et coût

- Même échec sur `code/jour-nuit` seule (2f74592) : (2, 2), 169 réussis. `code/ombres` n'y est pour rien : sa carte
  des mobiles est redessinée à chaque image et ne passe pas par ces drapeaux.
- `shadow_key` inclut la matrice de lumière : le soleil avance d'une minute de jeu par seconde (pas de 24 min),
  les deux cartes changent, le redessin est nécessaire. Rien à corriger sans retirer de qualité.
- Le test exige (0, 0) à l'arrêt : faux avec le cycle du jour. Non modifié.
- Proposé (à valider) : garder (0, 0) avec `day_minutes = 0` et ajouter « soleil mobile : au plus un redessin
  par seconde et par carte ».
- Coût à l'arrêt (temps iPhone de la capture 0.14.0, `optim-pixels.md`, non remesuré) : proche 0,44 à 0,53 ms et
  lointaine 0,50 à 0,54 ms par passe, une fois par seconde chacune : environ 1 ms de GPU par seconde, soit 0,1 %
  du temps et 0,016 à 0,018 ms par image à 60 images/s ; pointe d'environ +1 ms sur une image. Soleil haut, lune,
  CPU et chauffe : non mesurés.
