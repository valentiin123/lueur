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

## Reste
`test_interiors.py` échoue encore (6 fautes, aucune retirée du test) :
- `h_long` : le métier à tisser de l'étage, présent avant, n'a plus de place (6 lits et une table posés). À corriger avant fusion.
- `h_stone` : un lit et la table du rez-de-chaussée (absents avant aussi).
- `h_flower` (peintre) : un chevalet et l'établi (rez-de-chaussée, absents avant aussi).

Aussi : un métier sans mur libre passe devant une fenêtre ; décor mural au-dessus de l'escalier du salon de thé ;
escaliers de 0,66 m (potions, fleuriste, tour) ; bar de l'auberge ; tables rondes et de l'auberge sans ancre ;
couette non séparée ; râteliers de `joinery`, pelle et balai fixes ; outils sans l'éclairage cuit de la pièce.
Non lancés : `build.py` complet, `check.py`, tests Rust.
