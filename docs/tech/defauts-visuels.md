# Défauts visuels qui empêchent de faire réaliste (0.8.0)

24/12/2026. Critique sur images fixes : les références de `engine/Tests/reference/` et la capture iPhone `kite-dust-fine.png` (notée **K**, 2532×1170, coordonnées hors panneau). Les références font 844×390 (iPad 590×410) : **sq** = square, **ip** = iphone, **md** = meadow, **lk** = lake, **tr** = tree, **t20** = iphone_t20. Zones approximatives. Code cité : `engine/Shaders/Scene.metal` (« S »), qu'un autre agent modifiait pendant la lecture : se fier aux noms de fonctions.

**Cause** : « vérifiée » = lue dans le code (le lien avec l'image reste un jugement, aucun essai avant/après) ; « supposée » = hypothèse. **Coûts GPU** : estimations non mesurées. « 0 » = changement de formule ou de constante ; « cuit » = précalculé (mémoire ou triangles possibles).

## 0. Retour de Valentin : couleurs un peu trop saturées, tirant vers le gris

Mesures sur les PNG (K : bandes hors panneau seulement).

| Image | pixels avec un canal ≥ 254 | saturation médiane | pixels à saturation > 0,8 | luminance p1 / p99 |
|---|---|---|---|---|
| 5 références hors tr et t20 | 0 % | 0,29–0,44 | 0–0,7 % | 12–40 / 229–232 |
| tr | 0 % | 0,50 | 11,3 % | 12 / 230 |
| K | 0,7 % | 0,32 | 1,2 % | 4 / 238 |

Calcul de `develop()` (exposition 1, sortie sRGB `bgra8Unorm_srgb`), valeur sur 255 :

| Entrée linéaire (gris) | 0,05 | 0,18 | 0,5 | 1 | 2 | 4 |
|---|---|---|---|---|---|---|
| sRGB sans courbe | 63 | 117 | 187 | 254 | (coupé) | (coupé) |
| après `develop()` | 46 | 121 | 192 | 224 | 240 | 249 |

Saturation d'une même teinte selon son éclairement (×0,3 / ×1 / ×2,5) : tuile 0,67 / 0,55 / 0,39 ; bleu de ciel 0,49 / 0,26 / 0,11 ; enduit 0,22 / 0,11 / 0,05.

**Prouvé** :
- Pas d'écrêtage franc dans les références.
- La courbe ACES ×1,55 **assombrit et sature les ombres**, et **désature et tasse les clairs** : le blanc 1,0 sort à 224, presque rien n'atteint 255. C'est compatible avec les deux défauts signalés : saturation (ombres, feuillage) et grisaille (ciel, murs clairs).
- Le mélange final `mix(l, c, 0.92)` retire peu (tuile à ×1 : 0,59 → 0,55) et rien aux gris : ce n'est **pas** la cause principale.
- D'autres grisages existent en amont : `village_surface` ramène les peintures vers leur luminance (`mix(gris, tint, 0.62)`), et les ciels des références sont presque neutres (saturation médiane 0,01–0,10).

**Non prouvé** : que ce soit bien ce que Valentin perçoit (écran de l'iPhone, P3, True Tone non examinés). La seule photo réelle comparée (§ Références) a un ciel brûlé : elle ne sert pas de cible chiffrée.

**Essai proposé** (un réglage à la fois, mêmes vues) : (a) PBR Neutral [`rendu-realiste.md`, S14] ; (b) ACES avec point blanc (diviser par la valeur de la courbe pour un blanc choisi, vers 4) ; (c) seulement ensuite, retirer le 0,92 et le 0,62. Coût 0, voire négatif (PBR Neutral est plus court, et `develop()` est appelé 5 fois par pixel avec la netteté). Critères : blanc ensoleillé entre 240 et 252 sans aplat ; p99 ≥ 240 sur sq ; tuile au soleil et à l'ombre reconnaissable comme la même teinte ; aucune hausse des pixels ≥ 254 au-delà de 1 %.

## Liste, par effet décroissant sur le réalisme

Format : **où** · vu · cause · correction · coût · critère.

1. **Couleurs : ombres lourdes, clairs gris** (toutes les images). · voir §0. · vérifiée : `develop()`. · courbe et point blanc ci-dessus. · 0. · critères du §0.
2. **Peintures grisées** (sq et ip, murs, volets, toits ; K tour). · crèmes et verts ternes, variations de teinte écrasées. · vérifiée : saturation des teintes × 0,62 pour les couches < 50 (`village_surface`). · remonter vers 0,85, puis calibrer les teintes à la source d'après des albédos mesurés. · 0 (cuit). · brique, enduit, bois distincts à 10 m, sans couleur bonbon.
3. **Ombres solaires trop plates** (K pavés 900–2100×930–1170 ; sq sous les avant-toits 560–844×60–200). · peu d'écart soleil/ombre, relief effacé. · valeurs vérifiées : `light_in` (éclairage « wrap », soleil 3,75/3/2, ambiance 0,9 × ciel + 1,25 × rebond) ; rapport calculé sur sol plat ≈ 3:1 ; que ce soit trop peu est supposé. · réduire l'ambiance à visibilité égale, supprimer le wrap sur les surfaces dures, puis réexposer. · 0. · ombre portée lisible d'un coup d'œil sur la rue, sans noir bouché.
4. **Ciel délavé, sans bleu franc** (sq, lk haut ; K 900–1100×70–180, RGB médian 216/216/219). · blanc-gris presque uniforme. · supposée : couverture nuageuse + courbe ; `sky_bake_fragment` compense déjà le bleu (×0,74/0,93/1,22). · moins de couverture, zénith plus profond, horizon plus clair ; juger après le n° 1. · cuit, 0. · zénith nettement bleu, écart visible zénith/horizon.
5. **Nuages mous, sans volume** (lk 300–700×0–80 ; K haut). · taches floues, pas de bord net ni de base sombre. · vérifiée pour la résolution : panorama 1536×384, soit ≈ 4 texels par degré contre ≈ 28 pixels à l'écran (champ supposé ≈ 90°). · panorama 3072×768 cuit par tranches, ou détail haute fréquence d'une texture à l'affichage ; dessiner des formes de cumulus avec base ombrée. · cuit ; mémoire ≈ +18 Mo si RGBA16F ; +0 à 0,2 ms avec détail. · bords découpés et base plus sombre, sans grain.
6. **Feuilles en plans plats trop grands** (md 545–720×60–220 ; K 400–720×0–240 ; tr houppier). · losanges nets, papier découpé. · supposée : cartes larges de l'atlas, normale redressée vers le haut (`village_leaf_fragment`). · cartes de rameaux photoscannés (chaîne `art/nature` déjà préparée), feuilles 2 à 3 fois plus petites, normales arrondies par houppier cuites par sommet. · cuit ; risque de recouvrement : +0,3 à 1 ms. · aucune feuille individuelle géométrique lisible à 5 m.
7. **Herbe en lames rigides, vert clair uniforme** (md bas 0–700×230–390 ; tr 0–844×275–390 ; K 40–380×950–1065). · pics identiques plantés dans un sol lisse. · supposée : forme de brin unique, teinte peu variée. · brins plus fins et courbés, touffes de 3 hauteurs, brins secs, pied assombri. · 0 à +0,2 ms (même nombre de triangles). · pas deux touffes voisines identiques ; transition au sol invisible.
8. **Pas d'occlusion au pied des murs, murets, marches** (sq 560–844×300–390 ; K muret 2370–2532×560–940). · objets posés sur le décor. · supposée ; le contact (`contact_at`) ne vise que les faces horizontales, les murs ne s'assombrissent qu'avec la teinte « damp foot ». · occlusion cuite par sommet ou dans la carte de contact pour tout le bâti, plus bande de terre et mousse. · cuit, 0. · un liseré sombre continu à chaque jonction mur/sol.
9. **Vitres plates, à rayures, qui brillent à l'ombre** (sq 750×110 ; K 1592–1730×58–240, tour). · aplats jaunes ou voiles blancs. · vérifiée : rayures procédurales `smoothstep(..fract..)`, éclat solaire sans `lit`, pièce = teinte unie. · retirer les rayures, multiplier l'éclat par l'ombre, verre de jour sombre avec reflet (ciel + silhouette), léger bombé par carreau, embrasure assombrie. · 0. · vitre plus sombre que le mur, aucun éclat à l'ombre.
10. **Héros et personnages qui flottent** (K 1620–1710×925–1040 ; ip 440–466×205–237 ; sq 297×290). · pas d'ombre portée lisible, contact faible. · supposée : absent de la carte d'ombre, ou pénombre trop faible. · vérifier qu'il y est ; pastille de contact sous chaque pied. · 0 à +0,1 ms. · silhouette d'ombre orientée comme celles du décor.
11. **Disques verts flottant sur le chaume** (ip 665–830×120–190). · « nénuphars » horizontaux sur le toit. · vérifiée : `houses.py`, 7 ellipsoïdes plats (`ball`, 0,15×0,05×0,19) posés 0,14 m au-dessus de la pente, sans la suivre. · les incliner et les enfoncer, ou décalques de mousse. · 0. · aucun élément détaché du toit.
12. **Lanternes en aplat facetté** (K 135–225×108–205, haut ; ip guirlandes). · boules de plastique. · vérifiée : `color = tint * 1.1` pour les couches > 50, sans ombrage ; 6×10 faces. · dégradé vertical et côtes cuits dans la couleur des sommets, éteintes et diffuses le jour, plus de faces de près. · 0 ; quelques triangles. · on lit du papier côtelé, pas une bille.
13. **Grand volume rose lisse dans l'arbre** (md 600–844×0–130). · masse géante sans détail. · inconnue (supposée : fleur ou lanterne collée à la caméra, ou rose hors échelle). · identifier l'objet sur la vue `meadow`, puis le corriger ou éloigner la caméra. · 0. · plus aucune forme non identifiable.
14. **Pavés plats, « autocollants »** (K 900–2532×930–1170 ; ip 300–570×230–390). · dalles polygonales à dessus plat, fond de brindilles. · vérifiée : pierres procédurales du sol (`ground_fragment`, cellules) ; effet supposé. · texture photoscannée de pavage (couleur, normale, hauteur, occlusion), joints creux assombris. · souvent négatif (remplace des calculs) ; mémoire ≈ 2 Mo. · joints en creux, bords usés, aucune cellule de Voronoï reconnaissable.
15. **Pavage qui s'arrête net ou change de nature** (ip bas ; K 0–900×960–1170, dalles en damier). · plateau de jeu, puis aplat gris. · supposée : deux systèmes de sol (village et terrain). · mêmes matières et joints des deux côtés, bord irrégulier avec gravillons. · cuit, 0. · pas de frontière rectiligne visible.
16. **Toits trop réguliers et pastel** (sq 560–844×0–80 ; ip 20–290×0–95). · tuiles identiques mauves et vertes. · supposée : teinte et géométrie répétées. · tuiles brunes-rouges variées, décalées, quelques manquantes, mousse et coulures cuites, faîte ondulé. · cuit, 0. · pas de motif répété sur 5 tuiles.
17. **Chaume en plaque** (ip 560–840×40–220 ; K 1090–1420×130–245). · texture peinte, bord droit. · supposée : pas d'épaisseur à la rive. · rive épaisse et effilochée, normales plus marquées. · quelques centaines de triangles. · bord hérissé à contre-ciel.
18. **Cheminée enfoncée dans le toit** (ip 712–760×5–118). · aucune jonction. · supposée : boîtes qui se croisent. · solin et bourrelet de chaume, souche noircie. · cuit, 0. · raccord visible.
19. **Murs trop propres, briques apparentes en décalque** (sq 700–844×150–300 ; ip 228–262×225–250 ; K tour 2030–2390). · plastique, aucune coulure. · partiellement vérifiée : seule la couche enduit a des taches basse fréquence. · coulures sous appuis et poutres, salissure sous corniches (par sommet), bord d'enduit en relief. · cuit, 0. · histoire lisible : pied humide, traces sous fenêtres.
20. **Poutres et planches collées** (K 2325–2390×95–145 ; maison de gauche). · pièces flottantes sans ombre. · supposée : relief trop mince pour les ombres de 2 cm par texel (cascade ±22 m, 2048, vérifiée). · occlusion cuite autour du bois, saillie augmentée, chevilles. · cuit, 0. · filet d'ombre sur le côté opposé au soleil.
21. **Lierre et plantes grimpantes en pastilles** (ip 95–200×170–260 ; sq 660×250 ; K muret). · autocollants sans tiges. · supposée. · tiges visibles, feuilles petites et inclinées, occlusion cuite sur le mur derrière. · cuit ; 0 à +0,2 ms. · ombre du lierre sur la pierre.
22. **Fils noirs rigides et crénelés** (K 500–815×70–250). · traits droits à coudes durs. · en partie vérifiée : `rope` a une flèche, rayon 9 mm, 12 segments ; le crénelage est supposé. · couleur chanvre moins sombre, 20 segments, épaisseur d'au moins un pixel avec couverture, accroches visibles. · négligeable. · courbe continue, pas de scintillement en marchant.
23. **Fanions et lanternes devant le point de mire** (sq 200–560×60–150). · rangées régulières qui barrent la tour, ambiance décor de fête. · vérifiée : guirlandes placées aux coordonnées fixes dans `build.py`. · en retirer ou remonter, tissus délavés et inégaux. · négatif. · tour dégagée.
24. **Écorce et fourches** (md 690–844×150–300 ; K 0–430×0–245). · cylindres emboîtés, texture étirée. · supposée. · collets aux jonctions, UV corrigés, racines évasées. · cuit, 0. · aucune intersection nette.
25. **Pied d'arbre et rochers sans assise** (K 0–300×925–1040 ; tr 535–600×205–240). · posés sur le sol, rochers à facettes lisses. · supposée. · enfoncer, anneau de terre, feuilles, cailloux, occlusion. · cuit, 0. · pas de ligne d'intersection nue.
26. **Sol sans petits débris** (md, tr 60–520×330–390). · terre lisse entre les touffes. · supposée : albédo procédural sans relief fin. · texture de litière et cailloux photoscannée. · 0 (remplace le bruit). · détail visible à 2 m.
27. **Fleurs rudimentaires, tiges noires** (K 2370–2532×800–940). · allumettes à pastilles. · supposée. · tiges vertes courbées avec feuilles, cartes de fleurs, contact au sol. · cuit ; +0 à 0,1 ms. · tige jamais noire.
28. **Sapins et arbres clonés** (tr 160–390×130–220, 600–815×155–200 ; t20 haut gauche ; md 0–235×35–190). · cônes identiques à étages. · supposée : trop peu de variantes. · échelle, rotation, teinte aléatoires par instance ; 4 à 6 variantes, imposteurs `art/nature`. · cuit, 0. · silhouettes différentes côte à côte.
29. **Montagnes de craie** (md 320–640×10–120 ; sq 310×80 ; ip 385–490×30–135). · pics blancs mous, sans roche. · vérifiée pour les couleurs : neige `(0.66, 0.70, 0.84)`, bruit « massif » ; effet supposé. · occlusion et érosion cuites, neige en couloirs selon la pente, moins bleue. · cuit, 0. · strates et couloirs lisibles.
30. **Plans lointains tassés ou détachés** (sq 200–560×60–200 ; lk 435–520×100–122). · soit laiteux, soit bande découpée, bande bleue suspecte. · vérifiée pour la formule : `apply_fog` commence à 25 m, teinte bleue mêlée jusqu'à 3,5 km ; bande bleue inconnue. · régler densité et teinte sur 3 plans de référence, vérifier le trou à l'horizon. · 0. · trois plans distincts, de plus en plus clairs et bleus.
31. **Eau sans profondeur ni rive mouillée** (lk 130–590×140–200 ; md 440–660×225–290). · ruban de sable uni, bord net. · supposée (`water_fragment` a un alpha selon la profondeur). · sable mouillé sombre, fond visible au bord, galets et roseaux. · 0 à +0,2 ms. · dégradé de profondeur, liseré humide.
32. **Reflets pauvres et rides répétées** (lk 170–520×160–195). · le ciel seul, motif régulier. · supposée. · deux échelles de normales à vitesses différentes, silhouette de rive cuite dans le reflet. · cuit, +0 à 0,2 ms. · arbres reflétés, pas de motif périodique.
33. **Rive en dents de scie** (t20, droite). · le maillage du terrain se voit. · supposée. · bord lissé par bruit dans le shader du sol. · 0. · contour irrégulier mais sans facettes.
34. **Grain régulier sur les pentes lointaines** (lk 215–295×60–90). · pointillés. · supposée : forêt procédurale crénelée. · atténuer le bruit selon la distance. · 0 ou négatif. · pente stable en marchant.
35. **Ombres des nuages sans rapport avec le ciel** (toute vue large). · taches au sol que rien n'explique. · vérifiée : `cloud_shade` utilise un bruit 2D indépendant du panorama. · dériver les deux de la même carte, ou adoucir. · 0. · soleil voilé quand le ciel est couvert.

## Ordre conseillé (gratuit d'abord, le téléphone chauffe)

1. Image entière, sans coût GPU : 1, 2, 3, 9, 35 (formules et constantes).
2. Bogues visibles : 11, 13, 10, 23.
3. Précalculé : 8, 16, 19, 20, 4–5.
4. Sous mesure de chauffe seulement : 6, 7, 21, 31–32.

Juger chaque lot sur les mêmes vues de `Renderer.views`, avant/après, **puis sur l'iPhone** : la CI n'a pas MetalFX temporel.

## Références et limites

- Photo réelle regardée : [Gerberoy.jpg, Wikimedia Commons, Skadd77, CC BY-SA 3.0](https://commons.wikimedia.org/wiki/File:Gerberoy.jpg). Elle montre : occlusion marquée sous avancées et marches, briques toutes différentes, mousse sur tuiles, terre et herbes aux pieds de mur, poutres tordues, petits objets (gouttière, plaque, bouche d'égout). Une seule photo, par temps clair-voilé : pas une référence chiffrée.
- Images fixes : scintillement, apparitions, mouvements et chauffe non jugés.
- Défauts repérés avec un modèle de vision sur des recadrages : à confirmer à l'œil, surtout 13, 30 et 34. `ipad.png` et `t20` apportent peu.
