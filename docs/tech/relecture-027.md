# Relecture des corrections de la 0.26.0 et préparation de `release/027` (28/12)

## Corrections relues
- `Pompli.swift` (333ee4e) : ordre des arguments conforme à `States`. CI 52276107566 (3a25dc8) : 15 tests du moteur, 0 échec.
- `check_characters.py` (e38b66f) : boucle comme le moteur (`t % durée`, sauf `jump` et `sit`). CI : course du lapin à 0,4 s, 108,56 mm avant, 0,21 mm après (pire cas) ; seuil de 20 mm inchangé. Non relancé ici (`animal_rabbit.glb` absent).
- `testScannedNature` (f5addc8, 3a25dc8) : seuils 0,3 et 0,01 inchangés. Passe dans la CI 52276107566 (pire vue : 0,033 et 0,0017). Les mêmes seuils rejetaient l'ancienne comparaison (0,546 et 0,0174), un écart d'images dû à l'historique des rendus. **Non prouvé** : qu'un défaut de `cullsBackFaces` serait détecté (Metal ne tourne pas ici).

## Images de référence
Iphone, ipad, square, meadow : aucun rendu cassé vu à l'œil. **Non prouvé** que seuls les fichiers d'art les changent : les précédentes dataient de la 0.24 (e70dba0), et le code de la 0.25 et de la 0.26 a changé entre-temps (forêt, accessoires, pelage). `meadow` change (0,4 % des pixels : feuillage et bord du pré), ce que l'art du village n'explique pas à lui seul.

## Fusion de `relecture/decor-026`
`engine/Tests` et `art/` identiques à `b234221`.
- Cœur, village installé : 164 réussis, 1 ignoré (suite principale, robot exclu) ; robot complet, sans `ROBOT_MOVES` : passe ; FFI : 5 réussis.
- `art/village/check.py` : réussi (0 paire coplanaire, 0 pièce flottante).

## L'échec coplanaire de `in_h_long_o.glb`
Cause : la construction, pas l'art. Sans `xvfb-run`, `hidden.py` n'obtient pas de contexte OpenGL (`XOpenDisplay: cannot open display`) et ne retire aucun triangle caché. Reconstruit comme en CI (`xvfb-run`, `PYTHONPATH=scripts/ci_python`) : la paire disparaît. Rien à corriger dans l'art.

## Livraison 0.27.0 (5d6dfa5, run 52302675685)
- État réuni : check.py (0 paire coplanaire, 0 pièce flottante), cœur, FFI, robot `ROBOT_MOVES` et complet : réussis ici. CI : 15 tests du moteur, 0 échec.
- `testScannedNature`, run jetable 52302749182 : intact passe ; `.front` au lieu de `.back` le fait échouer (arbre : moyenne 1,18) ; culler aussi les maillages ouverts (`cull(e, true)`) passe. Le test voit donc une face inversée, **pas** un maillage ouvert cullé à tort.
- Références, run jetable 52302816321 (code 0.26, village et références 0.24, pixels > 8/255) : code seul 0,13 % (iphone), 0,16 % (ipad), 1,51 % (square), 0,21 % (meadow) ; art seul 13,2 %, 14,7 %, 23,6 %, 0,56 %. Les fichiers d'art **ne sont pas seuls** en cause. Sur square l'écart de code est le lapin du village devenu Pompli (0.25) : contre la référence 0.25, 0,019 %. Aucune référence réenregistrée pour la 0.27.
- Images Metal : intérieurs sans rendu cassé vu (planches réduites) ; chevreuils visibles mais petits ; aucun lapin lisible dans `look-foret-lapins`, un aperçu en partie dans l'herbe sur une vue jetable (run 52312587611).
