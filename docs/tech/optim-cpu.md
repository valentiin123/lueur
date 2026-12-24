# Optimisation CPU du cœur (branche `perf/cpu`, 24/12/2026)

## Mesure
`scripts/bench_inputs.py <nature.nnat> <dossier>` (avec `village.nvil` dans le dossier), puis
`cargo run --release --example bench -- <dossier> 3` dans `core/`.
Le banc donne le temps CPU du fil (meilleur de 3 passes), les allocations et une empreinte de la sortie.

**Tout est mesuré sur le VPS** (ARM Neoverse, 4 cœurs, charge d'environ 11), **pas sur iPhone**.
Base : `origin/main` à `4bc460e` ; après fusion de `df5c31a`, herbe, plantes et ombres restent égales à la nouvelle base
(temps du même ordre, une seule passe). Seuls les rapports comptent. La préparation d'image en Swift n'est pas mesurée.

| Image (cœur) | avant | après | allocations par image | triangles annoncés |
|---|---|---|---|---|
| à l'arrêt, départ | 3,30 ms | 0,23 ms | 502 → 0 | 1212 → 1156 k |
| rotation, village | 3,15 ms | 1,75 ms | 485 → 134 | 1172 → 1097 k |
| marche, village | 3,09 ms | 1,59 ms | 460 → 126 | 1081 → 998 k |
| marche, loin | 2,98 ms | 1,72 ms | 244 → 146 | 815 → 746 k |
| à l'arrêt, forêt | 2,80 ms | 0,13 ms | 265 → 0 | 695 → 624 k |

| Génération et chargement | avant | après |
|---|---|---|
| cellule d'herbe L0 / L1 / L2 | 2,52 / 1,39 / 0,55 ms | 2,04 / 1,12 / 0,46 ms |
| nœud de terrain | 1,23 ms | 0,67 ms |
| cellule de plantes, arbres / petites | 1,77 / 0,51 ms | 0,90 / 0,27 ms |
| `height` × 10 000 | 6,35 ms | 3,35 ms |
| carte de contact | 19,3 ms | 13,0 ms |
| premier plan (temps réel, indicatif) | 970 ms | 530 ms |

## Changements
1. **Bruit par quatre (NEON)** : relief, couverture, herbe. Les bruits indépendants sont rassemblés puis évalués
   par lots de 4. Même complexité, constante plus faible. Aucune multiplication-addition fusionnée : égal au bit près
   (test sur 200 000 valeurs). Écarté : approximer le bruit (le monde changerait).
2. **Plantes** : cellule classée dehors / dedans / coupée contre chaque volume (O(cellules)), test par plante seulement
   pour les coupées. Sphère et taille calculées à la création de la cellule, distances par espèce une fois par image.
   Vue inchangée : listes gardées, O(1) (plus la copie des projeteurs lointains). Tables de hachage simples,
   listes réutilisées, hauteurs mises en cache.
3. **Village** : listes gardées d'une image à l'autre, sphères et occulteurs précalculés, drapeaux au lieu de
   `contains`. Toujours O(instances) par image.
4. **Sommets envoyés** : un nœud de terrain ou un objet du village dont la **boîte** est hors champ n'est plus tiré
   (test par plan, O(1) par objet, marge pour le vent et le jitter). Ombres, plantes et herbe inchangées.
   Au départ : 68 → 44 nœuds tirés. En marche au village : 63 → 35 nœuds, 356 → 337 k triangles de village.
   La boîte d'un nœud n'est connue qu'après son premier maillage ; avant, il est tiré comme avant.
   Le budget d'herbe compte toujours les éléments écartés.

## « Sortie identique » : ce qui est prouvé
- Points 1 à 3 : empreintes identiques à la base au moment de chaque changement (le point 3 comparé à l'état après le point 4).
- Point 4 : la sortie change exprès (moins de tirages). L'herbe, les plantes et les projeteurs d'ombre du village
  ont la même empreinte que la base. Un test vérifie qu'aucun nœud écarté ne peut toucher un pixel.
- **Le culling du village par boîte n'a pas de test équivalent**, et aucune image n'a été rendue (pas de Metal ici).
- 56 tests du cœur et 2 de la FFI verts.

## Reste à faire
- Mesurer sur iPhone 13 (CPU et temps sommets), et comparer les images des vues de référence.
- Relecture par un autre agent (règle 4) : non faite.
- Les 126 à 146 allocations par image en mouvement : origine non cherchée.
- Plantes en mouvement et village : toujours le gros du plan. Pistes : hiérarchie spatiale du village, fils de fond.
- Génération des cellules de plantes encore synchrone dans l'image (audit, point 6).
- Carte de contact et cellules d'herbe : précalcul ou découpage possible.
- Non optimisés : scripts de cuisson, maillages de flore, côté Swift (`Caches.find` alloue à chaque appel).
- Réductions de sommets plus fortes (niveaux de détail, faces arrière) : demandent le cook et le moteur.
- Mémoire : `NODE_BOUNDS` n'est jamais vidé (quelques dizaines d'octets par nœud visité).
