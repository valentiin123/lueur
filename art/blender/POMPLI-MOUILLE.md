# Pompli mouillé : images de référence (brouillon, à faire valider par Valentin)

Script : `pompli_mouille.py` (Cycles, forme et pelage sec v10 repris de `pompli_v10.py`).
`blender -b -P pompli_mouille.py -- OUT --times 0,25,60,sec --views face,trois-quarts --res 1100 --samples 160`
Rendus : `02-art/rendus/pompli-mouille/reference/` sur le Drive. Aucun code moteur modifié.

## Principe
- Chaque mèche sèche garde sa racine ; les brins d'une mèche convergent vers une pointe courbe qui suit la gravité, plaquée au corps.
- L'état mouillé utilise plus de brins, plus fins (environ 176 000 sur le corps contre 95 000 à sec).
- Blanc conservé ; légère ombre froide dans les creux ; reflet plus net ; lueur intérieure à peine réduite.
- Gouttes, filets et flaque claire. Séchage du haut vers le bas, par plaques.

## Défauts restants
- Les mèches claires et pointues évoquent encore par endroits la plume ou la paille.
- Les gouttes paraissent posées comme des perles ; les filets ressemblent à des fils.
- 0 s et 25 s se ressemblent trop, surtout sur le visage et le corps.
- Disque beige gris autour de la bouche quand il est mouillé.
- Silhouette amincie, mais modestement.

## Moteur temps réel (tout est estimé, rien n'est mesuré)
Base : aperçu actuel d'environ 23 000 mèches, 77 000 triangles.

| Effet | Faisable ? | Coût estimé |
|---|---|---|
| Regroupement en pointes (décalage de pointe par mèche, mélangé par l'humidité) | oui | 6 à 8 octets par mèche (moins de 0,2 Mo), une dizaine d'opérations par sommet |
| Silhouette amincie (longueur et normale) | oui | négligeable |
| Séchage progressif (hauteur + bruit, sans texture) | oui | quelques opérations par sommet |
| Reflet allongé le long du poil | approché, par sommet | 20 à 30 opérations par sommet |
| Stries fines à l'intérieur des mèches | en partie : 23 000 mèches contre 176 000 | plus de mèches = coût par pixel à mesurer |
| Gouttes, filets | imposteurs sans vraie réfraction | 30 à 60 quads, moins de 200 triangles |
| Flaque | décalque brillant, sans vrai reflet | 1 quad |
| Ombre entre mèches, translucidité | seulement précalculées ou approchées | 1 octet par mèche |

## Passe 2 (reference-2)

Silhouette plus fine, mèches plus fines, gouttes aux pointes sans filets, flaque et gouttes qui n'ajoutent que des reflets, état humide à 42 s. Le sec est inchangé (écart moyen 0,0, maximum 1/255 avec le rendu `pompli_v10.py`, mêmes matières que la v9). Rendu sur Modal (T4) : Colab a refusé le runtime (`Precondition check failed.`).

Défauts restants : gouttes en perles de verre, certaines semblant flotter ; flaque en film laiteux ; halos autour des yeux et de la bouche ; entaille en haut à gauche de la tête (3/4, 0 s) ; bosse ronde entre les pieds ; sommet un peu cireux à 0 s ; 42 s et 60 s trop proches.
