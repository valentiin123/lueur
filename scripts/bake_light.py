"""Indirect light of the village, baked once: a volume of probes holding the
visibility of the sky (a) and the sunlight bounced off walls and ground (rgb).

The volume spans x, z in [-half, half] and y in [0, HEIGHT] of village space,
one probe every SPACING metres. Read by Scene.metal (`indirect`)."""

import struct

import numpy as np
from PIL import Image

SPACING, HEIGHT, VOXEL = 0.5, 8.0, 0.25
SUN = np.array([-0.74, 0.15, 0.40]) / np.linalg.norm([-0.74, 0.15, 0.40])  # core/src/game.rs
SUN_LIGHT = np.array([2.3, 1.4, 0.8], "f4")   # dusk
SKY_LIGHT = np.array([0.26, 0.34, 0.62], "f4")
# Lamps: colour of a flame, and the range of the volume (Scene.metal).
LAMP = np.array([1.0, 0.58, 0.24], "f4")
LAMP_RANGE = 6.0
RAYS = 72


def voxels(source, p, read_glb, half):
    shape = (int(2 * half / VOXEL), int((HEIGHT + 2) / VOXEL), int(2 * half / VOXEL))
    density = np.zeros(shape, "f4")
    albedo = np.zeros(shape + (3,), "f4")
    normal = np.zeros(shape + (3,), "f4")
    weight = np.zeros(shape, "f4")
    sheet = np.asarray(Image.open(source / "textures" / "albedo.png").convert("RGB"), "f4") / 255.0
    t = sheet.shape[0] // 4
    layer_mean = np.array([(sheet[i // 4 * t:(i // 4 + 1) * t, i % 4 * t:(i % 4 + 1) * t] ** 2.2).mean((0, 1))
                           for i in range(16)], "f4")
    rng = np.random.default_rng(5)
    cache = {}

    def samples(file, foliage):
        if file not in cache:
            g = read_glb(source / file)
            tri = g["indices"].reshape(-1, 3)
            a, b, c = (g["POSITION"][tri[:, k]] for k in range(3))
            cross = np.cross(b - a, c - a)
            area = np.linalg.norm(cross, axis=1) * 0.5
            count = np.floor(area * 3.0 / VOXEL ** 2 + rng.random(len(area))).astype(int)
            pick = np.repeat(np.arange(len(tri)), count)
            u, v = rng.random(len(pick)), rng.random(len(pick))
            u, v = np.where(u + v > 1, 1 - u, u), np.where(u + v > 1, 1 - v, v)
            point = a[pick] + (b - a)[pick] * u[:, None] + (c - a)[pick] * v[:, None]
            first = tri[pick, 0]
            tint = g["COLOR_0"][first, :3] / 65535.0
            if foliage:
                colour = tint * 0.35
            else:
                layer = np.clip(np.round(g["TEXCOORD_1"][first, 0]), 0, 15).astype(int)
                colour = np.minimum(layer_mean[layer] * tint * 1.72, 0.84)
            up = cross[pick] / np.maximum(area[pick, None] * 2, 1e-9)
            cache[file] = point, colour.astype("f4"), up.astype("f4")
        return cache[file]

    def splat(entry, x, y, z, yaw, scale):
        for key, foliage in (("opaque", False), ("foliage", True)):
            if key not in entry:
                continue
            point, colour, up = samples(entry[key]["file"], foliage)
            c, s = np.cos(yaw), np.sin(yaw)
            turn = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
            world = point @ turn.T * scale + (x, y, z)
            cell = np.floor((world + (half, 2.0, half)) / VOXEL).astype(int)
            ok = np.all((cell >= 0) & (cell < shape), axis=1)
            at = np.ravel_multi_index(cell[ok].T, shape)
            # Foliage lets most of the light through.
            np.maximum.at(density.reshape(-1), at, 0.22 if foliage else 1.0)
            np.add.at(weight.reshape(-1), at, 1.0)
            for k in range(3):
                np.add.at(albedo[..., k].reshape(-1), at, colour[ok, k])
                np.add.at(normal[..., k].reshape(-1), at, (up @ turn.T)[ok, k])

    for name, entry in p["kit"].items():
        for x, y, z, yaw, scale in p["instances"].get(name, []):
            splat(entry["lods"][0], x, y, z, yaw, scale)
    for sector in p["sectors"].values():
        if sector.get("kind") != "horizon":
            splat(sector["lods"][0], 0, 0, 0, 0, 1)
    albedo /= np.maximum(weight, 1)[..., None]
    normal /= np.maximum(np.linalg.norm(normal, axis=3), 1e-6)[..., None]
    return density, albedo, normal


def march(density, start, direction, half, distances):
    """Transmittance from every start point and the first solid voxel met (-1: none)."""
    shape = np.array(density.shape)
    flat = density.reshape(-1)
    through = np.ones(len(start), "f4")
    hit = np.full(len(start), -1, "i8")
    base = (start + (half, 2.0, half)) / VOXEL
    for d in distances:
        cell = np.floor(base + direction * (d / VOXEL)).astype(np.int32)
        inside = ((cell[:, 0] >= 0) & (cell[:, 0] < shape[0]) & (cell[:, 1] >= 0) & (cell[:, 1] < shape[1])
                  & (cell[:, 2] >= 0) & (cell[:, 2] < shape[2]))
        index = (cell[:, 0] * shape[1] + cell[:, 1]) * shape[2] + cell[:, 2]
        occupied = np.where(inside, flat[np.where(inside, index, 0)], 0.0)
        first = (occupied > 0.5) & (hit < 0) & (through > 0.3)
        hit[first] = index[first]
        through *= 1.0 - occupied
    return through, hit


def bake(source, p, read_glb):
    half = float(p["half_extent"])
    density, albedo, normal = voxels(source, p, read_glb, half)
    # Radiance leaving each solid voxel: sun where it sees it, plus some sky.
    solid = np.flatnonzero(density.reshape(-1) > 0.5)
    centre = (np.array(np.unravel_index(solid, density.shape)).T + 0.5) * VOXEL - (half, 2.0, half)
    seen, _ = march(density, centre + SUN * VOXEL * 1.8, SUN, half, np.arange(0.0, 14.0, 0.25))
    n = normal.reshape(-1, 3)[solid]
    facing = np.maximum(n @ SUN, 0.0)
    leaving = albedo.reshape(-1, 3)[solid] * (SUN_LIGHT * (facing * seen)[:, None]
                                              + SKY_LIGHT * (0.25 + 0.35 * np.maximum(n[:, 1], 0))[:, None])
    radiance = np.zeros((density.size, 3), "f4")
    radiance[solid] = leaving

    nx = nz = int(2 * half / SPACING)
    ny = int(HEIGHT / SPACING)
    z, y, x = np.meshgrid(np.arange(nz), np.arange(ny), np.arange(nx), indexing="ij")
    probes = (np.stack([x, y, z], -1).reshape(-1, 3) + 0.5) * SPACING - (half, 0.0, half)
    sky = np.zeros(len(probes), "f4")
    bounce = np.zeros((len(probes), 3), "f4")
    total = 0.0
    # Fibonacci sphere.
    for i in range(RAYS):
        up = 1 - (i + 0.5) * 2 / RAYS
        ring, turn = np.sqrt(1 - up * up), i * 2.39996323
        d = np.array([ring * np.cos(turn), up, ring * np.sin(turn)])
        reach = np.array([0.35, 0.6, 0.85, 1.1, 1.4, 1.75, 2.15, 2.6, 3.1, 3.7, 4.4, 5.2, 6.2, 7.4, 9.0, 11.0])
        through, hit = march(density, probes, d, half, reach)
        w = max(up, 0.0)
        sky += through * w
        total += w
        found = hit >= 0
        bounce[found] += radiance[hit[found]]
        # Downward rays that left the village meet open grass.
        if up < -0.2:
            bounce[~found] += np.array([0.10, 0.14, 0.04], "f4")
    sky /= total
    bounce /= RAYS

    # A probe buried in a wall takes the light of its free neighbours.
    buried = density[tuple(np.floor((probes + (half, 2.0, half)) / VOXEL).astype(int).T)] > 0.5
    volume = np.concatenate([bounce, sky[:, None]], 1).reshape(nz, ny, nx, 4)
    valid = (~buried).reshape(nz, ny, nx).astype("f4")
    for _ in range(3):
        acc = np.zeros_like(volume)
        count = np.zeros_like(valid)
        for axis in range(3):
            for step in (-1, 1):
                acc += np.roll(volume * valid[..., None], step, axis)
                count += np.roll(valid, step, axis)
        fill = (valid == 0) & (count > 0)
        volume[fill] = acc[fill] / count[fill][:, None]
        valid[fill] = 1
    out = np.empty(volume.shape, "u1")
    out[..., :3] = np.round(np.sqrt(np.clip(volume[..., :3] / 2.0, 0, 1)) * 255)
    out[..., 3] = np.round(np.clip(volume[..., 3], 0, 1) * 255)
    print("light volume %dx%dx%d, mean sky %.2f, bounce %.3f, buried %d"
          % (nx, ny, nz, sky.mean(), bounce.mean(), buried.sum()))
    return struct.pack("<4I", nx, ny, nz, 0) + out.tobytes(), density


def lamps(density, lights, half):
    """Every lamp of the village baked into two volumes on the probe grid of the
    indirect light: irradiance (rgb, square root) and mean direction towards the
    light (rgb) with how directed it is (a). The shader reads both once, however
    many lamps there are. Cost here: one march per probe in reach of a lamp."""
    nx = nz = int(2 * half / SPACING)
    ny = int(HEIGHT / SPACING)
    colour = np.zeros((nz, ny, nx, 3), "f4")
    toward = np.zeros((nz, ny, nx, 3), "f4")
    weight = np.zeros((nz, ny, nx), "f4")
    origin = np.array([-half, 0.0, -half])
    size = np.array([nx, ny, nz])
    for light in lights:
        at = np.array(light["position"], "f4")
        reach = float(light["radius"]) * 1.8
        low = np.maximum(np.floor((at - reach - origin) / SPACING).astype(int), 0)
        high = np.minimum(np.ceil((at + reach - origin) / SPACING).astype(int), size)
        if np.any(low >= high):
            continue
        z, y, x = np.meshgrid(*(np.arange(low[k], high[k]) for k in (2, 1, 0)), indexing="ij")
        ids = np.stack([x, y, z], -1).reshape(-1, 3)
        probe = (ids + 0.5) * SPACING + origin
        d = at - probe
        length = np.maximum(np.linalg.norm(d, axis=1), 1e-3)
        near = length < reach
        ids, probe, d, length = ids[near], probe[near], d[near], length[near]
        direction = d / length[:, None]
        # Walls stop the light; the first and last steps are the lamp itself.
        through = np.ones(len(probe), "f4")
        for step in np.arange(0.3, reach, VOXEL):
            walking = step < length - 0.35
            if not walking.any():
                break
            cell = np.floor((probe[walking] + direction[walking] * step + (half, 2.0, half)) / VOXEL).astype(int)
            cell = np.clip(cell, 0, np.array(density.shape) - 1)
            through[walking] *= 1.0 - density[tuple(cell.T)] * 0.9
        fall = (1 - (length / reach) ** 2) ** 2 / (0.35 + length ** 2 * 0.55)
        power = float(light["power"]) * fall * through * 2.2
        where = (ids[:, 2], ids[:, 1], ids[:, 0])
        np.add.at(colour, where, LAMP * power[:, None])
        np.add.at(toward, where, direction * power[:, None])
        np.add.at(weight, where, power)
    directed = np.linalg.norm(toward, axis=3)
    out = np.zeros((nz, ny, nx, 4), "u1")
    out[..., :3] = np.round(np.sqrt(np.clip(colour / LAMP_RANGE, 0, 1)) * 255)
    out[..., 3] = 255
    aim = np.zeros((nz, ny, nx, 4), "u1")
    aim[..., :3] = np.round((toward / np.maximum(directed, 1e-6)[..., None] * 0.5 + 0.5) * 255)
    aim[..., 3] = np.round(np.clip(directed / np.maximum(weight, 1e-6), 0, 1) * 255)
    print("lamp volumes %dx%dx%d, %d lamps, lit probes %d" % (nx, ny, nz, len(lights), (weight > 0.05).sum()))
    return struct.pack("<4I", nx, ny, nz, 0) + out.tobytes() + aim.tobytes()
