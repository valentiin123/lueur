# Herbe au changement de palier

Avant : part d'herbe recalculée d'un coup (jusqu'à 0,464 en une image dans le test) et portée de fondu des brins 66 / 79,2 / 88 m changée d'un coup.

Algorithme : le changement de palier ne remet plus la part à neuf, elle suit la règle existante (au plus 0,004 par image). La portée (`Plan::grass_reach`, lue par le moteur) avance d'au plus 0,2 m par image vers celle du palier. Seuls un chargement, un téléport et un changement de palier de « Comparer paliers » (caméra replacée) prennent les valeurs d'un coup.

Coût : O(1) par image, deux flottants, aucune allocation. Fin exacte : la part et la portée atteignent leur cible, l'image est celle d'un départ à ce palier.

Chaleur : elle ne change pas le palier (cadence seulement), rien n'est retardé. À la main vers le bas, les triangles d'herbe en trop disparaissent en 2 s environ.

Écarté : fondu entre deux listes d'herbe (double le coût des sommets) ; durée fixe en secondes (pas de `dt` dans le planificateur, la part avance déjà par image).


## Dépassement à la descente, image entière (herbe, plantes, village)

Relecture de l'herbe seule (0db2494) : 2 vers 0 reste à 1,02 à 1,07 M triangles pour 500 000 nominaux et rejoint sa valeur en 63 à 69 images ; le pic reste sous le palier 2 de départ.

Avec les plantes et le village progressifs (`core/tests/paliers.rs`, village cuit, vue et ombres). « Soulagé » : images jusqu'à ce que neuf dixièmes de l'économie soient faits. Le pic à l'arrêt est égal au coût de départ, jamais au-dessus.

| à l'arrêt | départ | arrivée (nominal) | à 30 / 60 / 120 images | soulagé |
|---|---|---|---|---|
| 2 vers 0 | 1 913 899 | 1 082 382 (500 000) | 1 624 182 / 1 326 226 / 1 097 910 | 98 |
| 2 vers 1 | 1 913 899 | 1 616 490 (1 000 000) | 1 656 700 / 1 627 884 / 1 616 490 | 31 |
| 1 vers 0 | 1 616 490 | 1 082 382 (500 000) | 1 315 046 / 1 160 755 / 1 082 382 | 63 |

En marchant, le pic reste sous celui d'un marcheur resté au palier quitté (vérifié par le test). Une fois arrivé, le coût reste au-dessus du nominal (1 082 382 pour 500 000 au palier 0) : c'est aussi celui d'un départ à ce palier dans cette vue du village.

CPU du planificateur (machine partagée, indicatif) : environ 1 à 4 ms par image pendant la transition, 0,3 à 0,9 ms ensuite à l'arrêt. GPU et iPhone non mesurés.
