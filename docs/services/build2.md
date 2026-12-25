# Autres options gratuites pour l'IPA (25/12/2026), complément de ~/lueur/docs/services/build.md

Hors GitHub Actions et Codemagic. [V] page officielle lue (aujourd'hui, ou reprise de build.md) ; [S] source tierce ; [?] non vérifié. Aucune inscription ni CI lancée.

## Classement

| # | Service | Gratuit / mois | Machine | Carte | Risque de facture | Attente | Migration | URL |
|---|---|---|---|---|---|---|---|---|
| 1 | CircleCI Free | 30 000 crédits = 150 min [V, repris] | M4 Pro 6 c 28 Go [V, repris] | non [V, repris] | nul : jobs en échec à court de crédits [V, repris] | [?] | réécrire en `.circleci/config.yml` | https://circleci.com/pricing/ |
| 2 | Azure Pipelines | 1 800 min, 60 min/job, projet privé [V] | macOS 3 c 14 Go (Intel) [V, repris] | abonnement Azure à lier [V] ; Azure for Students sans carte, acceptation pour ce quota [?] | faible si aucun job parallèle acheté [?] | [?] | réécrire le YAML ; chaîne iOS/Metal sur cette image [?] | https://learn.microsoft.com/en-us/azure/devops/pipelines/licensing/concurrent-jobs |
| 3 | Appcircle Starter | 20 builds, 30 min max, 1 à la fois [V] | M1 6 vCPU 7 Go [V, extrait de la doc] | non [S] | [?] | [?] | workflow Appcircle + étapes script ; moyen | https://appcircle.io/pricing , https://docs.appcircle.io/infrastructure/machine-plans |
| 4 | Expo EAS Build | 15 builds iOS, 45 min max [V] | macOS (modèle [?]) | [?] | pas de dépassement facturé en Free [V] | file basse priorité, **90 min ou plus aux pics** [V] | projets natifs sans React Native acceptés (doc Expo sur GitHub) [V extrait] ; `eas.json`, config Expo minimale, build personnalisé ; IPA non signée [?] ; moyen à élevé | https://expo.dev/pricing |

Expo : un seul compte par personne sans paiement [V, https://expo.dev/terms] ; plan Free réservé aux projets hobby/étudiants/preuve de concept [V, https://expo.dev/acceptable-use].

## Ponctuel
- Buildkite : essai 30 jours avec agents Mac hébergés, sans carte [V]. Ensuite, le plan gratuit n'a pas de Mac hébergé [V]. Quota Mac pendant l'essai [?] (le tableau montre « 3 000 min M4 incluses » en vCPU, soit 500 min sur 6 vCPU ; colonne non identifiée avec certitude). https://buildkite.com/pricing/

## Seulement si le dépôt est public / open source
- Semaphore : 15 $ de crédits/mois [V], Mac 0,09 $/min (~165 min) [V], Apple Silicon 4 c 8 Go [V]. La FAQ dit que les plans gratuits et open source ne peuvent pas créer de projets privés [V] ; inscription « free plan forever » [V], sans carte [S]. https://semaphore.io/pricing , https://docs.semaphore.io/getting-started/faq
- AppVeyor : gratuit pour projets publics, 1 job, 60 min [V] ; macOS inclus dans ce plan [?] ; image macOS avec Xcode 26.3 [V]. https://www.appveyor.com/pricing/
- CircleCI Open Source : 30 000 crédits macOS pour les builds open source [V], cumul avec le Free [?]. https://circleci.com/open-source/
- MacStadium FOSS : Mac mini prêté ; projet open source d'au moins 3 mois, mises à jour régulières, sans version payante, sur candidature [V]. https://macstadium.com/company/opensource
- Buildkite open source : conditions spéciales sur demande [V].

## Écarté
- **xtool / Theos / tout SDK Apple sur Linux ou Windows** : le contrat Xcode et SDK interdit l'usage sur une machine non Apple [V, https://www.apple.com/legal/sla/docs/xcode.pdf]. Cela tranche le point resté [?] dans build.md.
- Harness : carte exigée pour Harness Cloud en Free, et domaines comme Gmail bloqués [V]. https://developer.harness.io/continuous-integration/use-harness-ci/use-harness-ci/set-up-build-infrastructure/use-harness-cloud-build-infrastructure
- Buddy : essai avec carte, plus de plan gratuit [V pour la carte, https://buddy.works/pricing].
- Appflow (Ionic) : plus vendu, arrêt fin 2027 [S].
- Déjà écartés dans build.md : Bitrise (carte), Xcode Cloud (adhésion payante), Cirrus (fermé), GitLab (pas de Mac gratuit), Blacksmith (organisations seulement), WarpBuild/Depot/Namespace (essais).

## Hors CI
Un Mac prêté ou de l'université (Xcode gratuit) : sans quota ni facture ; disponibilité et droit d'usage [?].
