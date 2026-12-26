"""Videos and frame-by-frame sheets from the rendered clip frames.

    python3 pompli_v10_video.py FRAMES_DIR OUT_DIR
"""
import glob
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

import pompli_v10_anim as anim

src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
for i, (name, clip) in enumerate(anim.CLIPS.items(), 1):
    frames = sorted(glob.glob(os.path.join(src, name, "*.png")))
    if not frames:
        continue
    step = clip.get("step", 2)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", str(anim.FPS / step), "-i",
                    os.path.join(src, name, "%04d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19",
                    os.path.join(out, f"{i:02d}-{name}.mp4")], check=True)
    pick = [frames[round(k * (len(frames) - 1) / 11)] for k in range(12)]
    S = 320
    sheet = Image.new("RGB", (6 * S, 2 * S), "black")
    d = ImageDraw.Draw(sheet)
    for k, p in enumerate(pick):
        x, y = (k % 6) * S, (k // 6) * S
        sheet.paste(Image.open(p).convert("RGB").resize((S, S), Image.LANCZOS), (x, y))
        t = int(os.path.basename(p)[:4]) * step / anim.FPS
        d.text((x + 8, y + 6), f"{t:.2f} s", font=font, fill="white")
    sheet.save(os.path.join(out, f"{i:02d}-{name}-planche.png"))
    print(name, len(frames))

# v9 beside v10: python3 pompli_v10_video.py FRAMES OUT V9_DIR   (V9_DIR: the v9 mp4 files)
if len(sys.argv) > 3:
    font_f = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    for name in ("marche", "course", "saut", "elastique", "rire", "surprise", "depart-arret"):
        old = glob.glob(os.path.join(sys.argv[3], f"*-{name}.mp4"))
        new = glob.glob(os.path.join(out, f"[0-9][0-9]-{name}.mp4"))
        if not (old and new):
            print("missing", name)
            continue
        label = lambda s: f"drawtext=fontfile={font_f}:text='{s}':x=12:y=10:fontsize=26:fontcolor=white:borderw=2"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-stream_loop", "1", "-i", old[0], "-stream_loop", "1", "-i", new[0],
                        "-filter_complex", f"[0:v]scale=480:480,{label('v9 ' + name)}[l];[1:v]scale=480:480,{label('v10 ' + name)}[r];[l][r]hstack",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19", os.path.join(out, f"v9-v10-{name}.mp4")], check=True)
