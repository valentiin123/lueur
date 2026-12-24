#!/usr/bin/env python3
"""Asset catalog of the app (icon, launch image) from the engine's own renders.

usage: make_app_assets.py <directory with launch.png and icon.png>
"""
import json
import shutil
import sys
from pathlib import Path

CATALOG = Path(__file__).resolve().parent.parent / "app/Generated/Assets.xcassets"
INFO = {"author": "xcode", "version": 1}


def write(folder, images):
    folder.mkdir(parents=True, exist_ok=True)
    content = {"info": INFO} | ({"images": images} if images else {})
    (folder / "Contents.json").write_text(json.dumps(content, indent=1))


source = Path(sys.argv[1])
write(CATALOG, None)
write(CATALOG / "AppIcon.appiconset",
      [{"filename": "icon.png", "idiom": "universal", "platform": "ios", "size": "1024x1024"}])
write(CATALOG / "LaunchImage.imageset", [{"filename": "launch.png", "idiom": "universal"}])
shutil.copy(source / "icon.png", CATALOG / "AppIcon.appiconset/icon.png")
shutil.copy(source / "launch.png", CATALOG / "LaunchImage.imageset/launch.png")
