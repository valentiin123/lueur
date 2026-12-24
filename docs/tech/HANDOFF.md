# Passation 0.10.0 (en cours)

À faire : [x] deux défauts moyens de la relecture 0.9.0 (déjà corrigés et testés sur main) · [x] tests Rust (52+2) · [x] CI record 51684906726, images regardées · [ ] CI de comparaison + IPA · [ ] IPA contrôlée et déposée sur Drive · [ ] passation finale.

# Passation 0.9.0 (moteur)

IPA `noolume-0.9.0-4560a22-unsigned.ipa` (Drive `04-builds/`), run 51670413628 vert, simulateurs iPhone et iPad compris. Rien n'est essayé sur appareil.

## Fait
- 17 maisons où l'on entre : porte qui s'ouvre, collisions, caméra gardée dans la pièce, éclairage intérieur, pièces dessinées à 6 m à la place du faux décor.
- Perf : plantes écartées par cellule, liste d'ombre lointaine à la demande, cascades gardées tant que rien ne change, brume et ombres sautées là où elles ne changent rien, courbe en table, chronomètre par passe (1 image sur 7).
- Image : courbe au choix (neutre / AgX / 0.8.0), peintures moins grises, moins d'ambiance, vitres sans rayures ni éclat à l'ombre, contact plus marqué sous les personnages.

## Reporté
1. **Nature photoscannée (`art/nature/`) : rien d'intégré.** Commencer par sols, rochers, petits détails ; 105,8 Mo d'ASTC à budgéter, téléchargement non essayé en CI, imposteurs pâles, `shrub_01` qui change entre niveaux, densité à régler (~1,2 M de triangles contre 450 k visés).
2. Audit perf : points 3 (plantes opaques sans `discard`), 4, 5 (faces arrière), 6 à 11. Précision `half`.
3. Chargement des pièces à la demande : toutes sont en mémoire dès le démarrage (19,7 Mo cuits), seul le dessin dépend de la distance.
4. Défauts vus sur sa capture : motif croisé entre les pavés, ligne près du grand pignon, forme pâle au bord droit de la tour ; nuages mous ; occlusion au pied des murs et des marches ; reste de `defauts-visuels.md`.
5. Relecture par un autre agent (règle 4 de `regles-moteur.md`) : **non faite** sur le code de la 0.9.0.

## Limites connues
- Une porte ouverte projette encore l'ombre d'une porte fermée.
- Grange sans intérieur (art).
- Ombres gardées : l'égalité d'image à l'arrêt tient à un niveau près sur quelques pixels.

## À prouver sur iPhone 13
Temps GPU par passe, chauffe, 60 i/s, mémoire, démarrage (village cuit plus gros), MetalFX temporel, entrée dans les maisons au doigt, courbe préférée.
