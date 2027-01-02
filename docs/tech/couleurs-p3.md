# Couleurs P3 : lanternes et fleurs (validées le 02/01)

Simulation et table : Drive `08-creations/couleurs-p3/`. Validés : lanternes et fleurs seulement.
Choisi ensuite (02/01) : habitants +30 % (`pompli_final`, après le grade existant, même facteur sur les trois canaux,
`coat.w` 1 ; une multiplication par pixel d'habitant). Halo et flaque inchangés. Contrôles : `testVillagerGainKeepsHueAndHero`,
`coat_w_is_zero_for_the_hero_and_one_for_each_villager`. Les canaux les plus clairs peuvent passer 0,95 et entrer dans
l'épaule de la courbe de tons.

Non appliqués : feuillage, eau, ciel, Pompli. Pelages inchangés.

| Élément | Traitement (`Scene.metal`) | Coût |
|---|---|---|
| vitres, reflet de lampe, nénuphars, pétales au sol et du pré | constantes de la table, sRGB linéaire étendu | nul |
| verres des lampes et bocaux chauds | `purer`, pureté ×1,4 au moins | quelques opérations par pixel de verre |
| fleurs du cœur (espèces 5 à 8) | `vivid` | idem, par pixel de plante fleurie |
| fleurs du village (atlas, rangée 1 et cases 8, 9) | `vivid` | idem |
| chélidoine, pissenlit (`box.low.w`, `Nature.swift`) | `vivid` | un test par pixel de feuillage scanné |

- `purer` garde la luminance ; la teinte est gardée à peu près (RVB linéaire, pas OKLab comme la simulation).
- `vivid` ne touche ni blanc, ni crème, ni vert. Rien de recuit, aucune mémoire ajoutée. Coût GPU non mesuré.
- Les lanternes des habitants et les lueurs à ramasser de la table n'existent plus (`glow.rs` retiré) : rien à appliquer.
- SDR : la passe d'écran coupe les composantes négatives ; seuls les éléments ci-dessus changent.
- Non vérifié : MetalFX avec composantes négatives, rendu sur iPhone.

## État CI (02/01, run 53333328758)

Rust, compilation Swift/Metal, `testHDRPassShowsTheSDRColours` et `testVillagerGainKeepsHueAndHero` passent.
Ouvert : `testHDRTargetKeepsThePicture` échoue (1175 pixels, plafond 329) alors qu'il passe sans les couleurs
(run 53330723848). Cause probable, non prouvée : les couleurs hors sRGB, gardées en HDR et coupées en SDR.
Seuil inchangé. Les autres échecs de rendu existent aussi sans les couleurs.
