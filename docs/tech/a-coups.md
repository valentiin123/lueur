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

## État
Swift **non compilé** (pas de Swift sur ce VPS, CI réservée à un autre agent). Aucun test exécutable ici pour ces changements : ils sont tous dans `app/` et dans trois champs de `FrameInfo`. Relecture par un autre agent (règle 4) : à faire.
