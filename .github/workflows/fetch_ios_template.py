"""Extract only ios.zip from the Godot export templates archive (HTTP range reads)."""

import io
import pathlib
import sys
import time
import urllib.request
import zipfile


class HttpFile(io.RawIOBase):
    def __init__(self, url):
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD")) as r:
            self.url, self.size = r.url, int(r.headers["Content-Length"])
        self.pos = 0

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = offset + (0, self.pos, self.size)[whence]
        return self.pos

    def readinto(self, buf):
        if self.pos >= self.size:
            return 0
        end = min(self.pos + len(buf), self.size) - 1
        req = urllib.request.Request(self.url, headers={"Range": f"bytes={self.pos}-{end}"})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    if r.status != 206:
                        raise OSError(f"range not honoured: {r.status}")
                    data = r.read()
                break
            except OSError:
                if attempt == 3:
                    raise
                time.sleep(5)
        buf[: len(data)] = data
        self.pos += len(data)
        return len(data)


version, out_dir = sys.argv[1], pathlib.Path(sys.argv[2])
url = (
    "https://github.com/godotengine/godot-builds/releases/download/"
    f"{version}/Godot_v{version}_export_templates.tpz"
)
out_dir.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(io.BufferedReader(HttpFile(url), 8 * 1024 * 1024)) as tpz:
    for name in ("templates/ios.zip", "templates/version.txt"):
        with tpz.open(name) as src, open(out_dir / pathlib.Path(name).name, "wb") as dst:
            while chunk := src.read(8 * 1024 * 1024):
                dst.write(chunk)
