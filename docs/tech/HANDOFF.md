# Passation 0.8.0 (moteur)

Base : 0.7.0 (7172e29). Ne pas toucher `art/village/`.

Plan : (1) coût GPU : ordre de tirage (opaque avant ajouré), ciel en panorama calculé au chargement ; (2) HDR jusqu'à MetalFX, courbe tonale dans la passe finale, volume de lumière indirecte cuit (`GIVL`), texture ORM (`TORM`) ; (3) atmosphère et nuages ; (4) matières. Puis références CI, version 0.8.0 (8), IPA sur Drive.

État : analyse faite, implémentation en cours.
Intérieurs : aucun commit village au-delà de 76e6790 au démarrage (rien à intégrer pour l'instant).

## État en cours de route
- Fait et compilé en CI : lumière indirecte cuite, HDR, ORM + reflet spéculaire, ciel panorama, opaques d'abord.
- Nouvelle exigence (cahier, 9125b9f) : photoréalisme. 0.8.0 ne fait qu'une étape (couleurs moins saturées) ; reste : matières photoscannées, `art/nature/` (rien de commité), arbres/rochers/montagnes sans facettes, détails au sol.
- Intérieurs commités (1ac1416, boulangerie, auberge, moulin) : **pas intégrés au moteur** (portes, collisions, tri, lumière à faire).

## 0.8.0 livrée
IPA `noolume-0.8.0-eb962a1-unsigned.ipa` (détails dans `build-ios.md`). Suite, dans l'ordre : mesure iPhone ; matières photoscannées et `art/nature/` ; végétation et relief ; détails au sol ; intérieurs.
