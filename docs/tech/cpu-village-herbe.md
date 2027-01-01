# CPU : village à l'arrêt, ombre lointaine, semis d'herbe (audit-08, points 0 à 3)

## Algorithmes et coûts
- **Liste lointaine du village** : construite seulement quand la carte lointaine est redessinée
  (`Visible::skip_far`). Elle ne dépend que de la lumière lointaine et des vantaux (même sphère,
  même nombre de triangles) : le compte gardé est celui d'un calcul complet.
- **Village à l'arrêt** : si toutes les entrées de `Site::visible` sont identiques et qu'aucun
  fondu, voile ou porte n'a bougé à l'appel précédent, les listes sont gardées. Une comparaison
  d'environ 300 octets au lieu de O(instances), sans allocation. Écarté : hacher les listes.
- **Herbe** : un niveau grossier est le début du niveau fin. `blades_from` saute les candidats déjà
  semés (deux xorshifts chacun), `GrassCache` copie le tampon grossier puis ajoute le reste.
  Écarté : réutiliser le tampon fin en descendant (demande les comptes acceptés par seuil).

## Mesures (VPS ARM, temps CPU du fil, charge ~40 : à lire en relatif)
| Poste | Avant | Après |
|---|---|---|
| `frame()` immobile, village (3 passes) | 309 à 415 µs | 110 à 143 µs |
| `frame()` immobile, forêt | 177 à 239 µs | 93 à 105 µs |
| `frame()` en mouvement | 1155 à 1725 µs | dans le bruit |
| Semis L2→L1 / L2→L0 / L1→L0, par cellule | 936 / 1790 / 1877 µs | 578 / 1452 / 992 µs |

Hors `frame()` (point 0) : pompli, villageois, personnages, son et lueurs font ensemble
environ 60 à 75 µs sur 1,5 ms. Rien à y gagner d'important.

## Preuves
- `bench`, empreinte `read` (tout ce que le GPU lit, chaque image, cinq scènes) identique avant/après.
  Les empreintes `kept` et `key` diffèrent : la liste lointaine non lue n'est plus écrite.
- `village::tests::kept_and_skipped_lists_are_the_recomputed_ones`.
- `meadow::tests::a_completed_coarser_level_is_the_whole_sowing`, `examples/grass_complete`.
- `examples/rest` : sorties des autres appels identiques.

## Non prouvé
Swift **non compilé** (`Caches.swift`, en-tête C). Aucune mesure iPhone. La part des cellules qui
montent d'un niveau en jeu n'est pas mesurée.

## À la fusion
- `code/visibilite` ajoute des entrées à `Site::visible` (`Visible::cut`, `Visible::opened`) :
  **les ajouter à la clé `Rest`** (`village.rs`), sinon les listes peuvent rester périmées.
- `code/herbe` modifie `blades` (`meadow.rs`) : garder le `if i < from { continue; }` après les deux
  tirages, et ne rien faire passer d'un brin au suivant.
- `code/ombres` : fichiers communs `core/ffi/src/lib.rs` et `noolume_core.h`, lignes distinctes.

## À relire (règle 4)
La clé `Rest`, le drapeau `moved`, `GrassCache.start` et `make`.
