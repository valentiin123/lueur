# Sommets de la scène (branche perf/vertices)

Départ : iPhone 13, 0.10.0, scène sommets 9,47 ms (premier poste GPU), 1,2 à 1,85 M de triangles.
**Rien ici n'est mesuré sur appareil. Swift et Metal : non compilés.**

## Relecture de 88d56c3 (règle 4, Swift et shaders de ce commit seulement)
- Index 16 bits des plantes : correct (`vertex_count < 65536`, type transmis au tirage).
- Faces arrière des ombres de la nature : **défaut**. « Maillages fermés » est faux : 33 des 97 maillages
  pleins ont des arêtes ouvertes. Rastérisation vue du soleil (6 orientations, texel de 1 cm) : jusqu'à
  0,4 % d'ombre perdue et 12 % des texels d'ombre déplacés de plus de 2 cm (feuillus). Corrigé : drapeau
  `closed` par maillage posé à la cuisson ; sans lui (ancienne cuisson), rien n'est éliminé.
  Il faut **recuire `nature.nnat`** pour retrouver le gain (64 maillages, 57 % des triangles pleins uniques).
- La scène élimine déjà les faces arrière de toute la nature pleine, ouverte ou non : non modifié,
  à vérifier à l'œil sur les troncs de près.

## Compte avant (VPS, `core/examples/vertices.rs` + `scripts/count_vertices.py`)
8 vues, ressources de l'IPA construite le 24/12, sans vent. Moyennes par image ; « hors » hors champ,
« dos », « nul » aucun centre de pixel (à 2532 × 1170), « caché » derrière les opaques (en %).

| Scène | k triangles | k sommets | hors | dos | nul | caché |
|---|---|---|---|---|---|---|
| Herbe | 213 | 386 | 43 | non compté | | |
| Nature feuillage | 139 | 211 | 19 | 38 | 26 | 13 |
| Village | 209 | 151 | 53 | 20 | 8 | 18 |
| Village feuillage | 66 | 124 | 39 | 28 | 6 | 26 |
| Plantes | 82 | 99 | 3 | 37 | 46 | 13 |
| Nature pleine | 91 | 68 | 21 | 38 | 25 | 13 |
| Sol | 95 | 50 | 32 | 28 | 3 | 22 |
| Imposteurs | 9 | 17 | | | | |

Total : 903 k triangles, 1 106 k sommets. Ombres (seulement aux images où une cascade est redessinée) :
proche plantes 376 k sommets, lointaine village 143 k, lointaine sol 125 k, proche village 87 k,
proche sol 73 k (80 % hors de la boîte).

## Changement : brins d'herbe hors champ
Premier poste de la scène. Le GPU rejetait leurs triangles **après** le shader de sommets.

Algorithme (écrit avant le code). Dans la passe de calcul, déjà une fois par brin : le brin tient dans
l'enveloppe (pied, genou, pointe), élargie d'un rayon = max(0,02 × largeur, 0,00055 × distance). Si les
trois points sont au-delà d'un même plan de la vue de plus que ce rayon, il n'est pas listé ; sinon son
numéro est ajouté à la liste de sa cellule (compteur atomique = `instanceCount` d'un tirage indirect).
- Coût : O(brins), 18 produits scalaires par brin, 4 octets par brin listé, 16 octets par cellule.
  Les brins écartés sautent aussi 5 lectures de texture de la préparation. Aucune allocation par image.
- L'ordre des brins dans une cellule change d'une image à l'autre : sans effet (opaques, test de profondeur).
- Écarté : resserrer les cellules dans `core/` (leur coût règle la densité : l'image changerait) ;
  position NaN dans le shader de sommets (le sommet est quand même traité) ; compactage ordonné
  (plus de code pour rien de visible).

| Par image | Avant | Après |
|---|---|---|
| Sommets d'herbe | 386 k | 240 k (−37,8 %) |
| Sommets de la scène | 1 106 k | 960 k (−13 %) |

Test : `python3 scripts/test_grass_cull.py <dossier>` (copie en Python du test et de la forme du brin :
à changer ensemble). 690 k brins des 8 vues, courbures et hauteurs au-delà du jeu : aucun brin écarté
n'a un sommet de triangle qui pourrait se voir. Contrôle négatif (rayon négatif) : le test échoue.
L'image n'est pas comparée : lancer `testSameAsBaselineShaders` en CI.

Panneau : « sommets d'herbe » devient le nombre réellement tiré (lu 3 images après) ; la ligne des
triangles par famille reste le nombre soumis. Comparer « scène sommets » et « herbe (calcul) ».

## Pistes suivantes
1. Village : 53 % hors champ. Découper les grands maillages en grappes à la cuisson, élimination sur CPU
   par boîte. Puis occlusion par grappe.
2. Ombre proche des plantes (376 k sommets par redessin) : niveau de détail d'ombre, seulement si la
   silhouette dans la carte d'ombre est identique.
3. Sol : 80 % de l'ombre proche hors boîte ; éliminer les nœuds par la boîte de la cascade.
4. Plantes et nature : 25 à 46 % de triangles sans centre de pixel. Niveaux de détail à comparer image
   contre image avant tout changement.
5. Feuillage des arbres : grappes de feuilles hors champ (grands arbres proches).
6. Vérifier les maillages ouverts vus de dos dans la scène.
