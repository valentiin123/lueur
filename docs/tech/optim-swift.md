# CPU côté Swift : audit du travail par image (25/12/2026)

Code audité sur `perf/cellules-relue` (2d0289a). Rien n'est compilé ni mesuré : Swift ne se compile pas sur le VPS. **Tous les gains sont estimés.**

## Ce que mesure « CPU ms » (capture 0.10.0 : 8,1 à 8,4 ms)

`app/Sources/GameViewController.swift` `draw(in:)` (l. 248-307) : temps **d'horloge** de `encode` + `present` + `commit`, moins la seule attente de `currentDrawable`.

- **Comprend** `semaphore.wait()` (`Renderer.swift:455`), donc l'attente du GPU quand 3 images sont en vol.
- Comprend le cœur Rust (`noolume_frame`, `noolume_cast`), les caches, la création de cibles et de pipelines, MetalFX (encodage), et tout temps où le fil est préempté.
- N'est pas un temps processeur consommé. Sous chaleur, la fréquence et le type de cœur changent aussi la durée (non mesuré).

L'écart avec les 1 à 3 ms du cœur sur le VPS **n'est donc pas attribuable au Swift** en l'état. La capture suivante doit trancher.

## Travail par image

| Point | Où (`engine/Sources/NoolumeEngine`) | Coût | Décision | Gain estimé |
|---|---|---|---|---|
| Attente GPU comptée en CPU | `Renderer.swift:455` | inconnu (0 à plusieurs ms) | mesurée à part, retirée de `cpu_ms` | mesure, aucun gain réel |
| Tampons reliés en entier à chaque dessin alors que seul le décalage change [1][2] | `Renderer.swift` `drawVillage` 546-549, `drawPlants` 576-577, `drawScanned` 616-618, `drawImpostors` 632, herbe 747-753 et 809-814 | 1 appel par dessin | `setVertexBufferOffset` / `setBufferOffset` après le 1er dessin de la boucle | 0,02 à 0,2 ms |
| État de pipeline village reposé à chaque dessin | `Renderer.swift` 660, 796, 828, 847 | idem | posé seulement s'il change | < 0,05 ms |
| Tableau `cells` alloué et agrandi à chaque image | `Renderer.swift:698` | quelques allocations | stockage gardé (`removeAll(keepingCapacity:)`) [3] | < 0,02 ms |
| Tableau littéral dans `find`, par cellule d'herbe | `Caches.swift:77` | allocation possible (le compilateur peut l'éviter) | boucle sans tableau | 0 à 0,02 ms |
| `keys` et `result` alloués par image | `Caches.swift` 104, 122 | 2 allocations, 1 dictionnaire relu 2 fois | laissé : petit, et `perf/cellules` touche ce fichier | < 0,05 ms |
| `MTLRenderPassDescriptor()` par passe et par image | `Renderer.swift` 640, 884 ; `Targets.pass()` | 3 à 5 objets | laissé : les réutiliser garde des attaches de chronométrage | < 0,02 ms |
| Retenue des ressources par le tampon de commandes | `Renderer.swift:440` | 1 retain/release par ressource | **écarté** : `makeCommandBufferWithUnretainedReferences` [4] exige que caches et tampons remplacés survivent au GPU | non estimé |
| Fermetures de fin d'image et `DispatchQueue.main.async` | `Renderer.swift:922`, app 294 | 2 à 3 allocations | laissé | < 0,02 ms |
| Panneau (texte du cœur) | app `refresh`, 2 fois par seconde | pics possibles | désormais inclus dans « total draw » | — |

Déjà correct : drawable pris tard, juste avant la passe finale [5] ; triple tampon avec sémaphore [6] ; `setVertexBytes` seulement sous 4 Ko [2] ; herbe en dessin indirect ; chronométrage des passes 1 image sur 7.

Total estimé des réductions : **0,05 à 0,3 ms sur 8**. Le code Swift d'encodage, à lui seul, n'explique probablement pas la chauffe ; c'est une lecture du code, pas une mesure.

## Algorithme des changements (règle 1)

- Liaisons : un booléen local par boucle ; premier dessin = liaison complète, suivants = décalage seul. O(dessins), même ordre, mêmes arguments. Aucune autre liaison du même index ne s'intercale dans une boucle. Écarté : un cache global de l'état de l'encodeur (fragile avec `Characters`).
- Sonde : quelques lectures d'horloge par image et une structure de `Double`, sans allocation. Temps processeur du fil par `clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID)` [7].

## Attribution de la pire image

L'intervalle mesuré à l'image N couvre le travail de l'image N-1 : la sonde garde les parts de N-1 et les attache à l'intervalle (même décalage que `core/src/trial.rs`, même filtre des images cachées, démarrage < 10 s à part).

Parts : attente GPU, attente écran, cœur (`noolume_frame`, `noolume_cast`), cibles et pipelines, sol, contact et herbe (chargement), MetalFX, reste de l'encodage, total et processeur du fil, reste hors `draw`.

Lecture : total grand et processeur du fil petit = fil bloqué ou préempté ; « hors draw » grand avec total petit = cadence normale, système ou autre travail du fil principal (ou image suivante en retard à cause du GPU). Le temps GPU de l'image fautive n'est pas dans la sonde (il arrive après) : voir « pire en jeu » du cœur.

## Ce que change la prochaine capture

« CPU ms » **exclut désormais l'attente GPU** : ne pas le comparer tel quel aux 8,1-8,4 ms. L'ancienne valeur = CPU + attente GPU, tous deux au panneau. Les seuils de `perf.md` portent désormais sur la nouvelle valeur.

## État : Swift non compilé

- Fait : liaisons par décalage, état village, tableau d'herbe gardé, `find` sans tableau, sonde (`app/Sources/CpuProbe.swift`), affichée au panneau et dans le bilan.
- Relu à la main le 25/12 par un agent qui n'a pas écrit le code (types, liaisons par boucle, pipelines village, sonde sur le seul fil principal, sans allocation pendant le dessin). Aucune erreur de type trouvée ; la compilation reste seule juge.
- Corrigé à la relecture : herbe sans tampon d'état (décalage sur un index non lié, cas limite à 0 brin) ; « CPU sans attente » remplace « CPU » dans le titre, la pire image, et `cpu_nowait_ms` dans le CSV ; boutons du panneau placés avant les chiffres (hauteur non vérifiée sur appareil).
- `release/0.13` (7f27563) fusionnée sans conflit ; `main` y était déjà.
- Tests Rust passés (`core`, `core/ffi`).

### Qui lit « CPU ms »

- Passage 60 → 30 i/s et changement de palier : **ne le lisent pas** (chaleur et durée d'image seulement, `core/src/game.rs`). Inchangés.
- Bilan d'essai (`core/src/trial.rs`) : moyenne, pire image, CSV, et **verdict**. Les seuils (6/12 ms à 60 i/s, 10/20 ms à 30) sont gardés : sans l'attente GPU, le critère CPU est plus indulgent qu'avant quand le GPU est en retard (changement voulu ; GPU, i/s et images lentes jugent toujours ce retard).
- Une capture avec « CPU sans attente » est nouvelle ; « CPU » seul est ancienne. Ancien ≈ nouveau + « attente GPU » (ligne de la sonde).

### Compiler et vérifier (macOS avec Xcode)

1. Compiler et tester : workflow `engine.yml` (lancement manuel), qui fait le cœur Rust, `swift build --package-path engine --build-tests`, `swift test` avec `MTL_DEBUG_LAYER=1`, puis `xcodegen` et `xcodebuild` de l'app. `CpuProbe.swift` et `GameViewController.swift` ne sont compilés que par cette dernière étape.
2. Image identique : lancer `noolume-render build/scene.metallib <dossier> app/Generated/village.nvil app/Generated/nature.nnat` sur `release/0.13` puis sur cette branche, et comparer les PNG.
3. Validation Metal : relancer `noolume-render` avec `MTL_DEBUG_LAYER=1 MTL_SHADER_VALIDATION=1` ; aucune erreur attendue. `noolume-render` ne couvre pas forcément l'herbe triée ni le village de près : faire aussi une session depuis Xcode avec la validation activée.
4. iPhone 13 : panneau ouvert, vérifier que les boutons et les lignes « CPU (ms) » tiennent ; faire une capture de bilan à comparer (i/s, GPU, « CPU sans attente », attente GPU, processeur du fil).

## Sources ouvertes le 25/12/2026

1. https://developer.apple.com/documentation/metal/mtlrendercommandencoder/setvertexbufferoffset(_:index:)
2. https://developer.apple.com/library/archive/documentation/3DDrawing/Conceptual/MTLBestPracticesGuide/BufferBindings.html
3. https://github.com/swiftlang/swift/blob/main/docs/OptimizationTips.rst (projet Swift ; conseils sur les tableaux et le comptage de références ; la capacité gardée elle-même n'y est pas vérifiée)
4. https://developer.apple.com/documentation/metal/mtlcommandqueue/makecommandbufferwithunretainedreferences()
5. https://developer.apple.com/library/archive/documentation/3DDrawing/Conceptual/MTLBestPracticesGuide/Drawables.html
6. https://developer.apple.com/library/archive/documentation/3DDrawing/Conceptual/MTLBestPracticesGuide/TripleBuffering.html
7. https://github.com/apple-oss-distributions/Libc/blob/main/gen/clock_gettime.3
