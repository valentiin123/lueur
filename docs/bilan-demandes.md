# Bilan des demandes de Valentin (25/12/2026)

Référence : `origin/main` 8a6f25d. Dernière IPA notée : 0.15.0 (d2a82de), **jamais essayée**. Dernier essai iPhone 13 : 0.14.0.

« Prouvé sur iPhone » veut dire constaté par Valentin ou mesuré sur ses captures. Un test sur VPS, CI ou simulateur ne compte pas. États : **prouvé**, **non prouvé** (fait, non prouvé), **partiel**, **pas commencé**. « CdC » = `00-cahier-des-charges.md`.

## Apprentissage

| Demande | État | Preuve |
|---|---|---|
| Importer des cours en PDF, texte ou image | pas commencé | aucun code (recherche PDFKit, cours, savoir hors `docs/`) |
| C'est l'IA qui analyse le cours et l'intègre dans le jeu | pas commencé | `design/apprentissage.md`, `design/gdd.md` seulement |
| Son serveur OmniRoute, avec une clé d'API propre au jeu | pas commencé | aucun appel réseau IA dans le code ; clé pas encore fournie |
| Toute notion de tout type, pour n'importe qui | pas commencé | conception seulement |
| Révision réelle et efficace, pas de simples petites questions pour une mission ; psychologie étudiée | partiel | étude écrite (`design/apprentissage.md`), rien de jouable |
| Apprentissage sans y penser, mais qui reste apparent | pas commencé | idem ; aucune mesure de ce qu'on retient |
| Activable ; activé, il doit être impossible de ne pas apprendre, univers entier | pas commencé | décrit dans le GDD |

## Son

| Demande | État | Preuve |
|---|---|---|
| Musiques agréables, qui s'imprègnent dans l'esprit | pas commencé (dans le jeu) | 0 fichier audio dans git, aucun AVAudio ; essais hors jeu (`tech/audio-essais.md`), jamais intégrés |
| Effets sonores très soignés | pas commencé (dans le jeu) | idem ; 10 sons d'essai de Pompli sur Drive |

## Identité, interface, univers

| Demande | État | Preuve |
|---|---|---|
| Un vrai logo, identité visuelle complète | pas commencé | aucun catalogue d'images ni icône dans `app/` ; annoncé après le héros, consignes à venir |
| Nom « Noolum », `com.valentiin.noolum` | non prouvé | 0.10.0 et suivantes (HANDOFF) |
| Lancement directement dans le jeu, pas d'écran d'accueil | prouvé | essais jusqu'à 0.14.0 |
| Pas de boutons, très peu de menus | partiel | jeu au doigt, mais panneau de mesure à boutons (`app/Sources/Panel.swift`) |
| Aucun logo de moteur au démarrage | non prouvé | moteur Metal maison ; pas de retour explicite |
| Univers à part, riche ; Un véritable univers pour le jeu | partiel | un village et sa campagne ; les sept régions du GDD n'existent pas |
| Un vrai bon jeu même sans apprentissage | pas commencé | on se promène et on entre dans les maisons ; ni but ni interaction |
| Monde ouvert immense | partiel | village, hameaux de décor non jouables |

## Héros et mouvement

| Demande | État | Preuve |
|---|---|---|
| Petit être blanc, mignon, pas une peluche ; boule en œuf sur jambes | partiel | Pompli v9 (`art/pompli-v9`, ba14770), hors `main` et hors IPA ; vire au beige pêche ; il n'a validé aucune version |
| Vrais poils : lumineux, dégradé foncé en bas, peu aplatis, vent | partiel | v9 sur rendus ; en jeu, héros plus ancien, « boule blanche très plate » (HANDOFF 0.12) |
| Lumière au centre, placée haut, qui diffuse | partiel | rendus v9 ; non prouvée dans le moteur |
| Yeux très mignons, bouche souriante, nombreuses réactions | partiel | planches `pompli-v9/animations`, pas en jeu |
| Petits bras en pilule, une articulation | partiel | v9 : bras encore en nageoires pointues (planche d'attente) |
| Jambes prolongeant le corps, fines en bas de profil ; corps moins imposant | partiel | v9, pas validé par lui |
| Élasticité, rebond intermédiaire | partiel | vidéos v9, pas en jeu |
| Animations marche, course (sprint), saut ; façon propre de bouger | partiel | marche et course au moteur ; pas de saut dans `main` (`core/src/player.rs`) |
| Le héros ne doit pas glisser et doit avancer avec ses pieds | non prouvé | 0.15.0, `core/src/gait.rs` ; course encore faite de bonds à 4,2 m/s |
| Techniques de caméra du jeu vidéo, jamais dans un mur ni bloqué | partiel | caméra gardée dans les pièces (0.9.0) ; suite sur `fix/camera-4` (2ef5f4f), hors IPA |

## Monde et rendu

| Demande | État | Preuve |
|---|---|---|
| Rendu photographique partout, fini le dessin animé | partiel | référence `iphone.png` : arêtes nettes, trame de points, herbes en cartes plates |
| Petits détails un peu partout, chaque élément vérifié | partiel | jugé correct, beaucoup plus de détails demandés ; `tech/defauts-visuels.md` |
| Couleurs insatisfaisantes depuis le début | partiel | courbe neutre préférée, mais encore insuffisante ; orange saturé sur la référence |
| Ombres réalistes, contact au sol | partiel | `defauts-visuels.md` n° 3, 8, 10 |
| Ciel nettement plus réaliste | partiel | jugé correct (0.10.0) ; aplats en blocs sur la référence |
| Crépuscule, lampes, lampadaires | prouvé | vu en 0.10.0 (nette amélioration) |
| Surfaces jamais trop lisses, usure et saletés logiques | partiel | 0.11.0 (grain) ; pas de jugement depuis |
| Triangles invisibles | partiel | normales lissées 0.10.0 ; non jugé |
| Feuilles fixées à leur surface | non prouvé | 0.10.0 |
| Lointain réellement progressif, jamais de changement d'un coup ; rien qui disparaît | partiel | 0.14 encore bien trop visible ; 0.15.0 : 3,1 % et 2,1 % par pas, but 1,5 % ; `fix/lointain` non essayé |
| Fenêtres transparentes tout le temps | partiel | 0.11.0 : pièce simulée au loin, vitres pleines opaques |
| Plantes : disposition de la 0.13, et nombreuses améliorations à apporter | partiel | disposition en 0.15.0 non prouvée ; qualité : `art/plantes` (b624914) hors IPA |
| Herbe et environnement nettement meilleurs | partiel | `defauts-visuels.md` n° 7 |
| Eau et reflets très poussés | non prouvé | 0.12.0, `tech/eau.md` ; aspect jamais jugé |
| Héros mouillé, sèche, traces, ruissellement | non prouvé | `core/src/water.rs` |
| Physique bien travaillée | partiel | collisions et eau ; rien d'autre noté |
| Village moins médiéval, mélange fin avec la nature | partiel | 0.14.0 ; jugé un peu ancien, pas rejugé |
| Toutes les maisons visitables, différentes, avec leur intérieur | partiel | 17 en 0.9.0 ; 19 bâtiments dans le village d08111a, ailes annexes pleines |
| Étages avec escaliers, qu'on peut monter | partiel | visibles ; montée sur `fix/camera-*`, pas en IPA |
| PNJ non humains, chacun son occupation, qui nous ignorent | partiel | `feat/habitants-2` (f3c07bc) hors IPA ; la référence montre encore un humain ; beaucoup reste à améliorer |
| Gens et animaux avec qui interagir (24/12, remplacé en partie par la ligne ci-dessus) | pas commencé | aucune interaction |

## Technique et organisation

| Demande | État | Preuve |
|---|---|---|
| iPhone 13 : « beau » à 60 i/s, baisse seulement si trop chaud | partiel | 0.14.0 : sobre 59,6, moyen 36,9, riche 30 i/s |
| Ne pas chauffer, peu de batterie | partiel | 0.14.0 : chauffe légère, acceptable ; batterie jamais mesurée |
| Pas d'à-coups | partiel | 0.14.0 : pire image 316,9 ms |
| Démarrage instantané | prouvé | 0.8.0 ; 1489 ms en 0.14.0 |
| RAM, CPU, GPU et taille de l'application optimisés | partiel | pointe 745 Mo, IPA 116 Mo ; branches `perf/*` |
| Optimisation jamais interrompue, agents à chaque vague | partiel | règle dans `SUIVI.md`, à tenir à chaque relance |
| Moteur soigné, relu, sans calculs inutiles | partiel | `tech/regles-moteur.md` ; relecture (règle 4) non faite sur 0.15.0 |
| iPad sous iPadOS 26, écrans différents (il a aussi un iPhone 16) | non prouvé | famille 1,2 dans `app/project.yml` ; aucun essai |
| Appareils plus anciens, uniquement si c'est possible | non prouvé | cible iOS 16 ; mémoire à risque, aucun essai |
| IPA non signée pour sa clé développeur | prouvé | il a installé la 0.14.0 |
| GitHub privé, Drive pour le lourd, Colab d'abord, Modal jamais facturé, Sonnet 5.6, VPS non saturé, tout consigné | partiel (règles permanentes, sans objet sur iPhone) | `AGENTS.md`, CdC |

## Vagues suivantes, dans l'ordre

1. **Mettre dans une IPA ce qui attend, et la lui faire essayer** : caméra et étages (`fix/camera-4`), PNJ, plantes, lointain, Pompli v9 corrigée (blanc, bras) et réellement intégrée au moteur. *Optimisation :* intégrer les `perf/*` relues, mesurer avant/après sur son iPhone (chauffe, pire image, mémoire).
2. **Son** : musique en boucle, pas, saut, eau, ambiances, réactions de Pompli ; à lui faire écouter. *Optimisation :* format, lecture en flux, taille dans l'IPA, coût CPU.
3. **Apprentissage, première tranche jouable** : importer un texte, analyse par OmniRoute, une notion vécue dans le monde, interrupteur ; puis PDF et image. Il faut sa clé dédiée. Peut avancer en parallèle de 1 et 2 (hors rendu). *Optimisation :* analyse hors du fil de rendu, résultat gardé en cache, réseau au repos hors import.
4. **Un jeu, pas une promenade** : interactions avec les habitants, buts, première région du GDD, saut et sprint aboutis, physique. *Optimisation :* habitants lointains simulés à fréquence réduite sans différence visible.
5. **Réalisme** : couleurs, ombres de contact, trame de points, végétation, herbe, ciel, eau, détails ; un sujet à la fois avec image avant/après. *Optimisation :* budget GPU par passe, triangles du village.
6. **Identité** : logo, icône, style des rares éléments d'interface, retrait du panneau de mesure ; après validation du héros et ses consignes. *Optimisation :* taille de l'application.
7. **iPad et appareils plus anciens.** *Optimisation :* mémoire au chargement, paliers par appareil.

## À demander à Valentin

- La clé OmniRoute réservée au jeu (hors du chat).
- Ralentir le héros pour qu'il coure sans bondir ?
- Essayer l'iPad, et dire ce qu'il veut pour le logo.
