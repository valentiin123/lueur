# Mémoire 0.25 (branche `perf/memoire-025`)

## Ambiances lues en continu (écrit avant le code)
Avant : les 4 boucles d'ambiance (18 s, mono 32 kHz) sont décodées entières en PCM float : 4 × 576 000 × 4 o
= 8,8 Mo sales pendant toute la partie. Après : comme la musique, chaque lecteur lit le segment
`[pad, pad + 576 000)` de son fichier AAC, deux tours en attente, un reprogrammé quand l'un est consommé.
Génération propre aux ambiances (`stopMusic` ne doit pas couper leur chaîne).
Coût : décodage AAC de 4 flux mono en continu (hors image, fil audio ; estimé < 1 % d'un cœur, **non mesuré**) ;
une reprogrammation par boucle toutes les 18 s ; rien par image. Gain **estimé ≈ 8 Mo** (hors Metal), tampons
de lecture déduits. Contrepartie : un peu de CPU contre de la mémoire.
Écarté : PCM entier 16 bits (précision), PCM mappé depuis un cache (faute de page sur le fil audio),
chargement à l'approche (démarrage audible).
**À vérifier sur iPhone** : aucun clic à la couture des boucles (toutes les 18 s) ; sinon annuler ce commit.

## Examiné, sans gain (paquets de l'IPA 0.24.0, mesuré sur VPS)
- Village : 1,2 % de sommets identiques (≈ 0,6 Mo), aucun maillage en double, indices déjà en 16 bits, aucune
  couche de texture en double ou unie. Nature : 8 sommets identiques sur 259 198.
- Metal : aucune réduction sûre au-delà de `optim-memoire-metal.md` sans relevé de la ventilation sur iPhone
  (les 130 à 140 Mo non attribués).
