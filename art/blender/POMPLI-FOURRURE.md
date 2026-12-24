# Pompli v6 : forme, fourrure et technique proposée pour le moteur

Scripts : `pompli_v6_shape.py` (forme), `pompli_v6.py` (poil, rendus, vent, aperçu), `pompli_v6_boards.py` (planches). Rien n'est modifié dans `engine/`, rien n'est mesuré sur un iPhone.

## Ce qui fait la mignonnerie (parti pris)

- Une seule masse ronde, un peu plus large que haute, lourde en bas : pas de tête séparée.
- Deux appuis très courts, simples creux dans la masse : il se tient debout sans « pieds ».
- Petits yeux brillants, écartés, sous la mi-hauteur : grand front, visage de bébé.
- Joues à peine teintées dans le poil, pas de bouche, aucun accessoire.
- Contour flou et aérien, mais forme lisible en petit.

## Pourquoi les versions précédentes ont été refusées

v1 lisait comme un chat ; v3 n'avait pas le petit bonhomme debout ; v4 avait des poils trop longs et un blanc trop terne ; v5 avait des pattes posées sous le corps comme deux pièces, un corps trop petit pour elles et un poil trop court et trop sage.

## Forme

Un champ de distance unique (super-œuf posé au sol, moins une arche douce) maillé en une surface fermée. Il n'y a pas de patte à raccorder : densité, longueur, couleur et direction du poil sont des champs continus sur cette surface.

## Technique temps réel proposée

**Géométrie.** Corps décimé à environ 5 000 triangles, plus 22 811 mèches en rubans : 3 points (racine, milieu, pointe), 5 sommets, 3 triangles, largeur 1,4 mm à la racine, pointe fermée. 68 433 triangles de poil, 73 433 avec le corps (yeux à part : 3 424 dans l'aperçu, à réduire sous 500), environ 114 000 sommets de poil.

**Données par mèche** (tampon statique, instancié, ordre de grandeur 24 octets) : position racine, normale compactée, vecteurs vers le milieu et la pointe en demi-flottants, teinte, phase. Le ruban est élargi dans le vertex shader par `normalize(cross(tangente, vue))`. Aucune texture, aucune transparence : tout est opaque, avec test de profondeur.

**Ordre de dessin.** Yeux puis corps puis mèches, triées une fois de l'extérieur vers l'intérieur par secteur pour limiter le sur-dessin. Prévoir le MSAA 4x (natif et peu coûteux sur GPU à tuiles) avec alpha-to-coverage pour amincir les pointes sans crénelage.

**Vent.** Dans le vertex shader, racines fixes, déplacement proportionnel à `t^1,7` et à la longueur : rafale qui traverse le corps (`sin(wt - k·p)`), frémissement à 3w et 5w déphasé par mèche, puis remise à la longueur du segment pour que le poil pivote sans s'étirer ni se coucher.

**Saut.** Un seul ressort amorti pour tout le corps (environ 3,2 Hz, amortissement 0,22), calculé sur CPU à partir de l'accélération du corps ; le décalage est envoyé en uniforme et appliqué avec `t^1,6`, borné à 60 % de la longueur. Les amplitudes des vidéos viennent du script, à régler dans le moteur.

**Ombrage** (par sommet) : lumière enveloppante sur la normale de la racine, ciel du dessus, léger assombrissement à la racine, lumière traversante `(1 - N·V)² · f(N·contre-jour) · t` sur les pointes du contour. Teintes chaudes et blanches, jamais grises ni vertes. Ombre de contact au sol à part.

**LOD.** Réduire le nombre de mèches et les élargir avec la distance, sans changement brusque (fondu par largeur).

## Écarts connus avec le concept

Le concept compte environ 92 000 poils courbes à 7 points, éclairés par tracé de chemins (ombrage propre et diffusion entre poils). L'aperçu a quatre fois moins de mèches, 3 points, pas d'ombrage propre : poil plus rêche et plus plat, mèches lisibles une à une, moins de douceur au contour. À essayer dans le moteur avant tout jugement : MSAA, mèches plus nombreuses et plus fines (budget GPU à mesurer), occlusion précalculée par mèche.

## Non fait

Pas de rig, pas d'export, pas d'ombre propre de la fourrure en temps réel, aucune mesure de coût ni de chauffe.
