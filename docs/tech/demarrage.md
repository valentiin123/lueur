# Animation de démarrage (groupe 07)

Référence : `marque2/final/groupe-07/demarrage.mp4`. Code : `app/Sources/Demarrage/`, cuisson `scripts/demarrage/cuire.py`
(`demarrage.bin` n'est pas dans git), banc CPU dans le Drive (`08-creations/demarrage/sources/banc-relu/` : le dépôt
public n'accepte pas le C++). Rien n'est compilé en Swift ni en Metal.

## Algorithme et coût
- Un triangle plein écran par image dans une `CAMetalLayer` à part, dessinée par son fil. Aucune vidéo.
- Sommet : les courbes de temps. Fragment : lumière des bords, mot (mélange de deux flous cuits), reflets, grain.
  O(pixels), 60 i/s pendant 2,4 s ; image figée (aucune commande GPU) si le chargement dure plus.
- Écarté : flou au fragment (jusqu'à 2 000 lectures), champs de distance plein écran, lumière en demi-résolution.

## Enchaînement avec le jeu
Rien ne change jusqu'à 2,05 s. Pendant la sortie de la référence (2,05 à 2,40 s) la nuit autour du mot devient
transparente (`dm_sortie`, alpha prémultiplié) : le jeu apparaît dès 2,05 s, entier à 2,40 s. Posée sur la nuit,
l'image reste celle de la référence. Le fondu de 0,25 s ne sert plus que si l'animation ne peut pas se préparer.

## Fichier
Seul le rectangle non nul de chaque texture est gardé : 2 704 125 octets au lieu de 6 639 295. Les textures
reconstituées sont identiques octet pour octet (`rendu f.bin textures 0 0 0 0 sortie.bin`, banc). Même mémoire GPU ;
l'IPA compressée ne change presque pas (environ 370 Ko avant comme après pour les données).

## HDR (`relecture/hdr-p3`)
La couche de l'animation reste en sRGB 8 bits, indépendante de la couche PQ du jeu : mêmes couleurs tant qu'elle
est opaque. Pendant la sortie, le mélange avec une couche PQ est fait par le système : non mesuré.

## Limites
Non vérifié sur iPhone : compilation, couleurs à l'écran, temps GPU, effet sur le chargement, rayon des coins,
passage en arrière-plan pendant l'animation, mélange de la sortie.
