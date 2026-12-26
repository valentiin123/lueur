# Démarrage et mémoire du contenu récent (branche `perf/demarrage`)

## Avant la première image (par le code)
`Renderer.init` : en parallèle les pipelines, la nature et la table de ton ; sur le fil d'init, à la suite, village,
contact, **habitants** (`characters.nchr` et leurs pipelines), **Pompli** (`pompli.npom` et ses pipelines), cœur,
puis attente du parallèle. Le son est créé après la première image, hors du fil principal : rien au démarrage.

## En mémoire ensuite
Habitants : géométrie et textures décodées directement vers Metal (20,0 Mo). Pompli : un tampon de 1,0 Mo.
Son : 4 ambiances en PCM flottant (9,2 Mo, calculé) et 41 effets (28,4 s, 3,6 Mo, calculé) ; musique lue au fil.

## Changement (écrit avant le code)
Habitants et Pompli chargés chacun dans une tâche du groupe parallèle existant, récoltés après `wait()`. Ils ne
lisent que `device`, `library` et leur fichier ; ni le jeu ni le village. Mêmes fonctions, mêmes fichiers.
Coût : deux tâches, une fois ; rien par image. Durée d'init : de `max(V + H + P + C, parallèle)` à
`max(V + C, H, P, parallèle)` (V village, H habitants, P Pompli, C cœur), hors concurrence entre cœurs.

## Écarté
- Pipelines 1 ou 4 échantillons à la demande : gain sans doute limité au premier lancement (cache Metal, non
  mesuré), et compilation en jeu au changement de mode.
- `pompli.npom` mappé : 1 Mo transitoire.
- Ambiances en flux ou en 16 bits : au plus 9,2 Mo, risque sur la boucle ou la précision.

## Mesures (VPS ARM 4 cœurs, charge ≈ 4)
Décodage seul, meilleur de 5 : habitants (paquet 0.15) 21 ms, village 71 ms. Pipelines, textures Metal, Pompli et
démarrage iPhone : **non mesurés**. Gain **estimé** : entre 0 (si la nature ou les pipelines restent les plus longs)
et la durée de la ligne « préparation personnages » d'avant, quelques dizaines de ms. Mémoire : aucun gain.

## Identité et à vérifier
Code de chargement et fichiers inchangés (seul l'appelant change) : mêmes octets envoyés à Metal. **Swift non
compilé.** Sur iPhone : « démarrage (ms) » et les lignes « préparation … », images identiques, pic mémoire (les
décodages se recouvrent).


## Relecture (`perf/demarrage-relue`)
Parallèle habitants / Pompli : pas de course trouvée. `noolume_new` ne lit ni les personnages ni Pompli (créés à la
première image) ; la bibliothèque des habitants est un `OnceLock` ; résultats lus après `wait()`, erreurs relancées.
Si le village échoue, les tâches finissent seules sans toucher au moteur. Mémoire : les tampons de décodage du village
et des habitants peuvent maintenant coexister, et deux décodages ouvrent chacun leurs fils ; pic **non mesuré**.

## Premier plan (cellules de plantes) : essayé, non retenu
Mesure (VPS, `timing`) : le premier `noolume_frame` est à 99 % la génération de 569 cellules, déjà parallèle avec une
part fixe par fil. Essai écrit avant le code : compteur atomique, chaque fil prend la cellule suivante, ordre de sortie
conservé (102 empreintes du banc sans village identiques). 7 essais, VPS chargé (charge 3 à 9), médianes avant → après :
cœurs égaux 211 → 195 ms ; 3 cœurs sur 4 ralentis par des boucles 579 → 550 ms (minima 519 → 532). Dans le bruit :
pas de gain net, code retiré. Piste épuisée sans mesure sur iPhone de l'étape « monde » (634 ms en 0.10.0, dont la
part de ce plan n'est pas connue).
