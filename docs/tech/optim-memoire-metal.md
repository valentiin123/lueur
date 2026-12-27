# Mémoire Metal : inventaire et ventilation (branche `perf/memoire-metal`, 26/12/2026)

Relevé iPhone 13, 0.20.0 : mémoire 718 à 735 Mo, pic 741, **Metal 573 à 584**. Ici Mo = 2²⁰ octets, comme le
panneau. Règle : image identique, résolution comprise (3D 1696×782 vers 2532×1170).

## Inventaire (estimé)
Textures : formats et tailles lus dans les paquets de l'IPA 0.20.0, sans l'alignement de Metal. Tampons : code, et
`core/examples/gpu_inventory.rs` (parcours de 21 600 images sur VPS, règles de cache de `Caches.swift`). Rien ici
n'est un relevé iPhone. « Vie » : app = du chargement à la fermeture.

| Ressource | Taille, format (1 échantillon partout) | Vie | Mo |
|---|---|---|---|
| Nature, 17 textures 2D array | 1024² × 8 à 17 et 512² × 4, ASTC 5×5 et 6×6, mips, shared | app | 97,8 |
| Village, sommets et indices | 1 888 712 × 28 o ; indices, shared | app | 59,2 |
| Village, 4 textures | 512² × 16 (3) et 2048² × 1, ASTC, mips | app | 11,7 |
| Village, lumière | 3D 128×16×384 rgba8 | app | 3 |
| Nature, sommets et indices | shared | app | 8,4 |
| Plantes procédurales | 88 tampons, shared | app | 7,7 |
| Personnages | géométrie 7,3 ; texel blanc ; aucune texture ; palettes et taches × 3 | app | 7,4 |
| Pompli, indices du sol, halos, fumée | tampons shared | app | ≈ 1 |
| Ombres proche et lointaine | 2560² et 2048² depth32Float, private | app | 41 |
| Ciel | 2048×512 rgba16Float, mips, private | app | 10,7 |
| Bruit, contact, table de tons | 256² rgba8 mips ; 512² rg8 (× 2 au remplacement) ; 48³ rgb10a2 par courbe | app | ≈ 1,2 |
| Cache d'herbe | un tampon par cellule, 20 o par brin, shared (pointe) | cache | 61 |
| `bladeStates` | 198 k brins × 56 o × 5/4 × 3, private | pointe, jamais réduit | 40 |
| `bladeLists`, `grassArgs` | brins × 5 o × 3 ; arguments × 3 | idem | 3 |
| Nœuds de sol | 227 × 48 Kio, shared (pointe) | cache, 600 images | 10,6 |
| Instances (plantes, village) | 64 o par instance × 3, shared | idem | ≈ 4,5 |
| `resolved` 1696×782 rgba16Float | private, couleur de la 3D | taille d'écran | 10,1 |
| `motion` rg16Float, `depth` depth32Float | private, lues par MetalFX | idem | 10,2 |
| Sortie MetalFX 2532×1170 rgba16Float | private | idem | 22,6 |
| 3 images d'écran bgra8 2532×1170 | CAMetalLayer | idem | 33,9 |
| **Total listé** | | | **≈ 444** |

En MSAA (repli), couleur, mouvement et profondeur à 4 échantillons sont déjà `memoryless`.

**Non attribué : ≈ 130 à 140 Mo** sur 573 à 584. Candidats, **non vérifiés** : textures internes (historique) de
MetalFX temporel, alignement et métadonnées de compression, pipelines et tampons du pilote. Seul l'iPhone tranche :
la ventilation du panneau le fera.

## Algorithme de la ventilation (écrit avant le code)
À la construction du texte du panneau seulement : chaque détenteur rend ses ressources, on somme
`MTLResource.allocatedSize` par catégorie, chaque objet compté une fois (le cache d'herbe partage des tampons,
`resolved` est parfois `color` et `image`). Les images d'écran valent 3 × la dernière dessinée. « non attribué » =
`currentAllocatedSize` − somme (suppose les images d'écran comptées par `currentAllocatedSize`, non vérifié).
Coût : O(ressources), ≈ 2 000, avec allocations, **seulement quand le texte est construit** ; par image : un entier
écrit (taille du drawable), aucune allocation. Gain : 0 Mo, c'est une mesure.

## Réductions examinées (avant de coder) : aucune retenue
| Piste | Gain estimé | Pourquoi non |
|---|---|---|
| Cibles sans mémoire | 0 | en temporel, les quatre cibles sont relues ; en MSAA c'est déjà fait |
| Copies CPU du chargement | 0 | paquets mappés et libérés, décodage direct vers Metal, image de lancement relâchée |
| Un seul `bladeStates` pour les 3 images | ≈ 26 Mo | calcul et dessin de deux images sérialisés : cadence à risque |
| `bladeStates` sans marge 5/4 | ≈ 8 Mo | réallocations en jeu |
| Deux images d'écran | ≈ 11 Mo | cadence à risque |
| Sortie MetalFX en alias d'un tampon transitoire (`MTLHeap`) | ≤ 23 Mo | synchronisations à la main entre images en vol, non sûr sans appareil |
| Tas pour les nœuds et l'herbe (pages de 16 Kio) | ≈ 5 Mo | gestion de fragmentation pour presque rien |
| Purge plus tôt des caches | dizaines de Mo | cellule re-semée en retard : image différente |
| Ombres 16 bits, ciel `rg11b10`, autres formats | ≈ 30 Mo | précision perdue |

Prochain pas : un relevé iPhone avec la ventilation. Si « non attribué » reste proche de 135 Mo, mesurer
`currentAllocatedSize` autour de la création du scaler MetalFX.

## Fait
`MemoryTally.swift` et `Renderer.memoryReport`, affiché dans le panneau et le rapport copié. **Swift et Metal non
compilés**, pas de CI, pas de relecture par un autre agent (règle 4).
