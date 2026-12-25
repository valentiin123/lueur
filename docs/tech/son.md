# Son : première tranche (branche feat/son, 25/12/2026)

**Rien n'a été écouté** (l'agent ne peut pas juger à l'oreille). **Swift non compilé, rien mesuré sur iPhone.**

## Contenu
| Lot | Fichiers | Origine |
|---|---|---|
| Thème du village, 96 s, 4 couches (`bed`, `harmony`, `melody`, `pulse`) | 4 | nos notes et notre synthèse (`scripts/audio/compose.py`) |
| Ambiances en boucle de 18 s : vent, ruisseau, feu, grillons | 4 | ElevenLabs `eleven_text_to_sound_v3` |
| Pas (herbe, pierre, bois, sable, eau) × 5 | 25 | idem |
| Éclaboussure 3, porte 2 + 2, chouette 2, grenouille 2, oiseau 1 | 12 | idem |
| Voix sans mots du héros : surprise 2, contentement 2 | 4 | idem, dont les essais du 24/12 |

## Licence et dépôt
Formule Creator, crédits inclus, aucune dépense facturée. Conditions relues le 25/12 (music-terms du 09/10/2026, ElevenCreative du 18/12/2026) : usage dans un jeu permis ; pas de bibliothèque de sons redistribuée. **Aucun fichier audio n'est dans git**, même le temps d'un build public : ElevenCreative, annexe 4 §2 (18/12/2026, https://elevenlabs.io/sound-effects-terms), interdit de mettre les effets à disposition comme fichiers isolés.

## Fourniture à la CI (`scripts/audio/files.py`)
- Les 49 fichiers sont dans un zip attaché à une **release brouillon** du dépôt : GitHub ne liste les brouillons qu'aux comptes avec droit d'écriture, dépôt public compris. **Ne jamais publier ce brouillon.**
- `scripts/audio/lock.json` : nom de la release et SHA-256 de chaque fichier.
- `engine.yml` : téléchargement en première étape avec le `GITHUB_TOKEN` du job (`contents: write`, aucun secret ajouté), puis contrôle du dossier `audio` de l'app. Fichier manquant, en trop ou différent : le build échoue. **Pas encore exécuté en CI.**
- Sons changés : `python3 scripts/audio/files.py publish ~/drive-lueur/05-son/jeu`, puis commiter `lock.json`.
- Build local : `python3 scripts/audio/files.py fetch app/Generated/audio`.

## Régénérer
```
python3 scripts/audio/compose.py OUT
python3 scripts/audio/process.py RAW OUT ESSAIS_24_12
python3 scripts/audio/check.py OUT     # longueurs, crêtes, raccords, LUFS
python3 scripts/audio/listen.py OUT ECOUTE
```

## Règles (cœur, `core/src/sound.rs`, `noolume_sound`)
- Pas : à chaque pose de pied, selon le sol (eau, planches ou intérieur, pavé, sable, herbe).
- Portes à l'ouverture et à la fermeture ; éclaboussure et « oh » en entrant dans l'eau ; petit son après 9 s d'arrêt.
- Animaux toutes les 7 à 23 s, placés autour du héros.
- Ruisseau : point d'eau le plus proche (cherché 2 fois par seconde, 72 échantillons au plus). Feu : pièce la plus proche.
- Musique : 1 ou 2 boucles (96 à 192 s ; la première fois 192 s), puis 60 à 120 s d'ambiance seule. Mélodie une boucle sur deux, puis en retrait quand le lieu est éveillé ; percussions en course ; l'éveil monte avec les maisons visitées (non sauvegardé).

## App (`app/Sources/Audio.swift`)
- AVAudioEngine créé après la première image, hors du fil principal.
- Catégorie `.ambient` : le mode silencieux coupe le jeu ; la musique d'une autre app continue et la nôtre s'efface.
- Interruption ou changement de sortie : tout repart, couches alignées, la musique depuis le début en fondu. Retour au premier plan : reprise, et nouvelle lecture de « une autre app joue-t-elle ? ».
- Démarrages et arrêts sur une file à part, sous un verrou que l'image ne fait qu'essayer : le fil principal n'attend jamais le matériel audio.
- Les 4 flux de musique sont arrêtés pendant les silences et quand une autre app joue.
- Bouton « Son » dans le panneau.
- Pas d'allocation voulue par image ; Swift peut en faire dans les appels AVFoundation (à vérifier avec Instruments).

## Format et coût
AAC (`.m4a`) 32 kHz : lu nativement par AVAudioFile, sans bibliothèque ajoutée. Couches à 64–128 kb/s stéréo, lues en flux ; effets et ambiances mono à 64 kb/s, décodés en mémoire. Boucles : marge périodique de 8192 échantillons de chaque côté, pour ne pas dépendre de l'amorce du codec ; PNS désactivé (il cassait le raccord).
- Taille ajoutée : 5,5 Mo (49 fichiers).
- Mémoire : environ 13 Mo de PCM (effets et ambiances), plus les tampons de lecture.
- Batterie : **non mesurée**. À mesurer avec Instruments, 30 min, son oui puis non.

## Limites
Un seul thème ; une seule prise par ambiance ; pas de saut ni d'atterrissage (le héros ne saute pas encore) ; pas d'haptique ; pas de réglage séparé musique / sons ; la réverbération intérieure n'existe pas.
