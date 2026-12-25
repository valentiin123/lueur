# Compiler Lueur gratuitement et trouver des machines (recherche du 25/12/2026)

Aucune inscription, aucune CI lancée, rien modifié dans le dépôt. [V] = lu sur la page officielle ce jour ; [S] = source secondaire ; [?] = non vérifié (souvenir ou déduction).

**Constat à 18 h 13 UTC** : le dépôt était PUBLIC, avec un run `engine` en cours (51826165017, lancé par un autre travail). Vérifier qu'il repasse en privé ensuite.

## 1. Consommation mesurée (API Actions, 24-25/12)

| Job | Lancements | Minutes réelles | Médiane réussie |
|---|---|---|---|
| engine / macos-26 | 75 | 593 | 6,9 (22 à 30 avec simulateur) |
| engine / ubuntu (cuisson) | 56 | 255 (292 arrondies) | 0,3 (cache) ; max 28 |
| ios-unsigned-ipa (Godot) / macos-26 | 7 | 13 (17) | 2,2 |

- macOS : environ 649 min arrondies, soit environ 40 $ au tarif privé ; Linux environ 1,75 $.
- 256 min macOS sur 593 (43 %) sont des runs en échec.
- Étapes macOS (cumul) : Rust core 188 min, Simulator 133, Render tests 83, cuisson du village 78 (déjà déplacée sur Linux), shaders 38.
- Run réussi typique avec simulateur : Simulator 10-13 min, Rust core 3-10, rendu 3-5, IPA environ 1.

### Quota privé [V]
- Free 12 $/mois, Pro (étudiant) 18 $/mois ; macOS 0,062 $/min, Linux x64 2 cœurs 0,006, Linux ARM 0,005. Soit environ 193 min macOS (Free) ou 290 (Pro). Bloqué sans moyen de paiement : aucune facture possible.
- https://docs.github.com/en/billing/reference/product-usage-included
- https://docs.github.com/en/billing/reference/actions-runner-pricing
- https://docs.github.com/en/billing/concepts/product-billing/github-actions

### Réductions (gains estimés [?], sauf mesures ci-dessus)
| Action | Gain par run | Travail |
|---|---|---|
| `simulator` à false par défaut (et `no-simulator` dans `scripts/ci.py`) | 10-13 min sur 25 | 2 lignes |
| Cache cargo dans `engine.yml` (absent ; seul `ios.yml` en a un) | 2-8 min | petit |
| Mode « IPA seule » : cible iOS seulement, pas de tests ni simulateur | run d'environ 5 min au lieu de 25 | moyen |
| `cargo test` du cœur (et test du village cuit) sur le job Linux | 2-5 min | petit |
| Échouer tôt sur Linux avant de démarrer le Mac | une bonne part des 43 % | petit |
| Cuisson : garder sur Linux, caches existants | déjà fait | - |

Avec Pro : run complet 25 min = 1,55 $ (environ 11/mois) ; sans simulateur, environ 12 min (environ 24/mois) ; IPA seule environ 5 min (environ 58/mois ; Free : 38).
En privé le runner Linux n'a que 2 cœurs / 8 Go (public : 4 / 16) [V]. La cuisson du village a été vérifiée sous 7 Go et 2 CPU (pic 5,1 Go, 1 109 s ; `docs/tech/optim-cuisson.md`), pas sur ce runner précis.
Stockage d'artefacts inclus : 500 Mo (Free) / 1 Go (Pro) [V] ; garder la rétention courte.

## 2. Compiler l'IPA

| Service | Gratuit | Machine macOS | Carte | Risque de facture | Migration | URL |
|---|---|---|---|---|---|---|
| GitHub Pro via Education | 18 $ = ~290 min macOS | M1 3 cœurs 7 Go [V] | non [?] | nul sans paiement [V] | nulle | https://education.github.com/students |
| Azure Pipelines | 1 800 min/mois, 60 min par job, privé [V] | macOS-26 « Mac Pro » 3 cœurs 14 Go (donc Intel ; préversion ARM en pause) [V] | abonnement Azure requis [V] ; Azure for Students sans carte [V], son acceptation ici [?] | faible si aucun job parallèle acheté | YAML à réécrire ; rendu Metal probablement impossible [?] | https://learn.microsoft.com/en-us/azure/devops/pipelines/licensing/concurrent-jobs |
| Codemagic (compte personnel) | 250 min M2/mois [V] | M2 | non [S] https://freetier.wiki/tools/codemagic/ | nul tant que la facturation n'est pas activée [V/S] | `codemagic.yaml`, faible à moyen | https://docs.codemagic.io/billing/pricing/ |
| CircleCI Free | 30 000 crédits ; M4 Pro 200/min = 150 min [V] | M4 Pro 6 cœurs 28 Go [V] | non [V] | nul : les jobs échouent à court de crédits [V] | config à réécrire, moyen | https://circleci.com/pricing/ |
| Appcircle Starter | 20 builds/mois, 30 min max [V] | [?] | [?] | [?] | moyen ; 30 min trop court pour le run complet | https://appcircle.io/pricing |
| Semaphore | 15 $ de crédits/mois [V] ; Mac 0,09 $/min (~165 min) | [?] | [?] | [?] | moyen | https://semaphore.io/pricing |
| Bitrise Hobby | 500 min/mois (FAQ) [V] ; le tableau de la page est ambigu | M2 Pro 4 cœurs 6 Go [V, à confirmer] | **oui, vérification** [V] | paiement à l'usage désactivé par défaut | moyen. Écarté (carte) | https://bitrise.io/pricing |
| Xcode Cloud | 25 h/mois [V] | Apple | adhésion Apple Developer payante (99 $/an [?]) [V pour l'adhésion] | payant | écarté ; exemption refusée aux particuliers [V] | https://developer.apple.com/xcode-cloud/get-started/ |
| Cirrus CI | fermé depuis le 1/06/2026 [V] | - | - | - | écarté | https://cirruslabs.org/ |
| GitLab | 400 min Free [V] ; runners macOS réservés Premium/Ultimate/OSS [V] ; Education = établissements (50 000 min) [V] | - | non [V] | - | écarté pour macOS | https://docs.gitlab.com/ci/runners/hosted_runners/macos/ |
| Blacksmith | 3 000 min/mois (base de calcul [?]), Mac M4 0,08 $/min [V] | M4 6 vCPU 24 Go | non [V] | [?] | **organisations GitHub seulement** [V] : transférer le dépôt dans une organisation | https://docs.blacksmith.sh/introduction/quickstart |
| WarpBuild | quota d'essai, montant [?] | M4/M5 6 vCPU, 0,08 $/min [V] | non à l'inscription [V] | bloqué ensuite jusqu'à ajout de paiement [V] | `runs-on` | https://www.warpbuild.com/pricing |
| Depot, Namespace | essais 7 / 30 jours [V] | - | [?] | - | pas durable | https://depot.dev/pricing , https://namespace.so/pricing |
| Ubicloud | 1 250 min | Linux seulement | **oui** [V] | oui | écarté | https://www.ubicloud.com/docs/about/pricing |

Remarques : le GPU Metal des VM Codemagic/CircleCI/Azure n'est pas vérifié : les tests de rendu peuvent échouer ailleurs que sur GitHub. `make_app_assets.py` a besoin des images rendues par `noolume-render` (GPU) : pour un build sans GPU, il faudrait mettre en cache ou fournir ces images. Cumuler GitHub (rendu) et un second service (IPA) est possible.

### Runner auto-hébergé sur un Mac
Aucun Mac connu dans le dépôt (`docs/tech/moteur-metal.md` parle d'un Mac « loué ou prêté »). S'il en a un (Apple Silicon, Xcode 26) : illimité, dépôt privé, vrai GPU Metal. La redevance de 0,002 $/min annoncée pour 2026 a été reportée [V] (https://github.blog/changelog/2025-12-16-coming-soon-simpler-pricing-and-a-better-experience-for-github-actions/). Travail : installer le runner, changer `runs-on`. Ne pas l'utiliser sur un dépôt public.

### Compilation croisée sur Linux : xtool
- https://github.com/xtool-org/xtool ; AppImage par architecture [V] ; gratuit, sans carte.
- Demande Swift 6.4 et `Xcode.xip` téléchargé avec un identifiant Apple (gratuit) [V].
- Metal sous Linux : PR 471 fusionnée (outils Metal Windows sous Wine, testée sur ARM64 avec Hangover) [V] https://github.com/xtool-org/xtool/pull/471. Actool émulé : PR 531 fusionnée [V]. Présence dans la version stable 1.26.0 [?] ; les projets Xcode sont pris en charge par la bêta 2.0 [V].
- Obstacles : `LaunchScreen.storyboard` (ibtool ; remplacer par `UILaunchScreen`) [?], bibliothèque Rust à lier, catalogue d'assets, shaders, bogue ouvert bêta 5 avec paquets Swift locaux (#563). Aucun test de rendu possible.
- Licence : l'accord Xcode/SDK d'Apple restreint l'usage au matériel Apple [?] (à lire avant).
- Disque : plusieurs dizaines de Go [?] ; VPS à 42 Go libres. Travail élevé, essai expérimental seulement.

## 3. Machines pour les calculs CPU (village)

| Offre | Gratuit | Machine | Carte | Risque | Migration | URL |
|---|---|---|---|---|---|---|
| Actions Linux (actuel) | public illimité ; privé 2 000 min Free / 3 000 Pro en équivalent 2 cœurs [V] | 4 c/16 Go public, 2 c/8 Go privé [V] | non | bloqué sans paiement | nulle | https://docs.github.com/en/actions/reference/runners/github-hosted-runners |
| Codespaces | 120 h-cœur (Free), 180 (Pro) = 45 h en 4 cœurs [V] | 2 à 32 cœurs annoncés ; tailles offertes au compte [?] ; 4 c/16 Go [?] | non | bloqué sans moyen de paiement [V] ; arrêter le codespace | faible (`gh codespace ssh`) ; stockage 15/20 Go | https://docs.github.com/en/billing/concepts/product-billing/github-codespaces |
| Kaggle CPU | sessions 12 h [S] | 4 c / 30 Go [S] ; page officielle illisible sans navigateur | non [?] ; téléphone pour Internet [?] | nul | script + `kaggle kernels push` [V] ; faible à moyen | https://www.kaggle.com/docs/notebooks |
| Lightning AI | 1 Studio CPU gratuit, redémarrage toutes les 4 h, sans carte, téléphone demandé [V] | 16 Go [V] ; 4 cœurs [?] | non [V] | nul sans achat | SSH [?], faible | https://lightning.ai/pricing |
| Colab CPU (déjà en place) | dynamique, 12 h max [V] | ~2 vCPU / 12 Go [?] : pas plus rapide | non | nul ; en gratuit, l'usage hors notebook est non prioritaire et peut être coupé [V] | nulle | https://research.google.com/colaboratory/faq.html |
| Azure for Students | 100 $ sur 12 mois [V] | VM au choix (ex. 8 cœurs, quotas [?]) | non [V] | crédit épuisé = arrêt [?] ; éteindre (désallouer) la VM | moyen (SSH) | https://azure.microsoft.com/en-us/free/students |
| Cloud Shell | 50 h/semaine [V] | petite [?] | non [?] | nul | peu utile | https://cloud.google.com/shell/docs/quotas-limits |
| Oracle Always Free | **2 OCPU / 12 Go** au total [V] | ARM | oui à l'inscription [?] | instances inactives reprises [V] | n'apporte rien de plus au VPS | https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm |

À vérifier : le VPS actuel est chez Oracle (noyau) avec 4 cœurs ARM ; si le compte est en Always Free, la limite officielle est désormais 2 OCPU : contrôler la facturation dans la console [?].

## 4. Classement et recommandation
1. Demander GitHub Education (Pro) puis réduire les minutes : simulateur sur demande, cache cargo, mode IPA seule. Le dépôt peut rester privé pour environ 24 runs de test ou 58 IPA par mois (estimation).
2. Appoint si le quota ne suffit pas : Codemagic (250 min) ou CircleCI (150 min) pour l'IPA ; Azure Pipelines (1 800 min) à prouver : le plus gros volume, mais Intel et conditions d'accès incertaines.
3. Village : Actions Linux ; hors CI, Kaggle CPU (4 c/30 Go, [S]) ou Codespaces 4 cœurs pour décharger le VPS.
4. Mac personnel en runner auto-hébergé s'il existe : meilleure option de toutes.
5. xtool : curiosité à essayer plus tard, pas un plan principal.

Quota GitHub : remise à zéro mensuelle ; jusque-là (début janvier [?]) la règle actuelle reste nécessaire ou un service d'appoint.
