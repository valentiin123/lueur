# Nage et plongée (code/nage)

Étude : `07-etudes/audit-06-nage.md` sur le Drive. Pas de noyade, pas de jauge.

## Algorithme et coût

- Pieds au repos à `max(sol, niveau - 0,33 m)` : ressort amorti critique (formule exacte) en surface, vitesse lissée sous l'eau. Aucune limite de position. Quelques opérations par pas de 1/60 s, aucune allocation.
- Niveau : `swim::level` (village -0,10 ; ailleurs 0), commun à la physique, au mouillage et à la caméra.
- Commandes : deux `UIButton` (▲▼) qui prennent leurs propres doigts ; en avant suit le regard au-delà de 12°.
- Animation : pose de brasse (bras, jambes, inclinaison existante). Aucun terme de déformation ajouté : poil et silhouette inchangés.
- Mouillage : inchangé (hauteurs du corps au repos). Le corps reste droit en surface, donc la ligne suit l'eau ; complètement immergé, rien ne se passe en surface.
- Eau vue d'en dessous : absorption par distance (1 `exp` par pixel, seulement œil sous l'eau), ciel et fenêtre de surface. Hors de l'eau : un test uniforme par pixel.

## Reste à faire

- Swift et Metal non compilés ; aucune image, aucun essai sur iPhone ; coût GPU non mesuré.
- Passage sous le pont (le tablier bloque encore près de l'eau) ; ruisseau trop peu profond pour y nager (N6).
- Tangage complet du corps, bulles, caustiques ; le niveau d'eau change d'un coup au bord du carré du village si de l'eau le traverse.
- Relecture par un autre agent (règle 4).
