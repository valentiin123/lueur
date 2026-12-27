# Le village de Pomplis

Remplace les neuf créatures (27/12). Même forme et même fourrure que le héros (modèle v10) ; **Pompli reste le seul blanc**. Le chat, le chien et le canard restent. Données lisibles par le code : [`village-pomplis.json`](village-pomplis.json) (fait foi pour les couleurs).

## Qui

| Nom | Couleur (sRGB) | Caractère | Métier, lieu (routine reprise) | Accessoire |
|---|---|---|---|---|
| Mielle | abricot `#FAB578` | généreuse, chantonne, goûte tout avant les autres | boulangère : établi et porte de la boulangerie, ruelle ouest (`brioche`) | toque blanche de travers |
| Ondelin | bleu pervenche `#7C9FF0` | calme, rêveur, parle à l'eau | pêcheur : deux coins de la rive nord (`sillage`) | bob bleu nuit |
| Veillou | violet lilas `#BC92EE` | discret, attentionné, un peu lunaire | allumeur de lampadaires : tour des lampadaires autour de la place (`falot`) | bonnet de nuit pointu à pompon |
| Ramille | vert tendre `#8FD173` | patient, doux, donne un nom à chaque légume | jardinier : rangs du potager (`mousse`) | pousse à deux feuilles sur la tête |
| Timbrelin | rouge corail `#F57064` | pressé, joyeux, n'oublie jamais un nom | facteur : boîtes et portes, ruelle est et pont (`pli`) | sacoche en cuir avec une lettre qui dépasse |
| Houpin | caramel cacao `#A8745A` | bougon mais tendre, maniaque des feuilles | balayeur : devant le grand arbre (`brosse`) | foulard à carreaux noué devant |
| Bulline | rose dragée `#F794C6` | bavarde, rieuse, éclabousse | lavandière : rive ouest et fil à linge (`clapotis`) | pince à linge géante dans le poil |
| Épautin | jaune blé `#F4D452` | costaud, simple, éternue dans la farine | meunier : du moulin au tas de bois (`farine`) | épi de blé sur le côté de la tête |
| Tinteline | turquoise `#4ECDC0` | précise, curieuse, toujours cinq minutes d'avance | horlogère : pied de la tour, sur la terrasse (`tictac`) | grosses lunettes rondes dorées |

## Journée

| Nom | Matin | Midi | Après-midi | Crépuscule | Nuit |
|---|---|---|---|---|---|
| Mielle | pétrit à l'établi | sort la fournée à la porte | prépare le levain | pose les dernières miches au frais | dort près du four |
| Ondelin | lance la ligne au premier coin | somnole canne en main | change de coin | relève la ligne, compte les reflets | répare ses fils |
| Veillou | dort tard | nettoie les verres des lampes | taille les mèches | allume les lampadaires un à un | fait sa ronde |
| Ramille | arrose les rangs | désherbe | sème | arrose encore | écoute pousser, puis dort |
| Timbrelin | trie le courrier | première tournée | porte à porte, ruelle est | relève les boîtes au pont | lit les cartes reçues, pour lui |
| Houpin | balaie le pied de l'arbre | fait un tas | le vent l'a défait : recommence | balaie la place | ronfle |
| Bulline | lave à la rive | étend le linge | bat les draps | décroche et plie | fait des bulles |
| Épautin | surveille la meule | porte les sacs | fend le petit bois | livre la farine à Mielle | dort sur les sacs |
| Tinteline | remonte l'horloge | répare à l'établi | règle les pendules | sonne l'heure du soir | regarde les étoiles |

## Sorties hors du village

Conception : les zones (forêt, prairie, colline, amont, aval, route) n'existent pas encore.

- **Mielle** un matin sur trois, va cueillir des baies à la lisière de la forêt.
- **Ondelin** remonte la rivière jusqu'à l'amont et revient le soir.
- **Veillou** va allumer la lanterne du carrefour, sur le chemin hors du village.
- **Ramille** ramasse des graines dans la prairie.
- **Timbrelin** porte le courrier au relais au bout de la route.
- **Houpin** va chercher des brindilles en forêt pour refaire son balai.
- **Bulline** descend au gué en aval, où l'eau est la plus claire.
- **Épautin** va aux champs sur la colline surveiller le blé.
- **Tinteline** monte sur la colline comparer l'horloge au soleil.

Règles : une ou deux sorties à la fois au plus, le village ne se vide jamais ; départ et retour à pied par le pont ou la route, personne n'apparaît ni ne disparaît à vue ; comme avant, aucun ne s'occupe du joueur (les interactions viendront plus tard).

## Lisibilité au crépuscule

- Neuf teintes réparties autour du cercle, clartés différentes, chacune doublée d'un accessoire. Écart minimal calculé entre deux habitants sous lumière bleutée approchée : ΔE2000 = 12 (ondelin / veillou). Calcul, pas une mesure sur iPhone.
- Lueur intérieure à 55 % de celle du héros, blanc tiède : l'orange du héros mangerait les bleus et les violets, et lui doit rester le plus lumineux.

## Montures (conception seulement)

Aucune n'est modélisée ni codée. Même famille que les Pomplis (corps rond, même fourrure), pour que le monde reste cohérent ; noms provisoires.

| Monture | Silhouette | Allure | Qui la monte |
|---|---|---|---|
| Trottin (cheval) | haricot à quatre pattes courtes et fuselées, crinière en houppe, grandes oreilles | pas, trot rebondi léger, galop | Timbrelin (courrier), Pompli |
| Moussu (grosse tortue-coussin) | dôme large, pattes en moignons | très lent, porte les charges | Épautin (sacs), Ramille |
| Flottin (canard géant) | boule à bec plat | nage, dandine | Ondelin, Bulline |
| Duvon (grand oiseau, plus tard) | œuf à deux ailes larges | vol plané | Tinteline, Veillou |

- Assise : un creux sur le dos, le Pompli y est posé par son dessous (os `root` lié à un os `selle`), pieds cachés dans le poil : aucune jambe à écarter.
- Monter et descendre : un petit saut (clip `saut` existant) ; jamais de téléportation.
- Coût : une monture proche ≈ un Pompli et demi ; au plus deux à l'image, à vérifier avant tout code.
- Ordre conseillé : Trottin seul d'abord.

## Pour l'intégration

- `routine` donne la clé existante de `scripts/bake_routines.py` : trajets et durées sont repris tels quels.
- Couleur : `couleur_mèche = couleur_héros × albedo_lineaire / blanc_heros`, dégradé, touffes et ombrage inchangés.
- La journée par phases et les sorties demandent du code nouveau ; la première version peut garder la boucle actuelle.

## Planches

Rendus Cycles du modèle validé (v10), script `art/blender/village_pomplis.py` : Drive `02-art/rendus/village-pomplis/` (ligne des neuf, grille 3 × 3, comparaison avec Pompli, crépuscule et jour, images une à une). Lumière et exposition propres à ces planches : ni le moteur Metal ni l'iPhone ne sont mesurés.

Reste faible : accessoires plus lisses que la fourrure et posés dessus ; pince à linge et épi peu lisibles en petit ; foulard coupé net sur les côtés.
