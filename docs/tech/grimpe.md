# Grimpe aux arbres (code/grimpe, 01/01/2027)

Commande : le saut. En l'air, pousser vers un tronc agrippe. Manche avant/arrière : monter, descendre ; côtés : tourner autour ; en haut, pousser encore : passer sur une branche ; sur la branche, manche : avancer, revenir ; à l'arrêt : s'asseoir, puis rire ; saut : se lancer. Au pied, tirer en arrière : lâcher. Seuls les arbres sont saisissables : aucun mur n'est dans les données.

## Algorithme
- Arbre (`core/src/climb.rs`) : pied, fourche, deux rayons, une branche. Village : section `CLMB` (optionnelle, 16 flottants par arbre, écrite par `build.py` et `cook_village.py`). Ailleurs : le semis (`solids::trees`) autour d'un tronc déjà trouvé par le cache des formes solides.
- État (`core/src/player/grip.rs`) : tronc, passage à la fourche, branche. Sortie : le héros glisse hors du cercle de collision vers une place libre ; pendant un bond, la part du mouvement vers l'axe est retirée.
- Mains : cible au monde sur l'écorce, ancrée tant que la main porte (cycle de 0,28 m de hauteur). `pompli.rs` en déduit chaque image angle et étirement du bras (1 à 1,7), sans ressort. Étirement : 3e colonne de la matrice du bras ; `Scene.metal` garde la forme des mèches et corrige la normale. Les racines des mèches du bras s'écartent avec la peau.
- Caméra (groupé dans `Player::follow` et `aim`) : suit la hauteur, se place de trois quarts arrière, presque de profil (80°), pour voir les bras, garde la découpe ouverte. `plant_fragment` et `nature_leaf_fragment` appliquent aussi la découpe.

## Coût
0 triangle, 0 tampon GPU. 64 octets par arbre du village. Par image en l'air : parcours des arbres du village (quelques dizaines) et des troncs proches ; le semis n'alloue qu'à l'instant de la prise. Accroché : deux résolutions de bras. GPU : un test de découpe par fragment de feuillage, nul quand elle est fermée. Non mesuré sur iPhone.

## Limites
- Bras courts et fins : même étirés à 1,7, ils sont en grande partie noyés dans le poil, surtout vus de dos. La prise se lit de profil.
- Caméra de `code/camera` non fusionnée ici : à réunir à l'intégration.
- Village à recuire (`CLMB`), sinon ses arbres restent non grimpables.
- Hors village, les branches sont celles du maillage procédural : les modèles scannés ont d'autres branches.
- `plant_solid_fragment` (maillages sans trou) ne se découpe pas.
- Arbres du lointain du village (au-delà du carré, cuits dedans) : non grimpables.
- Swift inchangé. Metal non compilé.
