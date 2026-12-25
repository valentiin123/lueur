# Pompli v10 dans le moteur

Écrit avant le code (`regles-moteur.md`). Sources : `art/blender/pompli_v10*.py`, `POMPLI-FOURRURE.md`.

## 1. Fourrure : techniques comparées (A15, rendu par tuiles)

| technique | coût | aspect | choix |
|---|---|---|---|
| coques (N peaux avec découpe) | N fois le surdessin, `discard` qui coupe l'élimination des faces cachées | velours ras, pas de mèches libres | écartée |
| cartes / ailettes texturées | transparence ou `discard`, tri | plaques visibles de près | écartée |
| mèches courbes en géométrie opaque, **une instance par mèche** | 5 sommets, 3 triangles ; chaque pixel ombré une fois ; aucune texture | celui des rendus validés | **retenue** |

Une mèche = 32 octets (racine, milieu, pointe, normale, couleur, rayon, phase). Le shader de sommets développe une bande de 5 sommets face à la caméra. Aucun tampon de sommets par mèche, aucun travail CPU par mèche.

## 2. Maillage et mouvement

Pas de squelette : le rig de la v10 est une **fonction de la position au repos** (`pompli_v10_anim.deform`), évaluée dans le shader de sommets pour la peau, les mèches et le visage, avec une quinzaine de nombres par image (écrasement, penché, roulis, saut, pieds, bras). Bras : rotation rigide à l'épaule, mélangée près de la racine avec la position au repos fondue sur le corps (second poids). Visage : bouches en formes clés (13, deux actives au plus en pratique), yeux (clignement, courbe, inclinaison, taille) calculés au sommet.

CPU (`core/src/pompli.rs`) : courbes des clips portées en Rust, trois ressorts `ELASTIC` de la v10 (pas 1/480 s, soit 8 pas par image à 60 i/s, 9 canaux), pas, matrices des bras. Aucune allocation par image.

**Pas** : chaque pied en appui garde une ancre dans le monde ; son décalage dans le corps est recalculé depuis l'ancre, donc il ne glisse ni en ligne droite ni en virage. La phase avance de `distance / longueur de cycle`, jamais avec le temps. L'appui occupe une part `d` du cycle qui diminue avec la vitesse (vol entre les appuis), ce qui garde une cadence plausible malgré des jambes très courtes.

**Saut** : la physique est celle de `player.rs` (non modifiée). Pompli n'en lit que `airborne()` et la position : accélération verticale vers les ressorts, bras levés en vol, écrasement à la réception selon la vitesse de chute.

## 3. Niveaux de détail, sans saut

Les mèches sont mélangées au hasard à la cuisson. À la distance `r`, on dessine les `n(r)` premières, `n` continu : `n = N · clamp((r0 / r)^1,3 ; 0,12 ; 1)` avec `r0` = 3,2 m. La largeur est multipliée par `sqrt(N / n)` (couverture constante). Les 12 % dernières mèches du préfixe s'amincissent jusqu'à zéro : aucune n'apparaît d'un coup. La peau a la même teinte que les mèches, donc leur raréfaction ne change pas la couleur. Peau : un seul niveau (environ 5 000 triangles), le gain d'un second est négligeable.

## 4. Lumière intérieure et halo

Formule v9 par sommet (2 `exp`, 1 `pow`), rien par pixel : le fragment ne fait que sortir la couleur interpolée et le brouillard. Halo : un quad additif derrière le corps, gaussienne par pixel, sans écriture de profondeur. Lueur au sol : un quad additif. Ombre de contact : un quad multiplicatif, qui rétrécit et pâlit avec la hauteur. **Aucun flou plein écran** (bloom écarté : passe par pixel sur tout l'écran pour un seul personnage).

## 5. Coût par image (estimé, non mesuré sur iPhone)

| poste | avant (héros provisoire) | après (Pompli, près) | Pompli à 6 m |
|---|---|---|---|
| triangles | environ 30 000 | voir le tableau de la cuisson | moitié moins |
| CPU | pose d'un squelette, quelques µs | ressorts et pas, quelques µs (test `pompli_cost`) | idem |
| pixels | < 5 % de l'écran | idem, plus le halo (< 10 % de l'écran, 1 `exp`) | moins |
| mémoire GPU | héros dans `characters.nchr` | environ 1,5 Mo | idem |

Variantes écartées aussi : déformation en compute (une seule passe de géométrie) ; simulation par mèche (CPU et mémoire sans gain visible à cette taille) ; transparence pour les pointes (tri et surdessin).
