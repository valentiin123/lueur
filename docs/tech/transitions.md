# Transitions au loin (0.15.0)

Écrit après le premier code, contrairement à la règle 1 : signalé.

| Quoi | Avant | Après | Coût |
|---|---|---|---|
| Maisons et blocs du village (`village.rs`) | bascule à un seuil, puis fondu en temps | part du niveau lointain = fonction continue de la distance, de 80 % à 120 % du seuil | les deux niveaux dessinés dans la bande ; plus d'état d'hystérésis (inutile : rien ne bascule) |
| Plantes et kit scanné (`planner.rs`) | bande de 95 à 105 % | 90 à 110 % | environ 3 % de triangles en plus sur la pire vue |
| Imposteurs (`Scene.metal`) | une vue sur 64, choisie par arrondi | 3 vues voisines mélangées, carte face à l'œil | +2 lectures albédo et +2 normales par pixel d'imposteur (non mesuré sur iPhone) |
| Cuisson des imposteurs d'arbres (`art/nature/build.py`) | rendus depuis les feuilles d'origine | depuis le maillage du dernier niveau (mêmes cartes, textures, normales) | cuisson seule |

## Non traité
- Ombres : à 14 m, l'ombre d'une plante scannée passe au maillage procédural d'un coup (`planner.rs`, `stand_in`).
- Niveaux lointains des maisons : géométrie cuite différente (moins de pierres), seulement fondue.
- Grand arbre et fleurs procédurales : masses sans UV au loin (`flora.rs`).
- Sol, herbe : teintes en fonction continue de la distance (`Scene.metal`), inchangées.
- Le budget de maisons détaillées (palier sobre) et les pièces intérieures gardent un fondu en temps.

# Pieds du héros (`core/src/gait.rs`)
Pied d'appui fixe dans le monde, l'autre balance ; le cycle avance avec les mètres parcourus. O(1) par image, sans allocation.
À 4,2 m/s avec des jambes de 13 cm, le contact dure environ 45 ms : la course est faite de bonds. Alternative non retenue sans l'avis de Valentin : ralentir le héros.
