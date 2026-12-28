# Défauts du village, extérieur (vérification du 27/12)

Méthode : chaque bâtiment rendu sous 4 angles et les objets placés sous 2 angles
(aperçu GLSL, pas Metal), images regardées une à une par un modèle de vision sur
un échantillon, puis les soupçons mesurés sur la géométrie. Toutes les images
n'ont pas été regardées, et certains objets (animaux, petits accessoires) n'ont
pas été rendus seuls.

## Corrigés

| Défaut | Où | Correction |
|---|---|---|
| Briques en relief en l'air : devant les fenêtres et la porte, au-delà du mur (121) | h_tea (84), h_bakery (27), h_inn (7), h_potion (2), h_tall (1) | `on_face` dans `houses.py` : un relief n'est posé que sur du mur plein |
| Étagère, pots et couronne des façades en brique en travers d'une ouverture | maisons en brique | idem |
| Fenêtres (et volets) traversées par une aile de la même maison | h_bakery, h_inn, h_ell, h_stone | fenêtre retirée (`buried`) |
| Poteaux et guirlandes plantés dans des façades | ruelle et place | bouts accrochés aux façades ou poteaux déplacés (`POLES`, `HOOKS`) |
| Pattes de gouttière qui traversent les tuiles (petits cubes verts) | toits de tuiles | raccourcies, sous les tuiles |
| Descente de gouttière vrillée en ruban | coudes des descentes | section portée le long du tracé (`Mesh.tube`) |
| Descente traversant le bandeau de pierre | maisons à étage sans avancée | écartée du mur |

Contrôle : `python3 art/village/flush.py` (briques hors mur, poteaux dans un
bâtiment). Sur l'ancien code : 121 briques en l'air, échec. Il ne contrôle pas
les fenêtres enfouies ni les gouttières.

## Mesures après correction

| Triangles | Avant | Après |
|---|---|---|
| Bâtiments et portes, de près | 610 878 | 593 627 |
| Bâtiments et portes, de loin | 31 554 | 30 722 |
| Toutes les instances, de près | 1 826 323 | 1 800 582 |
| Grappes | 139 107 | 138 187 |
| Secteurs | 282 809 | 281 838 |

`check.py` complet sur la construction corrigée : réussi (0 pièce flottante au
village et à la campagne).

Aucune plante n'est déplacée, mais les fleurs et feuillages accrochés aux
fenêtres, à l'étagère ou à la couronne retirées disparaissent avec elles.

## Restants

- **h_stone** : une fenêtre d'étage à arc de brique reste en partie cachée par
  le toit de l'aile (`buried` compare à l'égout, pas au faîtage). Vu sur l'image
  après correction.
- **h_mill** : le volet droit de la fenêtre du bas semble entrer dans l'arc de
  la porte (signalé par la vision, non mesuré).
- **h_tea** : chats endormis signalés contre la porte sans appui visible (non
  mesuré ; `check.py` ne trouve rien qui flotte).

- ~~Intérieurs qui dépassent des murs~~ **corrigé (0.25)** : deux causes, la
  hotte ronde des âtres (`homes.hearth`, moitié arrière aplatie sur le mur) et
  le comptoir de la boulangerie (`interiors.bakery`, fenêtre mesurée dans la
  pièce entière). Contrôlé sur les six maisons : rien au rez-de-chaussée
  au-delà de la face extérieure des côtés et du fond.
- À confirmer, signalés par la vision sans mesure : chevrons du puits au-dessus
  des tuiles, roue du moulin sans palier visible, ail des étals sans ficelle.

## Relecture 0.25 (28/12) : robot sur le village réuni — **non réglé**

`robot_walks_the_cooked_village` échoue sur `release/025-decor`, sans plafond relevé :
vues aveugles dehors 27 pour 26 (main construit ici : 20), dont 10 vers (9 ; 16 à 20) ;
retours de l'œil après une image immobile dedans 76 pour 73 (main : 65), la hausse
étant à l'étage (8 → 19). Cause non attribuée. Points dessinés dans les murs :
911 contre 656 sur main. Sur main le robot échoue aussi (une pièce d'étage
non atteinte, corrigée sur la branche : 33 sur 33).

### Suite (28/12, branche `fix/decor26-robot`) — **pas encore livrable**

Corrigé : escalier de la boulangerie à travers les étagères à pain (étagères
passées sur le mur avant quand l'escalier tourne) ; épouvantail avancé d'un rang
(les vues aveugles vers (9 ; 16 à 20) venaient de lui : 0 après). Robot sur cette
construction : vues aveugles dehors 12 (limite 26), retours de l'œil 72 (limite 73).

Reste : **bras courts au rez-de-chaussée 3225 pour 3095** (plafond non relevé).
Cette mesure dépend des places que le robot trouve : 2806 à 3225 selon des
constructions qui ne changent pas les pièces concernées. Points dessinés dans les
murs 916 (652 sans les intérieurs `2df7c5a`, qui en sont donc la cause) : non
corrigé. La tringle aux herbes (y 1,44) traverse encore la seconde volée.

### Fin de liste (28/12, après fusion de `origin/main` 0.25.0 et `fix/robot-interieur`)

`robot_walks_the_cooked_village` **passe**, sans plafond relevé ; `check.py`
passe (0 pièce flottante, aucune fenêtre murée).

- **Bras courts** : avec la caméra d'avant la fusion (`c394625`), sur le même jeu
  de places enregistrées : 3208 avant les correctifs de décor, 3225 après (+17).
  Le même décor d'avant donnait 2862 sur ses propres places : l'écart venait du
  jeu de places. Avec la caméra fusionnée, la mesure vaut 0 avant et après.
- **Tringle aux herbes** : arrêtée au bord de l'escalier. La sonde ne trouve plus
  que le plafond et une solive au-dessus de la première volée.
- **Points dessinés dans les murs : non réduits, 916** (656 sur main). Sur 916,
  273 sont hors des pièces, 309 sur la face des murs (plinthes, lambris,
  carreaux). Reculer le dessin des murs de 3 cm donnait 650 à 708, mais le robot
  marcheur échouait (pièces non atteintes, places piégées) : essai retiré.
