# Direction artistique — Lueur

Statut : proposition v1 (24/12/2026). Tous les budgets chiffrés sont des **cibles à mesurer sur iPhone**, aucune n'a été mesurée.

## 1. Noms

### 1.1 Héros : **Orlune** (remplace « Nouk »)
*Ours + lune.* Prononcé « or-lune », identique à l'écrit dans la plupart des langues latines. Identifiants : `orlune`.

Pourquoi abandonner Nouk : la marque de puériculture Noukie's vend un ours en peluche nommé **Nouky**, présenté comme son « ours iconique » ([page produit](https://www.noukies.com/fr/peluche-ours-beige-nouky-25-cm-avec-pochon-cadeau-n2682-25/)). Un ourson « Nouk » prête à confusion.

Recherche faite le 24/12/2026 (web, API App Store FR et US, recherche boutique Steam) :

| Nom | Résultat | Verdict |
|---|---|---|
| Nouk | Deux applis « Nouk » (cuisine, productivité), un studio « Studios Nouk », proximité Nouky | écarté |
| Lumignon | Jeu « Lumignon: Shadow Puzzle » ([classification australienne](https://www.classification.gov.au/titles/lumignon-shadow-puzzle)) | écarté |
| **Orlune** | Aucun jeu trouvé. Le mot sert à d'autres activités : [logiciel d'IA](https://getorlune.one/), cosmétiques, bijoux, SDK npm | retenu, avec réserve |

Ce n'est **pas** une recherche d'antériorité de marque. Avant toute diffusion publique : vérifier INPI, EUIPO, USPTO (classes 9, 28, 41).

### 1.2 Titre du jeu
**Lueur** reste le nom de code (D1). Il est faible comme titre public : l'App Store contient déjà de nombreuses applis « Lueur », et un jeu s'est appelé [*Lueur and the Dim Settlers*](https://darenn.github.io/lueur_presskit/) pendant son développement (publié sous le nom *Dawnfolk*). Titre public à trancher avant diffusion ; piste non vérifiée : « La Veille d'Orlune ».

## 2. Monde : la Combe des Veilles

Une nuit douce et habitée, jamais un monde d'horreur. Une grande vallée continue de **combes** reliées par des cols, sous une lune basse.

- **Le Foyer** : au centre, un vieil arbre creux où Orlune se réveille. Point de repère visible de partout.
- **Une combe par cours.** Les crêtes séparent les combes : elles donnent une identité à chaque région et masquent le reste (occlusion culling). La matière ne change pas la qualité, seulement le biome (8 variations prévues : roseaux, bouleaux, pierres levées, champignons, vergers, dunes, sources, pins), tiré au sort avec une graine stable.
- **Les Veilleurs** : chaque notion est un être ou un lieu (luciole-pierre, fleur-lanterne, pont, carillon). Sa lumière suit la probabilité de rappel.
- **Sans cours** : les combes de départ se jouent en entier (exploration, chemins à rallumer, rencontres).

### 2.1 États de mémoire (critique de la graine)
« Oublier assombrit » ne doit pas punir : un monde qui noircit décourage de revenir. L'oublié devient **endormi** : beau, bleu, sous la lune, et toujours lisible. Jamais sous la luminosité de base.

| État | Rappel estimé R (seuils provisoires, à aligner avec FSRS) | Lumière | Forme (lisible sans la couleur) | Mouvement |
|---|---|---|---|---|
| Graine | jamais vu | point lilas faible | bourgeon fermé | immobile |
| Vive | ≥ 0,90 | ambre plein, halo | grande ouverte, redressée | lucioles, respiration ample |
| Douce | 0,75–0,90 | ambre adouci | ouverte | respiration |
| Pâle | 0,55–0,75 | rose pâle | à demi repliée | lent |
| Endormie | < 0,55 | bleu lune | repliée, penchée | très lent, « zzz » de poussière |

Interpolation continue entre états ; rallumage animé en 1,2 s, onde qui se propage aux plantes voisines.

## 3. Palette (sRGB)

| Rôle | Nom | Hex |
|---|---|---|
| Ciel zénith | Nuit profonde | `#171430` |
| Ciel horizon | Prune | `#4B3566` |
| Brouillard | Brume lilas | `#6D5A8C` |
| Ombres (jamais de noir) | Encre | `#221D42` |
| Lune (lumière principale) | Clair de lune | `#A9C4FF` |
| Sol | Mousse de nuit | `#2F5A5A` |
| Végétation | Sauge | `#7FB8A4` |
| Roche | Ardoise douce | `#6B6C8E` |
| Eau | Sarcelle | `#1F6F78` |
| Savoir vif | Ambre | `#FFC766` |
| Cœur de lumière | Crème chaude | `#FFF0C2` |
| Savoir pâle | Rose cendre | `#D99AA8` |
| Endormi | Bleu sommeil | `#6F86C9` |
| Graine | Lilas | `#B6A2E0` |

Règle : le monde est froid, Orlune et le savoir sont chauds. L'ambre pur est réservé à ce qui est vivant ou mémorisé, jamais au décor.

## 4. Formes et matériaux

- Formes rondes, silhouettes larges en bas. Aucune pointe agressive. Grandes masses simples, détails groupés (lisible sur 6 pouces).
- Arbres et rochers légèrement penchés vers le Foyer : repère d'orientation sans carte.
- Matériaux : peint à la main, mat, sans photoréalisme. Trois familles de shaders seulement : `character`, `world_opaque`, `foliage_scissor`, plus `glow_card` (additif) et `water`.
- `world_opaque` : couleur de sommet + un atlas de détail, **AO cuite en couleur de sommet**, éclairage « wrap » doux à deux tons.
- `character` : wrap lighting teinté dans la pénombre (imite la diffusion sous-surfacique, **absente du renderer Mobile**), liseré lunaire par Fresnel. Fourrure suggérée par normal map et touffes modelées sur la silhouette ; **pas de fur shells** (surdessin).
- Eau : opaque, normales défilantes, reflet depuis une ReflectionProbe, rive peinte en couleur de sommet. Pas de lecture écran ni profondeur.

## 5. Lumière et effets (Godot 4.8, renderer Mobile)

### 5.1 Ce que la doc dit
Source : [comparatif des renderers 4.8](https://docs.godotengine.org/en/4.8/tutorials/rendering/renderers.html) et [architecture interne](https://docs.godotengine.org/en/4.8/engine_details/architecture/internal_rendering_architecture.html).

| Disponible en Mobile | Indisponible en Mobile |
|---|---|
| LightmapGI, ReflectionProbe (8 par mesh), decals (8 par mesh) | SDFGI, VoxelGI, SSIL, SSR, SSAO |
| Brouillard de profondeur et de hauteur, glow, tonemapping, réglages couleur | Brouillard volumétrique |
| MSAA 3D, FXAA, SMAA, debanding | TAA, FSR2 (FSR1 aussi, selon [la page resolution scaling](https://docs.godotengine.org/en/4.8/tutorials/3d/resolution_scaling.html)) |
| 8 omni + 8 spot par mesh, 256 de chaque par vue | Subsurface scattering, ombres de contact |

Contraintes à respecter :
- Tampon couleur RGB10A2 par défaut : **plage HDR limitée**. Garder HDR 2D désactivé, émissifs entre 1,0 et 2,0, couleurs calibrées sur appareil.
- Glow, profondeur de champ, lecture de l'écran ou de la profondeur cassent les sous-passes et coûtent cher sur GPU à tuiles.
- Pas de prépasse de profondeur ni d'instanciation automatique en Mobile ([optimisation 3D](https://docs.godotengine.org/en/4.8/tutorials/performance/optimizing_3d_performance.html)) : surdessin à surveiller, végétation en `MultiMesh`.

### 5.2 Recette
1. **Une DirectionalLight3D** (lune), seule à projeter des ombres temps réel, sur les objets proches (≤ 18 m).
2. **LightmapGI** pour l'indirect de la lune sur le décor statique, avec sondes pour Orlune (les objets dynamiques n'en reçoivent que l'indirect). Bake sur Colab (D6).
3. **La mémoire n'est jamais cuite.** Une petite texture « carte des lueurs » vue de dessus (256×256 par combe, couleur + intensité), mise à jour seulement quand un état change, est lue par les shaders du sol, des plantes et d'Orlune via des [uniformes globaux](https://docs.godotengine.org/en/4.8/tutorials/shaders/shader_reference/shading_language.html). Des centaines de Veilleurs éclairent ainsi leur entourage **sans aucune lumière dynamique**. C'est la technique centrale ; à prototyper en premier.
4. Au plus **4 OmniLight3D sans ombre**, déplacées vers les Veilleurs les plus proches. La queue d'Orlune en utilise une.
5. Halos : quads additifs (`glow_card`), dégradé précalculé. Rayons de lune : 2 ou 3 cartes additives, jamais plein écran.
6. **Glow Godot** : niveaux peu nombreux, seuil proche de 1, activé seulement si la mesure le permet. Repli : halos seuls, le jeu doit rester beau sans glow.
7. Brouillard de profondeur + hauteur en `#6D5A8C` : ambiance, profondeur, masque la distance.
8. Tonemap : essayer Filmic contre AgX (la doc signale AgX comme le plus lent, et ignore son réglage White en Mobile sans HDR 2D).
9. Ombre d'Orlune : ombre directionnelle + petit decal ou quad rond pour l'ancrage.
10. Anticrénelage : MSAA 2× (comparer à SMAA et FXAA sur appareil).

## 6. Orlune — fiche de modélisation

Ourson-lanterne original : pelage miel, extrémités prune comme trempées dans la nuit, oreilles en coupe qui luisent, collerette de feuilles, et une **queue-aigrette** lumineuse (un duvet, pas une flamme). La queue est ce que le joueur voit de dos : elle indique son humeur. Aucun emblème sur le ventre, aucun vêtement. Ne s'inspirer d'aucun personnage existant ; contrôle visuel des ressemblances à la première maquette.

### 6.1 Repère et mesures
Blender, mètres, Z en haut, **face vers −Y** (la face exportée en glTF regarde +Z dans Godot). Gauche du personnage = +X = suffixe `_L`. Origine au sol entre les pieds. Toutes les coordonnées sont `(x, y, z)` ; `±` = symétrique.

Hauteur : 1,00 au sommet du crâne, 1,045 aux oreilles, 1,07 à la mèche. Tête ≈ 48 % de la hauteur.

| Partie | Forme | Centre / points | Dimensions (l × p × h) | Couleur |
|---|---|---|---|---|
| Tête | ellipsoïde, joues un peu élargies en bas (+4 %) | (0, 0, 0,76) | 0,54 × 0,46 × 0,48 | miel |
| Torse | poire | (0, 0, 0,37), z de 0,16 à 0,58 | largeur 0,38 (z 0,30) → 0,28 (z 0,52), profondeur 0,32 | miel |
| Ventre | zone peinte ovale, sans relief | (0, avant, 0,34) | 0,22 × 0,26 | crème |
| Museau | ellipsoïde fondu dans la tête | (0, −0,205, 0,66) | 0,20 × 0,12 × 0,13 | crème |
| Nez | triangle très arrondi, pointe en bas | (0, −0,258, 0,69) | 0,060 × 0,036 × 0,044 | prune nez |
| Bouche | trait en « ω » large et plat, intérieur modelé | z 0,645 | largeur 0,07 | prune / langue |
| Yeux ×2 | dômes ovales aplatis, très légèrement saillants | (±0,105, −0,211, 0,74) | 0,075 × 0,030 × 0,085 | œil |
| Reflets | 2 disques par œil, même côté pour les deux yeux (haut, +X) | sur l'œil | ⌀ 0,022 et 0,010 | blanc chaud |
| Sourcils | 2 petites pastilles de poil | (±0,11, avant, 0,815) | 0,055 × 0,018 | crème |
| Joues | taches peintes douces | (±0,165, avant, 0,665) | ⌀ 0,06 | joue |
| Oreilles ×2 | disque épais creusé en coupe, inclinées de 20° vers l'extérieur | (±0,20, 0,01, 0,95) | 0,19 × 0,07 × 0,19 | dehors miel, bord prune |
| Creux d'oreille | disque concave, émissif 1,2 | face avant de l'oreille | ⌀ 0,11 | ambre |
| Mèche | 3 touffes recourbées vers +X | base (0, −0,08, 0,99) | hauteurs 0,07 / 0,05 / 0,035 | miel clair |
| Collerette | 5 feuilles arrondies qui se chevauchent : 1 devant, 2 sur les côtés, 2 derrière | anneau z 0,54 | feuille 0,13 × 0,11, ép. 0,015 ; devant 0,15 | sauge, nervure `#A8D5C2` |
| Bras ×2 | capsule conique, pose A à 40° de la verticale | épaule (±0,15, 0, 0,48), coude (±0,227, 0, 0,388), poignet (±0,304, 0, 0,296) | ⌀ 0,11 → 0,095 | miel |
| Pattes avant | moufle ronde, sans doigts | (±0,33, 0, 0,265) | ⌀ 0,11 | prune, coussinet joue |
| Jambes ×2 | cylindre court | hanche (±0,09, 0, 0,20), genou z 0,12, cheville z 0,06 | ⌀ 0,14 → 0,12 | miel |
| Pieds ×2 | galet | (±0,095, −0,025, 0,045) | 0,13 × 0,17 × 0,09 | prune, dessous : 1 coussinet + 3 pois |
| Queue | tube effilé courbé | (0, 0,14, 0,24) → (0, 0,22, 0,24) → (0, 0,29, 0,30) → (0, 0,33, 0,39) → (0, 0,35, 0,47) | rayon 0,045 → 0,030 | miel → crème |
| Aigrette | boule duveteuse, 7 touffes larges arrondies | (0, 0,36, 0,52) | 0,17 × 0,17 × 0,19 | crème lumière → ambre, émissif 1,6 |

### 6.2 Palette du héros
| Nom | Hex |
|---|---|
| miel | `#D9945C` |
| miel clair (dessus tête, mèche) | `#EDB277` |
| ombre du miel | `#8E5566` |
| crème | `#FBE8CB` |
| prune extrémités | `#56385F` |
| prune nez | `#3A2444` |
| œil | `#1E1535` |
| blanc chaud | `#FFF8EA` |
| joue | `#EE8C86` |
| langue | `#D9707A` |
| sauge (collerette) | `#7FB8A4` |
| ambre lumière | `#FFC766` |
| crème lumière | `#FFF0C2` |

### 6.3 Maillage et textures
- Cible **≤ 12 000 triangles** (tête et visage 4 500, corps et membres 4 500, collerette, oreilles, queue 3 000). LOD1 à 5 000.
- Un seul maillage skinné, **2 matériaux** (`orlune_body`, `orlune_glow`). Yeux et sourcils inclus.
- 1 atlas albédo 1024², 1 normal 1024², 1 masque 512² (R = émissif, G = liseré). Dégradés peints ; aucun texte.
- Couleur de sommet : R = AO.
- Boucles d'arêtes aux épaules, coudes, hanches, genoux, base de queue, autour de la bouche et des yeux.
- Touffes sur joues, coudes et mèche : géométrie, pas de cartes transparentes.

### 6.4 Rig
Os de déformation (29 os avec `root`, qui ne déforme pas), **4 influences max** par sommet :

`root` (0,0,0) → `hips` (z 0,24) → `spine` (0,34) → `chest` (0,44) → `neck` (0,52) → `head` (0,56).
Sous `head` : `ear_01_L/R`, `ear_02_L/R`, `eye_L/R` (regard, ±15°). Sous `chest` : `upperarm_L/R`, `forearm_L/R`, `hand_L/R`. Sous `hips` : `thigh_L/R`, `shin_L/R`, `foot_L/R`, `tail_01`…`tail_04`, `tail_plume`. Positions selon le tableau 6.1. La collerette est pondérée sur `chest` et `neck`.

Contrôles (non exportés) : IK pieds et mains avec bascule FK, contrôleur de regard. Squash and stretch par l'échelle de `hips`/`chest`/`head`, ±12 % max.

**Shape keys** (noms exacts) : `blink_L`, `blink_R` (paupière miel qui descend), `eyes_happy` (arcs ∩), `eyes_wide` (+12 %), `eyes_soft` (paupière haute au tiers), `brow_up`, `brow_worry` (intérieur relevé de 0,02), `mouth_open`, `mouth_o`, `mouth_smile`.

Les bras sont courts : aucune pose ne doit exiger que la patte atteigne le dessus de la tête ou les yeux.

### 6.5 Animations
30 i/s, sur place (pas de root motion). Les clips en boucle finissent par `-loop` ([Godot les importe en boucle](https://docs.godotengine.org/en/4.8/tutorials/assets_pipeline/importing_3d_scenes/node_type_customization.html)). Une action par clip, en NLA. Export `orlune.glb` avec os de déformation et shape keys.

| Clip | Images | Intention | Poses et détails |
|---|---|---|---|
| `wake` | 75 | **Premier instant du jeu** : intimité | roulé en boule, queue sur le museau, aigrette faible → paupières → étirement → ébrouement → regard caméra, sourire. Interruptible après 30 |
| `idle-loop` | 90 | vivant, serein | respiration (torse 2 %), queue en 8 lent, un clignement vers 40 |
| `idle_look` | 75 | curiosité | tête à gauche puis droite, une oreille d'abord |
| `idle_scratch` | 60 | malice | patte à la joue, tête penchée, oreille qui tressaute |
| `sit_down` / `sit-loop` / `stand_up` | 20 / 90 / 20 | invitation à souffler | assis, pieds devant, plantes visibles, regarde le ciel en boucle |
| `sleep-loop` | 120 | repos quand l'appli est inactive | en boule, aigrette qui pulse au rythme du souffle |
| `walk-loop` | 18 | petit pas décidé, 0,7 m/s | contacts en 0 et 9, balancement du bassin, queue en retard de 3 images |
| `run-loop` | 14 | joie, 2,4 m/s | bonds, envol images 4–7 et 11–14, oreilles en arrière, queue haute |
| `turn_L` / `turn_R` | 10 | poids | la tête mène, le corps suit |
| `jump_start` | 6 | élan | écrasement 10 % |
| `jump_up-loop` | 12 | légèreté | pieds groupés, bras ouverts |
| `fall-loop` | 16 | doux, pas de peur | aigrette relevée en « parachute », pattes qui pagaient |
| `land` | 12 | rebond mœlleux | écrasement 12 %, oreilles qui rebondissent |
| `discover` | 45 | émerveillement | arrêt, petit recul, yeux grands, oreilles dressées, bouche `o` |
| `think-loop` | 60 | « je cherche » (moment du rappel), jamais de pression | tête penchée, patte au museau, aigrette qui palpite lentement, regard en haut |
| `reach` | 24 | tenter | deux pattes tendues vers le Veilleur, image 12 = contact |
| `rekindle` | 48 | **réussite**, récompense principale | inspiration, petit saut, aigrette qui éclate (image 20), `eyes_happy` |
| `rekindle_big` | 72 | région ravivée | pirouette complète, queue en spirale, assis d'un coup, rire |
| `not_yet` | 40 | se tromper est permis | oreilles de côté un instant, petit « hm », puis hochement encourageant et regard vers l'indice. Jamais de tête basse |
| `cozy_shiver-loop` | 30 | zone endormie | queue ramenée devant, petit frisson, curiosité plus que peur |
| `wave` | 40 | complicité | une patte à hauteur de joue, 2 balancements |
| `petted` | 45 | tendresse (toucher sur Orlune) | tête contre le doigt, yeux heureux, queue rapide |

Couches procédurales dans Godot : clignement toutes les 2 à 6 s, regard vers la cible, inclinaison dans les virages, ressort sur oreilles et queue. Événements : `footstep` (walk 0, 9 ; run 0, 7), `light_burst` (rekindle 20), `contact` (reach 12). Transitions 0,1 à 0,25 s ; tout clip non vital est interruptible.

## 7. Caméra, typographie, interface

**Caméra** : troisième personne, hauteur douce (≈ 30° de plongée), focale serrée (FOV vertical ≈ 45°), suivi amorti. Paysage. Aucun flou de profondeur en jeu.

**Typographie** (licence OFL, fichiers à embarquer avec leur licence) :
- [Fraunces](https://github.com/google/fonts/tree/main/ofl/fraunces) : titre, noms des combes.
- [Atkinson Hyperlegible Next](https://github.com/google/fonts/tree/main/ofl/atkinsonhyperlegiblenext) : contenu des cours et réglages.
- [Noto Sans Math](https://github.com/google/fonts/tree/main/ofl/notosansmath) : repli pour les symboles. La composition d'équations et les écritures non latines restent à concevoir.

Texte `#F6EEDF` sur panneau `#171430` opaque à 92 % (contraste calculé entre les deux couleurs opaques : 15,4:1). Corps ≥ 17 pt, respecte la taille de texte choisie par le joueur.

**Interface quasi absente**
- Aucun écran d'accueil, ni HUD, ni score, ni barre, ni minuteur. Lancement → `wake`.
- Pouce gauche : joystick qui n'apparaît que sous le doigt. Pouce droit : toucher = sauter ou interagir selon le contexte, glisser = caméra.
- **Un seul bouton** : une luciole en haut à droite (44 pt, zone sûre), qui ouvre la **besace** : ajouter un cours, son, confort, pause.
- Le savoir s'affiche dans le monde (stèles, lanternes, bulles attachées aux Veilleurs), pas dans des fenêtres de quiz.
- L'attente d'un import est un événement du monde : une combe qui germe au loin.
- Confort : réduire les mouvements (caméra, rebonds, particules), états lisibles par la forme autant que par la couleur, gaucher.

## 8. Icône

Orlune de face en gros plan, légèrement de trois quarts, tête coupée au menton par la collerette, yeux sur le tiers central ; creux d'oreilles et aigrette (en haut à droite, derrière) comme seules sources chaudes ; fond dégradé `#4B3566` → `#171430`. Rendu depuis le vrai modèle (Blender), 1024×1024, sans texte, sans alpha, sans coins arrondis dessinés. Prévoir variantes sombre et teintée. Tester la lisibilité à 40 px. Exigences Apple à revérifier au moment de l'export.

## 9. Budgets iPhone — cibles à mesurer

Appareil plancher supposé : **iPhone 12 (A14)**, à confirmer avec Valentin.

| Poste | Cible |
|---|---|
| Cadence | 60 i/s en mouvement (plafonnées à 60, même sur ProMotion) ; 30 après 10 s sans toucher, en économie d'énergie ou si l'appareil chauffe |
| Temps GPU / CPU par image | ≤ 10 ms / ≤ 6 ms |
| Résolution 3D | échelle bilinéaire 0,75 (plage 0,65–0,85), interface native |
| Triangles rendus par image, ombres comprises | ≤ 200 000 (décor proche 120 000, végétation 50 000, personnages 30 000) |
| Draw calls, ombres comprises | ≤ 120 (alerte à 150) |
| Orlune | ≤ 12 000 triangles, 2 draw calls hors ombre, ≤ 32 os |
| Veilleurs | ≤ 1 500 triangles, ≤ 6 animés au squelette à la fois ; les autres par shader |
| Textures | ASTC, mémoire vidéo ≤ 150 Mo ; atlas monde 2048² par biome ; 1024² max sinon |
| Lightmaps | ≤ 2 × 1024² par combe |
| Lumières | 1 directionnelle avec ombre (carte 1024, 2 splits) ; ≤ 4 omni sans ombre visibles ; 0 spot |
| ReflectionProbe / decals visibles | ≤ 2 (cuites) / ≤ 4 |
| Particules | `GPUParticles3D`, ≤ 600 vivantes, petites ; 0 hors champ |
| Transparences additives | ≤ 2 couches plein écran en équivalent |
| Mémoire totale | ≤ 600 Mo |
| Démarrage à froid → Orlune visible | ≤ 3 s |
| Batterie | ≤ 12 % par 30 min, luminosité 50 %, et pas d'état thermique « serious » après 30 min |

Moyens : combes chargées une à une (la courante + voisines en basse définition), crêtes comme occulteurs ([occlusion culling](https://docs.godotengine.org/en/4.8/tutorials/3d/occlusion_culling.html), particulièrement utile en Mobile), LOD automatiques, `MultiMesh` découpés en tuiles de 12 m (la tuile est l'unité de culling), `alpha scissor` plutôt que mélange, streaming de textures de la [4.8](https://godotengine.org/releases/4.8/) seulement si le budget mémoire est dépassé.

### 9.1 Ordre de preuve
1. Scène témoin : une combe, 200 000 triangles, carte des lueurs, brouillard, ombre ; mesurer sur iPhone avec les moniteurs Godot et Xcode Instruments (GPU, énergie).
2. Ajouter un par un glow, MSAA, AgX ; noter le coût en ms ; garder ce qui tient.
3. Orlune avec `idle`, `run`, `rekindle` : validation visuelle par Valentin avant de produire les autres clips.
