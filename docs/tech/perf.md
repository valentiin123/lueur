# Performance : la scène de charge tranche-t-elle pour Godot ?

Seuils écrits le 24/12/2026, **avant toute mesure**. Ne pas les assouplir après lecture des résultats.

## Question
Godot 4.8 (renderer Mobile, Metal) tient-il 60 i/s stables sur iPhone 13, sans surchauffe, avec une charge proche des budgets de `docs/design/direction-artistique.md` §9 ?

## Conditions d'un essai valable
- iPhone 13, mode économie d'énergie **désactivé**, **hors charge**, luminosité 50 %, pièce à 20–25 °C.
- Téléphone froid au départ (état « nominal »), autres apps fermées, sans coque.
- Palier **Réf** (celui du lancement), 10 minutes sans toucher l'écran ni quitter l'app.

## Seuils (palier Réf, 10 minutes, les 10 premières secondes exclues)
| Mesure | Réussite | Échec |
|---|---|---|
| FPS moyen de chaque minute | ≥ 59,0 | < 57,0 sur une minute |
| Images de plus de 20 ms (rendez-vous 60 Hz manqué) | ≤ 1 % de chaque minute | > 5 % sur une minute |
| Pire image | ≤ 33,4 ms | > 100 ms |
| Temps GPU moyen | ≤ 10 ms | > 14 ms |
| Temps CPU de rendu + scripts moyen | ≤ 6 ms | > 12 ms |
| État thermique iOS | « nominal » ou « fair » jusqu'au bout | « serious » ou « critical » |
| FPS minute 10 − minute 1 | ≥ −1 | < −3 |

Entre les deux colonnes : **zone grise**. On optimise et on remesure ; on ne conclut pas.

- Si le temps GPU n'est pas donné par Godot, lire celui de l'affichage Metal d'Apple (en haut à droite).
- La charge doit être représentative, sinon l'essai ne vaut rien : 180 000 à 250 000 triangles par image (ombres et fourrure comprises), au plus 130 appels de dessin, 3D à l'échelle 0,70, MSAA 2×.
- Mémoire ≤ 700 Mo : suivie, mais la scène n'a pas le volume de contenu du jeu, donc elle ne prouve rien.
- Batterie (≤ 12 % pour 30 min) : non couverte par un essai de 10 minutes.

## Lire le verdict
- **Réussite** : Godot reste le moteur. Cela ne prouve pas que le jeu fini tiendra : garder une marge et remesurer à chaque tuile de monde.
- **Échec** : lancer « Bilan » (coût de chaque élément). Si un seul élément explique l'écart et a un repli connu (fourrure en moins de couches, herbe, échelle 3D), corriger et remesurer. Si le GPU reste au-delà de 14 ms avec la scène allégée, ou si le CPU dépasse ses seuils à cause du moteur, rouvrir D2.
- Une scène de charge ne compare pas Godot à un autre moteur : elle dit seulement si Godot suffit.

## Non représenté par la scène
Physique et collisions, IA, son, chargement de ressources depuis le disque, textures en volume réel, LightmapGI, interface du jeu.
