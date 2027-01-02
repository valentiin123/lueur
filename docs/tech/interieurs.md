# Intérieurs : échelle, passages, outils à part (01/01/2027)

## Algorithme (à la génération ; rien à l'image)
- `homes.Fitter` pose dans l'ordre âtre, lit, table, métier, étagères, reste.
- Lit 0,93 × 1,09 m (Pompli : 0,82), tête au mur, ou tourné le long du mur si la pièce est trop petite.
- Lit et table rectangulaire exigent un côté libre de 0,5 m, gardé ensuite contre les autres meubles.
- Sans place : mur de devant et allées plus fines, puis étagère murale (étagères ; plante, panier, tonneau,
  coffre en petit), puis l'étage. Le reste est listé (`no room for`).
- `realism.clutter` ne pose rien au-dessus de `room.keep` (lits, tables).
- La tringle à sécher s'arrête au bord de l'escalier, avec le même nombre de bouquets.

## Données de `placement.json` (`interiors[]`)
- `anchors` : `id`, `kind` (`bed`, `table`), `level`, `approach`, `target` (oreiller ou plateau), en mètres monde.
- `tools` : `id` stable, `module` (`tool_hammer`, `tool_blade`, `tool_pan`, `tool_paddle`), `instance`,
  `position` (la cheville), `yaw`. Les outils d'établi et de râtelier sont des instances, jamais en clusters.
- `core` ne lit pas encore `anchors` ni `tools`.

## Coût
- CPU à l'image : nul. Outils : 4 modèles instanciés. Mémoire : quelques centaines d'octets.

## Vérification
`python3 art/village/test_interiors.py` : largeur des lits, côté d'approche libre, ancres du rez-de-chaussée
atteintes depuis la porte avec le disque de 0,23 m.

## Pour l'intégration
`art/village/build.py` (ajouts isolés, à côté de `code/maisons`) : `import homes`, modules `tool_*`, leurs
instances dans `main`, `"tool_"` exclu du nettoyage des faces, `anchors` et `tools` dans `rooms`.
`pegs_and_tools` change aussi le râtelier du moulin (la fonction `mill` n'est pas touchée).

## Passages (02/01)
- Maisons agrandies pour des volées de 0,90 m : potions (+0,4 × 0,3 m), fleuriste, tour, berger (+0,4 × 0,4),
  longère (+0,4 en profondeur). La façade sur rue ne bouge pas (`PLACES` recule de la moitié). `NARROW` est vide.
- Les meubles indispensables sont arrangés ensemble (`Fitter.arrange`, retour arrière, 4 000 nœuds au plus,
  à la génération seulement). Aucune pose ne coupe le chemin d'un lit, d'une table ou de l'escalier.
- Auberge : 0,86 m derrière le comptoir ; lune peinte sur le mur gauche ; ancres aux deux grandes tables.
- Tables rondes : plateau de 0,60 m, ancre. Les lampes sortent du volume des volées.

## Plantation figée (02/01, décidé : les nouvelles tailles restent)
`scripts/refreeze_planting.py` refige `planting.json` par une règle, sans tirage : hors d'un mur, un élément garde sa
distance à ce mur ; le long du mur, sa place en proportion. Objet, variante, angle et taille inchangés.
`--prove` compare à 93275f6 : les autres maisons (façades et décor) identiques ; au sol, seuls des triangles sous ou
contre un mur agrandi disparaissent, aucun n'est ajouté (`build.py` pose le sol avec les anciennes emprises, `UNGROWN`).
249 éléments suivent leur mur. Un seul ne peut pas garder sa place relative : un buisson (`bush_b`) près de la tour,
serré entre deux maisons agrandies, gardé mais écarté de 0,75 m : (4,49 ; -14,44) -> (4,79 ; -15,53).

## Façades des maisons agrandies
`houses.build` monte d'abord la maison à son ancienne emprise (`grown`), puis reprend les mêmes états du tirage
détail par détail (`Same`) : fenêtres et chats, jardinières, pots, cheminée suivent leur mur. Coût : à la génération.
Les gouttières suivent la nouvelle longueur (attaches comprises). `h_long` : la nouvelle volée libère la façade,
qui a des fenêtres de plus au rez (13 → 15 ouvertures).
`refreeze_planting.py --prove` échoue depuis la fusion de `code/maisons` sur les façades de `h_bakery`, `h_tea`,
`h_inn`, `h_narrow` : voulu (96fed75, la pièce meublée n'emporte plus le rez sous un encorbellement). Prouvé le
02/01 : la preuve passe avant fusion (13f7255), et c329149 avec l'ancien `build.py` redonne les mêmes façades.
Triangles rendus, tous présents dans `houses.build`, aucun retiré. La référence `BASE` n'a pas été changée.
`h_mill` : `test_interiors.py h_mill` sans faute sur une fusion locale avec `release/028-monde` (fa6f97c).

## Reste
- `h_mill` : des dents du rouet dépassent de quelques cm sur la volée (seule faute restante de `test_interiors.py`).
  Avec `code/eau-roue` fusionnée, qui réécrit le mécanisme, le test du moulin passe (essai sur une copie).
- Couette non séparée ; râteliers de `joinery`, pelle et balai fixes ; outils sans l'éclairage cuit de la pièce.
- `core` ne lit pas encore `anchors` ni `tools`. Tests Rust et rendu du jeu non lancés.

## Recouvrements de `build.py`
- `code/maisons` et `code/collisions` : fusion d'essai sans conflit.
- `code/eau-roue` : deux conflits. Garder les deux côtés : la boucle des outils puis le nouveau `put("mill_wheel", …)` ;
  le bloc `turning` et `"tool_"` dans la liste des noms exclus du nettoyage des faces.
