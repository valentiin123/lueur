# Décisions

Statut : **provisoire** = à confirmer par une preuve ou une recherche ; **acté** = en vigueur.

| # | Décision | Statut | Raison |
|---|---|---|---|
| D1 | Nom de code **Lueur** | provisoire | Le savoir est la lumière du monde |
| D2 | Moteur **Godot 4.8**, renderer Mobile (Metal) | provisoire | Éditeur et scènes en texte, animation et éclairage matures, léger ; Bevy (0.20) reste moins mûr sur mobile |
| D3 | Cœur en **Rust** (`core/`, sans dépendance à Godot), branché par `gdext` | provisoire | Testable sur le VPS ; `gdext` iOS est « très précoce » : à prouver par un prototype avant tout |
| D4 | IPA **non signée** via GitHub Actions macOS | provisoire | Chemin le plus fiable ; dépôt privé ≈ 190 min macOS/mois sur le plan gratuit, donc builds rares et cache |
| D5 | Git pour code et petits assets ; `~/drive-lueur` pour .blend, rendus, audio brut, IPA | acté | Un dépôt git sur un montage Drive se corrompt |
| D6 | Rendus et bake sur Colab T4 (seul GPU éligible) | acté | VPS sans GPU |
| D7 | Clé OmniRoute saisie sur l'appareil, rangée dans le Trousseau iOS | acté | Jamais dans le dépôt ni le binaire |
| D8 | Le jeu fonctionne hors ligne ; l'IA sert à l'import des cours | provisoire | Batterie, fiabilité, coût |
