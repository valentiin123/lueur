"""Videos and frame-by-frame sheets from the rendered clip frames.

    python3 pompli_v9_video.py FRAMES_DIR OUT_DIR
"""
import glob
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

import pompli_v9_anim as anim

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

# v8 beside v9 (rebound): python3 pompli_v9_video.py FRAMES OUT V8_ANIMATIONS_DIR
if len(sys.argv) > 3:
    parts = []
    for i, name in ((4, "saut"), (5, "elastique")):
        a, b = os.path.join(sys.argv[3], f"{i:02d}-{name}.mp4"), os.path.join(out, f"{i:02d}-{name}.mp4")
        p = os.path.join(out, f"cmp-{name}.mp4")
        label = lambda t: f"drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='{t}':x=12:y=10:fontsize=26:fontcolor=white:borderw=2"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", a, "-i", b, "-filter_complex",
                        f"[0:v]scale=480:480,{label('v8 ' + name)}[l];[1:v]scale=480:480,{label('v9 ' + name)}[r];[l][r]hstack",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19", p], check=True)
        parts.append(p)
    lst = os.path.join(out, "cmp.txt")
    with open(lst, "w") as fh:
        fh.write("".join(f"file '{os.path.abspath(p)}'\n" for p in parts * 2))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy",
                    os.path.join(out, "00-rebond-v8-v9.mp4")], check=True)
    for p in parts + [lst]:
        os.remove(p)
