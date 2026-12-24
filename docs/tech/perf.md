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

## Faire l'essai
1. Installer l'IPA signée, lancer : la scène et l'essai de 10 minutes démarrent seuls (10 s de chauffe des shaders non comptées). Ne rien toucher.
2. À la fin, le verdict s'affiche en bas à gauche et le tableau minute par minute en bas à droite : **une capture d'écran suffit**.
3. En cas d'échec ou de zone grise, toucher « Bilan 2 min » et capturer le tableau (coût de chaque élément retiré).
4. « Palier » passe à Éco (30 i/s), Réf, Haut, Max et relance l'essai. Seul Réf donne un verdict.

Le HUD Metal d'Apple est activé (`MetalHudEnabled`) : il donne le temps GPU si Godot affiche « n/d ». Le tableau est aussi écrit en CSV dans le dossier de l'app (app Fichiers).

## Ce que contient la scène (palier Réf)
Terrain de 320 m en tuiles à 2 niveaux, herbe en `MultiMesh` chargée par tuiles de 10 m avec vent, arbres à 2 niveaux, lac avec ReflectionProbe, soleil avec ombres 2 splits 2048 jusqu'à 25 m, brouillard, 4 lumières omni, 600 particules, héros de substitution skinné (37 os, fourrure 8 coques) et 6 créatures skinnées, Rust appelé à chaque image. Boucle automatique de 60 s.

Compté sur le VPS (rendu logiciel, donc les temps n'ont aucune valeur) : environ 220 000 à 250 000 triangles et 70 à 80 appels de dessin, ombres comprises.

Écarts avec la cible : géométrie et textures sont procédurales et plus simples que le futur contenu (peu de variété de matériaux, peu de mémoire texture), d'où moins d'appels de dessin que le budget de 130. Une réussite ici laisse donc une marge à vérifier, pas acquise.

## Résultats
Aucun : rien n'a été lancé sur un iPhone.
