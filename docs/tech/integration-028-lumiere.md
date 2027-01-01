# release/028-lumiere : notes pour l'intégrateur

- `code/jour-nuit` (2f74592), `relecture/hdr-p3` (e3b0d03) et `code/ombres` (dfb4dd6) réunis.
- Une fois `code/sans-objectifs` réuni : dans `core/ffi/src/sound.rs`, garder leur version et passer `night: game.night(),`.
- Corrigé à la relecture : une accolade dans un commentaire (`SkyCycle.swift`), l'argument `u` manquant
  d'`indoor_light` (personnages dedans), les ombres des mobiles et leur pose hors champ qui restaient
  sur le soleil du crépuscule (`mobile_box`, `shadow_seen`).
- Swift : syntaxe seule vérifiée (`swiftc -parse`, Linux). Types Swift et Metal **non compilés**.
- HDR : seuils inchangés. Estimation : le pic d'une surface claire au soleil ne dépasse à aucun moment
  celui du crépuscule (2,5 en lumière de scène, soit environ ×1,8 à marge 3, déjà vrai avant le cycle).
