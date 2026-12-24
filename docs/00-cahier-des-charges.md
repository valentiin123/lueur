# Cahier des charges — demande de Valentin (24/12/2026)

Source de vérité du *quoi*. Ne pas affaiblir une exigence sans son accord.

## Le jeu
- Jeu **iPhone**, **monde ouvert en 3D**, qualité très haute : modèles, animations, éclairage, effets, identité graphique complète et définie.
- Héros : petit animal fantastique mignon, type nounours, très bien animé.
- **Lancé directement dans le jeu** : pas d'écran d'accueil, très peu de menus et de boutons.
- Doit être un vrai bon jeu **même sans objectif d'apprentissage**. Pas un jeu éducatif enfermant, pas de quiz plaqués sur des missions.
- Son : musique agréable et mémorable, effets sonores très soignés.

## L'apprentissage
- Importer des cours en **PDF, texte ou image** ; l'IA les analyse (quelques minutes acceptées) et les intègre dans tout le jeu.
- **Toute matière** (sciences, français, etc.), utilisable par n'importe qui.
- On doit **réellement apprendre**, de façon naturelle : ça doit s'imprimer sans avoir l'impression de travailler, tout en restant visible dans le jeu.
- Concevoir à partir de la psychologie de l'apprentissage.

## Technique
- Moteur très performant, faible consommation de batterie et de ressources ; Rust si possible ou équivalent ; chercher des solutions récentes.
- Le jeu appelle le serveur **OmniRoute** de Valentin avec **sa propre clé** (fournie plus tard). La clé ne va jamais dans le dépôt ni dans l'IPA.
- Livrables de test : **IPA**.
- Compilation : Linux si possible, sinon GitHub Actions. Dépôt **privé** ; le passer public temporairement pour compiler est autorisé (de préférence non).

## Organisation
- Code et tout le projet sur **GitHub** ; fichiers lourds sur **Google Drive** (400 Go).
- GPU : **Google Colab**. Ne pas saturer le VPS (CPU, RAM, disque).
- Agents : **Claude Sonnet 5.6 uniquement**, sous-agents en parallèle, workflows dynamiques.
- Carte blanche sur la conception. Tout consigner dans des fichiers : rien ne dépend du chat.
- Travailler en autonomie, sans s'arrêter à chaque étape.
