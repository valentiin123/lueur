# Optimisation du travail GPU (branche perf/gpu)

## Mesure de départ : 0.9.0 sur iPhone 13 (capture du joueur, 30 s par palier)

| Palier | i/s | GPU | CPU | Triangles réels | Chaleur |
|---|---|---|---|---|---|
| 0,5 M | 59,7 | 18,1 ms | 3,2 ms | 1043 k | nominale |
| 1 M | 43,1 | 29,0 ms | | 1535 k | modérée |
| 1,5 M | 30 (plafond auto dès 81 s) | 24,9 ms | | 1811 k | |

Passes (ms quand elles tournent) : scène sommets 9,47 ; « MetalFX et attente » 8,56 (attente comprise) ; scène pixels 3,82 ; ombre lointaine 2,81 + 1,13 (121 images sur 729) ; finale 2,24 ; ombre proche 2,03 + 0,84 (13 sur 729 : le cache marche).

Premier poste : les sommets de la scène.

**Aucun gain de temps de cette branche n'est mesuré** (le GPU du runner n'en donne pas). Les nombres ci-dessous sont des comptes de lectures et d'octets.

## Changements

| Changement | Coût avant → après | Image |
|---|---|---|
| Herbe : travail par brin dans une passe de calcul (`grass_prepare`) | 11 lectures de texture à chacun des 3 à 7 sommets → 14 par brin et par image, 0 par sommet. Mémoire : 56 o par brin dessiné, 3 tampons privés. Ajoute une passe (chronométrée « herbe (calcul) ») | nuage et lueur des lampes interpolés entre pied et pointe (le nuage au seul pied se voyait : écart moyen 0,2/255 sur la vue du lac) |
| Sorties de sommets réduites (`current`/`previous` en 3 floats ; normales, couleurs, tangentes en `half`) | moins d'octets écrits par sommet vers le tuilage | écart d'arrondi |
| Village : pas de sinus pour les sommets immobiles | 3 à 6 `sin` en moins par sommet fixe | identique |
| Prairie : 2 lectures partagées, feuillage hors sol sans les 5 lectures | pixels | arrondi |
| Sol du village remplacé par la matière scannée : ses 3 textures ne sont plus lues | pixels | arrondi |
| Faces tournées à l'opposé du soleil et pièces : pas de lecture d'ombre | pixels | identique |
| Ciel : rayon calculé par sommet | pixels | arrondi |
| Éclairage et couleur de prairie en `half` | pixels | arrondi |

## Chronomètre
MetalFX est encadré par deux petits blits ordonnés par `MTLFence` : « attente avant MetalFX », « MetalFX », « attente avant finale ». Une ligne donne les triangles de la scène par famille (sol, herbe, village, plantes, nature) et les sommets d'herbe. Rien de cela n'a tourné sur un appareil : sur le runner le chronomètre est absent.

## Vérification
`testSameAsBaselineShaders` : 14 vues, MSAA et chemin temporel (28 comparaisons), shaders de la base de fusion contre ceux de la branche, même GPU du runner, même Swift. Run 51682743854 (`eef9387`) : les 28 passent. Écart moyen ≤ 0,047/255 ; pixels différant de plus de 8 niveaux ≤ 0,018 % ; des pixels isolés vont jusqu'à 141/255. Invisibilité jugée sur ces chiffres, pas à l'œil sur iPhone.

Limites : la comparaison ne couvre que les shaders (les changements Swift valent pour les deux images), à l'arrêt, sans MetalFX. `testReferenceImages` échoue : les références datent de la 0.9.0 et `main` a changé l'image depuis sans les réenregistrer.

Run 51683670099 (`eef9387`, mode `record`, donc sans comparaison aux références) : 10 tests sans échec, IPA non signée construite, simulateurs iPhone et iPad passés (herbe visible sur la capture iPhone).

Relecture par un autre agent (règle 4) : non faite.

## Écarté ou reporté (sommets)
- Faces arrière du village : ne réduit pas l'exécution du shader de sommets, et rien ne garantit que les maillages opaques sont fermés. Il faut un drapeau posé à la cuisson.
- Tri des brins hors champ : le travail par sommet restant est faible et le GPU rejette déjà les triangles hors champ.
- Mesh shaders : A15 les a, le runner CI plante dessus.
- Niveaux de détail continus, format compact des plantes : travail dans `core/` et les scripts de cuisson.
- Ordre des index : nature déjà passée par `meshopt_optimizeVertexCache`, village à ACMR 1,11 (audit).

## À lire sur la prochaine capture iPhone
Scène sommets, herbe (calcul), MetalFX seul, les deux attentes, la ligne des triangles par famille.
