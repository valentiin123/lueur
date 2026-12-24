# Règles du moteur

Demande de Valentin (24/12) : tout optimiser à fond, sans code écrit à la va-vite ; chaque traitement est à revoir et réanalysé, avec les algorithmes les plus optimisés possible, sans travail refait à chaque fois ni calculs inutiles qui font chauffer.

Elles s'appliquent à tout changement dans `engine/`, `core/` et `app/`.

1. **Avant de coder** un effet ou un traitement : écrire son algorithme, sa complexité, ce qu'il coûte par image (par pixel, sommet ou instance) et les variantes écartées.
2. **Rien de recalculé sans raison** : ce qui ne change pas se calcule au cook, sinon au chargement, sinon à basse fréquence, et seulement en dernier à chaque image.
3. **Mesurer avant et après**, passe par passe. Ce qui n'est pas mesurable sans iPhone est marqué « non mesuré » et affiché dans le panneau pour sa prochaine capture.
4. **Relecture par un agent qui n'a pas écrit le code**, avant livraison : calculs redondants, allocations par image, précision inutile, surdessin, états de rendu, synchronisations.
5. **Pas de gain de performance obtenu en retirant de la qualité** (règle « Qualité et cadence » du cahier des charges).
6. Une IPA n'est livrée qu'avec ses limites écrites.
