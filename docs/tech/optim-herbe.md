# Mémoire de l'herbe (branche `perf/herbe`, 25/12/2026)

Écrit **avant** le code Swift. Chiffres : modèle du moteur exécuté sur le **VPS** (`core/examples/grass_memory.rs`,
village et kits réels). Ce sont des **estimations**, pas des relevés iPhone.

## Où sont les octets
Une session de 21 600 images (village, loin, retour), mêmes règles de cache que `Caches.swift`.

| Poste | Calcul | Mesure du modèle |
|---|---|---|
| Cache des cellules | un tampon par (cellule, niveau), 20 o par brin, arrondi à 16 Ko | 42,7 Mo en moyenne, 80,2 en pointe, 914 entrées |
| `bladeStates` | brins × 56 o × 5/4 × 3 images en vol | 30,7 Mo (146 308 brins en pointe) |
| `bladeLists` | brins × 5 o × 3 | 2,2 Mo |

## Constat
La suite des brins d'une cellule ne dépend pas du niveau : un niveau lointain est le **début** du niveau proche.
Le cache garde pourtant un tampon par niveau, donc les mêmes octets jusqu'à trois fois.

## Algorithme
Les niveaux d'une cellule lisent **un seul tampon**, long comme le plus grand niveau présent. Les entrées restent
(clé, nombre de brins propre au niveau) : ce qui est demandé, semé, déclaré au planificateur et dessiné ne change
pas, seul le tampon lu change.

`share(cx, cz)` :
1. prendre le tampon de l'entrée qui a le plus de brins (3 niveaux au plus) ;
2. s'il est plus long qu'elle (le niveau fin a été purgé), en recopier le début dans un tampon à sa taille ;
3. chaque entrée de la cellule adopte ce tampon **si `memcmp` dit que ses octets en sont le début**, sinon elle
   garde le sien (graine ou village qui changerait en route). L'identité est donc vérifiée sur l'appareil.

Appelé à l'arrivée d'une cellule, et après la purge pour les cellules gardées : celles-ci passent par une file
(capacité conservée) vidée à raison de **2 recopies et 32 cellules par image au plus**, pour ne pas faire les
recopies d'un coup (jusqu'à 80 dans une purge selon le modèle). Une image sans arrivée, file vide, n'alloue
rien de plus : **aucune allocation par image ajoutée**.

## Coût
| | complexité | quand |
|---|---|---|
| arrivée d'une cellule | 3 recherches, `memcmp` de 243 Ko au plus | 8 arrivées au plus à la fois |
| après une purge | `share` sur les entrées gardées ; recopie des seules cellules dont le niveau fin est parti | 2 recopies (≤ 122 Ko chacune) et 32 cellules par image au plus |
| GPU, `find`, dessin | inchangés | |

## Gain estimé
Cache : 42,7 → 33,8 Mo en moyenne (−8,9 Mo), 80,2 → 64,7 Mo en pointe (**−15,5 Mo**), soit environ 2 % des
745 Mo de pointe relevés en 0.14 (ce relevé n'est pas décomposé : part réelle de l'herbe non mesurée).

## Variantes écartées
- Purger plus tôt ou plafonner le cache : une cellule revenue serait re-semée en retard, donc image différente.
- Garder le tampon long après la purge du niveau fin : un niveau lointain retiendrait 243 Ko au lieu de 49.
- `MTLHeap` ou tranches d'un grand tampon (arrondi à 16 Ko) : gestion de fragmentation, gain d'au plus
  8 Ko par tampon en moyenne (estimé).
- `BladeState` : 54 octets utiles sur 56 ; le réduire demande de perdre de la précision ou de recalculer par sommet.
- Un seul `bladeStates` pour les 3 images en vol : sérialise calcul et dessin, risque sur la cadence.
- Retirer la marge de 5/4 : réallocations pendant le jeu.

## Preuves
- Modèle du cache avec `share` : empreinte des brins de chaque entrée, lus dans son propre tampon puis dans le
  tampon partagé, identique (`ca361d84c6854dd6`). Le modèle recopie dès la purge, sans la file.
- `every_coarser_level_is_the_start_of_every_finer_one` (`core/src/world/meadow.rs`).
- Sur l'appareil, `memcmp` avant tout partage.

## Limites
- Swift **non compilé**, rien mesuré sur iPhone ; aucune image rendue. Relecture par un autre agent (règle 4) à faire.
- Le partage se voit sur iPhone dans la mémoire totale seulement : pas de compteur ajouté au panneau.
- `bladeStates` et `bladeLists` inchangés.
