# Décisions

Statut : **provisoire** = à confirmer par une preuve ou une recherche ; **acté** = en vigueur.

| # | Décision | Statut | Raison |
|---|---|---|---|
| D1 | Jeu **Noolume**, héros **Pompli**. « lueur » reste le nom du dépôt et du dossier Drive | acté (choix délégué par Valentin) | Noms doux, inventés. Aucun résultat exact vu sur l'App Store US/FR ni dans une recherche web le 24/12 ; marques non vérifiées |
| D2 | Moteur **Godot 4.8**, renderer Mobile (Metal) | provisoire, à trancher par mesure | Éditeur et scènes en texte, tourne sur le VPS arm64, léger. Pas le plus performant par principe (Unity est plus mûr sur mobile). Valider avec une scène de charge (herbe, arbres, lumières, fourrure) sur iPhone 13 avant de produire du contenu ; `core/` en Rust reste réutilisable si on change |
| D3 | Cœur en **Rust** (`core/`, sans dépendance à Godot), branché par `gdext` | provisoire | Testable sur le VPS ; `gdext` iOS est « très précoce » : à prouver par un prototype avant tout |
| D4 | IPA **non signée** via GitHub Actions macOS | acté (build) | IPA produite le 24/12 (`docs/tech/build-ios.md`) ; pas encore lancée sur appareil. Quota macOS restant estimé à 90 min, non vérifié : builds rares |
| D5 | Git pour code et petits assets ; `~/drive-lueur` pour .blend, rendus, audio brut, IPA | acté | Un dépôt git sur un montage Drive se corrompt |
| D6 | Rendus et bake sur Colab T4 (seul GPU éligible) | acté | VPS sans GPU |
| D7 | Clé OmniRoute saisie sur l'appareil, rangée dans le Trousseau iOS | acté | Jamais dans le dépôt ni le binaire |
| D8 | Le jeu fonctionne hors ligne ; l'IA sert à l'import des cours | provisoire | Batterie, fiabilité, coût |
| D9 | Prémisse : sept Grands Vents assoupis, un par région, une brise court toujours ; on les réveille | provisoire (agent parent, carte blanche) | Monde vivant dès la 1re minute, progression par ajout (`design/gdd.md` §2) |
| D10 | Les sept régions de la DA font foi, l'audio s'aligne ; aucune n'est liée à un cours ; l'oubli ne dégrade ni le pays ni la musique | provisoire (agent parent, carte blanche) | Un seul pays, complet sans cours |
| D11 | Tous les verbes dès le départ ; apprentissage activé : verrou sur les souffles et vents seulement, déplacement et exploration libres | provisoire | Le verrou ne se contourne pas par l'acrobatie, le monde reste entier |
| D12 | Première tranche : J0 corps, J1 jeu sans cours, J2 verrou (M3, M5), J3 import texte | provisoire | Le plaisir de bouger se prouve avant le reste |
| D13 | Porteurs de savoir : les **Lumis** (un Lumi) | provisoire (agent parent, carte blanche) | Doux, mignon, écho à Noolume ; marque non vérifiée |
| D14 | Écarter ou supprimer un item ou un cours ne débloque jamais : rappels demandés jamais réduits, verrou gardé une fois armé. Seul l'arrêt explicite du mode le lève | provisoire (agent parent, carte blanche) | Ferme le contournement (`design/gdd.md` §8.1) |
| D15 | Cours épuisé : rappel anticipé ; un item compte au plus une fois par 12 h | provisoire (agent parent, carte blanche) | Attente bornée, rappels toujours espacés, pas de rafale ; FSRS tient compte du temps écoulé. 12 h à régler |
| D16 | À droite : tirer vers le bas = glisser, tirer de côté = caméra horizontale ; inclinaison automatique | provisoire (agent parent, carte blanche) | La direction tranche sans seuil de vitesse ; à prouver en J0 |
| D17 | Une seule progression ; sauvegarde locale pour la première tranche, synchronisation iPhone/iPad ensuite | provisoire (agent parent, carte blanche) | Changer de mode ne perd rien ; la synchronisation ne retarde pas J0–J2 |
