# Relecture de la 0.9.0 (règle 4)

Diff `eb962a1..ce9af14` (`engine/`, `core/`, `app/`, `scripts/`), lecture seule. Lignes au commit `ce9af14`.

**Verdict : rien trouvé qui bloque l'essai.** Aucun plantage certain. Un défaut visible est à attendre aux portes (n° 1). Rien n'a été exécuté sur Metal ni sur iPhone.

« Vérifié » : sonde Rust temporaire sur une copie de `ce9af14`, village cuit depuis `art/village/out` du clone (peut différer de celui de l'IPA). « Lu » : par le code seul.

## Moyenne

### 1. Porte ouverte alors que la pièce meublée n'est pas dessinée
- Où : `core/src/village.rs:703` et `708`.
- La porte s'ouvre si le marcheur est à moins de 2,5 m. La pièce n'apparaît que si l'**œil** est à moins de 6 m, et la caméra est 5,2 m derrière le marcheur.
- Scénario : arriver face à une porte, à 2,4 m, tangage par défaut. **Vérifié** : 13 portes sur 17 ont alors l'œil à plus de 6 m de la pièce (jusqu'à 7,4 m), donc porte ouverte et pièce absente. **Supposé** (non rendu) : on voit dans une coque vide ou à travers la maison, puis la pièce surgit.
- Correction : `wanted_shown = inside || state.wanted_open || state.open > 0.0 || far < …`.

### 2. Ombres marquées « dessinées » alors que l'image est abandonnée
- Où : `core/src/game.rs:367-374`, `engine/.../Renderer.swift:546`.
- Le cœur mémorise la clé avant le rendu. Si `currentDrawable` est nil (ligne 546, après l'encodage des ombres), ou si une erreur survient sur les cibles ou les pipelines, le tampon n'est jamais soumis. La même perte arrive si le GPU rejette le tampon (passage en arrière-plan).
- Scénario : à l'arrêt, les cascades restent anciennes, ou non initialisées si c'est la première image, jusqu'à ce que la clé change (marcher ; la lointaine attend en plus son tour, 1 sur 6).
- **Lu** ; la fréquence sur iPhone est inconnue.
- Correction : sur abandon ou `commands.error`, appeler une fonction du cœur qui remet `near_key` et `far_key` à 0 (lever un drapeau depuis le completion handler, l'appliquer sur le fil principal).

## Faible

### 3. Panneau : la rangée de 8 boutons déborde probablement sur iPhone 13
- Où : `app/Sources/Panel.swift:48-51`.
- **Supposé** (calcul) : environ 785 pt demandés pour environ 710 pt utiles en paysage. Titres tronqués possibles, dont « Courbe » ou « Comparer … ».
- Correction : deux rangées.

### 4. Caméra d'intérieur souvent collée au point visé
- Où : `core/src/village.rs:530-570`.
- **Vérifié** : selon la pièce, 5 à 25 % des couples position/direction donnent un bras de moins de 0,5 m. Aucun œil dans un mur.
- **Lu** : le mobilier n'est pas testé par la caméra, elle peut donc entrer dans un meuble haut.
- Correction : à juger au doigt ; sinon relever l'œil quand le bras raccourcit, et ajouter les meubles hauts.

## Coûts inutiles (lus, gain faible, non mesuré séparément)
- `village.rs:590` : `hidden` parcourt les 17 pièces pour chaque occulteur, à chaque objet testé. Précalculer un booléen par occulteur.
- `village.rs:699` et `744` : `special` alloué à chaque image, puis `contains` linéaire (51 entrées) sur 2 709 instances. Drapeau calculé au chargement.
- `village.rs:648` : la liste lointaine du village est construite et copiée vers le GPU à chaque image, pour un usage au plus 1 image sur 6. Passer `update_far`, comme pour les plantes (garder le dernier total).
- La passe « village » complète prend 0,59 ms sur le VPS : ces trois points restent petits.

## Vérifié sans défaut
- **Sortie des 17 intérieurs** : parcours exhaustif avec `resolve` depuis la rue, aucun point atteignable d'où l'on ne peut pas ressortir.
- **Chutes** : sol et plancher concordent (écart constant de 5 cm) dans les 17 pièces, étage compris.
- **Ombres des pièces** : les pièces meublées ne projettent pas d'ombre (pas de surcoût caché).

## Lu sans défaut
- Tri par cellule : sphère englobante conservatrice, boîtes d'ombre comprises ; test d'équivalence présent.
- Cascades : la lointaine reçoit bien les projeteurs de la zone proche montrée ; fondu recentré (`detail.yz`) ; marge de 4,5 m inférieure aux 5,5 m de débord.
- Clé d'ombre : nœuds, plantes et village couverts ; les portes projettent toujours la porte fermée (limite déjà écrite).
- Table de courbe et chronomètre : synchronisations correctes, pas d'allocation notable par image hors lecture 1 sur 7.
- Mémoire : ombre proche +9,4 Mo ; 2560² est loin des limites de l'A15.
