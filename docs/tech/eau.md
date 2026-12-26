# Eau et mouillage

25/12/2026. Répond à « Eau et reflets (très important) » (cahier des charges, fin) et précise le §2 de `plan-rendu-suivant.md`.
**Tous les coûts GPU sont des estimations non mesurées (A15, 1696×782), fiables au mieux à un facteur 2.**

**État (26/12) : `core/` testé sur le VPS. Swift et Metal non compilés, jamais vus sur iPhone. Le poil mouillé de Pompli n'a été vu que dans l'aperçu `preview_pompli.py` (GLSL, pas du Metal). Relecture par un autre agent (règle 4) non faite.** L'eau, les traces et les gouttes sont dans la passe « scène » : pas de chronomètre séparé.

## 1. Où vit quoi

- `core/src/water.rs` : tout l'état (mouillage, gouttes, traces, ondes, lampes proches). Tableaux fixes, aucune allocation par image, aléa déterministe. Testé sur le VPS.
- `engine/Shaders/Scene.metal` (un seul fichier, celui que la CI compile) : lecture seule de cet état.
- Indépendance du maillage : le corps est **16 tranches de hauteur normalisée** (0 aux pieds, 1 au sommet). Tout maillage lit son mouillage à la hauteur du sommet en pose de repos. Héros provisoire ou Pompli : seule la hauteur en mètres change.

## 2. Simulation (CPU, 60 Hz avec l'image)

Par tranche : `film` (eau libre, qui coule) et `soak` (eau tenue par les poils).

| Phénomène | Algorithme | Coût |
|---|---|---|
| Immersion | part de la tranche sous la surface : `film = soak = part` ; rien ne coule ni ne sèche sous l'eau | O(16) |
| Ruissellement | débit vers la tranche du dessous `q = k·film³` : forme du film mince visqueux (lubrification [E1]). Un film seul décroît alors en t^-1/2, comme la solution de Jeffreys `h = √(μ·x/(ρ·g·t))` [E2] (testé) | O(16) |
| Absorption | le film qui passe sur du poil sec l’imbibe jusqu’à sa rétention ; au-delà il continue de couler | O(16) |
| Égouttage | au-dessus d'une rétention, `soak` rend lentement de l'eau au film ; le bas du corps la perd en gouttes et recharge les pieds | O(16) |
| Séchage | film d'abord, puis poil : vitesse constante, puis ralentie sous une teneur critique [E3]. Haut plus exposé, course et lampe proche accélèrent | O(16) |
| Gouttes et éclaboussures | 96 particules balistiques, sol = niveau des pieds à l'émission (aucune lecture du relief) ; une goutte qui touche l'eau fait un petit rond | O(96) |
| Traces | 48 en anneau, une par foulée. Chacune prend 18 % de l'eau des pieds : suite géométrique, taille `∝ 0,45 + 0,55·√eau`, jamais plus grande que la précédente ; puis elle sèche et se rétracte | O(48) |
| Ondes | 16 ronds en anneau (entrée, pas, repos, gouttes) | O(16) |
| Lampes | les 6 plus proches, recalculées quand le joueur a bougé de 1,5 m | O(6·L), rare |

CPU estimé < 0,02 ms. Octets envoyés : uniformes ≈ 0,5 Ko, traces ≤ 1,5 Ko, gouttes ≤ 3 Ko.

**Durées (choix de jeu, pas de la physique** : un pelage réel met bien plus longtemps) : après un bain, gouttes pendant quelques dizaines de secondes, sec en ≈ 2 min 45 à l’arrêt et ≈ 2 min en courant (mesuré par le test, bain à mi-corps), encore plus près d'une lampe ; une trace tient ≤ 45 s. Les valeurs exactes sont celles des tests et de `Tuning`.

**Marche dans l'eau** : jusqu'à 0,5 m de fond (avant : bord interdit), ralentie jusqu'à 45 %. Le ruisseau du village reste infranchissable hors du pont (règle de `village.rs`, non touchée).

## 3. Rendu

### Eau (fragment, remplace l'ancien)
- **Absorption** de Beer-Lambert sur le trajet descendant puis montant : `T = exp(-σ·d·(1 + 1/cosθ))`. Mélange prémultiplié `rgb = F·R + (1-F)(1-T)·corps`, `a = 1-(1-F)·T` : le **vrai fond** dessiné dessous se voit, sans copie d'écran.
- **Réflexion** : Fresnel (approximation de Schlick), ciel, ligne de berges, et **reflets des 6 lampes proches** allongés verticalement par les rides : la direction réfléchie est comparée à la direction de chaque lampe.
- **Ondes** : pente analytique d'un train de vagues `sin(k·(d - c·t))` enveloppé, ajoutée à la normale. 16 itérations, rejet par distance.
- **Rive** : écume en dentelle existante, conservée ; sable mouillé et sombre juste au-dessus de l'eau ; **caustiques** faibles sur le fond (deux bruits qui se croisent).
- Coût ajouté estimé quand l'eau couvre un tiers de l'écran : **+0,4 à +0,9 ms** (ondes et lampes surtout) ; sol : +0,1 ms.

### Traces, gouttes
Quads instanciés, mélange prémultiplié, test de profondeur sans écriture. Trace : sol assombri + reflet du ciel en incidence rasante (l'eau comble la rugosité, le matériau paraît plus sombre et plus brillant [E4], [E5]). Goutte : petite bille étirée selon sa vitesse, bord brillant, ciel retourné. ≤ 144 quads minuscules : **< 0,1 ms**.

### Pompli mouillé (écrit avant le code)
Rien ne change à sec : chaque terme vaut 0 et le shader sort sur une seule branche uniforme (`humidité moyenne + film < 0,004`).

| Effet | Algorithme | Coût (mouillé) |
|---|---|---|
| Hauteur | `h = z de la racine au repos / 0,482` (sommet du modèle), mêmes 16 tranches ; bras : hauteur de l'épaule + z local. Le CPU prend 0,723 m (`pompli::HEIGHT`) au lieu de 0,9 m | O(1) par sommet |
| Mèches collées | la racine au repos tombe dans une cellule de 3,4 cm (modèle) ; les brins d'une cellule rejoignent une pointe commune, dans l'axe de la cellule, vers le bas et près de la peau (`∝ eau·t`), longueur conservée (`wet_clump`) ; vent amorti. Sans cuisson ni lecture en plus | ≈ 25 opérations par sommet |
| Matière | `wet_albedo` ; la lumière intérieure baisse de 38 à 53 % (plus chaude), et jusqu'à 42 % de plus entre deux mèches collées (distance à l'axe de la cellule) | ≈ 8 |
| Eau qui coule | 48 colonnes autour du corps, une sur deux active : tête brillante et traîne au-dessus, `fract(2h + phase + hachage)`. La phase est intégrée sur le CPU (`0,2 + 0,8·film²` par seconde) : le filet descend, sans saut quand le débit change | ≈ 20 par sommet ; O(16) CPU |
| Reflets sur le poil | lobe le long du brin (`wet_shine`) pour le soleil (ombré) et les 3 lampes proches ; ciel en incidence rasante, dehors seulement | ≈ 60 par sommet, ≈ 123 000 sommets de près : **+0,2 à +0,6 ms, non mesuré** |
| Reflet de Pompli dans l'eau | le rayon réfléchi (donc déformé par les rides) contre un ellipsoïde à la place du corps, partie émergée ; silhouette lumineuse floue, pas un reflet détaillé | ≈ 20 par pixel d'eau à moins de 2,5 m |
| Traces | posées quand un pied de Pompli touche le sol (`Water::foot`), à la place de la semelle ; même anneau de 48, même suite décroissante ; fondu jusqu'à 0 avant retrait | O(1) par pas |
| Imbibition | le poil immergé se remplit en ≈ 0,3 s au lieu d'une image | O(16) |

Écartés : guide de mèche cuit (format de `pompli.npom` à changer, pour le même aspect à cette taille) ; gouttelettes par pixel (un bruit de plus par pixel) ; reflet planaire de Pompli (le redessine) ; mouillage par texture.

### Passe 2 (écrit avant le code) : le volume, les mèches, les gouttes
À sec tout vaut 0 ; chaque terme est continu en l'humidité, donc revient sans saut.

| Effet | Algorithme | Coût (mouillé seulement) |
|---|---|---|
| Silhouette | `lod.y` = humidité moyenne (CPU) ; dans `pompli_deform`, largeur et profondeur au repos × (1 − 0,14·lod.y) : peau, mèches et visage ensemble. Bras : peau et racines rentrées de 7 mm (modèle) le long de la normale | O(1) par sommet |
| Mèches | voisin le plus proche sur une grille de 3 cm à germes décalés et pondérés (8 cases) : tailles variées, pas de motif. La pointe et le milieu du brin vont vers une pointe commune, le long de la peau vers le bas (tangente), longueur propre à la mèche (10 à 46 mm, surtout courtes), courbure, raies sombres ; les brins du rouge des joues ne se rassemblent presque pas ; `mix` avec le brin sec | ≈ 150 opérations par sommet de mèche, ≈ 110 000 sommets : **+0,3 à +0,8 ms, non mesuré** |
| Yeux | brin dont le milieu ou la pointe mouillés approcheraient un œil : raccourci en fondu | ≈ 15 |
| Matière | teinte du brin ramenée vers la moyenne du poil, assombrie chaud ; plus de perle ni de lobe par brin | ≈ 10 |
| Reflets | une bande fine par mèche, à la position en travers qui renvoie la lumière : continue d'un bout à l'autre ; soleil et 3 lampes ; l'eau qui coule est un passage clair qui descend la mèche | ≈ 40 |
| Gouttes | 6 quads attachés au corps (menton, bouts des bras, bas du ventre) : grossit, tombe, `fract(phase + décalage)` ; taille nulle quand sec | 24 sommets, quelques centaines de pixels |
| Tête | à l'entrée dans l'eau, la gerbe mouille aussi le haut (0,65) pendant 0,5 s : choix de jeu, l'eau ne fait que 0,5 m | O(16) CPU |

Remplace, pour les mèches, la grille de la passe 1 (`wet_clump`, motif visible, aspect paille) et `wet_shine`.

### Passe 3 (écrit avant le code) : mèches trempées préparées à la cuisson, séchage par front

La passe 2 déformait les brins secs au vol : paille. Ici la forme mouillée est calculée **à la cuisson** ; le shader ne fait que passer du brin sec au brin trempé. À sec, rien ne change.

**Cuisson** (`cook_pompli.py`, `wet_coat`, aléa séparé : les champs secs restent identiques à l'octet près)
1. Germes de mèches répartis sur le corps et les bras (espacement ≈ 1,5 cm, plus serré au visage) ; chaque brin rejoint le germe le plus proche. O(brins × germes), une fois.
2. Axe de la mèche : parti du germe, vers le bas le long de la peau, tourné au hasard (±40°), courbé, longueur 12 à 32 mm (moitié au visage), chaque point reprojeté sur la surface (plaqué).
3. Brin : milieu réparti en rond autour de l'axe (section ronde), pointe réunie au bout (effilée) ; normale = peau + direction radiale (mèche ronde à la lumière). Yeux et bouche : brins très courts, couchés. Rouge des joues : couché, non rassemblé.
4. Seuil de séchage par mèche : somme de sinus de la position du germe, égalisée sur [0,08 ; 0,80].

**Format** (`pompli.npom` version 3) : brin de 32 à 40 octets (milieu, pointe 3×i8 chacun au pas de 0,63 mm, normale 2×i8 ; seuil et ombre dans 2 octets jusque-là vides). Fichier et mémoire GPU : **+ 8 × 26 000 = + 208 Ko** (≈ 1,0 → 1,2 Mo).

**Au vol** : `l = smoothstep(seuil − 0,07 ; seuil + 0,07 ; eau retenue de la tranche)` ; milieu, pointe, normale = `mix(sec, trempé, l)`. La peau calcule le même champ de sinus sur sa position au repos. Les zones sèchent donc une à une, en taches, le haut d'abord. Valeurs de la simulation : à 25 s l'eau retenue vaut 0,69 (bas) à 0,46 (haut), à 60 s 0,49 à 0,28, à 100 s 0,21 à 0,02, soit environ 80 %, 45 % puis 10 % de mèches encore trempées.

**Coût GPU** (compté, non mesuré) : remplace le voisin le plus proche sur 8 cases et les distances aux yeux (≈ 150 opérations) par 8 octets lus et ≈ 25 opérations par sommet de mèche ; peau : 3 sinus par sommet mouillé. Mêmes instances, mêmes 5 sommets, même surdessin à peu près (mèches couchées : moins de silhouette). **Devrait coûter moins que la passe 2** ; à sec, inchangé (une branche).

Écartés : mèches séparées en plus des brins secs (deux jeux dessinés pendant le fondu) ; rubans de 7 sommets (+40 % de sommets) ; ombrage par pixel en travers du brin (varying de plus pour toute la fourrure).

**Résultat (26/12) : la piste ne suffit pas pour le poil trempé.** Aperçu GLSL (pas du Metal), jugé par un modèle de vision qui n'a pas écrit le code : 2 à 3 sur 10, il y voit de la paille, du chaume ou des copeaux, pas du poil trempé. Des brins plus fins font moins bien. Le séchage par taches, lui, distingue 60 s nettement ; 25 s reste proche de 0,5 s. Ce qu'il faudrait (non codé, chiffres estimés) : des **mèches en volume** qui remplacent les brins mouillés (≈ 1 800 cônes courbes effilés de 24 sommets, ≈ 43 000 sommets et 65 000 triangles, moins que les ≈ 110 000 sommets actuels), avec **stries de poils et reflet allongé par pixel** (texture 256², ≈ 90 Ko ; fichier ≈ + 60 Ko ; GPU +0,2 à +0,5 ms de fragment, non mesuré). Aspect non garanti : le valider d'abord sur une image de référence Blender.

## 4. Variantes écartées

| Variante | Raison |
|---|---|
| Fluide par particules (SPH) ou grille 3D sur le corps | chauffe ; invisible à l'échelle d'un personnage de 0,9 m à l'écran |
| Carte de mouillage en texture UV du héros | dépend du maillage et de ses UV ; une passe de calcul de plus. À reconsidérer si les 16 tranches se voient (mouillage latéral d'une éclaboussure) |
| Simulation de chaque poil dans l'eau (Lin et al. [E7]) | plusieurs secondes par image d'après leur article : hors temps réel |
| Grille de hauteur pour les ondes | passe de calcul et texture à chaque image pour ≤ 16 sources |
| FFT de Tessendorf | faite pour la mer |
| Réfraction par copie d'écran | coupe la passe en deux sur GPU à tuiles (bande passante). Conséquence : le fond n'est **pas déformé** par les rides |
| Reflet planaire | redessine la scène |
| Reflet en espace écran | instable en bord d'écran, copie de l'image |
| Cube 256² cuit par plan d'eau (`plan-rendu-suivant.md` §2) | **reporté**, pas écarté : c'est ce qui manque pour refléter berges et maisons à leur place |
| Décalques de traces dans le shader du sol | boucle sur 48 traces pour chaque pixel de sol ; les quads ne paient que leurs pixels |
| Ébrouement (secousse) | demande le squelette du héros |

## 5. Manques connus

- Poil trempé non convaincant (voir « Passe 3 », résultat).
- Avec 0,5 m de fond au plus, la tête n'est mouillée que par la gerbe d'entrée (choix de jeu).
- Reflet de Pompli : une tache lumineuse à sa place, sans visage ni bras. Aperçu : ni l'eau, ni les traces, ni les gouttes en vol (seules les gouttes pendantes).
- Berges et maisons ne se reflètent pas réellement (ligne de berges simulée).
- Le mouillage est le même tout autour du corps à hauteur égale.
- Ruisseau du village : pas d'immersion, pas de courant.

## 6. Sources

Ouvertes le 25/12/2026, en partie seulement. Les modèles chiffrés ci-dessus restent nos choix.

- [E1] Théorie de la lubrification (films à surface libre) : https://en.wikipedia.org/wiki/Lubrication_theory
- [E2] Xue, Pack, Stone, J. Fluid Mech. 886, 2020, qui reprend la solution de Jeffreys (1930) : https://par.nsf.gov/servlets/purl/10197861
- [E3] Earle, Unit Operations, ch. 7 « Drying » : https://fenix.isa.ulisboa.pt/downloadFile/281547991168288/UnitopsCh7-drying-Earle.pdf
- [E4] Lagarde, Water drop 3a, surfaces mouillées : https://seblagarde.wordpress.com/2013/03/19/water-drop-3a-physically-based-wet-surfaces/
- [E5] Jensen, Legakis, Dorsey, Rendering of Wet Materials (résumé) : https://graphics.ucsd.edu/~henrik/papers/rendering_wet_materials/
- [E6] Silva et al., Curling and Clumping Fur : https://web.media.mit.edu/~bandy/fur/CGI10fur.pdf
- [E7] Lin, Liao, Animating Wet Hair (extrait de recherche, article non ouvert : **non vérifié**) : https://dl.acm.org/doi/pdf/10.1145/2542302.2542342
- Vagues et normales : GPU Gems ch. 1 : https://developer.nvidia.com/gpugems/gpugems/part-i-natural-effects/chapter-1-effective-water-simulation-physical-models
