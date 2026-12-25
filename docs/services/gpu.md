# GPU/calcul gratuits pour Blender Cycles depuis un serveur Linux ARM64 sans écran (25/12/2026)

Recherche web seulement : aucun compte, inscription, installation ni secret.
[O] = lu sur page officielle ce jour · [T] = source tierce · [NV] = non vérifié. Aucune offre n'a été testée en exécution.
La compatibilité des CLI avec ARM64 n'est vérifiée pour aucune.

## Classement

| # | Service | Quota | GPU / VRAM | Durée max | API/CLI | Carte |
|---|---|---|---|---|---|---|
|1|Modal Starter (déjà utilisé)|30 $/mois [O]|catalogue Modal (T4 et plus)|[NV]|CLI/SDK|moyen de paiement requis d'après tiers [T]|
|2|Hugging Face ZeroGPU|5 min GPU/jour, compte gratuit [O]|RTX PRO 6000 : 48 Go (moitié) ou 96 Go (coût x2) [O]|60 s par appel par défaut, réglable [O] ; max [NV]|API Gradio|aucune demandée [NV]|
|3|JANCTION Render|100 JPY = 1000 s GPU, 14 jours ; ensuite aperçus 2 min GPU/jour [O]|NVIDIA, modèle/VRAM [NV]|[NV]|HTTP, CLI `uvx janction-render`, MCP [O]|non [O]|
|4|ParalonCloud Render|10 min (RTX 4090), +60 contre un post X [O]|RTX 4090, 24 Go|[NV]|API REST [O]|non [O]|
|5|Colab gratuit (déjà utilisé)|dynamique, non publié [O]|souvent T4|12 h au plus [O]|CLI officielle google-colab-cli [O]|non|
|6|SheepIt|sans quota, file selon points [O]|GPU de bénévoles, variable|3 projets en rendu simultané [O]|pas d'API d'envoi [T] ; client en ligne de commande pour contribuer [O]|non [O]|
|7|Azure for Students|100 $/an, renouvelable [O]|CPU sûr ; GPU : quota souvent 0 [T/forums MS]|pas de session imposée [NV]|CLI `az`|non [O]|
|8|GarageFarm / Fox (essais)|25 $ une fois [O]|[NV]|[NV]|GarageFarm : client bureau + plugin [O] ; Fox : API annoncée [T]|GarageFarm non [O] ; Fox [NV]|

## Détail

### 1. Modal
- Facturation : au-delà des 30 $ [O]. Blocage [O] : Usage & Billing > **spend limit** (plafond net payé, après crédits), à mettre à 0 $ (valeur 0 acceptée : [NV]) ; et workspace budget (usage avant crédits) à 30 $.
- Des tiers indiquent que sans carte le crédit tombe à 1 $ [T].
- Conditions : rendu par lots sans interface = usage normal (CGU non relues [NV]).
- https://modal.com/pricing · https://modal.com/docs/guide/budgets

### 2. Hugging Face ZeroGPU
- Héberger un Space ZeroGPU gratuit : 2 max, e-mail vérifié, compte de plus de 30 jours [O]. Gradio obligatoire, pensé pour PyTorch [O].
- Blender headless dans un Space : signalé par le dépôt huggingface/skills [T, extrait de recherche] ; Cycles OptiX dans la fenêtre ZeroGPU [NV].
- Facturation : dépassement seulement sur crédits prépayés (PRO/Team/Enterprise) [O]. Ne rien prépayer.
- Conditions : politique de contenu interdit le minage ; interdiction explicite du rendu non trouvée [NV].
- https://huggingface.co/docs/hub/spaces-zerogpu

### 3. JANCTION Render (JasmyLab, Japon)
- Clé API sans inscription ; une clé de bienvenue par réseau tous les 30 jours [O]. Enregistrer une carte ajoute 400 JPY : **ne pas le faire**.
- Finales gratuites limitées à 1080p [O]. Fichiers effacés 24 h après dernier usage [O].
- Mineur : accord parental exigé pour acheter. Obtenir le crédit gratuit de façon déloyale = interdit [O].
- Blocage facturation : ni carte ni auto-recharge.
- https://render.janction.jp/pricing · https://render.janction.jp/terms

### 4. ParalonCloud (Neurostack SRL, Roumanie)
- Rien n'est débité après l'essai [O]. Essai unique.
- Les machines appartiennent à des tiers indépendants [O] : éviter les assets confidentiels. Service jeune.
- https://paraloncloud.com/render/blender · https://paraloncloud.com/docs/render-api · https://paraloncloud.com/terms

### 5. Colab gratuit
- Interdits sans unités payantes : SSH / bureau à distance, contournement de l'interface notebook pour une interface web, calcul distribué [O]. Donc **pas de `colab ssh`**. `colab run/exec` n'est pas cité dans la liste (tolérance [NV]).
- GPU « fortement restreint » en gratuit [O].
- https://research.google.com/colaboratory/faq.html · https://github.com/googlecolab/google-colab-cli

### 6. SheepIt
- Animations seulement, pas d'image fixe ; 2048 Mo par projet ; 4096x2160 max ; pas de script Python propre au projet [O].
- Les fichiers partent chez des bénévoles. Envoi par le site web (pas d'API [T]).
- Points : 0 point = priorité basse. Contribuer demande 8 Go de RAM, 40 Go de disque et une machine capable de lancer Blender 5.1 [O] ; ARM64 [NV], probablement non.
- Abus : comptes multiples, client trafiqué, NSFW [O].
- https://www.sheepit-renderfarm.com/index.php/faq · https://www.sheepit-renderfarm.com/termsofuse

### 7. Azure for Students
- Étudiant à temps plein ; sans carte ; crédit épuisé = abonnement désactivé sauf passage volontaire au payant [O]. Ne pas passer en pay-as-you-go.
- GPU : quota vCPU NC initialement à 0 (doc NCv3) et refus fréquents sur abonnement étudiant [T]. Utile surtout pour calculs CPU / rendu CPU.
- https://azure.microsoft.com/en-us/free/students

### 8. Essais de fermes
- GarageFarm : 25 $, sans carte [O] mais application bureau + plugin : mal adapté à ARM64 sans écran. https://garagefarm.net/pricing
- Fox Renderfarm : 25 $ [O]. https://www.foxrenderfarm.com/pricing.html
- RebusFarm (~29 $) [T] ; FXRender (15 min, CLI annoncée) [T] : à vérifier. https://fxrender.com/blog/blender-render-farm-comparison/

## Écartés
- **Kaggle** (30 h/semaine, 2x T4 16 Go, 12 h, `kaggle kernels push --accelerator`) : l'AUP interdit « activity unrelated to ML data science » et « server farming » [O] ; un membre du staff (Dustin, ~déc. 2026) écrit : « you shouldn't be using Blender or similar rendering tools on Kaggle » [O]. Risque de bannissement. https://www.kaggle.com/aup · https://www.kaggle.com/discussions/product-feedback/766456 · https://www.kaggle.com/docs/notebooks
- Lightning AI : gratuit = 1 Studio CPU (redémarrage 4 h), « Free credits : Not included » ; GPU payants. https://lightning.ai/pricing [O] (des annuaires citent encore 80 h : périmé ou contradictoire)
- SageMaker Studio Lab : fermé aux nouveaux clients [O]. https://docs.aws.amazon.com/sagemaker/latest/dg/studio-lab-availability-change.html
- Saturn Cloud : la page tarifs ne montre plus d'offre gratuite [O]. https://saturncloud.io/pricing/
- AMD Developer Cloud : 100 $, mais moyen de paiement valide exigé, débit automatique ensuite [O]. https://docs.digitalocean.com/products/amd/details/credits/
- Google Cloud : carte exigée, pas de GPU pendant l'essai [O]. Oracle : carte exigée [O].
- Northflank : sandbox 20 $/mois sans GPU mentionné [O partiel] ; carte exigée [T]. https://northflank.com/pricing
- Beam : crédit gratuit retiré en sept. 2026 [T]. Cerebrium : plus de crédit d'inscription affiché [T].
- RunPod, Vast.ai : pas de crédit gratuit [T]. Salad : « no free trial » [O]. https://salad.com/pricing/
- Thunder Compute : 20 $ étudiant ; page officielle encore en ligne [O] mais tiers : réservé aux étudiants US / fermé le 27/11/2026. Carte et éligibilité France [NV]. https://www.thundercompute.com/students
- Paperspace : GPU gratuit (M4000 8 Go) seulement d'après tiers ; état et carte [NV]. https://www.paperspace.com/pricing
- GitHub Student Pack : surtout les 100 $ Azure [O]. https://education.github.com/pack
- Deepnote : GPU non inclus en gratuit (lecture partielle) [NV]. https://deepnote.com/pricing

## Conseil d'usage
Modal pour la production (spend limit à 0 $), ZeroGPU à tester pour de gros VRAM sur des rendus courts, JANCTION/ParalonCloud pour des aperçus ou un coup de pouce ponctuel, SheepIt pour une animation finale non confidentielle.
