# Personnages dans le moteur Metal

Branche `feat/personnages`. Sources : `art/characters/` (glTF). Ce document fixe l'algorithme et le coût **avant** le code (`regles-moteur.md`).

## 1. Algorithme

**Cuisson** (`scripts/cook_characters.py` → `app/Generated/characters.nchr`, hors git).
- Sommet de 24 octets : position 3×u16 (boîte du modèle), normale octaédrique 2×i8, os 4×u8, poids 4×u8, couleur 4×u8 (racine carrée), uv 2×u16.
- Clips : rotations en 4×i16 par os et par clé (30 clés/s), translations seulement pour les os qui bougent.
- Textures des habitants : ASTC 6×6 sRGB avec mips, taille d'origine.
- Noms d'os et de clips conservés tels quels. Contrat avec le futur Pompli : mêmes noms, rotation de repos identité.

**Pose** (`core/src/character.rs`, CPU). Un poids par clip, qui rejoint sa cible en 0,15 s (interruptible, sans saut). Mélange des clips de poids non nul, hiérarchie, matrices 3×4 déjà placées dans le monde. La palette de l'image précédente est gardée pour les vecteurs de mouvement. Tableaux fixes, aucune allocation par image.

**Dessin** (GPU). Skinning à 4 os dans le vertex shader, une seule passe. Héros : `hero_lod1` au-delà de 3,5 m de la caméra (retour sous 3,0 m), bascule tramée de 0,25 s (les deux niveaux se complètent pixel à pixel). Élimination par sphère hors champ.

**Ombre** : pastille douce multipliée sur le sol (un quad par personnage). Les personnages reçoivent les ombres du village mais n'en projettent pas dans les cartes d'ombre.

## 2. Coût par image (estimé, rien n'est mesuré sur iPhone)

| Poste | Travail | Estimation |
|---|---|---|
| Pose CPU | 8 personnages, ≤ 31 os, ≤ 3 clips | < 0,05 ms |
| Palette envoyée | 2 × os × 48 octets, ≤ 24 Ko | négligeable |
| Sommets, cas courant | héros allégé + 2 habitants, ≈ 55 k | ≈ 0,4 à 0,8 ms GPU |
| Sommets, pire cas | tous visibles, ≈ 190 k | 1 à 2 ms GPU |
| Pixels | < 5 % de l'écran en général | ≈ 0,2 ms |
| Pastilles | 8 quads | négligeable |
| Mémoire | géométrie ≈ 10 Mo, textures ≈ 17 Mo | une fois |

Le pire cas est significatif pour un téléphone qui chauffe. Premier levier ensuite : niveaux de détail des habitants et animaux (ils n'en ont pas).

## 3. Variantes écartées
- Skinning CPU : jusqu'à 190 k sommets transformés par le CPU à chaque image.
- Pré-skinning en compute : utile avec plusieurs passes ; il n'y en a qu'une.
- Personnages dans les cartes d'ombre : la carte proche est mise en cache ; il faudrait la redessiner à chaque image.
- Pose à fréquence réduite au loin : gain < 0,05 ms, saccade visible.
- Textures PNG décodées au lancement : démarrage plus lent, 6× plus de mémoire.
