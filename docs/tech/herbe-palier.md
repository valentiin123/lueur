# Herbe au changement de palier

Avant : part d'herbe recalculée d'un coup (jusqu'à 0,464 en une image dans le test) et portée de fondu des brins 66 / 79,2 / 88 m changée d'un coup.

Algorithme : le changement de palier ne remet plus la part à neuf, elle suit la règle existante (au plus 0,004 par image). La portée (`Plan::grass_reach`, lue par le moteur) avance d'au plus 0,2 m par image vers celle du palier. Seuls un chargement, un téléport et un changement de palier de « Comparer paliers » (caméra replacée) prennent les valeurs d'un coup.

Coût : O(1) par image, deux flottants, aucune allocation. Fin exacte : la part et la portée atteignent leur cible, l'image est celle d'un départ à ce palier.

Chaleur : elle ne change pas le palier (cadence seulement), rien n'est retardé. À la main vers le bas, les triangles d'herbe en trop disparaissent en 2 s environ.

Écarté : fondu entre deux listes d'herbe (double le coût des sommets) ; durée fixe en secondes (pas de `dt` dans le planificateur, la part avance déjà par image).
