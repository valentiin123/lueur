# Mémoire au chargement et mémoire GPU (branche `perf/memoire`)

## Décodage par morceaux vers Metal (écrit avant le code)
Entrée : le paquet `NPK1` mappé (pages propres). Le chargement donne la liste des morceaux voulus
`(début, longueur, destination)` : sommets et indices vers `MTLBuffer.contents`, chaque couche × niveau de
texture vers une fonction de rappel (`replace`), le reste vers une image « creuse » (`calloc` de la longueur
décodée : les pages non écrites ne sont pas résidentes), ce qui laisse `Site::parse` et ses positions inchangés.
Chaque segment utile est décodé **une fois**, en parallèle : directement dans la destination s'il y tient
entier ; segment `STORED` lu dans le paquet mappé, sans copie ; sinon dans un tampon du fil puis recopié. Un
morceau à cheval sur deux segments (texture) est assemblé dans un tampon libéré dès le rappel.
Coût : O(octets), une fois ; rien par image ; aucun shader. Mémoire sale transitoire : quelques Mo par fil au
lieu de 119 puis 91 Mo. Une copie de moins qu'avant pour ce qui va au GPU.
Écarté : `MTLTexture` privées + blit depuis un tampon (file de commandes au chargement, tampon de la taille
des textures) ; décoder section par section (les segments aux frontières seraient décodés deux fois, moins de
parallélisme) ; changer le format du paquet (inutile).

## Couches de texture en double (écrit avant le code)
`pack_assets.share_layers`, au cook, sur `nature.nnat` : (a) une couche identique à une autre en albédo,
normale et orm est retirée des trois tableaux et les sommets renumérotés (`opaque_1024` 3 → 2) ; (b) les
couches orm identiques restantes sont retirées et une table `ormLayers` (couche → couche orm) est écrite dans
l'en-tête. Comparaison des octets ASTC : mêmes blocs, mêmes pixels. Shader : une lecture de 2 octets dans
un tampon constant par fragment de `nature_solid` qui échantillonne déjà trois textures (coût GPU non mesuré).
Écarté : table lue au sommet (un varying de plus) ; comparaison au chargement (temps de démarrage).

## Icône en double (écrit avant le code)
`Assets.car` contient deux rendus identiques de `icon.png` 1024 × 1024 (2,46 Mo chacun) avec l'entrée unique
« universal » et `TARGETED_DEVICE_FAMILY` 1,2. Le catalogue liste désormais les tailles iPhone et iPad
explicites, réduites (Lanczos) depuis le même 1024, plus une seule `ios-marketing` 1024. Écarté : retirer
l'iPad (changement visible). Effet sur `Assets.car` **non vérifié** (actool : CI).

Segments (ajouté après mesure) : le cook coupe les segments ordinaires autour de l'en-tête (ou de la table), des
en-têtes de texture et des grandes sections, pour qu'aucun ne soit décodé deux fois (sans cela, les lectures
préalables de nature prenaient 30 à 60 ms sur le VPS chargé, contre quelques ms). Format inchangé.

## Résultats (VPS ARM 4 cœurs, paquets refaits depuis l'IPA 0.11 r4, Mo = 10⁶ octets)
| | avant | après |
|---|---|---|
| nature : pic du processus d'essai | 313 | 210 |
| village : pic du processus d'essai | 227 | 141 |
| nature : textures GPU (octets ASTC) | 110,30 | 102,51 (−7,79) |
| nature.nnat brut / paquet | 119,2 / 75,7 | 111,4 / 73,9 |
| village.nvil brut / paquet (+0,1 dû aux coupes) | 91,0 / 22,6 | 91,0 / 22,7 |

Les pics viennent de `core/examples/scatter.rs`, qui imite le chargement (la mémoire « GPU » y est comptée dans les
deux cas) ; ils ne sont pas l'empreinte iOS. **Non mesuré sur iPhone.**

Temps, 31 passes alternées, charge 12 à 15 sur 4 cœurs, ancien → nouveau : CPU du processus, médiane, nature
189 → 187 ms, village 225 → 194 ms ; durée, médiane, 151 → 152 ms et 252 → 213 ms. La charge rend les durées
bruitées : pas de ralentissement observé, gain de démarrage non établi.

Preuves : mode `check` (toutes les lectures, en-têtes compris, comparées au fichier décodé entier : 1400 morceaux
nature, 396 village) ; tests Rust (découpes de 1 octet à tout le fichier, paquet ou brut, fichiers tronqués) ;
`check_layers` (mêmes octets albédo, normale, orm pour chaque sommet ; une table faussée est refusée) puis
`check` (mêmes 28 octets à chaque coin de triangle).

Essai : `python3 scripts/pieces.py x.npk x.txt && cargo run --release --example scatter -- x.npk x.txt check`.

## Limites
- **Swift et Metal non compilés**, pas de CI, aucune image rendue. À vérifier : compilation, images de référence
  (identiques à celles de `release/0.12`), « mémoire (dont Metal) » et « démarrage (ms) » sur iPhone.
- Icône : effet sur `Assets.car` non vérifié (actool), rendu de `sips` non vu.

## Relecture (règle 4, branche `perf/memoire-relue`)
- Corrigé : la table `ormLayers` était liée au tampon de fragment 2, où le sol et les fondus du village lisent
  `rect` ; liée une fois pour la nature, elle l'écrasait. Elle est au tampon 6 (l'eau le relie avant de s'en servir).
- Corrigé : écritures `replace` simultanées sur une même texture. La
  [page Apple](https://developer.apple.com/documentation/metal/mtltexture/1515679-replaceregion) ne les garantit pas :
  un verrou par texture ; le décodage et les textures différentes restent parallèles (comme avant la branche, un fil
  par texture).
- Corrigé : segment vide d'un paquet abîmé (panique, donc arrêt de l'app) ; longueurs et en-têtes de texture abîmés
  (allocation démesurée, lecture hors du fichier des personnages).
- Vérifié : tampons `MTLBuffer` et textures tenus jusqu'à la fin du décodage ; `Site::parse` ne lit pas les sections
  envoyées à Metal.
- Démarrage : non mesuré ; le verrou et les lectures du paquet faites sous lui sont à surveiller sur iPhone.

## Réunion avec `release/0.12`
Fait dans `perf/memoire-relue` (`release/0.12` à `8c34611`, sans conflit) : pour réunir, fusionner cette branche dans
`release/0.12`. `.github/workflows/engine.yml` reste celui de `release/0.12` : `make_app_assets.py` se sert de
`sips` quand Pillow manque (Lanczos avec Pillow). Les paquets doivent être recuits pour partager les couches (le
cache CI de nature suit `pack_assets.py`). Rejoué sur des paquets 0.12 : `pack_assets.py` (contrôles compris) puis
`scatter … check`, 1400 morceaux nature et 396 village égaux ; tests Rust de `core` et `core/ffi` verts.
Comparaison d'anciens shaders (`engine/Tests/reference/shaders-baseline`) : des shaders d'avant cette branche
ignorent `ormLayers` et liraient de mauvaises couches orm sur des paquets recuits ; avancer la référence après la
réunion avant de se fier à cette comparaison.
