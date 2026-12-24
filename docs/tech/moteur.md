# Moteur : peut-on tenir un grand monde détaillé sur iPhone 13 ?

Recherche du 24/12/2026. Pages ouvertes ce jour, URL citées. « Estimation » = jugement non mesuré. Une seule mesure sur appareil, ci-dessous ; le reste n'est pas mesuré.

## Verdict
**Garder Godot 4.8 Mobile, sous condition d'une preuve.** Il faut écrire nous-mêmes la couche « monde ouvert » (streaming, lointain, végétation GPU). Repli si la preuve échoue : **rendu maison en Rust sur wgpu**. D2 reste « provisoire ». La mesure sur iPhone 13 ne change pas ce choix : elle lève un doute (Godot et Rust tournent correctement sur l'appareil), pas le principal (le monde en streaming).

## Mesure sur iPhone 13 (24/12)
Captures de Valentin : scène de charge, IPA 0.2.0, Godot 4.8 Mobile/Metal, palier **Max** (3D native 2532×1170 ; MSAA 4×, ombres 4 splits 4096 jusqu'à 50 m d'après `game/main.gd` au commit `3583725`).

| Mesure | Valeur |
|---|---|
| FPS moyen / 1 % bas | 59,6 / 48 |
| Pire image | **153,4 ms**, cause inconnue |
| GPU / CPU | 13,9–14,4 ms / 1,2–1,5 ms |
| Appels de dessin / triangles | 68 / 398 000 |
| Mémoire / chaleur | 940 Mo / nominale |
| Durée | interrompu à 3 min 24 sur 10 |

L'extension Rust se charge sur l'appareil.

**Ce qu'on en tire**
- Pas de verdict au sens de `perf.md` : seul le palier Réf en donne un, et l'essai est interrompu. La chauffe longue et la batterie restent inconnues.
- Le CPU n'est pas la limite **à cette charge** (68 appels, rien ne se charge en jeu). Cela ne dit rien du streaming.
- Au réglage le plus lourd, le GPU tient à peu près 60 i/s. À Réf (3D 0,70, MSAA 2×) il devrait avoir de la marge : estimation, à mesurer. Les millisecondes GPU ne s'extrapolent pas en règle de trois (fréquence variable ; non vérifié).
- La pire image dépasse le seuil d'échec de `perf.md` (100 ms). Hypothèse non vérifiée : l'interruption elle-même, car `meter.gd` continue de compter quand l'app perd le focus. Le tableau par minute ou le CSV dirait à quelle minute elle tombe.
- 940 Mo pour une scène pauvre (au-dessus des 700 Mo suivis par `perf.md`, à un palier plus lourd) : la mémoire est à surveiller dès maintenant. La part des tampons en 3D native n'est pas mesurée.

À dire à Valentin : « immense + très détaillé + 60 i/s + peu de batterie » ne s'obtient avec aucun moteur sans compromis. Le détail se concentre près du joueur, le lointain est simplifié, l'image 3D est calculée sous la résolution de l'écran.

Valentin juge le niveau de détail **très insuffisant**, et la scène est visuellement pauvre : géométrie et textures procédurales. C'est d'abord un manque de **contenu** et de travail de rendu (estimation). Les FPS obtenus ne valent donc pas réussite : ils sont mesurés sur une image qu'il refuse.

## Ce que permet l'A15 (iPhone 13, 4 Go)
Puce : famille Metal Apple8 sur iOS. Mesh shaders (Apple7+), command buffers indirects et MetalFX temporel (Apple7+) oui ; arguments de *mesh draw* indirects seulement Apple9+ ([tables Apple](https://developer.apple.com/metal/Metal-Feature-Set-Tables.pdf)). iOS tue l'app sous pression mémoire, sans seuil publié ([doc Unity](https://docs.unity.com/en-us/engine/6000.7/manual/platform-specific/iphone/ios-developing/performance/mobile-optimize-ios)).

Repère réel : Infinity Nikki (Unreal 5) recommande **6 Go et iPhone 12 Pro** dès son préréglage « équilibré » ([éditeur](https://infinitynikki.infoldgames.com/en/news/670)).

**Atteignable (estimation)**
- Monde de plusieurs km², chargé par tuiles, sans écran de chargement ; horizon en maillages simplifiés et imposteurs.
- Herbe et arbres denses près du joueur, triés par le GPU ; vent, fourrure du héros.
- Une lumière solaire avec ombres courtes, éclairage lointain précalculé, brouillard, eau stylisée-réaliste, particules, bloom.
- 60 i/s avec 3D à environ 0,65–0,75 et un repli Éco à 30 i/s. Mémoire visée ≤ 1,5 Go.

**Pas atteignable, ou à ne pas promettre**
- Nanite, Lumen, illumination globale dynamique, ray tracing de qualité, nuages et brouillard volumétriques en pleine résolution.
- Détail « AAA console » partout jusqu'à l'horizon.
- 60 i/s tenus **et** peu de batterie avec tous les effets au maximum. Le seuil de batterie de `perf.md` (≤ 12 % en 30 min) est le plus menacé.

## Godot 4.8 Mobile
**Acquis**
- Streaming des **textures** (mip), nouveau en 4.8, y compris Mobile ([notes 4.8](https://godotengine.org/releases/4.8/)).
- LOD automatique à l'import ([doc](https://docs.godotengine.org/en/4.8/tutorials/3d/mesh_lod.html)), HLOD manuel par plages de visibilité ([doc](https://docs.godotengine.org/en/4.8/tutorials/3d/visibility_ranges.html)).
- `MultiMesh` indirect : le GPU peut fixer le nombre d'instances ([API](https://github.com/godotengine/godot/blob/4.8-stable/doc/classes/RenderingServer.xml), [rendu Mobile](https://github.com/godotengine/godot/blob/4.8-stable/servers/rendering/renderer_rd/forward_mobile/render_forward_mobile.cpp)). Un tri GPU de la végétation est donc faisable en compute, à écrire.

**Manques**
- Pas de streaming de monde intégré ni de partition ([proposition ouverte](https://github.com/godotengine/godot-proposals/issues/11728)), pas de streaming de maillages ([ouverte](https://github.com/godotengine/godot-proposals/issues/6109)).
- Occlusion calculée **sur CPU** (Embree), occludeurs précalculés ; `MultiMesh` ignoré par le bake ([doc](https://docs.godotengine.org/en/4.8/tutorials/3d/occlusion_culling.html)). Pour un terrain généré : `ArrayOccluder3D` par script.
- `MultiMesh` : ni tri ni LOD par instance ; tout le lot a le même ([doc](https://docs.godotengine.org/en/4.8/tutorials/3d/mesh_lod.html)). Donc découper en tuiles.
- Pas de rendu GPU-driven général (le [design de reduz](https://gist.github.com/reduz/c5769d0e705d8ab7ac187d63be0099b5) est un projet, pas vu livré).
- Mobile : ni SSAO, ni SSR, ni brouillard volumétrique, ni SDFGI, ni TAA ; 8 omni et 8 spots par maillage ([comparatif](https://docs.godotengine.org/en/4.8/tutorials/rendering/renderers.html)).
- **MetalFX temporel et FSR refusés en Mobile** (repli bilinéaire) ; seul MetalFX **spatial** reste ([code 4.8](https://github.com/godotengine/godot/blob/4.8-stable/servers/rendering/renderer_viewport.cpp)). C'est le manque le plus coûteux pour l'image.
- Terrain : extension [Terrain3D](https://github.com/TokisanGames/Terrain3D) (jusqu'à 65 km de côté, LOD, végétation ; [v1.1 pour Godot 4.8](https://github.com/TokisanGames/Terrain3D/releases/)). iOS « signalé fonctionnel » par ses auteurs, support Metal complet incertain ([plateformes](https://terrain3d.readthedocs.io/en/latest/docs/platforms.html)) ; non essayé par nous.

**Jeux réels** : aucun monde ouvert mobile Godot d'envergure et vérifiable trouvé. C'est le principal risque.

## Les autres

| Option | Jeux mobiles en monde ouvert | Verdict pour nous |
|---|---|---|
| Unity 6 | [Genshin Impact](https://en.wikipedia.org/wiki/Genshin_Impact) | Le plus éprouvé ; bloqué par l'outillage |
| Unreal | [Wuthering Waves](https://en.wikipedia.org/wiki/Wuthering_Waves) (UE4), [Infinity Nikki](https://en.wikipedia.org/wiki/Infinity_Nikki) (UE5), [Oceanhorn 2](https://en.wikipedia.org/wiki/Oceanhorn_2:_Knights_of_the_Lost_Realm) (UE4) | Impossible avec nos machines |
| Bevy | aucun trouvé | Repli possible, pas premier choix |
| Maison (Metal) | [Sky](https://developer.apple.com/news/?id=zm47it7t), moteur Metal sur mesure | Plafond le plus haut, coût le plus haut |

Le moteur des jeux Unity/Unreal cités est celui d'équipes professionnelles, avec contenu considérable ; il ne garantit rien pour nous.

**Unity 6**
- Atouts : GPU Resident Drawer (Forward+, compute, hors OpenGL ES, [doc](https://docs.unity3d.com/6000.0/Documentation/Manual/urp/gpu-resident-drawer.html)) et occlusion GPU ([doc](https://docs.unity3d.com/6000.0/Documentation/Manual/urp/gpu-culling.html)).
- Éditeur Linux **x86_64 seulement**, pas de Linux arm64 ([prérequis](https://docs.unity.com/en-us/engine/6000.7/manual/get-started/install-and-upgrade/getting-started-installing-unity/system-requirements)). Sur le VPS : pas d'édition ni d'essai.
- En CI : projet Xcode puis compilation sur Mac ([GameCI](https://game.ci/docs/github/deployment/ios)). Personal gratuit sous 200 000 $ ([Unity](https://unity.com/products/unity-personal)), écran de démarrage désactivable en Unity 6 ([support](https://support.unity.com/hc/en-us/articles/212165803-How-do-I-remove-the-Splash-Screen-from-my-build)).
- Licence en CI : l'activation en ligne de commande ne vaut pas pour Personal ([manuel](https://docs.unity3d.com/6/Documentation/Manual/ManagingYourUnityLicense.html)) ; GameCI contourne avec un fichier `.ulf` créé par Unity Hub ([guide](https://game.ci/docs/github/activation)), fragile. L'image officielle exige un serveur de licences ([Unity](https://discussions.unity.com/t/build-unity-projects-in-docker-with-the-new-unity-editor-base-image-beta-now-available/1742375)).
- **Redevient le bon choix si** on dispose d'une machine x86_64 avec GPU et d'un humain pour la licence.

**Unreal 5**
- Sur mobile : **ni Nanite, ni Lumen, ni Virtual Shadow Maps, ni nuages volumétriques** ([référence officielle](https://dev.epicgames.com/documentation/unreal-engine/rendering-features-reference?lang=en-US)).
- Linux : x86_64 seulement pris en charge ([Epic](https://dev.epicgames.com/documentation/unreal-engine/linux-development-requirements-for-unreal-engine)). iOS demande un Mac avec Xcode ([Epic](https://dev.epicgames.com/documentation/unreal-engine/ios-ipados-tvos-quick-start-guide-for-unreal-engine?lang=en-US)).
- 32 Go de RAM conseillés ([Epic](https://dev.epicgames.com/documentation/unreal-engine/hardware-and-software-specifications-for-unreal-engine)) contre 7 Go et 14 Go de disque sur le runner macOS arm64 ([GitHub](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)). Écarté.

**Bevy** ([0.20](https://bevy.org/news/bevy-0-20/))
- Rust, iOS pris en charge ([guide communautaire](https://bevy-cheatbook.github.io/platforms.html)), pas d'éditeur, ruptures d'API entre versions ([migration](https://bevy.org/learn/migration-guides/0-18-to-0-19/)).
- Sa géométrie virtuelle (meshlets) exige des atomiques 64 bits sur texture ([Bevy](https://docs.rs/bevy/latest/bevy/pbr/experimental/meshlet/struct.MeshletPlugin.html)), que wgpu n'offre sur Metal qu'à partir d'Apple9 hors Mac ([wgpu](https://docs.rs/wgpu/latest/wgpu/struct.Features.html)) : **pas sur iPhone 13**.

**Moteur maison (Metal, Rust ou Swift)**
- Contrôle total : rendu par tuiles, GPU-driven, upscaling temporel. Mais tout est à écrire (assets, animation, audio, interface, physique, outils).
- Metal direct (Swift ou Rust) : aucun rendu vérifiable sur le VPS ni sur Colab ; chaque essai passe par la CI puis l'iPhone de Valentin.
- Rust + **wgpu** : même code en Metal sur iOS et en Vulkan ailleurs ([wgpu](https://github.com/gfx-rs/wgpu)). Rendu vérifiable sur T4 (estimation : Vulkan sur Colab à prouver ; les performances n'y disent rien de l'A15).

## Techniques retenues (quel que soit le moteur)
1. Tuiles en anneaux autour du joueur, chargées en arrière-plan avec budget par image ; précharge dans le sens du mouvement.
2. Trois distances : proche détaillé, moyen en LOD/HLOD fusionnés, lointain en silhouettes et imposteurs.
3. Végétation : tuiles `MultiMesh`, puis tri et densité en compute si le CPU ou les sommets saturent.
4. Éclairage précalculé sur Colab (couleur de sommet, textures d'occlusion, sondes) ; une seule ombre dynamique, courte.
5. Textures ASTC + streaming mip ; atlas et peu de matériaux.
6. Limiter la transparence et l'alpha-test (coûteux sur GPU par tuiles) : herbe en géométrie, fourrure réservée au héros.
7. 3D à échelle réduite + MetalFX spatial ; antialiasing MSAA 2× à mesurer.
8. Qualité qui baisse selon l'état thermique iOS.

## Coût d'un changement
- Gardé dans tous les cas : `core/` Rust, modèles glTF, sons, design.
- Vers wgpu maison : perdus scènes, scripts, shaders Godot, `bridge/` ; à réécrire le rendu, l'import, l'animation, l'audio, l'interface, le tactile, la physique. Très lourd, et il croît avec chaque contenu produit sous Godot : **décider avant la production du monde**.
- Vers Unity : même perte, gameplay en C#, Rust en bibliothèque native, plus une machine x86_64 et la licence.
- Minutes macOS : 1 min 55 à 2 min 30 par build réussi (`build-ios.md`). Les runners standards sont gratuits en dépôt public ([GitHub](https://docs.github.com/en/billing/concepts/product-billing/github-actions)) ; le cahier autorise le public temporaire après contrôle de l'historique.

## La mesure qui confirme (ou renverse)
Une **tranche de monde** dans Godot, installée sur l'iPhone 13 :
- 2 × 2 km en streaming, caméra automatique rapide qui traverse les tuiles ;
- détail proche au niveau visé avec de **vrais assets** (roches, arbres, herbe, textures), tri d'occlusion actif ;
- paliers de 0,5, 1 puis 1,5 M de triangles par image ; MetalFX spatial comparé au natif ;
- essai de 30 min sans interruption, dans les conditions de `perf.md`, au palier Réf d'abord ;
- journal de chaque image > 33,4 ms (instant, tuile chargée) pour expliquer les pics.

**Godot confirmé** si, au palier que Valentin juge assez détaillé : seuils de `perf.md` tenus (≥ 59 i/s par minute, GPU ≤ 10 ms), aucune image > 33,4 ms au passage des tuiles, mémoire ≤ 1,5 Go, batterie ≤ 12 %. Les deux derniers chiffres sont des cibles, à relever dans le bilan.

**Sinon**, isoler la cause (« Bilan »). Si la limite vient du moteur (CPU de rendu, à-coups de streaming, image trop molle sans temporel), porter **la même tranche** en Rust + wgpu et comparer sur le même téléphone. Si la limite est le GPU (surdessin, shaders, chauffe), changer de moteur n'aidera guère : réduire le contenu ou passer à 30 i/s.

Il faut aussi un jugement visuel de Valentin sur captures : des FPS réussis avec un rendu qu'il trouve pauvre valent un échec.
