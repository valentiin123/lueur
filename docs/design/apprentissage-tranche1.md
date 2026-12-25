# Apprentissage, tranche 1 : le village

État au 25/12/2026. **Proposition. Aucun joueur ne l'a essayée.** Complète `apprentissage.md` et le remplace pour cette tranche. Le cœur est dans `learn/` (testé sur le VPS) ; rien n'est branché au jeu.

## 1. Critique de la conception existante

| Point | Ce que disent les sources | Conséquence |
|---|---|---|
| Rappel actif | Se tester bat réétudier : g = 0,50 sur 61 études (Rowland 2014, chiffre lu dans [a]) | Solide, on le garde. Ce n'est pas un apprentissage sans effort |
| Espacement | Rappels espacés contre groupés : g = 0,74 ; intervalles croissants contre réguliers : pas de différence significative (g = 0,03) [b]. L'écart utile dépend du délai visé [c] | FSRS est un choix pratique, pas une preuve qu'un calendrier est meilleur. Le seuil de 2 min et celui de 12 h sont des réglages |
| Deviner d'abord | Souvent utile si la réponse est ensuite étudiée ; ampleur variable [d] | On montre toujours la réponse après l'essai |
| Entrelacement | g = 0,42 en moyenne, ambigu pour les textes explicatifs [e] | Seulement entre catégories confusables (accord avec être / avoir) |
| Lieux de mémoire | Fort effet sur le rappel **sériel immédiat** contre la répétition (d = 0,88), preuve jugée faible à très faible [f]. Un essai à 3 semaines avec 48 personnes est favorable [g] | Ces études construisent des images mentales associées à des lieux. **Poser un savoir chez un habitant n'est pas la méthode des lieux.** Aucune promesse |
| Contexte | La mémoire dépend en partie du lieu d'apprentissage ; d'autres indices réduisent cet effet [h] | Risque de savoir « dans le village » seulement : changer de lieu et de cas entre rappels, mesurer hors du jeu |
| Détails séduisants | Un décor intéressant mais hors sujet peut gêner [i] ; résumé lu, ampleur non vérifiée | Pendant un rappel : cadrage sur les objets utiles. Un monde riche n'aide pas en soi |
| Musique | Paroles : d ≈ −0,3 sur mémoire et lecture, instrumental sans effet crédible [j]. Une méta-analyse trouve un petit effet positif (d = 0,31) [k] | La musique n'enseigne rien. Sans paroles, et en retrait pendant le rappel |
| Apprentissage inconscient | Rien ne le soutient pour un cours | On promet : se souvenir sans avoir l'impression de réviser, avec un effort réel |

Défauts trouvés dans `apprentissage.md` et le GDD :

1. **Contradiction avec la règle des PNJ du 25/12.** M7 (convaincre un conseil), M9 (porter un message à un habitant) et le mime d'un besoin supposent des habitants qui réagissent. Ils ne nous regardent plus. Le joueur agit sur **leurs ouvrages**, jamais avec eux.
2. **Le test de substitution (§3.1) n'est qu'à moitié réussi** : ordonner et trier acceptent n'importe quel contenu. La structure du savoir est la règle, mais le décor reste interchangeable.
3. **Peu de rappels par minute** si chaque pièce se transporte à pied (M6). Ici tout tient dans 15 m.
4. **La validation automatique ne prouve pas la justesse.** Vérifier qu'une citation est dans le cours ne vérifie ni l'ordre des étapes, ni la catégorie d'un exemple inventé, ni l'explication.

## 2. La tranche jouable

Un cours d'essai (`learn/tests/fixtures/`) : cycle de l'eau, accord du participe passé, dates de 1789 à 1804. Trois ouvrages sur la place, sans fenêtre ni score. Les habitants continuent leur routine ; aucun ne salue ni ne commente.

| Notion | Lieu | Ce que le joueur fait | Ce que le monde répond |
|---|---|---|---|
| **Sciences**, suite (`sequence`) | Rigole du potager de Mousse | Pose 4 pierres gravées dans 4 vannes, dans l'ordre du cycle | L'eau avance jusqu'à la première pierre mal placée et déborde là. Juste : elle atteint les rangs |
| **Français**, tri (`sort`) | Boîtes à côté de la tournée de Pli | Glisse 6 lettres (« Elles sont parties », « Ils ont dormi »…) dans 2 boîtes : accord avec le sujet, ou non | Une lettre mal rangée ressort. Juste : le fanion de la boîte se lève |
| **Histoire**, frise (`timeline`) | Lampadaires de la tournée de Falot | Accroche 4 bannières d'événements, de la plus ancienne à la plus récente | Les lampes s'allument dans l'ordre jusqu'à la première erreur ; les années apparaissent ensuite |

Commandes : toucher un objet pour le prendre, toucher un support pour le poser, toucher la cloche de l'ouvrage pour valider.

**Déroulé** (10 à 15 min, durées non mesurées) :
1. Essai à l'aveugle du premier ouvrage (non compté).
2. La bonne solution se met en place, avec la phrase du cours et le « pourquoi ».
3. Au moins 2 min ailleurs : les deux autres ouvrages, la promenade.
4. Le premier ouvrage est remis en désordre : rappel sans aide (compté).
5. Une session un autre jour : les ouvrages dus sont de nouveau défaits, avant toute réexposition.

Apprentissage désactivé : mêmes ouvrages avec les signes du monde, réponse visible sur place.

**Limites** : une suite ou une frise est notée tout ou rien ; deviner juste arrive une fois sur 23 pour 4 pièces, 1 sur 64 pour 6 lettres à 2 boîtes, mais **1 sur 4 pour les paires** (repli pour les autres matières, à durcir en faisant composer la réponse). Les lieux ci-dessus demandent à être placés dans le village réel.

## 3. Mesurer qu'il a appris

Les réussites en jeu ne suffisent pas. Pour chaque essai :
1. Avant : questions sur papier, « je ne sais pas » permis.
2. Deux lots de notions comparables tirés au sort : l'un joué, l'autre seulement lu, même durée.
3. À **J+7** puis J+28 (notions distinctes), hors du jeu et sans correction : dessiner le cycle de mémoire et expliquer une étape ; accorder **des phrases jamais vues** ; replacer les dates.
4. Comparer les gains des deux lots. Puis contre de simples cartes mémoire à temps égal : si le jeu fait moins bien par minute, le dire.

Avec une personne et trois notions, le résultat n'est qu'indicatif. En jeu, on garde le journal brut (objet, date, juste, aidé).

## 4. Cœur et contrat

`learn/` : crate `noolum-learn` (`fsrs` 7.0.0, paramètres FSRS-6 par défaut, `serde`).

- `schema` : quatre formes (`sequence`, `timeline`, `sort`, `pairs`), champs inconnus refusés, notion mal formée rejetée ; citation absente du cours → lecture seule.
- `memory` : le 1er essai est une découverte non notée ; compte un rappel juste, sans aide, 2 min après la dernière exposition ; un objet non dû compte au plus une fois par 12 h.
- `round` : objets mélangés, jamais déjà résolus, vérification.
- `save` : écriture atomique, copie `.bak`, version plus récente jamais écrasée.
- `contract` : `POST {adresse}/v1/chat/completions` (format OpenAI), HTTPS obligatoire hors boucle locale. L'app ajoute `Authorization: Bearer <clé>` ; la crate ne reçoit jamais la clé. Cours envoyé comme chaîne JSON étiquetée donnée ; image → transcription, relue par le joueur, puis analyse. 401/403, 413, 429, 5xx et réponse coupée ont chacun leur erreur.

L'injection de consignes par un cours n'est pas empêchée à coup sûr : le modèle n'a aucun outil, sa sortie est validée, et le joueur peut écarter une notion.

**Pas fait** : liaison FFI et Swift (écran d'import, PDFKit, Trousseau, URLSession), rendu des ouvrages, compilation iOS, essai contre le vrai OmniRoute. Swift : non écrit, donc non compilé.

## 5. À fournir par Valentin

1. L'adresse HTTPS d'OmniRoute joignable depuis l'iPhone.
2. Une clé réservée au jeu, avec plafond de dépense, **saisie sur l'appareil** (jamais dans le chat ni le dépôt).
3. Le nom du modèle pour le texte, et d'un modèle qui lit les images ; la taille maximale de requête du serveur.
4. Son accord pour que le texte des cours parte vers ce serveur et le fournisseur du modèle.
5. Deux ou trois vrais cours (quelques pages), et sa disponibilité pour les tests à J+7 et J+28.

## 6. Décisions à valider

1. Ouvrages autour des habitants, sans interaction avec eux.
2. Un exemple de tri inventé par l'IA (une phrase absente du cours) est-il jouable d'emblée, ou après relecture dans le carnet ? Aujourd'hui : jouable.
3. Aide ou erreur = rappel raté ; rien n'est perdu dans le monde.
4. Limite d'import : 60 000 caractères par cours, sans découpage automatique.

## Sources

Ouvertes le 25/12 ; « résumé » : seul le résumé a été lu.

- [a] https://pmc.ncbi.nlm.nih.gov/articles/PMC6760123/ (cite Rowland 2014 ; l'article de Rowland n'a pas été lu)
- [b] https://link.springer.com/article/10.1007/s10648-020-09572-8 — Latimier et al. 2021 (résumé)
- [c] https://wixtedlab.ucsd.edu/publications/wixted/Cepeda_Vul_Rohrer_Wixted_Pashler.pdf
- [d] https://sc-pan.github.io/pdf/PC_2023.pdf — Pan & Carpenter 2023 (résumé)
- [e] https://www.uni-wuerzburg.de/fileadmin/06020400/2019/Brunmair_Richter_in_press__2019_META-ANALYSIS_OF_INTERLEAVED_LEARNING.pdf (résumé)
- [f] https://bpspsychub.onlinelibrary.wiley.com/doi/full/10.1111/bjop.12799 — Ondřej 2025 (résumé)
- [g] https://pmc.ncbi.nlm.nih.gov/articles/PMC13352563/ (résumé)
- [h] https://psycnet.apa.org/record/2001-07942-002 — Smith & Vela 2001 (résumé)
- [i] https://link.springer.com/article/10.1007/s10648-020-09522-4 — Sundararajan & Adesope 2020 (résumé)
- [j] https://pmc.ncbi.nlm.nih.gov/articles/PMC10162369 — Souza & Barbosa 2023
- [k] https://journals.sagepub.com/doi/10.1177/03057356231153070 — de la Mora Velasco et al. 2023

Les autres sources d'`apprentissage.md` n'ont pas été revérifiées ici, sauf le temps de jeu libre sept fois plus long de Habgood & Ainsworth (résumé).
