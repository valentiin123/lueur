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

## Cibles de la première image en parallèle (26/12, relevé 0.20.0)

**Constat (code).** « image 1 : cibles » (370 ms ; 191 en 0.14) ne contient que le choix du mode et `Targets(...)` (`Renderer.encode`), sur le fil principal, après tout le chargement. Que le coût soit surtout la création du scaler MetalFX temporel est **supposé** (le reste : quatre textures). L'écart 191 → 370 est inexpliqué.

**Algorithme.** La taille 3D et le mode ne dépendent que des réglages et de la taille de l'écran : le cœur les donne sans créer le jeu (`noolume_first_targets`, même code que `frame`). Au début de `Renderer.init`, un fil crée ces `Targets` à côté du chargement. La première image attend ce fil (`attente` comprise dans « image 1 : cibles »), et ne les prend que si mode, taille, sortie et échantillons concordent ; sinon chemin d'avant.

**Coût.** O(1), une seule fois ; rien par image (un test d'optionnel). Une prévision fausse libère les cibles anticipées avant de créer les bonnes. Si la prévision est juste, les cibles existent plus tôt, pendant le chargement : pic mémoire au chargement **non mesuré** (panneau : « mémoire … pic »). Gain attendu jusqu'à environ 300 ms, **non mesuré** : un fil de plus se dispute les cœurs avec le village et la nature. Écarté : mémoriser la taille du lancement précédent (périmée après un réglage) ; différer MetalFX après la première image (qualité de la première image).

## À-coup d'attente écran : ce que la prochaine capture dira (26/12)

`attente GPU 0` dit seulement qu'une des 3 places est libre : les deux images précédentes peuvent encore être chez le GPU et tenir leurs drawables. Pour les 6 dernières images, on garde (fin GPU, durée GPU, affichage), et la ligne d'un à-coup les écrit.

**Coût.** Tableau fixe, O(1) par image ; un bloc `addPresentedHandler` de plus par image ; texte formaté seulement pour une image retenue.
**Lecture** (ms après l'envoi) : fin GPU tardive avec durée GPU longue → notre travail GPU ; fin tardive avec durée courte → GPU pris ailleurs ou non ordonnancé ; fin normale et affichage tardif ou « jamais » → l'écran (système) ; tout normal → la réserve de drawables elle-même, hors de l'application.

## Relecture (0.22, agent qui n'a pas écrit le code)

Corrigé : sur un appareil à MetalFX temporel, les cibles anticipées en MSAA ou spatial avaient 1 échantillon au lieu de 4 et étaient recréées ; les deux chemins utilisent la même règle. UIKit : la taille d'écran est lue sur le fil principal, avant le fil de chargement. Échec de MetalFX temporel : l'erreur anticipée est ignorée, la première image réessaie puis passe en MSAA ; le fichier témoin est posé avant le fil de chargement. Accès à `Early` ordonnés par `group`.

À lire sur iPhone (bilan) : « préparation (ms) » → « cibles en parallèle (reprises) » (sinon « refaites » ou « échec »), « image 1 : attente des cibles », « image 1 : cibles » (370 en 0.20.0) ; « démarrage (ms) », étape image (1683 en 0.20.0) ; pic mémoire (741 Mo en 0.20.0).
