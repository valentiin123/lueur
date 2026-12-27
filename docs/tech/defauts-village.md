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

## Restants

- **Intérieurs qui dépassent des murs de 6 à 8 cm, visibles dehors** (triangles
  beiges entre deux fenêtres), vers 0,6 m de haut : h_ell, h_long, h_tea,
  h_bakery, h_potion, h_thatch_a (deux fois). Relève des intérieurs
  (`interiors.py`, `homes.py`), non touché ici.
- À confirmer, signalés par la vision sans mesure : chevrons du puits au-dessus
  des tuiles, roue du moulin sans palier visible, ail des étals sans ficelle.
