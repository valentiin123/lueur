"""What the pack contains. One line per source asset (CC0 only)."""

# Poly Haven photoscanned models. category, then recipe options for build.py.
MODELS = {
    # trees
    "tree_small_02": "tree", "fir_sapling_medium": "tree", "pine_sapling_small": "tree",
    # bushes
    "shrub_01": "bush", "shrub_02": "bush", "shrub_04": "bush",
    # grasses and plants
    "grass_medium_01": "grass", "grass_medium_02": "grass",
    "fern_02": "plant", "nettle_plant": "plant", "dandelion_01": "plant",
    "celandine_01": "plant", "shrub_sorrel_01": "plant",
    "moss_01": "moss",
    # rocks
    "rock_moss_set_01": "rock", "rock_moss_set_02": "rock", "boulder_01": "rock",
    "rock_09": "pebble", "stone_01": "pebble",
    # wood
    "tree_stump_01": "wood", "tree_stump_02": "wood", "dead_tree_trunk": "wood",
    "dead_tree_trunk_02": "wood", "dry_branches_medium_01": "wood", "pine_roots": "wood",
    "bark_debris_01": "litter",
}

# Poly Haven ground and bark materials (colour, normal, occlusion-roughness-height/metal).
MATERIALS = [
    "forrest_ground_01", "forest_leaves_02", "leaves_forest_ground", "rocky_trail",
    "brown_mud_03", "gravel_ground_01", "mossy_rock", "leafy_grass", "bark_brown_02",
]

# ambientCG photoscanned leaf atlases: fallen leaves.
ATLASES = ["LeafSet008", "LeafSet011", "LeafSet012", "LeafSet030"]
