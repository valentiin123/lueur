# Autres GPU gratuits pour Blender Cycles (complément de gpu.md), 25/12/2026

Recherche web seulement, aucun compte ni installation. [O] = lu sur page officielle ce jour ; [T] = tiers ; [NV] = non vérifié.
Aucune offre testée ; CLI sur ARM64 non vérifiée.

## Conclusion
Aucun nouveau service ne remplit tous les critères de façon vérifiée. Trois pistes douteuses, le reste écarté.

## Pistes à confirmer (dans l'ordre)

### 1. Lightning AI
- Quota : contradictoire. Tableau tarifs, plan Free : « Free credits : Not included » [O]. Doc étudiants : « All verified users get free credits », 80 h [O, probablement périmée]. Tiers (26/10) : 5 crédits à l'inscription + 25 avec carte (1 crédit = 1 $) [T]. Mensuel : [NV].
- GPU : T4, L4, L40S, RTX Pro 6000, A100 dans les crédits [T].
- Pilotage : SSH au tableau tarifs [O, valeur pour Free NV] ; API/CLI [NV].
- Carte : pas pour s'inscrire [O] ; téléphone demandé [O].
- Facturation : recharge automatique des crédits dans le tableau [O] : ne pas l'activer, ne pas ajouter de carte.
- Conditions : lecture partielle, aucune clause sur le rendu trouvée [NV].
- https://lightning.ai/pricing · https://lightning.ai/docs/platform/overview/setups/academia/students · https://lightning.ai/legal/terms-and-conditions

### 2. Paperspace (DigitalOcean), notebooks gratuits
- Quota : machine « Free GPU » M4000 sur plan à 0 $, sans échéance ; coupure auto 6 h ou 12 h selon source [T].
- GPU : M4000 8 Go [O pour le modèle, VRAM T].
- Pilotage : CLI/API Gradient dépréciées [T] ; usage notebook web, mal adapté à un agent.
- Carte : exigée selon aifree.dev [T], à considérer comme bloquant tant que non démenti.
- Facturation : risque si carte (stockage au-delà du quota 0,29 $/Go, machines payantes) [O].
- Conditions : AUP DigitalOcean interdit le minage et la consommation disproportionnée ; rien sur le rendu vu [O, lecture partielle].
- Disponibilité pour nouveaux comptes [NV] (DigitalOcean les oriente ailleurs [T]).
- https://www.paperspace.com/pricing · https://www.digitalocean.com/legal/acceptable-use-policy

### 3. Hyperstack (essai unique)
- « Jusqu'à 200 $ » après vérification, non récurrent [T]. Aucune page officielle de l'offre trouvée (404).
- GPU : L40, A100, H100 [T] ; API : oui selon tiers [T] ; carte et solde prépayé [NV].
- Conditions (13/01/2026) : lecture partielle, rien sur le rendu vu [NV].
- https://www.hyperstack.cloud/terms-and-conditions

## Écartés
- **marimo molab** : le plus tentant (RTX Pro 6000 96 Go gratuite, sessions 12 h, agent branchable via marimo pair [O]), mais GPU réservé aux universitaires vérifiés et au cas par cas [O] ; les règles disent que les notebooks utilisés pour des **tâches non interactives** peuvent être coupés sans préavis, SSH interdit [O]. Rendu lancé par agent = non conforme. Coupures GPU après 15-45 min signalées (issue 11058). https://marimo.io/pages/molab/restrictions · https://docs.marimo.io/guides/molab/
- **Sceneplane** : 30 min/mois sans carte, MCP/clé API [O], mais rendu Cycles sur **CPU** seulement, 1024 px, 128 samples, non commercial [O]. Pas du GPU. https://sceneplane.online/pricing
- **Camber** : plans Free et Student = 0 h GPU [O] (les annuaires annonçant 5 h sont périmés). https://docs.cambercloud.com/docs/plans-pricing
- **Northflank** : GPU débloqué par un achat de 50 $ minimum [O]. https://northflank.com/docs/v1/application/billing/credits
- **Saturn Cloud** : le plan gratuit ne sert qu'à découvrir, ressources en Pro avec carte [O]. https://saturncloud.io/plans/hosted/
- **Civo** : 250 $ un mois, carte obligatoire et débitée ensuite [O]. https://www.civo.com/docs/faq
- **Beam** : crédits liés au plan à 20 $/mois [O]. https://docs.beam.cloud/v2/resources/pricing-and-billing
- **Cerebrium** : aucun crédit gratuit affiché [O], Hobby = 0 $ + calcul facturé [T]. https://cerebrium.ai/pricing
- **Thunder Compute** : page étudiants en 404 [O], close le 27/11/2026 et réservée aux universités US [T].
- **Koyeb** : pas de plan gratuit pour nouveaux [T] ; crédits startups seulement. https://www.koyeb.com/pricing
- **Baseten** : crédits d'essai de montant non publié, parrainage réservé aux e-mails professionnels [O] ; plateforme d'inférence.
- **Deepnote** : gratuit = machines CPU 5 Go / 2 vCPU [O]. https://deepnote.com/pricing
- **Salad** : pas d'essai (déjà dans gpu.md).
- **Nebius** : subventions sur dossier pour recherche (master/doctorat/chercheurs) [O] ; pas une offre libre. https://nebius.com/nebius-research-grants
- **Jarvislabs** : programme universitaire payé par l'établissement [O].
- **ModelScope** : 36 h A10 24 Go une seule fois, liaison compte Alibaba Cloud avec identité réelle [T].
