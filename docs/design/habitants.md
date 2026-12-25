# Les habitants de Noolum

Retour du 25/12 : des PNJ non humains, tous différents, à leurs occupations, sans se préoccuper du joueur. Créatures originales, aucun personnage existant repris. Ils remplacent les quatre humains et les Mimos immobiles posés dans les rues (ceux des étals et des intérieurs restent).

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
`art/characters/residents.py` : corps implicite (capsules), pelage, plumage ou piquants en mèches opaques, peau lisse pour la grenouille, squelette commun (bassin, torse, tête, bras et jambes à deux segments, os propres à l'espèce), jambes et bras résolus par cinématique inverse. Clips `idle`, `walk`, `work`, `tend`. Deux niveaux : proche (mèches complètes) et lointain (peau simplifiée, mêmes couleurs, quelques mèches élargies), échange tramé de 0,25 s, au-delà de 8 m (retour sous 7 m).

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

## Reste faible (planches `02-art/rendus/habitants-v2/`, aperçu OpenGL)
- Vêtements en bandes rigides, traversés par le corps dans certaines poses ; mains sans doigts, objets mal empoignés.
- Occupations peu lisibles en image fixe : Mousse, Tic-Tac, Falot, entretien de Pli ; marche à peine visible chez Mousse et Tic-Tac.
- Accessoires ambigus : sac de Farine, sacoche de Pli, linge de Clapotis.
- Niveau lointain plus lisse ou plus pâle chez certains : l'échange à 8 m peut se voir.
- Trajets cuits sur le village construit avant le retrait des Mimos : à recuire après reconstruction.
- Partie Swift et Metal non compilée, jamais vue sur iPhone.
