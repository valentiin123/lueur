# À-coups : ce qui peut bloquer une image (branche `perf/a-coups`, 25/12/2026)

**La cause des 217 ms (0.10.0, à 122,5 s) reste inconnue.** Rien de ce qui suit ne l'explique de façon établie. Tout vient d'une lecture du code de 5bd05db, sauf la mesure des tuiles (VPS). Rien n'a été mesuré sur iPhone.

## Pistes
« Vérifié » = lu dans le code (ou exécuté sur VPS, précisé). « Supposé » = coût ou effet non mesuré. R = `engine/Sources/NoolumeEngine/Renderer.swift`, C = `Caches.swift`, V = `app/Sources/GameViewController.swift`.

| Piste | Où | Constat | Preuve |
|---|---|---|---|
| Attente du GPU | R:460 | Le fil principal bloque si 3 images sont en vol. Chronométré. | vérifié ; durée dans les 217 ms inconnue |
| Attente de l'écran | V:285 | `currentDrawable` peut bloquer jusqu'à 1 s. Chronométré. | vérifié (code) ; 1 s : documentation d'Apple, non relue |
| Pipelines pendant le jeu | R:296 | Compilés sur le fil principal au premier usage d'un nombre d'échantillons. Seulement après un bouton de mode ou l'essai « Modes ». | vérifié ; image marquée `reset`, exclue de la mesure |
| Cibles et MetalFX recréés | R:499-505 | Seulement si mode, taille ou échantillons changent (bouton, essai). Le palier et la cadence ne les changent pas. | vérifié |
| Remise à zéro (palier, essai, bouton) | R:519-521, `core/src/game.rs` | Carte de contact et herbe faites en bloquant. Image exclue de la mesure, mais visible comme un gel par le joueur. | vérifié ; durée supposée |
| Tuiles de sol | C:`NodeCache.update`, R:516 | Maillées sur le fil principal (`concurrentPerform`). 0,62 ms par tuile sur VPS (`bench`) ; 45 tuiles d'un coup feraient environ 7 ms sur 4 cœurs. | vérifié (VPS) ; n'explique pas 217 ms |
| Cellules d'herbe, contact, plantes | C, `Contact.swift`, `core/src/planner` | Faites hors du fil principal ; verrous tenus le temps d'un échange. | vérifié |
| Purge des caches | C:70, C:133 | Filtre et libération toutes les 240 / 300 images. | vérifié ; coût supposé petit |
| Tampons | R:526, R:537, `Characters.swift:116` | Recréés seulement quand ils grandissent. | vérifié |
| Textures | `Cooked.swift` | Chargées au démarrage seulement. | vérifié |
| Ombres | R:716-719, `game.rs:368` | Proche : quand la marge est consommée ; lointaine : 1 image sur 6. Travail GPU, encodage compris dans « encodage ». | vérifié ; GPU de l'image fautive non connu |
| Intérieurs | `core`, `Village.swift` | Aucun chargement ni création de ressource propre aux intérieurs trouvé (recherche des créations Metal). | vérifié (recherche), coût GPU supposé |
| Fichiers en fin de mesure | V:370-371 | CSV et bilan écrits **sur le fil principal**. | vérifié ; quelques ms supposées. **Corrigé** |
| Autres fichiers | V:68, V:75, V:141 | Au démarrage ou sur bouton « mode » ; la relecture immédiate ou la garde anti-plantage impose le synchrone. | vérifié, gardé |
| Journal | `Journal.swift:36` | File en arrière-plan. | vérifié |
| Panneau ouvert | V:400, `Panel.swift:82` | Long texte reconstruit et remis en page sur le fil principal toutes les 0,5 s. | vérifié ; coût non mesuré, désormais chronométré |
| Fin de mesure | V:364 | Rapport et mise en page : l'image suivante entre dans « pire en jeu ». | vérifié ; désormais étiquetée |
| Arrière-plan | V:152, V:261 | `lastDraw = 0`, vue en pause : non compté. Un intervalle ≥ 1 s est aussi écarté, sans trace. | vérifié ; désormais journalisé |
| Sonde effacée par un bouton | `CpuProbe.reset` | Le « pire » du cœur couvre toute la séance, celui de la sonde était effacé à chaque bouton (et l'image du bouton perdue) : le détail pouvait manquer. | vérifié. **Corrigé** |
| Pression mémoire | V:`lowMemory` | 666 Mo relevés ; l'alerte est seulement journalisée. Défauts de page possibles. | supposé ; désormais compté |
| Chaleur, préemption, système, capture d'écran | — | Processeur ralenti, fil ou app suspendus. | supposé ; désormais distinguable |

À propos de 122,5 s : un essai « Comparer paliers » dure 114 s (3 × 38 s). L'instant peut tomber près d'une bascule de palier ou de la fin selon l'heure du toucher, que la capture ne donne pas. Les images de bascule sont exclues. **Hypothèse, pas un constat.**

## Algorithme et coût (écrits avant le code)

1. **Fin de mesure** : CSV et bilan passent par la file du journal (`writeLater`). Coût sur le fil principal : une soumission de bloc par fichier. Risque : fichier perdu si l'app est tuée dans la milliseconde.
2. **Sonde conservée** : `reset` n'efface que les moyennes. O(1).
3. **Attribution**, sans rien changer à l'image :
   - par image : `task_info(TASK_EVENTS_INFO)` et l'horloge processeur du processus, différence avec l'image précédente (défauts de page, lectures disque, changements de contexte, processeur de tous les fils). Deux appels système, quelques µs supposées ; aucune allocation.
   - tuiles et cellules faites, temps du panneau : quelques entiers et deux lectures d'horloge.
   - événements (bits) : remise à zéro, cibles refaites, bouton, fin de mesure, cadence, chaleur, alerte mémoire, capture d'écran. Ceux survenus depuis l'intervalle précédent lui sont rattachés.
   - journal : une ligne complète par image de plus de 50 ms (100 au plus) ; formatage seulement après un à-coup. Une ligne par tampon de commandes dont l'exécution dépasse 50 ms ou qui finit plus de 100 ms après l'envoi (100 au plus). Une ligne par intervalle ≥ 1 s hors arrière-plan.

Écarté : déplacer le maillage du sol hors du fil principal (il faudrait l'anticiper pour que rien n'apparaisse à vue, pour un gain d'environ 7 ms au pire, hors cause recherchée) ; compiler d'avance les pipelines des autres modes (mémoire et démarrage, pour des images de bouton) ; masquer de la mesure les images de bouton (le joueur les subit).

## Lire la prochaine capture
Envoyer le bilan **et** `journal.txt` (app Fichiers). Pour la ligne de l'à-coup :
- `processeur du processus` petit devant l'intervalle : app suspendue ou en attente (voir attente GPU, écran, ligne « GPU lent »).
- `processeur du fil` grand : travail de l'application ; la part la plus grosse le désigne.
- processeur du processus grand, fil petit : un autre fil occupe les cœurs.
- `lectures disque` ou `défauts` élevés : mémoire.
- `hors draw` grand sans rien d'autre : système ou travail du fil principal hors image (les événements disent lequel).

## Relecture (25/12, agent qui n'a pas écrit le code)

Lu à la main : types, signatures, fils, allocations. Corrigé :
- Un intervalle ≥ 1 s (le gel le plus grave) était journalisé sans détail et ses événements perdus : la ligne porte maintenant les parts de l'image précédente, les compteurs et les événements.
- `currentDrawable` rendant `nil` (jusqu'à 1 s) sortait sans trace : ligne « image perdue » (100 au plus).
- Passage en arrière-plan : `Journal.flush()` attend la file avant de rendre la main (CSV, bilan, journal). Attente courte sur le fil principal, vue en pause.
- Panneau et bilan plus hauts que l'écran (paysage) : texte coupé, sans défilement. Ils défilent désormais.

Vérifié sans changement : le CSV et le texte sont copiés en `String` avant l'envoi sur la file ; `Journal.write` ne lit que `folder` (constant). Les compteurs par image ne sont que des types valeur, sans allocation. `task_info` et l'horloge du processus sont deux appels système dont le coût sur iPhone est **non mesuré** (compris dans « total draw »).

## Compiler et vérifier les branches en attente, dans l'ordre

`perf/a-coups-relue` contient déjà `perf/cellules-relue`, `perf/cpu-swift-relue`, `perf/a-coups`, `main` (d08111a) et `release/0.13` (7f27563) : une seule compilation les couvre.

1. Attendre la 0.13.0, puis dans `perf/a-coups-relue` : `git fetch && git merge origin/main origin/release/0.13`.
2. Cœur : `cargo test --release` dans `core/` (90 réussis, 1 ignoré au 25/12).
3. Swift et MSL : workflow `engine.yml` (lancement manuel) sur la branche : `swift build --build-tests`, `swift test`, `xcodegen`, `xcodebuild`. Les fichiers d'`app/` ne sont compilés que par la dernière étape.
4. Image et validation Metal : étapes 2 et 3 d'`optim-swift.md`, « Compiler et vérifier » (herbe et sol préparés hors fil : marcher et se téléporter, voir `optim-cellules.md`).
5. iPhone 13 : ouvrir le panneau et le bilan (défilement, bouton « Fermer » visible, un toucher hors panneau pilote toujours) ; lancer une mesure puis quitter l'app aussitôt, vérifier `mesure-*.csv` et `bilan-*.txt` ; envoyer `journal.txt`.
6. Réunir dans `main`, puis seulement ensuite `fix/camera-collisions` (conflit à résoudre dans `Renderer.swift`), et relancer 2 à 5.

## État
Swift **non compilé** (pas de Swift sur ce VPS, CI réservée à un autre agent). Contrôle syntaxique tree-sitter sur `app/Sources`, `Renderer.swift` et `Caches.swift` : aucune erreur (ni types ni accès vérifiés par cet outil).

## Attente écran de 302 ms (capture de la 0.14.0) : cause inconnue

`currentDrawable` (V `GameViewController.swift:301`) a bloqué ; l'attente du GPU est nulle. Le bilan des paliers est figé à la fin de l'essai (`finishRun`) : l'image de 128,2 s date donc d'avant cette fin, l'instant du départ n'étant pas connu. La ligne des événements était coupée sur la capture et `journal.txt` n'a pas été reçu.

| Piste | Ce que dit le code | Verdict |
|---|---|---|
| Bascule de palier ou de mode | `reset` (`core/src/game.rs:323`) : cette image est écartée de la mesure (`GameViewController.swift:360-361`) | écartée pour cette image |
| Recréation des cibles | `Renderer.swift:500` ; « cibles 0.00 » sur la ligne | écartée pour cette image |
| Sol, herbe, panneau | parts quasi nulles, « total draw » = l'attente | écartés |
| Arrière-plan, bannière, centre de contrôle | `willResignActive` (l. 105) annule l'essai et remet `lastDraw = 0` (l. 163) | l'essai a fini : pas pendant l'essai ; possible avant lui seulement après retour, non établi |
| Changement de cadence | `preferredFramesPerSecond` (l. 351), événement rattaché au seul intervalle suivant | ni établi ni écarté |
| Capture d'écran, système, chaleur | aucune trace exploitable | ni établi ni écarté |

**Ajouté pour trancher** (non compilé) : la ligne du pire et des à-coups commence par les événements, puis ceux des 2 s précédentes avec leur âge, l'essai en cours et sa seconde, les i/s demandés, l'économie d'énergie. Envoyer aussi `journal.txt`.

## Relecture de `perf/mesures` (25/12, branche `perf/mesures-relue`)
- Corrigé : un essai annulé (application quittée) ne comptait pas comme « essai précédent » ; le bilan annonçait « premier essai » sur un téléphone chaud.
- Corrigé (non compilé) : `PassTimer.collect` copiait un dictionnaire à chaque image chronométrée.
- Vérifié par test : cadence normale après un essai terminé ou arrêté (`game.rs`) ; marge du rejet d'herbe (`grass_cull_bound.rs`). L'arrière-plan passe par le même arrêt (`interrupted`, lu, non exécuté).
- Swift et Metal : relus à la main, **non compilés**.

### Réunion après la 0.15.0
`release/0.15` n'était pas dans `main` à la relecture. Fusion d’essai avec `1192616` : **aucun conflit** ; la 0.15 ne touche que les imposteurs dans `Scene.metal`. Tests du cœur et de la marge d’herbe passés sur l’arbre fusionné (`lockfiles` non jugé : l’extrait n’avait pas tous les fichiers). Si la 0.15 avance encore, garder des deux côtés ; dans `grass_cull`, garder `bend` avant le rejet et relancer `cargo test --test grass_cull_bound`.

## Attente écran de 268 ms (0.20.0, 161,7 s) : cause inconnue
`currentDrawable` (`GameViewController.draw`) a bloqué ; « attente GPU 0 » n'écarte pas un GPU en retard de une ou deux images. Dans le même intervalle : 202,5 ms de processeur du processus (5,7 pour le fil principal), 249 lectures disque, sans fil identifié. Ajouté (non compilé) : fin GPU et affichage des 6 dernières images sur la ligne de l'à-coup (`FrameHistory`, algorithme et lecture dans `optim-demarrage.md`).
