# Offres gratuites pour étudiant en France, vérifiées le 25/12/2026
Projet : jeu iPhone, moteur Metal maison, dépôt privé, CI macOS, rendus GPU, serveur Linux ARM64.
Légende : [O] = lu sur la page officielle ; [T] = source tierce ; [NV] = non vérifié (inférence ou non testé). Aucune inscription faite.

## A. CI macOS
### 1. Azure Pipelines (offre ouverte à tous, pas étudiante)
- Montant : 1 job hébergé, 1 800 min/mois, 60 min max par job, projets privés ; aucun coefficient macOS mentionné [O]. Permanent.
- Images gratuites : macOS 26 et 15 (Intel) ; l'ARM64 est payant/preview [O]. Compiler de l'arm64 iOS depuis Intel est standard [NV ici]. Tests Metal sur VM : [NV].
- Condition : lier l'organisation Azure DevOps à un abonnement Azure ; les abonnements « student » sont listés comme acceptés [O]. Mais la doc demande de retirer le spending limit pour certains abonnements à crédit (Visual Studio) [O] ; que Azure for Students passe avec sa limite : [NV], à tester.
- Carte : non avec Azure for Students [O pour l'abonnement]. Risque : au-delà du gratuit, l'abonnement lié est facturé [O] ; sur Azure for Students il est désactivé à épuisement du crédit [O]. Ne jamais acheter de job parallèle ni passer en pay-as-you-go.
- Apport : dépôt GitHub privé utilisable comme source [NV, non relu], IPA non signée. Il faut réécrire le workflow en azure-pipelines.yml.
- https://learn.microsoft.com/en-us/azure/devops/pipelines/licensing/concurrent-jobs
- https://learn.microsoft.com/en-us/azure/devops/organizations/billing/billing-faq

### 2. Codemagic (ouvert à tous)
- 250 min/mois Mac mini M2, compte personnel, remise à zéro le 1er ; passé de 500 à 250 le 16/12/2026 [O]. 250 min Linux annoncées début 2027 [O].
- Files d'attente M2 très longues (motif officiel de la baisse) [O]. Carte : non pour le gratuit [T] ; facturation seulement si « Enable billing » est activé [O].
- https://codemagic.io/pricing/ · https://blog.codemagic.io/m2-queue-and-free-plan-changes/

### 3. GitHub Pro via GitHub Education
- Inclus privé : Free 12 $/mois, Pro 18 $/mois [O]. macOS standard 0,062 $/min, arrondi à la minute par job [O] => ~193 min (Free) contre ~290 min (Pro), soit +97. Linux x64 0,006, ARM 0,005. Stockage artefacts 1 Go (Pro). Ces montants sont partagés par tous les runners.
- Dépôts publics : runners standard gratuits [O] (exposerait le code).
- Éligibilité : 13 ans+, programme diplômant, compte personnel ; justificatif : mail scolaire et/ou carte étudiante datée, certificat de scolarité, emploi du temps, relevé [O]. Valable 2 ans puis revalidation [O].
- Carte : non [NV pour la formulation exacte]. Sans moyen de paiement, l'usage s'arrête au quota [NV, non retrouvé mot pour mot] ; budgets avec arrêt possibles pour Actions [O].
- Effet immédiat sur un quota déjà épuisé ce mois-ci : [NV].
- Codespaces Pro : 180 h cœur/mois [O], Linux seulement.
- https://docs.github.com/en/billing/concepts/product-billing/github-actions
- https://docs.github.com/en/education/about-github-education/github-education-for-students/apply-to-github-education-as-a-student

Autres : Xcode Cloud (25 h/mois mais Apple Developer Program 99 $/an requis [O]) : exclu. CircleCI macOS gratuit : [NV].

## B. GPU
- Azure for Students : PAS de GPU. Réponse Microsoft Q&A « not eligible for GPU VMs » (modérateur/communauté, juin 2026) + quotas non modifiables sur Azure for Students [O doc limites]. https://learn.microsoft.com/en-us/answers/questions/5912988/not-able-to-access-nv-gpus
- Kaggle (tous) : 30 h/semaine ou plus, remise à zéro hebdo [O] ; 2x T4, sessions 12 h, vérification téléphone [T] ; sans carte [T]. 13 ans+. https://www.kaggle.com/docs/efficient-gpu-usage
- Modal Starter (tous) : 30 $/mois de crédit [O]. Carte : sources tierces contradictoires [NV] ; au-delà de 30 $ facturation si carte enregistrée. https://modal.com/pricing
  - Modal Academics 10 000 $ : étudiants de licence/premier cycle REFUSÉS [O]. https://modal.com/academics
- Lightning AI : Studio CPU gratuit (redémarrage /4 h), sans carte [O]. « Chaque étudiant reçoit 30 crédits au départ (jusqu'à 80 h GPU) » [O, page Academia] ; la page tarifs ne les liste plus sur Free et un tiers dit supprimés le 11/12/2026 : [NV]. Pro académique -80 % = payant. https://lightning.ai/docs/platform/overview/setups/academia
- Google Colab gratuit : GPU non garanti, SSH/contrôle à distance interdit [O]. Colab Pro for Education : fermé aux nouvelles inscriptions, était réservé aux US [O]. https://research.google.com/colaboratory/faq.html
- Hugging Face ZeroGPU : 5 min/jour en gratuit, pour Spaces Gradio [O] : peu utile.
- SageMaker Studio Lab : fermé aux nouveaux [O].
- Jean Zay (GENCI) : gratuit mais seuls doctorants et stagiaires M2 parmi les étudiants, rattachés à un projet porté par un permanent/chercheur ; recherche ouverte [O]. Pas pour un jeu. https://www.edari.fr/documentation/index.php/Conditions_%C3%A9ligibilit%C3%A9
- NVIDIA Academic Grant : enseignants-chercheurs à temps plein seulement [O].

## C. Cloud / stockage
- Azure for Students : 100 $/12 mois, renouvelable chaque année d'études ; 18 ans+, temps plein, établissement délivrant des diplômes, mail de l'établissement ; sans carte ; désactivé à épuisement (pas de facture) [O]. Apport : VM CPU/stockage, et lien Azure DevOps. Une variante 13-17 ans (services limités) est dans le pack [O]. https://azure.microsoft.com/en-us/pricing/offers/ms-azr-0170p
- Oracle Always Free : A1 2 OCPU/12 Go (1 500 h OCPU/mois), 200 Go bloc, 20 Go objet, 10 To sortants ; instances inactives récupérables [O]. Carte bancaire exigée pour la plupart, non débitée sans upgrade [O]. Pas de GPU gratuit permanent ; essai 300 $/30 j. Le serveur actuel semble déjà chez Oracle (noyau « -oracle ») [NV]. https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier.htm
  - Oracle Academy : passe par un établissement membre [O] ; 300 $ étudiant [T/NV].
- AWS : jusqu'à 200 $, 6 mois, nouveaux clients, pas propre aux étudiants ; « pas de carte pour la plupart » [O]. GPU en plan gratuit : [NV]. AWS Educate : formations/labs, pas de crédits libres [T]. https://aws.amazon.com/free/free-tier-faqs/
- Google Cloud essai : 300 $/90 j, carte exigée, pas de GPU sans passer en payant (alors facturable) [O] : à éviter. Crédits éducation : demande par un enseignant/cours, France dépend de la liste de pays [O/NV]. https://cloud.google.com/free/docs/free-cloud-features
- DigitalOcean : sorti du pack, offre close le 31/07/2026 [O : changelog GitHub]. https://github.com/github-education-resources/Student-Developer-Pack-Current-Partners-FAQ/blob/main/SDP-changelog.md

## D. Autres offres du pack [O sur education.github.com/pack]
- Sentry : 50k erreurs, 1 an renouvelable : rapports de plantage iOS (utile plus tard).
- JetBrains : gratuit, usage NON commercial [O] ; pas d'outil Swift/Metal majeur : marginal.
- BrowserStack Automate Mobile 1 an : test sur vrais iPhone ; acceptation d'une IPA non signée et rendu Metal : [NV].
- Codecov, New Relic, Notion, Camber, Appwrite (6 mois), LocalStack : marginaux. Heroku 13 $/mois 24 mois : inutile ici, carte probable [NV]. Copilot Student : listé ; restrictions d'inscription en 2026 [NV].
- Unity Student (16 ans+ en UE) et Autodesk Éducation (18 ans+, supérieur ; usage non commercial [NV]) : inutiles avec un moteur maison ; Blender suffit. Aucune licence Unity/Autodesk à prendre.
- Programmes propres à son école : [NV], à demander (Mac de prêt ou Mac en salle = runner auto-hébergé, sans minutes facturées ; l'usage doit être autorisé).
