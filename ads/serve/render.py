#!/usr/bin/env python3
"""Serve Pest Control 9:16 ad.

Step 1: ffmpeg cuts the site's brand video (site_media/servepest.mp4) into a vertical base track.
Step 2: Python reads the base frames, draws graphics/captions on top, and pipes to ffmpeg with the
        ElevenLabs voiceover plus a synth music bed.
"""
import json, math, random, subprocess, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
DUR = 24.0
N = int(DUR * FPS)
M = "site_media/"
FONT = "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf"
FONT_B = "/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf"
random.seed(3)

BLUE = (0, 70, 171)          # #0046AB, Serve logo / site
NAVY = (0, 38, 92)           # from site illustrations
YELLOW = (251, 214, 120)     # warm yellow from site illustrations
GOLD = (255, 196, 0)
WHITE = (255, 255, 255)
HOOK_END = 5.1

# (ad_start, ad_end, src_start, focal_x)  -- shots from servepest.mp4
SHOTS = [
    (5.10, 6.00, 0.50, 0.33),    # truck with logo
    (6.00, 7.00, 13.20, 0.60),   # web pole, whole house
    (7.00, 7.90, 19.20, 0.55),   # backpack sprayer, mountains
    (7.90, 8.80, 29.20, 0.60),   # mist on lawn
    (8.80, 10.00, 27.20, 0.42),  # backpack sprayer with truck behind
    (10.00, 11.30, 21.50, 0.60), # garage spray
    (11.30, 12.10, 23.10, 0.50), # granule spreader
    (12.10, 14.60, 30.60, 0.47), # door hanger
    (14.60, 16.15, 11.00, 0.62), # web pole along the side
    (16.15, 17.40, 7.30, 0.45),  # spraying the wall
    (17.40, 18.80, 3.00, 0.35),  # tech at the truck
    (18.80, 24.00, 33.50, 0.50), # truck drives away
]

def build_base(path="base.mp4"):
    parts, inputs = [], []
    inputs += ["-f", "lavfi", "-t", str(HOOK_END), "-i", f"color=c=0x0046AB:s={W}x{H}:r={FPS}"]
    parts.append("[0:v]setsar=1[s0]")
    for k, (a, b, src, fx) in enumerate(SHOTS, start=1):
        d = b - a
        inputs += ["-ss", str(src), "-t", f"{d:.3f}", "-i", M + "servepest.mp4"]
        # 1280x720 -> crop 405x720 around focal x -> 1080x1920
        cx = max(0, min(1280 - 405, int(1280 * fx - 202)))
        parts.append(f"[{k}:v]fps={FPS},crop=405:720:{cx}:0,scale={W}:{H}:flags=lanczos,unsharp=5:5:0.6,"
                     f"eq=contrast=1.06:saturation=1.12,setsar=1,trim=duration={d:.3f},setpts=PTS-STARTPTS[s{k}]")
    n = len(SHOTS) + 1
    fc = ";".join(parts) + ";" + "".join(f"[s{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[v]"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", fc, "-map", "[v]",
                    "-c:v", "libx264", "-crf", "14", "-preset", "fast", "-pix_fmt", "yuv420p", path], check=True)

# ---------------- helpers ----------------
_fc = {}
def font(size, path=FONT):
    if (size, path) not in _fc: _fc[(size, path)] = ImageFont.truetype(path, size)
    return _fc[(size, path)]

def ease_out_back(x):
    x = max(0.0, min(1.0, x)); c1 = 1.70158; c3 = c1 + 1
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2

def ease_out(x):
    x = max(0.0, min(1.0, x)); return 1 - (1 - x) ** 3

_tc = {}
def text_img(txt, size, fill, path=FONT, stroke=0, stroke_fill=(0, 0, 0), maxw=980, shadow=True):
    k = (txt, size, fill, path, stroke, stroke_fill, maxw, shadow)
    if k in _tc: return _tc[k]
    f = font(size, path)
    while f.getlength(txt) > maxw and size > 20:
        size -= 4; f = font(size, path)
    bb = f.getbbox(txt, stroke_width=stroke)
    pad = 30
    im = Image.new("RGBA", (bb[2] - bb[0] + 2 * pad, bb[3] - bb[1] + 2 * pad), (0, 0, 0, 0))
    if shadow:
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((pad - bb[0] + 4, pad - bb[1] + 8), txt, font=f, fill=(0, 0, 0, 170), stroke_width=stroke, stroke_fill=(0, 0, 0, 170))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(8)))
    ImageDraw.Draw(im).text((pad - bb[0], pad - bb[1]), txt, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
    _tc[k] = im
    return im

def paste_pop(frame, im, cx, cy, t, t0, dur=0.35, alpha=1.0, rot=0.0):
    if t < t0: return
    s = ease_out_back((t - t0) / dur)
    if s <= 0.01: return
    w, h = max(1, int(im.width * s)), max(1, int(im.height * s))
    im2 = im.resize((w, h), Image.LANCZOS)
    if rot: im2 = im2.rotate(rot, resample=Image.BICUBIC, expand=True); w, h = im2.size
    if alpha < 1: im2.putalpha(im2.getchannel("A").point(lambda v: int(v * alpha)))
    frame.alpha_composite(im2, (int(cx - w / 2), int(cy - h / 2)))

def slide_in(frame, im, cx, cy, t, t0, dx=-700, dur=0.35):
    if t < t0: return
    p = ease_out((t - t0) / dur)
    a = im.copy(); a.putalpha(a.getchannel("A").point(lambda v: int(v * p)))
    frame.alpha_composite(a, (int(cx - im.width / 2 + dx * (1 - p)), int(cy - im.height / 2)))

def pill(txt, size, bg, fg, path=FONT, padx=48, pady=26, radius=None):
    f = font(size, path)
    bb = f.getbbox(txt)
    w, h = bb[2] - bb[0] + 2 * padx, bb[3] - bb[1] + 2 * pady
    im = Image.new("RGBA", (w + 40, h + 40), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([20, 28, 20 + w, 28 + h], radius=radius or h // 2, fill=(0, 0, 0, 120))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(10)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([20, 20, 20 + w, 20 + h], radius=radius or h // 2, fill=bg)
    d.text((20 + padx - bb[0], 20 + pady - bb[1]), txt, font=f, fill=fg)
    return im

def check_pill(txt, size=66):
    f = font(size, FONT)
    bb = f.getbbox(txt)
    h = bb[3] - bb[1] + 56; w = bb[2] - bb[0] + 200
    im = Image.new("RGBA", (w + 40, h + 40), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([20, 28, 20 + w, 28 + h], radius=h // 2, fill=(0, 0, 0, 120))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(10)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([20, 20, 20 + w, 20 + h], radius=h // 2, fill=WHITE)
    r = h // 2 - 12; cx, cy = 20 + 14 + r, 20 + h // 2
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=BLUE)
    d.line([(cx - r * 0.45, cy + 2), (cx - r * 0.1, cy + r * 0.38), (cx + r * 0.5, cy - r * 0.35)], fill=WHITE, width=10, joint="curve")
    d.text((20 + 2 * r + 50 - bb[0], 20 + 28 - bb[1]), txt, font=f, fill=NAVY)
    return im

def stars(n=5, size=70, color=GOLD):
    im = Image.new("RGBA", (int(n * size * 1.1), size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for k in range(n):
        cx, cy, R, r = k * size * 1.1 + size / 2, size / 2, size / 2, size / 5
        pts = []
        for j in range(10):
            ang = -math.pi / 2 + j * math.pi / 5
            rad = R if j % 2 == 0 else r
            pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang) + 3))
        d.polygon(pts, fill=color)
    return im

def load_rgba(f, w=None):
    im = Image.open(M + f).convert("RGBA")
    if w: im = im.resize((w, int(im.height * w / im.width)), Image.LANCZOS)
    return im

LOGO_W = load_rgba("serve-1-1.png", 620)    # white wordmark
LOGO_B = load_rgba("serve.png", 520)        # blue wordmark
PESTS = [("SPIDERS", "spider.png", 1.68), ("ANTS", "ants.png", 2.31), ("WASPS", "Group-34527.png", 2.71), ("MICE", "rodents.png", 3.27)]
PEST_IMG = {f: load_rgba(f, 420) for _, f, _ in PESTS}

# hook background: brand blue gradient with soft light
yy = np.linspace(0, 1, H)[:, None, None]
HOOK_BG = (np.array(BLUE) * (1 - yy * 0.55) + np.array(NAVY) * yy * 0.55)
HOOK_BG = np.broadcast_to(HOOK_BG, (H, W, 3)).astype(np.uint8)
HOOK_BG = Image.fromarray(HOOK_BG.copy()).convert("RGBA")
_g = Image.new("RGBA", (W, H), (0, 0, 0, 0))
ImageDraw.Draw(_g).ellipse([-300, 300, W + 300, 1500], fill=(80, 140, 255, 70))
HOOK_BG.alpha_composite(_g.filter(ImageFilter.GaussianBlur(180)))

def draw_loop_arrow(frame, cx, cy, r, t, t0):
    if t < t0: return
    p = ease_out((t - t0) / 0.5)
    spin = (t - t0) * 240
    d = ImageDraw.Draw(frame)
    d.arc([cx - r, cy - r, cx + r, cy + r], start=spin, end=spin + 300 * p, fill=YELLOW, width=22)
    if p > 0.95:
        a = math.radians(spin + 300)
        tip = (cx + r * math.cos(a), cy + r * math.sin(a))
        tang = a + math.pi / 2
        pts = [(tip[0] + 44 * math.cos(tang), tip[1] + 44 * math.sin(tang)),
               (tip[0] + 34 * math.cos(a), tip[1] + 34 * math.sin(a)),
               (tip[0] - 34 * math.cos(a), tip[1] - 34 * math.sin(a))]
        d.polygon(pts, fill=YELLOW)

# ---------------- captions ----------------
words = json.load(open("words.json"))
CHUNKS, cur = [], []
for w in words:
    cur.append(w)
    if len(cur) == 3 or w[0].endswith((".", "?", ",", "!", "...")):
        CHUNKS.append(cur); cur = []
if cur: CHUNKS.append(cur)

def draw_caption(frame, t, y):
    chunk = None
    for i, c in enumerate(CHUNKS):
        nxt = CHUNKS[i + 1][0][1] if i + 1 < len(CHUNKS) else DUR
        if c[0][1] - 0.05 <= t < min(nxt, c[-1][2] + 0.6):
            chunk = c; break
    if not chunk: return
    f = font(64, FONT)
    toks = [w[0].upper() for w in chunk]
    widths = [f.getlength(x) for x in toks]
    total = sum(widths) + 22 * (len(toks) - 1)
    x = (W - total) / 2
    d = ImageDraw.Draw(frame)
    for (wt, ws, we), tok, wd in zip(chunk, toks, widths):
        col = YELLOW if ws - 0.03 <= t < we + 0.08 else WHITE
        d.text((x, y), tok, font=f, fill=col, stroke_width=7, stroke_fill=(0, 0, 0))
        x += wd + 22

def grade_bottom(frame):
    """Dark gradient at top and bottom so text reads over footage."""
    frame.alpha_composite(SHADE)

_sh = np.zeros((H, W, 4), np.uint8)
ys = np.arange(H)
alpha = np.clip(np.maximum((ys - H * 0.62) / (H * 0.38), (H * 0.28 - ys) / (H * 0.28)), 0, 1) * 170
_sh[..., 3] = alpha[:, None].astype(np.uint8)
SHADE = Image.fromarray(_sh, "RGBA")

# ---------------- frame ----------------
def render(base, t):
    shake = (0, 0)
    if t < HOOK_END:
        frame = HOOK_BG.copy()
        # WAIT!
        if t < 1.68:
            paste_pop(frame, text_img("WAIT!", 300, YELLOW), W / 2, 700, t, 0.0, 0.25)
            paste_pop(frame, text_img("PUT DOWN THE", 96, WHITE), W / 2, 960, t, 0.8, 0.25)
            paste_pop(frame, text_img("BUG SPRAY", 150, WHITE), W / 2, 1100, t, 1.1, 0.25)
            if t < 0.35: k = (0.35 - t) * 70; shake = (random.uniform(-k, k), random.uniform(-k, k))
        else:
            pos = [(290, 520), (790, 520), (290, 1000), (790, 1000)]
            for (label, f, t0), (cx, cy) in zip(PESTS, pos):
                wob = math.sin((t - t0) * 9) * 4 if t > t0 + 0.3 else 0
                paste_pop(frame, PEST_IMG[f], cx, cy, t, t0, 0.3, rot=wob)
                paste_pop(frame, text_img(label, 70, WHITE), cx, cy + 210, t, t0 + 0.05, 0.3)
            if t >= 3.68:
                draw_loop_arrow(frame, W / 2, 1260, 85, t, 3.68)
                paste_pop(frame, text_img("KEEP COMING BACK", 104, YELLOW), W / 2, 1440, t, 3.95, 0.3)
            if 3.95 <= t < 4.3: k = (4.3 - t) * 40; shake = (random.uniform(-k, k), random.uniform(-k, k))
        # flash into footage
    else:
        frame = base.convert("RGBA")
        grade_bottom(frame)
        if t < 6.0:
            paste_pop(frame, LOGO_W, W / 2, 330, t, 5.15, 0.35)
            paste_pop(frame, text_img("PEST CONTROL", 70, WHITE), W / 2, 450, t, 5.4, 0.3)
        elif t < 8.8:
            paste_pop(frame, text_img("YOUR WHOLE PROPERTY", 84, WHITE), W / 2, 300, t, 6.0, 0.3)
            if t >= 7.0: slide_in(frame, check_pill("Front curb"), W / 2, 440, t, 7.27)
            if t >= 7.9: slide_in(frame, check_pill("Back fence"), W / 2, 580, t, 8.0, dx=700)
        elif t < 12.1:
            slide_in(frame, check_pill("Kid & pet safe"), W / 2, 320, t, 8.86)
            if t >= 10.0:
                paste_pop(frame, text_img("100%", 230, YELLOW), W / 2, 560, t, 10.4, 0.35)
                paste_pop(frame, text_img("YEAR-ROUND WARRANTY", 76, WHITE), W / 2, 720, t, 11.18, 0.3)
        elif t < 14.6:
            paste_pop(frame, text_img("PESTS COME BACK?", 92, WHITE), W / 2, 300, t, 12.17, 0.3)
            paste_pop(frame, text_img("SO DO WE.", 150, YELLOW), W / 2, 460, t, 13.39, 0.3)
            if t >= 14.0:
                paste_pop(frame, pill("FREE", 90, GOLD, NAVY), W / 2, 640, t, 14.04, 0.3, rot=-4)
        elif t < 17.4:
            # review card
            if t >= 14.65:
                p = ease_out((t - 14.65) / 0.4)
                card = Image.new("RGBA", (920, 640), (0, 0, 0, 0))
                d = ImageDraw.Draw(card)
                d.rounded_rectangle([0, 0, 919, 639], radius=48, fill=(255, 255, 255, 245))
                st = stars(5, 92)
                card.alpha_composite(st, ((920 - st.width) // 2, 70))
                f1 = font(120, FONT); d.text((460, 270), "5.0", font=f1, fill=NAVY, anchor="mm")
                d.text((460, 380), "500+ happy Utah customers", font=font(50, FONT_B), fill=BLUE, anchor="mm")
                d.line([(110, 450), (810, 450)], fill=(220, 228, 240), width=4)
                d.text((460, 515), "“Stop searching. These guys are it!”", font=font(42, FONT_B), fill=NAVY, anchor="mm")
                d.text((460, 580), "Shanna F., Orem", font=font(34, FONT_B), fill=(110, 120, 140), anchor="mm")
                card.putalpha(card.getchannel("A").point(lambda v: int(v * p)))
                frame.alpha_composite(card, (int(W / 2 - 460), int(560 - 320 + 120 * (1 - p))))
        else:
            # offer + CTA over the truck driving away
            if t < 20.3:
                dim = Image.new("RGBA", (W, H), (0, 25, 70, int(120 * ease_out((t - 17.4) / 0.3))))
                frame.alpha_composite(dim)
                if t >= 17.45:
                    s = ease_out_back((t - 17.45) / 0.4)
                    burst = Image.new("RGBA", (640, 640), (0, 0, 0, 0))
                    d = ImageDraw.Draw(burst)
                    pts = []
                    for j in range(32):
                        ang = j * math.pi / 16 + t * 0.6
                        rad = 300 if j % 2 == 0 else 262
                        pts.append((320 + rad * math.cos(ang), 320 + rad * math.sin(ang)))
                    d.polygon(pts, fill=GOLD)
                    d.text((320, 225), "GET", font=font(64, FONT), fill=NAVY, anchor="mm")
                    d.text((320, 330), "$100", font=font(170, FONT), fill=NAVY, anchor="mm")
                    d.text((320, 440), "OFF", font=font(80, FONT), fill=NAVY, anchor="mm")
                    paste_pop(frame, burst, W / 2, 620, t, 17.45, 0.4)
                paste_pop(frame, text_img("YOUR FIRST SERVICE", 84, WHITE), W / 2, 1020, t, 18.6, 0.3)
            else:
                panel = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                p = ease_out((t - 20.3) / 0.4)
                ImageDraw.Draw(panel).rectangle([0, 0, W, H], fill=(0, 40, 110, int(205 * p)))
                frame.alpha_composite(panel)
                paste_pop(frame, LOGO_W, W / 2, 330, t, 20.3, 0.35)
                paste_pop(frame, text_img("GET YOUR FREE QUOTE", 88, YELLOW), W / 2, 560, t, 20.5, 0.3)
                if t >= 20.8:
                    pulse = 1 + 0.035 * math.sin((t - 21.2) * 6) if t > 21.2 else 1
                    btn = pill("385-309-3101", 104, WHITE, BLUE, padx=70, pady=40)
                    btn = btn.resize((int(btn.width * pulse), int(btn.height * pulse)), Image.LANCZOS)
                    paste_pop(frame, btn, W / 2, 760, t, 20.8, 0.35)
                paste_pop(frame, text_img("servepestcontrol.com", 60, WHITE, FONT_B), W / 2, 930, t, 21.3, 0.3)
                paste_pop(frame, pill("$100 OFF YOUR FIRST SERVICE", 46, GOLD, NAVY), W / 2, 1060, t, 21.6, 0.3)
                paste_pop(frame, text_img("Salt Lake & Utah County", 50, WHITE, FONT_B), W / 2, 1170, t, 22.0, 0.3)

    if t < 20.9:
        draw_caption(frame, t, 1600)

    # white flash at the hook -> footage cut
    if HOOK_END <= t < HOOK_END + 0.12:
        frame = Image.blend(frame, Image.new("RGBA", frame.size, (255, 255, 255, 255)), 0.6 * (1 - (t - HOOK_END) / 0.12))
    if shake != (0, 0):
        frame = frame.transform(frame.size, Image.AFFINE, (1, 0, shake[0], 0, 1, shake[1]))
    out = frame.convert("RGB")
    if t > DUR - 0.4:
        out = Image.blend(Image.new("RGB", out.size), out, max(0, (DUR - t) / 0.4))
    return out

# ---------------- music bed ----------------
def sound_bed(path):
    sr = 44100
    t = np.arange(int(DUR * sr)) / sr
    out = np.zeros_like(t)
    rng = np.random.default_rng(2)
    bpm = 120; beat = 60 / bpm
    # upbeat four-on-the-floor kick + offbeat hats, from the hook onward
    for bt in np.arange(0.0, DUR, beat):
        s = int(bt * sr); n = int(0.25 * sr); tt = np.arange(n) / sr
        if s + n < len(out):
            out[s:s + n] += 0.55 * np.sin(2 * np.pi * (120 * np.exp(-tt * 18) + 45) * tt) * np.exp(-tt * 14)
        s2 = int((bt + beat / 2) * sr); n2 = int(0.05 * sr)
        if s2 + n2 < len(out):
            hat = rng.standard_normal(n2); hat = np.diff(hat, prepend=0)
            out[s2:s2 + n2] += 0.06 * hat * np.exp(-np.arange(n2) / sr * 80)
    # bass + chords, I-V-vi-IV in C, one bar each
    prog = [(130.81, (261.63, 329.63, 392.0)), (98.0, (246.94, 293.66, 392.0)),
            (110.0, (220.0, 261.63, 329.63)), (87.31, (220.0, 261.63, 349.23))]
    bar = beat * 4
    for k, bt in enumerate(np.arange(0, DUR, bar)):
        root, chord = prog[k % 4]
        s = int(bt * sr); n = min(int(bar * sr), len(out) - s); tt = np.arange(n) / sr
        env = np.minimum(1, tt * 20) * np.exp(-tt * 0.6)
        out[s:s + n] += 0.16 * np.sin(2 * np.pi * root * tt) * env
        stab = sum(np.sin(2 * np.pi * f * tt) for f in chord) / 3
        gate = (np.sin(2 * np.pi * (2 / beat) * tt) > 0).astype(float)   # 8th-note pluck
        out[s:s + n] += 0.07 * stab * gate * np.exp(-((tt % (beat / 2)) * 10))
    # quieter during the hook "WAIT!" so the voice punches
    duck = np.where(t < 1.6, 0.35, 1.0)
    out *= duck
    # risers / hits
    s = int(HOOK_END * sr); n = int(0.5 * sr); tt = np.arange(n) / sr
    out[s:s + n] += 0.12 * rng.standard_normal(n) * np.exp(-tt * 8)
    for st in (0.0, 17.45, 20.8):
        s = int(st * sr); n = int(0.6 * sr); tt = np.arange(n) / sr
        out[s:s + n] += 0.15 * (np.sin(2 * np.pi * 1568 * tt) + np.sin(2 * np.pi * 2093 * tt)) * np.exp(-tt * 7)
    out *= np.clip((DUR - t) / 0.8, 0, 1)
    out = np.clip(out, -1, 1)
    with wave.open(path, "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((out * 32767 * 0.8).astype(np.int16).tobytes())

if __name__ == "__main__":
    build_base("base.mp4")
    sound_bed("bed.wav")
    rd = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", "base.mp4", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                          stdout=subprocess.PIPE)
    wr = subprocess.Popen([
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", "voice.mp3", "-i", "bed.wav",
        "-filter_complex", "[2:a]volume=0.55[b];[1:a][b]amix=inputs=2:duration=longest:normalize=0,loudnorm=I=-14:TP=-1.0[a]",
        "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-t", str(DUR), "-movflags", "+faststart",
        "serve_ad_9x16.mp4"], stdin=subprocess.PIPE)
    fs = W * H * 3
    for i in range(N):
        raw = rd.stdout.read(fs)
        base = Image.frombytes("RGB", (W, H), raw) if len(raw) == fs else Image.new("RGB", (W, H))
        wr.stdin.write(render(base, i / FPS).tobytes())
    wr.stdin.close(); wr.wait(); rd.kill()
    print("done")
