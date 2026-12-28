# GPU de la chaîne temporelle (branche `perf/gpu-028`, 28/12/2026)

Note écrite avant le code. **Rien n'est mesuré sur iPhone. Swift : non compilé.**

## Où est le coût (0.20.0, iPhone 13)
MetalFX temporel : 8,5 à 9,9 ms sur 31,2 ; aucun autre poste propre au temporel n'approche.
Sortie, résolution et formats restent : les réduire change l'image. `perf/gpu-027` (eau, ombre lointaine)
et `perf/gpu` ne sont pas refaits.

## Seul levier trouvé : l'exposition automatique
MetalFX calcule une exposition à chaque image. La scène est en HDR linéaire et l'exposition finale est faite
après lui : une texture 1×1 `r16Float` égale à 1 peut la remplacer.
- Algorithme : texture créée et remplie une fois avec les cibles ; par image, rien de plus côté application.
- Coût : 2 octets ; O(1). Retiré : la réduction de luminance interne (O(pixels d'entrée), coût non documenté).
- Risque : la pondération de l'historique change (traînées, scintillement, surtout de nuit).
- Gain **estimé** : 0 à 1 ms. Non garanti.

Donc **essai seulement** : bouton « Expo MetalFX », réglage par défaut inchangé (automatique).

## Écarté
Sortie ou couleur en `rg11b10Float` (précision), sortie plus petite (résolution), TAAU maison (image
différente, gros chantier), MetalFX une image sur deux (traînées).

## À mesurer (iPhone 13, téléphone froid)
Deux « Comparer modes », un par réglage, app relancée entre les deux (les temps par passe ne séparent pas
les deux réglages). Lire « MetalFX » et le GPU du temporel. Filmer la nuit, en marchant, avec les lampes.
Adopter seulement si le gain est net et l'image jugée égale.
