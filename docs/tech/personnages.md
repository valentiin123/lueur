# Personnages dans le moteur Metal

Branche `feat/personnages`. Sources : `art/characters/` (glTF). Ce document fixe l'algorithme et le coût **avant** le code (`regles-moteur.md`).

## 1. Algorithme

**Cuisson** (`scripts/cook_characters.py` → `app/Generated/characters.nchr`, hors git).
- Sommet de 24 octets : position 3×u16 (boîte du modèle), normale octaédrique 2×i8, os 4×u8, poids 4×u8, couleur 4×u8 (racine carrée), uv 2×u16.
- Clips : rotations en 4×i16 par os et par clé (30 clés/s), translations seulement pour les os qui bougent.
- Textures (aucune aujourd'hui) : ASTC 6×6 sRGB avec mips, taille d'origine.
- Noms d'os et de clips conservés tels quels. Contrat avec le futur Pompli : mêmes noms, rotation de repos identité.

**Pose** (`core/src/character.rs`, CPU). Un poids par clip, qui rejoint sa cible en 0,15 s (interruptible, sans saut). Mélange des clips de poids non nul, hiérarchie, matrices 3×4 déjà placées dans le monde. La palette de l'image précédente est gardée pour les vecteurs de mouvement. Tableaux fixes, aucune allocation par image.

**Dessin** (GPU). Skinning à 4 os dans le vertex shader, une seule passe. Héros : `hero_lod1` au-delà de 3,5 m de la caméra (retour sous 3,0 m) ; habitants et animaux : au-delà de 8 m (retour sous 7 m), chacun pour soi. Bascule tramée de 0,25 s (les deux niveaux se complètent pixel à pixel). Élimination par sphère hors champ.

**Ombre** : pastille douce multipliée sur le sol (un quad par personnage). Les personnages reçoivent les ombres du village mais n'en projettent pas dans les cartes d'ombre.

## 2. Coût par image

Tableau de `docs/design/habitants.md` (écrit avant le code, non mesuré sur iPhone). Ombre : une pastille par personnage (13 au plus, capacité Swift 16).

## 3. Variantes écartées
- Skinning CPU : jusqu'à 190 k sommets transformés par le CPU à chaque image.
- Pré-skinning en compute : utile avec plusieurs passes ; il n'y en a qu'une.
- Personnages dans les cartes d'ombre : la carte proche est mise en cache ; il faudrait la redessiner à chaque image.
- Pose à fréquence réduite au loin : gain < 0,05 ms, saccade visible.
- Textures PNG décodées au lancement : démarrage plus lent, 6× plus de mémoire.

## 4. État et reprise (25/12)

**Fait** : neuf habitants non humains, routines en boucle (`core/src/residents.rs`), trajets cuits (`scripts/bake_routines.py`), niveau lointain pour habitants et animaux, héros poussé hors des habitants (`core/ffi/src/cast.rs`).

**Non compilé, jamais vu à l'écran** : la partie Swift et Metal (inchangée par cette branche).

**Pour l'agent qui tient la CI** : dans `.github/workflows/engine.yml`, remplacer `for part in hero fetch humans animals` par `for part in hero residents animals` (`humans.py` et `fetch.py` n'existent plus) et retirer `art/characters/build/cache` du cache des sources.

**Manque**
- Personnages absents des cartes d'ombre (pastille seule).
- Pas de clignement ni de doigts.
- Relecture par un autre agent (règle 4) : à faire avant livraison.

```
python3 scripts/cook_characters.py
python3 scripts/check_characters.py
python3 scripts/bake_routines.py --check
```
