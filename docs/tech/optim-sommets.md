# Sommets de la scène (branche perf/vertices)

Départ : iPhone 13, 0.10.0, scène sommets 9,47 ms (premier poste GPU), 1,2 à 1,85 M de triangles.
**Rien ici n'est mesuré sur appareil. Swift et Metal : non compilés.**

## Relecture de 88d56c3 (règle 4, Swift et shaders de ce commit seulement)
- Index 16 bits des plantes : correct (`vertex_count < 65536`, type transmis au tirage).
- Faces arrière des ombres de la nature : **défaut**. « Maillages fermés » est faux : 33 des 97 maillages
  pleins ont des arêtes ouvertes. Rastérisation vue du soleil (6 orientations, texel de 1 cm) : jusqu'à
  0,4 % d'ombre perdue et 12 % des texels d'ombre déplacés de plus de 2 cm (feuillus). Corrigé : drapeau
  `closed` par maillage posé à la cuisson ; sans lui (ancienne cuisson), rien n'est éliminé.
  Il faut **recuire `nature.nnat`** pour retrouver le gain (64 maillages, 57 % des triangles pleins uniques).
- La scène élimine déjà les faces arrière de toute la nature pleine, ouverte ou non : non modifié,
  à vérifier à l'œil sur les troncs de près.

## Compte avant (VPS, `core/examples/vertices.rs` + `scripts/count_vertices.py`)
8 vues, ressources de l'IPA construite le 24/12, sans vent. Moyennes par image ; « hors » hors champ,
« dos », « nul » aucun centre de pixel (à 2532 × 1170), « caché » derrière les opaques (en %).

| Scène | k triangles | k sommets | hors | dos | nul | caché |
|---|---|---|---|---|---|---|
| Herbe | 213 | 386 | 43 | non compté | | |
| Nature feuillage | 139 | 211 | 19 | 38 | 26 | 13 |
| Village | 209 | 151 | 53 | 20 | 8 | 18 |
| Village feuillage | 66 | 124 | 39 | 28 | 6 | 26 |
| Plantes | 82 | 99 | 3 | 37 | 46 | 13 |
| Nature pleine | 91 | 68 | 21 | 38 | 25 | 13 |
| Sol | 95 | 50 | 32 | 28 | 3 | 22 |
| Imposteurs | 9 | 17 | | | | |

Total : 903 k triangles, 1 106 k sommets. Ombres (seulement aux images où une cascade est redessinée) :
proche plantes 376 k sommets, lointaine village 143 k, lointaine sol 125 k, proche village 87 k,
proche sol 73 k (80 % hors de la boîte).

## Changement : brins d'herbe hors champ
Premier poste de la scène. Le GPU rejetait leurs triangles **après** le shader de sommets.

Algorithme (écrit avant le code). Dans la passe de calcul, déjà une fois par brin : le brin tient dans
l'enveloppe (pied, genou, pointe), élargie d'un rayon = max(0,02 × largeur, 0,00055 × distance). Si les
trois points sont au-delà d'un même plan de la vue de plus que ce rayon, il n'est pas listé ; sinon son
numéro est ajouté à la liste de sa cellule (compteur atomique = `instanceCount` d'un tirage indirect).
- Coût : O(brins), 18 produits scalaires par brin, 4 octets par brin listé, 16 octets par cellule.
  Les brins écartés sautent aussi 5 lectures de texture de la préparation. Aucune allocation par image.
- L'ordre des brins dans une cellule change d'une image à l'autre : sans effet (opaques, test de profondeur).
- Écarté : resserrer les cellules dans `core/` (leur coût règle la densité : l'image changerait) ;
  position NaN dans le shader de sommets (le sommet est quand même traité) ; compactage ordonné
  (plus de code pour rien de visible).

| Par image | Avant | Après |
|---|---|---|
| Sommets d'herbe | 386 k | 240 k (−37,8 %) |
| Sommets de la scène | 1 106 k | 960 k (−13 %) |

Test : `python3 scripts/test_grass_cull.py <dossier>` (copie en Python du test et de la forme du brin :
à changer ensemble). 690 k brins des 8 vues, courbures et hauteurs au-delà du jeu : aucun brin écarté
n'a un sommet de triangle qui pourrait se voir. Contrôle négatif (rayon négatif) : le test échoue.
L'image n'est pas comparée : lancer `testSameAsBaselineShaders` en CI.

Panneau : « sommets d'herbe » devient le nombre réellement tiré (lu 3 images après) ; la ligne des
triangles par famille reste le nombre soumis. Comparer « scène sommets » et « herbe (calcul) ».

## Relecture de 7aa79b7 (règle 4, agent différent de l'auteur)
- Brins : rayon suffisant (demi-largeur maximale 0,02 × largeur, distance prise sur la courbe, dans
  l'enveloppe) ; culling avec la matrice gigotée qui dessine (MetalFX) ; arguments indirects écrits par
  emplacement protégé par le sémaphore ; l'herbe ne projette pas d'ombre. Pas de défaut visible trouvé.
- Détail corrigé : sans aucun brin, le panneau gardait l'ancien compte de sommets.
- `closed` : sur les 61 maillages de la source actuelle jugés fermés, aucune composante retournée (le
  test de volume est global : à revérifier si les maillages changent).

## Changement : village en grappes (branche perf/clusters)
Algorithme (consigné ici après le code). Cuisson (`scripts/village_parts.py`) : tout maillage de plus de
512 triangles, sauf l'eau, est coupé par médianes sur le plus grand côté des centres ; seul **l'ordre des
triangles** change (sommets, quantification, table `MESH` intacts). Section facultative `PART` (maillage,
début, nombre, boîte ; 36 octets). Image par image (`village.rs`, O(grappes des instances listées)) : boîte
tournée contre la vue et contre la cascade proche ; instance entière = tirage instancié comme avant, sinon
un tirage par suite de grappes voisines. Marges : 2 cm, +12 cm pour le feuillage en vue (vent ≤ 11 cm),
+2 mm par mètre en vue (culling sans gigue). La cascade lointaine n'est pas testée : rien à y gagner.
Les budgets du planificateur ne bougent pas (triangles écartés comptés dans `culled`).
Écarté : une boîte par grappe avec sommets requantifiés (l'image changerait) ; culling GPU (quelques
centaines de boîtes ne le justifient pas) ; maillages < 512 triangles.

Taille (simulation, 8 vues, sommets du village en vue / tirages) : 256 → 176 k / 105 ; **512 → 185 k / 90** ;
1024 → 194 k / 83 ; 2048 → 206 k / 75 ; sans grappes 276 k / 70.

| Par image, 8 vues (`vertices` + `count_vertices.py`) | Avant | Après |
|---|---|---|
| Village : k triangles / k sommets | 209 / 151 | 121 / 94 |
| Feuillage du village | 66 / 124 | 49 / 92 |
| Ombre proche du village (par redessin) | 83 / 87 | 79 / 81 |
| Ombre lointaine | inchangée | inchangée |
| Scène | 903 / 1 106 | 799 / 1 017 |

- CPU (`Site::visible`, VPS ARM, 3 000 images le long du parcours) : 219 → 240 µs, +25 tirages en vue.
  Coût d'encodage Metal des tirages : **non mesuré**.
- Cache de sommets (FIFO 32, maillages coupés) : 1,31 → 1,25 défaut par triangle.
- Test : `NOOLUME_VILLAGE=<cuit avec PART> cargo test --release cooked_village` (≈ 5 min) : 4 260 vues,
  aucun triangle écarté ne touche la vue (feuillage déplacé de 12 cm) ni la cascade proche. Contrôles
  négatifs exécutés : marge de vent à 0 → échec ; marge négative côté ombre → échec.
  Le test du parcours, instance par instance, dessine désormais les maillages entiers.
- **Non mesuré sur appareil. Swift : non compilé. Image non comparée** : l'ordre des triangles change,
  seules des surfaces exactement coplanaires pourraient différer. `cook_village.py` n'a pas été relancé
  de bout en bout (`art/village/out/mesh` vide) : la coupe a été appliquée à un `village.nvil` déjà cuit
  (`python3 scripts/village_parts.py entrée sortie`).

### Réunion avec les autres branches
- perf/suite : `pack_file` s'applique après l'écriture, donc après la coupe ; garder les deux ajouts de
  `cook_village.py`. L'outil et le test lisent un `.nvil` non compressé.
- fix/0.11, feat/eau : `Renderer.swift` change seulement dans `drawVillage` ; `NoolumeVillageDraw` gagne
  `index_first` et `index_count`. Toute nouvelle vue (reflet) doit avoir **sa propre liste** : celle de la
  caméra a des grappes en moins.
- Maillages en cours de changement dans `art/village/` : rien à faire, la coupe est refaite à chaque cuisson.

## Relecture de 594317a et cb0626b (règle 4) : défaut dans la coupe
Cuisson complète (assets, `build.py`, `cook_village.py`) puis même cuisson sans coupe : la coupe
**inversait l'ordre de 11 426 paires de triangles coplanaires (≤ 1 mm) qui se recouvrent**, dont 2 839
exactement coplanaires, de même face et d'aspect différent (UV, couleur, matière ou normale). Le village
est tiré sans élimination des faces : à profondeur égale, l'ordre décide de ce qu'on voit.

Correctif, algorithme (écrit avant le code). À la cuisson seulement, par maillage à couper : (1) grille 3D,
paires de triangles qui partagent une case ; (2) on garde celles de plans confondus à 1 mm près et dont
les projections se recouvrent (axes séparateurs) ; (3) union-find : un groupe va entier dans une seule
grappe, dans son ordre d'origine ; la coupe médiane ne tranche qu'entre deux groupes (un groupe de plus
de 512 triangles fait une grappe plus grosse). Coût : O(n × voisins) à la cuisson, rien par image.
Écarté : pas de coupe des maillages concernés (ce sont les plus gros) ; biais de profondeur (change
l'image). Ces coplanaires sont aussi un défaut des sources (`art/village/`), signalé, non corrigé ici.

Résultat : village recuit, **0 paire inversée** sur 263 723 paires coplanaires trouvées
(`scripts/test_village_parts.py <village.nvil>` ; avec `--without-groups` : 31 773 inversées, échec).
6 001 grappes, la plus grosse de 809 triangles ; village en vue 106 → 107 k sommets. Les 3 tests
`cooked_village` passent sur ce fichier. Cuisson de bout en bout réussie (`fetch_assets.py`, `build.py`,
`cook_village.py`), avant le correctif ; le fichier corrigé a été obtenu par `village_parts.py`, la même
fonction `add_parts`. Non vérifié : l'ordre entre deux instances d'un même maillage dont une seule est
coupée. Swift de 594317a relu, non compilé. Image non comparée.

## Sol dans l'ombre proche (piste 3)
Algorithme (écrit avant le code). `planner.rs`, par image et par nœud de sol : le test par sphère reste
le premier filtre (on n'ajoute jamais de nœud). S'il passe et que le maillage du nœud existe déjà, sa
boîte réelle (`node_bounds`, jupe comprise, 25 cm de marge) est testée contre la boîte de la cascade
proche ; dehors, le nœud perd `NODE_NEAR`. Le shader d'ombre du sol ne déplace pas les sommets.
Coût : au plus une boîte contre 6 plans par nœud déjà retenu (quelques dizaines par image), la recherche
de `node_bounds` est celle de la vue, faite une fois ; aucune allocation. Le budget de triangles (compté
sur `inner`, par sphère) ne change pas. Écarté : découper les nœuds (plus de tirages, maillage à
changer) ; élimination par triangle (CPU par image).

Résultat (VPS, 8 vues, village recuit) : ombre proche du sol **138 k → 68 k triangles, 73 k → 36 k
sommets** par redessin (60 % restent hors boîte, dans des nœuds à cheval). Total « scène » inchangé : il
ne compte pas les ombres. CPU et temps GPU : non mesurés.
Test `a_node_left_out_of_the_near_cascade_casts_nothing_in_it` : 16 vues, tous les sommets de chaque
nœud écarté sont du même côté hors de la cascade (137 gardés, 71 retirés par leur boîte). Contrôle
négatif (marge négative) : échec. Aucun Swift ni Metal changé.

Réunion : `planner.rs` seulement (bloc des nœuds, fonction `in_shadow`, un test) ; si feat/eau touche le
même bloc, garder `NODE_SEEN` tel quel et `casts` pour `NODE_NEAR`.

## Pistes suivantes
1. Village : il reste 19 % hors champ (grappes de 256, ou élimination des grappes vues de dos par cône de
   normales : 35 % de dos), puis occlusion par grappe (31 % cachés).
2. Ombre proche des plantes (376 k sommets par redessin) : niveau de détail d'ombre, seulement si la
   silhouette dans la carte d'ombre est identique.
3. (fait, voir plus haut) Sol dans l'ombre proche.
4. Plantes et nature : 25 à 46 % de triangles sans centre de pixel. Niveaux de détail à comparer image
   contre image avant tout changement.
5. Feuillage des arbres : mêmes grappes que le village (grands arbres proches).
6. `Site::visible` : 220 µs sur VPS, à profiler (parcours de toutes les instances à chaque image).
7. Vérifier les maillages ouverts vus de dos dans la scène.

## Relecture de 988307d et 4f75a67 (règle 4, branche perf/sommets-3)
- 988307d : groupes coplanaires corrects (tri par centre puis groupe, ordre d'origine dans la grappe).
- 4f75a67 : correct (boîte avec jupe, ombre du sol sans déplacement, pas de `depthClamp`).
- **Défaut d'ordre entre instances** (le point non vérifié) : une instance coupée passait en vue avant
  toutes les entières du même maillage (`first` plus petit), donc l'ordre dépendait de la caméra.
  Correctif, algorithme (écrit avant le code) : en vue seulement, parcourir les instances dans l'ordre de
  la liste ; une instance coupée ferme d'abord la suite des entières. O(instances), rien d'alloué à chaud ;
  coût : au plus un tirage de plus par instance coupée. Les ombres (profondeur seule) gardent le tirage
  regroupé. Écarté : chercher à la cuisson quelles instances se recouvrent (dépend du placement).

## Plantes hors de la cascade proche (piste 2, sans niveau de détail)
Constat : 20 % des triangles de cette ombre sortent de la boîte. Seules les instances entièrement dehors
peuvent être retirées sans coupe : au plus 30 k des 376 k sommets par redessin (mesuré sur les 8 vues).
Algorithme (écrit avant le code). À la création du planificateur, boîte de chaque maillage procédural
(espèce, niveau), calculée dans la boucle qui lit déjà ses sommets. Au plan, après le test de sphère
(on n'ajoute jamais rien), pour une plante d'une case à cheval sur la cascade : boîte transformée par
`rows` (centre + |M| × demi-taille, 2 cm de marge) contre les plans de la cascade ; dehors, pas listée.
`plant_shadow_vertex` ne déplace pas les sommets (pas de vent) : un tel maillage est entièrement rejeté
par le découpage du GPU, la carte d'ombre est identique. Budgets inchangés (`near_triangles` ne change
pas). Coût : au plus 9 produits et 5 plans par projeteur déjà retenu, seulement quand le plan est refait ;
aucune allocation. Exclus : la nature scannée (boîte non connue du cœur sous cette forme, sphère gardée).
Écarté : niveau de détail d'ombre (silhouette non identique) ; découpe des plantes (plus de tirages).

Piste 1 essayée : occlusion par grappe avec les occulteurs des bâtiments (`hidden`) : **0 triangle de
gagné** sur les 8 vues (code non gardé). Cône de normales écarté : le village est tiré sans élimination
des faces, une grappe vue de dos peut se voir.

## Résultats (perf/sommets-3, VPS, 8 vues, village recuit avec PART)
| Ombre proche des plantes, par redessin | Avant | Après |
|---|---|---|
| k triangles / k sommets | 246 / 376 | 235 / 360 (−4,3 %) |

Scène en vue inchangée (799 k triangles, 1 017 k sommets). Gain modeste : le reste du « hors » est dans des
plantes à cheval. La boîte droite autour de la boîte tournée ne donnait que 369 k (`Frustum::turned`).
Test `a_plant_left_out_of_the_near_cascade_casts_nothing_in_it` : 24 vues, soleils hauts et bas ; chaque
triangle de chaque plante écartée est entièrement hors d'un plan de la cascade, liste sinon identique et dans
le même ordre, budgets égaux. Contrôle négatif (marge −0,5 m) : échec. CPU et temps GPU : non mesurés.

Ordre entre instances : le défaut existait (test `cooked_village` sur l'ancien code : « instances of mesh 152
out of order » dès la vue 0). Corrigé, les 3 tests `cooked_village` passent (4 260 vues par niveau) ;
tirages du village en vue sur ce parcours, moyenne par vue : 137.2 → 137,4 (complet),
123.8 → 124,0 (sobre). Encodage Metal : non mesuré.

Aucun Swift ni Metal changé (non compilés ici de toute façon). Image non comparée sur appareil.

### Réunion
`planner.rs` (`SpeciesInfo.boxes`, `caster_meets`, bloc des projeteurs proches, un test), `math.rs`
(`Frustum::turned`, ajout seul), `village.rs` (boucle des listes en tirages, ajouts au test `cooked_village`).
Si une autre branche touche cette boucle : garder `flush` avant chaque instance coupée en vue.

## Pistes suivantes (mise à jour)
1. Feuillage des arbres en grappes (piste 5).
2. `Site::visible` à profiler (piste 6).
3. Occlusion par grappe : demande un tampon de profondeur côté CPU ou GPU, les occulteurs actuels ne gagnent rien.
4. Grappes de 256 : −9 k sommets pour +15 tirages, à trancher avec une mesure sur appareil.

## Relecture de ef1d694, 8a79de9, 289827a (règle 4, branche perf/sommets-4)
- 289827a : correct.
- ef1d694 / 8a79de9 : **défaut**. La doublure procédurale d'une plante scannée (au-delà de 14 m) est dessinée
  à sa taille d'origine, mais sa boîte était testée avec la transformation réduite ou agrandie du kit : une
  ombre visible pouvait disparaître. Corrigé (ddf23bc) ; le test, passé aussi avec le kit, échouait avant.

## `Site::visible` (algorithmes écrits avant le code)
Profil (VPS, 3 000 images, `examples/site.rs`) : 113 µs ; `hidden` 16 µs, découpe en grappes 23 µs.
1. `hidden` : si les huit coins d'une boîte sont derrière un bâtiment, son centre l'est aussi (ombre d'un
   convexe convexe). Le segment œil-centre doit donc passer à moins de la demi-diagonale au sol du
   bâtiment : un produit en croix par bâtiment avant les coins (quelques opérations contre un changement de
   repère et trois tranches). Marge 1 % + 1 cm. Sortie identique.
2. Découpe : boîte de toutes les grappes d'un maillage, calculée au chargement. Entièrement dans le volume,
   aucune grappe ne peut être écartée : un test au lieu d'un par grappe. Coût sinon : un test de plus.
   Sortie identique.
Écarté : hiérarchie sur les instances (leurs fondus doivent avancer à chaque image) ; trier moins (2 µs).

### Résultat : presque rien, code non gardé
Sortie identique à l'octet près (empreinte `a856d15c30446b9d` des tirages et instances). Meilleur de 8 séries
(VPS chargé) : 112,9 µs avant ; 110,1 avec le seul test 1 ; 110,1 avec le seul test 2 ; 105,1 avec les deux.
−8 µs, soit 0,05 % d'une image à 60 i/s : retiré, donc pas de test de marge ajouté. L'outil
`cargo run --release --example site -- <village.nvil>` reste, pour comparer temps et sortie.
Le reste est dans la boucle des 2 723 instances (fondus, sphère, copie des listes) et la découpe : gagner
plus demanderait de la réécrire pour moins de 1 % d'une image. Temps iPhone : non mesuré.

## Feuillage des arbres en grappes : non essayé
Rien n'a été codé, l'ordre de dessin n'a donc pas changé. Plafond d'après le tableau « avant » : 19 % de
139 k triangles hors champ, soit au mieux 26 k sur environ 900 k (3 %) avec un tri triangle par triangle ;
des grappes en prendraient moins, pour des tirages en plus.

## Où chercher maintenant
Dernière mesure par passe (0.9.0, `optim-gpu.md`) : sommets de la scène 9,47 ms, « MetalFX et attente »
8,56 ms (attente comprise, coût propre inconnu), pixels 3,82 ms, ombre lointaine 2,81 + 1,13, finale 2,24.
Ces chiffres précèdent les réductions de sommets : **une nouvelle capture sur iPhone est le préalable**.
Sans elle, candidats les plus probables : les sommets restants sans centre de pixel (25 à 46 % des plantes,
niveaux de détail à comparer image contre image), puis les ombres. Le CPU (1,2 à 3,2 ms) n'est pas le poste.

### Réunion (perf/sommets-4)
`planner.rs` (bloc des projeteurs proches : la doublure est construite avant le test ; test étendu au kit),
`core/examples/site.rs` (nouveau), ce document. Aucun Swift ni Metal touché (non compilés).

## perf/sommets-5 : réutilisation des sommets (base 0.18.0)

Compte avant (VPS, 8 vues, paquets de l'IPA 0.18.0, k sommets uniques / défauts d'un cache FIFO de 32) :
village + feuillage 300 / 343 ; nature feuillage 216 / 216 ; plantes 112 / 112 ; **sol 50 / 98** ; nature pleine 74 / 77 ;
herbe 364 soumis (avant le rejet GPU des brins, non simulé par l'outil) ; imposteurs 17. Ombres par redessin :
plantes 357, sol lointain 124, village lointain 114, village proche 63, sol proche 36, nature proche 34.
Le cache de réutilisation d'Apple n'est pas documenté : ces « défauts » sont un **modèle**, pas une mesure.

### Sol : ordre des quads (écrit avant le code)
La grille 32 × 32 est tirée par rangées de 33 sommets : la rangée précédente est sortie du cache quand on y
revient, chaque sommet intérieur est transformé deux fois. Algorithme : mêmes triangles, mêmes trois sommets dans
le même ordre, tirés par bandes verticales de 6 quads (rangée de 7 sommets). Jupe inchangée, toujours à la fin
(les 32 × 32 × 6 premiers indices restent la grille sans jupe). Coût : une fois au chargement, O(quads) ; par
image, rien. Écarté : meshoptimizer (dépendance ou table pour 4 % de mieux) ; bandes de 8 (mauvais à 16
entrées) ; courbe de Morton (moins bon).

| Défauts par maillage de sol (1 221 sommets) | FIFO 16 / 32 | lots de 32 / 64 / 128 |
|---|---|---|
| rangées | 2376 / 2376 | 2520 / 2448 / 1699 |
| bandes de 6 | 1518 / 1518 | 1823 / 1651 / 1588 |

### Village : ordre des triangles dans une grappe (écrit avant le code)
La coupe en grappes garde l'ordre de la source, peu favorable à la réutilisation. À la cuisson seulement
(`village_parts.py`) : dans chaque grappe (et chaque petit maillage, eau exclue), `meshopt_optimizeVertexCache`,
puis chaque groupe de triangles coplanaires qui se recouvrent reprend son ordre d'origine dans les places que
meshoptimizer lui a données. Mêmes triangles, mêmes grappes, mêmes boîtes, mêmes sommets. Coût : O(triangles)
à la cuisson ; rien par image. Écarté : optimiser avant la coupe (la coupe reforme l'ordre) ; fusionner des
sommets (identiques < 0,06 %). Préalable à l'identité : `test_village_parts.py`, 0 paire coplanaire inversée.

### Résultats (VPS, 8 vues, k sommets transformés par image selon le modèle de cache ; iPhone non mesuré)
| Scène | FIFO 16 | FIFO 32 | lots de 32 | lots de 64 |
|---|---|---|---|---|
| Village + feuillage | 381 → 325 | 343 → 323 | 378 → 336 | 350 → 329 |
| Sol (41 nœuds) | 98 → 62 | 98 → 62 | 104 → 75 | 101 → 68 |

Total de la scène (FIFO 32, herbe estimée après rejet) : environ 1 070 k → 1 015 k, soit −5 % ; −7 à −8 % avec
FIFO 16 ou des lots de 32. Gain en temps **estimé**, 0,2 à 0,5 ms sur les 5,3 à 6,8 ms de « scène sommets ».
Sol dans les ombres, par redessin, même rapport (−36 % en FIFO) ; village dans les ombres : non compté.
Le compte de sommets du panneau (maillages soumis) ne change pas : comparer « scène sommets » sur iPhone.

Identité : sol, mêmes triangles, mêmes sommets dans le même ordre (test
`node_grid_is_the_row_major_one_in_another_order`) ; village, `test_village_parts.py` sur le paquet de l'IPA
0.18.0, étendu aux petits maillages : 137 646 paires coplanaires, **0 inversée** (sans les groupes : 25 601,
échec). Restent théoriques les égalités de profondeur sur une arête ou une intersection. Image non comparée ;
relecture règle 4 à faire. Le village ne change qu'à la prochaine cuisson (`village_parts.py` est dans la clé
de cache CI) ; cuisson plus longue, non chronométrée. Plantes et nature : déjà à un défaut par sommet.
`count_vertices.py` corrigé (bit « plante pleine » de `lod`).

## Relecture de 88e1e11, fada177 et du non relu de la 0.19.0 (règle 4, branche perf/019-relue)
- Sommets-5 : pas de défaut trouvé. `test_village_parts.py` sur le village 0.19 décompressé : 136 334 paires,
  0 inversée ; témoin sans groupes : 22 820 inversées (échec attendu). Exécuté sur aarch64, pas sur x86_64 (CI).
- 0.19.0 : poussée par `walk`, lumière au seuil, halo après ciel et eau, teinte, `Cooked.decode` : pas de
  défaut trouvé à la lecture (Swift et Metal non compilés). `cook_pompli.py` non touché.
- Tests : `core` 142 réussis, 1 ignoré ; `core/ffi` 4 réussis.

## Ombres recomptées après sommets-5 : rien codé
8 vues, village 0.19, kit 0.15, cache FIFO de 16 simulé, milliers de sommets par redessin ; ordre de
sommets-5 approché (sans les groupes coplanaires).

| Ombre | 0.19.0 | sommets-5 | soudée par position et réordonnée |
|---|---|---|---|
| Village opaque proche | 73 | 64 | 59 |
| Village opaque lointaine | 130 | 114 | 107 |
| Plantes proche | 358 | 357 | 344 |

Piste (algorithme, avant tout code) : à la cuisson, pour les ombres sans fragment, un second tampon d'indices
où les sommets de même position n'en font qu'un, réordonné par grappe ; O(indices) au cook, rien par image
côté CPU, mêmes triangles donc même carte. Coût : un tampon d'indices en double (mémoire et application).
Gain : 5 et 7 k sommets par redessin au village, 13 k sur les plantes, aux seules images de redessin.
**Presque rien : non codé.** Écarté aussi : niveau de détail d'ombre (silhouette différente).

## perf/village-triangles (26/12, base 0.21.0) : rien de gardé

Compte avant : VPS, 8 vues, paquets de l'IPA 0.21.0 (`vertices` + `count_vertices.py`). Temps iPhone non mesuré.

- La ligne « village » du panneau n'est pas que le village : `Renderer.swift` y ajoute les personnages
  (`characters.draw`) et Pompli (`pompli.draw`).
- Décor du village, moyenne des 8 vues : 215 k triangles en vue (hors champ ≈ 18 %, dos ≈ 37 %, sans pixel ≈ 10 %,
  caché ≈ 32 %). Vues tournées vers le village : environ 400 à 420 k soumis.

Pistes comptées, aucune codée :
- Triangles enfouis dans un volume fermé convexe du même maillage (retrait à la cuisson) : 2 084 sur
  1 525 694 (0,14 %).
- Faces arrière : 9 % seulement des triangles sont dans un composant fermé (soudure par position exacte) ;
  éliminer des grappes par cône de normales ne peut donc presque rien.
- Triangles plats (deux sommets à la même position et au même vent, donc jamais rastérisés) : 73 631 (4,8 %),
  tous opaques. Les retirer des tirages donnerait en vue −8,8 k triangles (−4,1 %) mais −3,5 k sommets (−1,2 %)
  en moyenne, −15,9 k triangles sur la vue « village ». Le GPU rejette ces triangles dès leur assemblage : gain en
  temps **estimé** négligeable. Pour le faire sans changer les budgets (densité d'herbe) : les placer en fin de
  maillage à la cuisson (`village_parts.py`), garder `MESH.triangles` pour les budgets et raccourcir les tirages
  dans `village.rs`.
