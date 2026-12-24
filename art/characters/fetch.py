#!/usr/bin/env python3
"""Downloads the third-party sources of the villagers into build/cache/ and checks their SHA-256.

Licences (checked on 2026-12-24, see README.md): MakeHuman / MPFB assets CC0 1.0; CMU motion capture
(cgspeed BVH conversion): free for use, including commercial.
"""
import hashlib
import os
import urllib.request

from common import CACHE

FILES = {
    "mh/assets.zip": ("https://files.makehumancommunity.org/asset_packs/makehuman_system_assets/makehuman_system_assets_cc0.zip",
        "b542127a8e25547c7c29c19f2d1d2adb9a664c80396ecd694095dbc8028a0107"),
    "mh/base.obj": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/3dobjs/base.obj",
        "8e761e6624b8f54536409135d1636da63b32486a90d4897f84e121d144f6fb4c"),
    "mh/rig.cmu_mb.json": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/rigs/standard/rig.cmu_mb.json",
        "a751d730091304de2a7f7407a57976e86f71f75125e21fa2626ca5c661a6ad68"),
    "mh/weights.cmu_mb.json": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/rigs/standard/weights.cmu_mb.json",
        "e349f27b120b848858fca21c386b257de0b93e7ec26113f6dd2e8caa8ce11e9b"),
    "mocap/08_11.bvh": ("https://raw.githubusercontent.com/una-dinosauria/cmu-mocap/09a07f54f3bbb58797325f009282d0b2048a2871/data/008/08_11.bvh",
        "bfae5b6a26ade217c171e3ba028d8a01af9f95e908328e611bd7d9c2a8616d9c"),
    "mocap/09_01.bvh": ("https://raw.githubusercontent.com/una-dinosauria/cmu-mocap/09a07f54f3bbb58797325f009282d0b2048a2871/data/009/09_01.bvh",
        "90641ccca814b9d8d59f63576a548bb5612477364462d142a9f741268fbe3b78"),
    "mocap/18_08.bvh": ("https://raw.githubusercontent.com/una-dinosauria/cmu-mocap/09a07f54f3bbb58797325f009282d0b2048a2871/data/018/18_08.bvh",
        "b57e6ba15cf2bde4e6e4233da53425dde6d91952fb2bff17a89c5fce18a1a0ce"),
    "mocap/111_37.bvh": ("https://raw.githubusercontent.com/una-dinosauria/cmu-mocap/09a07f54f3bbb58797325f009282d0b2048a2871/data/111/111_37.bvh",
        "96578c5750c486a25b6cd2b39beae88fd04829e925992f9e6f3e3629b95b046f"),
    "mocap/137_28.bvh": ("https://raw.githubusercontent.com/una-dinosauria/cmu-mocap/09a07f54f3bbb58797325f009282d0b2048a2871/data/137/137_28.bvh",
        "10ee250f5676265860a4fa4bad8c5d74af7116c038f9fea998e1bbd7f4d395ad"),
    "mh/targets/african-female-young.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/african-female-young.target.gz",
        "1147ae55ecb0f66bade3f45176b3af187e265878322db172ad1090e9f3108e84"),
    "mh/targets/universal-female-young-averagemuscle-averageweight.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/universal-female-young-averagemuscle-averageweight.target.gz",
        "30046c85a461249824548d5319d74c16392842a1ee00ca9a4485ea3eeb06e2e8"),
    "mh/targets/universal-female-young-averagemuscle-minweight.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/universal-female-young-averagemuscle-minweight.target.gz",
        "5c65527e5d6e83b98ffa3da5bd61372eff70f89e95585bdacd0e3f70e48062aa"),
    "mh/targets/universal-female-young-averagemuscle-maxweight.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/universal-female-young-averagemuscle-maxweight.target.gz",
        "eaec00c7fe67738765170b94648e6cdf1078ff15a2c0f745645750eb6fef45bf"),
    "mh/targets/female-young-averagemuscle-averageweight-minheight.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/height/female-young-averagemuscle-averageweight-minheight.target.gz",
        "74ac00a058c43d5779169897234ed90cf3570ece15b13f1497afee68527c2504"),
    "mh/targets/female-young-averagemuscle-averageweight-maxheight.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/height/female-young-averagemuscle-averageweight-maxheight.target.gz",
        "fd692c1dc10a8b1d791436bb034e1f1cfcb18bee722e9f5df07656553dec4116"),
    "mh/targets/caucasian-male-old.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/caucasian-male-old.target.gz",
        "123cb7758c86aa2aa71d80ea0c8f5f4b3e96f394180edc1682e34720c4949df6"),
    "mh/targets/universal-male-old-averagemuscle-averageweight.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/universal-male-old-averagemuscle-averageweight.target.gz",
        "3721ecc3f7a6af1d7c22ef20c709b1d37402445b3d203fe31e762b12356b59a6"),
    "mh/targets/universal-male-old-averagemuscle-minweight.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/universal-male-old-averagemuscle-minweight.target.gz",
        "c9698e079ab31870666948b804c1f3b633338c16a216e2494ede7809969dee40"),
    "mh/targets/universal-male-old-averagemuscle-maxweight.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/universal-male-old-averagemuscle-maxweight.target.gz",
        "185c7fba104d170770240e8700f0ff8ea03b348412af7f3496d6f047d50beb39"),
    "mh/targets/male-old-averagemuscle-averageweight-minheight.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/height/male-old-averagemuscle-averageweight-minheight.target.gz",
        "4d218544db9bf485b3c7290086960d8f4987f9142fb95968d454d5e38cbb3c0c"),
    "mh/targets/male-old-averagemuscle-averageweight-maxheight.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/height/male-old-averagemuscle-averageweight-maxheight.target.gz",
        "c522d7c8595c9c3f1ef21ec9c087f060c13f12c54c616d482e5da3296dca02b8"),
    "mh/targets/asian-male-young.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/asian-male-young.target.gz",
        "0928ed8b9f08f60afb9884cf9e9f33a939ed3a85d7f136de9ccc88a76981d6d7"),
    "mh/targets/universal-male-young-averagemuscle-averageweight.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/universal-male-young-averagemuscle-averageweight.target.gz",
        "e814651195c53971503d9823d6841216718a561951ef064f81d132297f4fa494"),
    "mh/targets/universal-male-young-averagemuscle-minweight.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/universal-male-young-averagemuscle-minweight.target.gz",
        "e4a993057e265088e082ee2aeccc860505e759b27251dc63a78314e1f8c78a16"),
    "mh/targets/universal-male-young-averagemuscle-maxweight.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/universal-male-young-averagemuscle-maxweight.target.gz",
        "13b79074ecf00a0d028495a51865ae9e86c06b5801b6a614257b455ffbec7d10"),
    "mh/targets/male-young-averagemuscle-averageweight-minheight.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/height/male-young-averagemuscle-averageweight-minheight.target.gz",
        "8d62bfc00708e12589d4c59204cb75cd529c49f3c7c48930ce14361c1237c268"),
    "mh/targets/male-young-averagemuscle-averageweight-maxheight.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/height/male-young-averagemuscle-averageweight-maxheight.target.gz",
        "d9cfea6360e29628fdcaeb1991ba1fb11f64e4ae5067cd7d0ebc494e393d83e5"),
    "mh/targets/caucasian-female-old.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/caucasian-female-old.target.gz",
        "2f2e27968953da08ab3bb048ce178e2936e32856f65f397968499567d3afd08f"),
    "mh/targets/universal-female-old-averagemuscle-averageweight.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/universal-female-old-averagemuscle-averageweight.target.gz",
        "e592836eee975b83de976b30a04444a36c1f4da7abe8c7c910e751926f040a7e"),
    "mh/targets/universal-female-old-averagemuscle-minweight.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/universal-female-old-averagemuscle-minweight.target.gz",
        "6714a95eb7af3b1247b4bf0446f8dfd57731362cc171dbbbdca97291c5dfe55a"),
    "mh/targets/universal-female-old-averagemuscle-maxweight.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/universal-female-old-averagemuscle-maxweight.target.gz",
        "020f83918f355e2a6a5b46d4707c0fa6a713c0e2923d686cb0f999978c34d956"),
    "mh/targets/female-old-averagemuscle-averageweight-minheight.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/height/female-old-averagemuscle-averageweight-minheight.target.gz",
        "31c678faff860afeb92215d2d8d77d6a159a21aaa138fe490ff25404431d07b5"),
    "mh/targets/female-old-averagemuscle-averageweight-maxheight.target.gz": ("https://raw.githubusercontent.com/makehumancommunity/mpfb2/30c159e4632ce72a6c0c6ec9650987cf432608cc/src/mpfb/data/targets/macrodetails/height/female-old-averagemuscle-averageweight-maxheight.target.gz",
        "4fd925a528f349cdc1f4bade8163b487c1ed940e4d6e5f127fb0749398a78af0"),
}


def fetch():
    for name, (url, digest) in FILES.items():
        path = os.path.join(CACHE, name)
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            request = urllib.request.Request(url, headers={"User-Agent": "noolum-art"})
            with urllib.request.urlopen(request, timeout=900) as response, open(path + ".part", "wb") as out:
                while chunk := response.read(1 << 20):
                    out.write(chunk)
            os.replace(path + ".part", path)
        with open(path, "rb") as fh:
            found = hashlib.file_digest(fh, "sha256").hexdigest()
        if found != digest:
            raise SystemExit(f"{name}: SHA-256 {found}, expected {digest}")


if __name__ == "__main__":
    fetch()
    print(len(FILES), "files verified")
