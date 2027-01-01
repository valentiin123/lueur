# Posture de marche et de course de Pompli (audit-05, point 1)

## Algorithme
Cisaillement horizontal de la pose au repos, dans `pompli_deform` :
`h = z/H`, `u = clamp((h - 0,12) / 0,88, 0, 1)`,
`y += -BOW * 16u²(1-u)² + TRAIL * u²(3-2u)` (-Y : l'avant).
Pente nulle aux deux bouts, rien sous h = 0,12 (pieds), volume conservé.
La normale de la peau et des mèches reçoit la transposée inverse :
`n.z -= n.y * dy/dz`.

`BOW`, `TRAIL` : marche 0,045 / 0,028, course 0,065 / 0,040, sprint
0,080 / 0,052 ; `LEAN_Y` nul à ces allures. `TRAIL` passe par un 10e ressort
(2,8 Hz, amortissement 0,55), cible `TRAIL + 0,004 × accélération avant`,
bornée à 0..0,07. Héros seul : les habitants gardent leur penché.

Transport : `arms[0][1].w` (BOW) et `arms[0][2].w` (TRAIL), libres. `lod.zw`,
proposé par l'audit, est pris par les habitants (ruban aplati, accessoire).

## Coût
Processeur : un ressort de plus (240 pas/s), O(1), aucune allocation.
GPU : une dizaine d'opérations par appel de déformation (peau, visage,
mèches), O(sommets) ; 0 triangle, 0 mémoire, `Uniform` de même taille.
Non mesuré sur iPhone.

## Écarté
Squelette ou maillages par allure (mémoire) ; rotation par tranches (volume
non conservé, sinus par sommet) ; poids `(z/H)²` actuel (la tête plonge).
