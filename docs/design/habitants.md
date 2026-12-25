# Les habitants de Noolum

Retour du 25/12 : des PNJ non humains, tous différents, à leurs occupations, sans se préoccuper du joueur. Créatures originales, aucun personnage existant repris. Ils remplacent les quatre humains et les Mimos immobiles posés dans les rues ; ceux des étals et des intérieurs sont retirés aussi.

## Règles de vie
- Aucun salut, aucun regard, aucune rotation vers le joueur. Le joueur ne change rien à leur routine ; s'il est sur leur chemin, ils le poussent doucement (personne ne traverse personne).
- Routine en boucle : marcher jusqu'à un poste, s'y tourner, travailler, repartir. La routine continue hors champ : personne n'apparaît, ne disparaît ni ne saute.
- Chacun a son territoire : les trajets sont calculés pour ne jamais se croiser (pas d'évitement à l'image, pas d'interblocage).

## Qui
| Nom | Créature | Silhouette | Occupation, lieu, trajet | Objet tenu |
|---|---|---|---|---|
| Brioche | taupe | boule basse, museau rose, grosses mains | boulangère : établi et porte de la boulangerie, ruelle ouest | pelle à pain |
| Sillage | héron | très haut, échasses, long bec | pêcheur : deux coins de la rive nord | canne et ligne |
| Falot | phalène | élancée, antennes en plumes, ailes en cape | allumeuse : de lampadaire en lampadaire, autour de la place | perche à flamme |
| Mousse | tortue | dôme large et lent, mousse et fleurs sur le dos | jardinière : rangs du potager | arrosoir |
| Pli | lièvre | fin, oreilles immenses, pattes longues | facteur : boîtes et portes, ruelle est et pont | sacoche et lettre |
| Brosse | hérisson | dos en piquants, nez pointu | balayeur : devant le grand arbre | balai |
| Clapotis | grenouille | large, yeux sur la tête, peau lisse | lavandière : rive ouest et fil à linge | linge |
| Farine | castor | trapu, queue plate, dents | meunier : du moulin au tas de bois | sac de farine |
| Tic-Tac | chouette | ronde, aigrettes, plumes, lunettes | horlogère : pied de la tour, sur la terrasse | grande clé |

Le chat, le chien et le canard restent, à leurs affaires (assis, à l'arrêt, picorant), sans réaction au joueur.

## Construction
`art/characters/residents.py` : corps implicite (capsules), pelage, plumage ou piquants en mèches opaques, peau lisse pour la grenouille, squelette commun (bassin, torse, tête, bras et jambes à deux segments, os propres à l'espèce), jambes et bras résolus par cinématique inverse. Clips `idle`, `walk`, `work`, `tend`. Deux niveaux : proche (mèches complètes) et lointain (peau simplifiée, mêmes couleurs ; habitants : premier quart des mêmes mèches ; animaux : moins de mèches, élargies), relais tramé continu de 7 à 10 m.

## Marche sans glissement
Le clip est construit pour une vitesse `v_ref` : le pied d'appui recule exactement à `v_ref`. La cadence est `vitesse réelle / v_ref`, donc la phase avance avec la distance parcourue. Reste un léger glissement pendant le fondu de 0,15 s au départ et à l'arrivée.

## Coût par image (écrit avant le code ; estimé, non mesuré sur iPhone)
| Poste | Travail | Estimation |
|---|---|---|
| Routine | 12 acteurs, O(1) chacun : avancer sur une ligne brisée, un échantillon de hauteur | < 0,01 ms CPU |
| Pose | 13 squelettes au plus (≤ 24 os, ≤ 3 clips), seulement ceux dans le champ | < 0,1 ms CPU |
| Poussée du héros | 12 distances | négligeable |
| Palette | 2 × os × 48 octets, ≤ 30 Ko | négligeable |
| Sommets | proche ≤ 14 k triangles, lointain ≤ 3 k. Vue courante 3 proches + 6 lointains ≈ 60 k ; les 9 proches ≈ 125 k | 0,5 à 1,5 ms GPU |
| Appels | ≤ 5 par acteur visible, ≤ 65 | < 0,3 ms CPU |

Avant (humains) : 4 × 32 k + 3 animaux à 16-32 k, sans niveau lointain, soit ≈ 200 k au pire.

- Trajets : calculés **hors ligne** (`scripts/bake_routines.py`, A* sur la géométrie réelle du village) et écrits dans `core/src/routines.rs`. Rien à chercher à l'exécution, aucune allocation par image.
- Écarté : A* ou évitement à l'image (chaleur, interblocages) ; pose à fréquence réduite (saccades) ; imposteurs (changement visible) ; physique pour les objets tenus (ils sont liés à la main).

## Vérifié (25/12, VPS)
- `scripts/check_characters.py` : poses du jeu contre le glTF, écart maximal 0,81 mm ; `bake_routines.py --check` à jour.
- Tests Rust : routes jamais proches, dix minutes sans saut, cadence égale au sol parcouru, aucune allocation par image.
- `cast_timing` : 66 µs CPU par image sur le VPS ARM. GPU non mesuré.

## v3 (25/12) : mesures sur VPS, iPhone non mesuré
- Vêtements taillés dans la peau (mêmes poids), bras construits séparés du tronc, mains à doigts, objets tenus ; les Mimos des étals et des intérieurs sont retirés.
- Triangles, 9 habitants au proche : 93 884 -> 117 885 (108 000 à 5 m, 98 600 à 7 m, les poils s'amincissant mèche par mèche) ; lointain 27 762 -> 28 883. Le budget « proche <= 14 k » ci-dessus est dépassé par farine (15,6 k) et brioche (14,1 k).
- `characters.nchr` : 2,98 -> 3,12 Mo. Palette : 20 832 -> 22 560 octets, 53 appels inchangés. `cast_timing` : 13,5 -> 15,1 µs par image.

## Reste faible (planches `02-art/rendus/habitants-v3/`, aperçu OpenGL)
- Rendu encore stylisé, pas photographique.
- Doigts en boudins ; bords de vêtements crénelés ; linge plat.
- Sac de Farine, panier de Sillage et sacoche de Pli : attaches peu lisibles. Tic-Tac : visage encombré par le réveil et les lunettes.
- Poses d'un même geste trop proches en image fixe ; écart proche/lointain encore visible sur certains (chapeau, linge).
- Prises manquées jusqu'à 23 mm pendant la marche ou le balayage (brioche, brosse, pli, sillage).
- Partie Swift et Metal non compilée, jamais vue sur iPhone.

## Optimisations à image égale (écrit avant le code)
| Quoi | Algorithme | Coût | Écarté |
|---|---|---|---|
| Fourrure lointaine | les mèches lointaines sont le premier quart des proches : le cuiseur voit que leurs octets (sommets, indices) sont un préfixe d'une partie déjà écrite et pointe dessus | cuisson O(parties²) sur ~100 parties ; rien à l'image | un champ de plus dans le format |
| Partie commune aux deux niveaux | pendant la bande, si les deux niveaux demandent le même dessin (mêmes décalages, nombre, matière), un seul, opaque | O(parties² d'un modèle ≤ 5²) par acteur dans la bande | tramer deux fois la même géométrie |
| Sommets identiques | à la cuisson, sommets de 24 octets égaux fusionnés (hors fourrure, dont l'ordre porte l'amincissement) ; triangles d'indices répétés retirés | cuisson O(n log n) ; mêmes triangles à l'écran | simplifier encore le maillage (changerait l'image) |
| Niveau lointain | bande de 7 à 10 m, part tramée fonction de la distance seule | les deux maillages (hors fourrure) dans la bande | fondu en temps (se voit) ; géomorphose (pas de correspondance entre les sommets) |

Appels de dessin : fusionner peau, fourrure et yeux demanderait la rugosité par sommet (changement Metal) pour ≤ 53 appels : non fait.
