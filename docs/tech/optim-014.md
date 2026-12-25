# 014 : personnages empaquetés, ordre des plantes

Branche `perf/suite-014`, depuis `perf/integration-013` (f3caa97). **Swift : non compilé.** Ni CI ni iPhone.
La règle 1 n'a pas été tenue : cette note a été écrite après le code, pas avant. Relecture (règle 4) à faire.

## 1. `characters.nchr`
Algorithme : paquet `NPK2` = segments de `NPK1` + CRC-32 de tout le fichier. Sommets de 24 octets : différences
(u16 zigzag pour position et uv, octets pour le reste) puis plans d'octets ; indices : filtre « suivant − indice »
(le décodeur Rust accepte tout ordre ; le décodeur Python a été corrigé pour) ; le reste : zstd 19. Rien n'est
renuméroté : le fichier décodé est celui de la cuisson.
Coût : O(octets), une fois au chargement, sur tous les cœurs ; rien par image. CRC vérifié à chaque appel de
décodage (4 au chargement). Géométrie et textures décodées droit dans Metal, seuls les 0,6 Mo d'en-tête en `Data`.
Écarté : renumérotation des sommets (octets différents de la cuisson) ; `NPK1` seul (un octet altéré dans la table
ou un segment non compressé passait).

Mesuré sur le fichier cuit du 25/12 (VPS) :
- 20 003 264 -> 9 155 811 octets. Compressé par gzip -9 (proche de l'IPA) : 11,17 Mo -> 9,15 Mo : **le gain dans l’IPA est d’environ 2 Mo**, pas 10,8 ; installé, 10,8 Mo.
- Décodage Rust : 15 ms (meilleur de 5). Sorties Rust et Python identiques à l'original (`cmp`).
- Lecture par morceaux comme le moteur (`scatter check`) : 237 morceaux égaux.
- Refus : 211/211 troncatures, 672/672 bits inversés, 1 allongement, par le Rust et le Python, sans plantage.

## 2. Plantes pleines avant les plantes en fondu : non retenu, aucun code
La scène écrit la profondeur avec `.greater` : à égalité, le premier dessiné gagne. Avancer un dessin plein devant
un dessin en fondu change donc le gagnant partout où leurs profondeurs sont égales. Ce sont des instances
différentes, qui se chevauchent et se traversent librement : rien n'interdit deux profondeurs `depth32Float`
identiques le long d'une intersection. Pas de preuve possible, donc pas de changement (lecture du code ; aucun cas
reproduit). Le bouton A/B « Plantes pleines » existant ne change pas.

## Reste
Compiler et tester le Swift (CI), chargement et mémoire sur iPhone. Relecture faite : `integration-013.md`, « 014 ».
