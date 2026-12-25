# Tuiles de sol préparées en avance (branche `perf/sol`, 25/12/2026)

Écrit **avant** le code. Toutes les mesures : **VPS** (4 cœurs Neoverse, très chargé), **pas iPhone**.

## Problème
`NodeCache.update` (Swift) appelle `noolume_node` pour chaque tuile absente et le fil principal attend.
La téléportation (chargement complet, imprévisible) et la marche n'ont pas le même remède.

## Algorithme
- `noolume_node` ne change pas de signature : il copie la tuile si le fil de fond l'a prête, sinon la calcule
  comme avant. Aucun Swift touché.
- Candidates : toutes les feuilles que le quadtree peut avoir pour un œil à moins de `R` = 24 m.
  La règle de découpe (`distance < 0,9 × côté`) porte sur une distance à l'œil, qui varie au plus de `R` :
  un carré est découpé si `d − R < 0,9 c`, et peut être feuille si `c = 32` ou `d + R ≥ 0,9 c`.
  Sur-ensemble exact, sans échantillonner de directions. Indépendant du regard : le demi-tour est couvert.
- On ne prépare pas ce que le moteur tient : le cœur note l'image où chaque tuile était dans `plan.nodes`.
  Le moteur ne libère qu'après 600 images sans usage ; le cœur la redemande dès 300.
- Relevé : tous les 4 m parcourus ou toutes les 60 images. Trié de la plus proche à la plus lointaine.
- Le fil existant (`cells`) alterne une cellule et une tuile.
- Verrous : la prise fait `try_read` (les fils de `concurrentPerform` ne se gênent pas), le relevé `try_write` ;
  seul le fil de fond attend. Verrou occupé : la tuile est calculée dans l'image, identique.
- Les bornes (`NODE_BOUNDS`, qui servent au culling) ne sont publiées qu'à la prise, comme avant au maillage :
  le fil de fond ne change donc pas la sortie.

## Coût
| | avant | après |
|---|---|---|
| image courante | 0 | une écriture de table par tuile du plan (~150), sans allocation |
| relevé | | un parcours du quadtree (quelques centaines de carrés), sans allocation |
| tuile qui entre | maillage (0,6 ms de VPS) | copie de 24 Ko |
| mémoire | | les candidates non tenues, 24 Ko chacune, mesurée plus bas |
| travail total | | le même, plus les tuiles jamais vues (chauffe non mesurée) |

## Variantes écartées
- Fonction de prise à part ou poignée du jeu dans la FFI : Swift à changer, non compilable ici.
- Échantillonner 8 directions à `R` : pas de garantie entre les directions.
- Garder aussi les tuiles tenues par le moteur : mémoire double.
- Préparer les destinations de téléportation : inconnues. Le chargement complet reste inchangé.
