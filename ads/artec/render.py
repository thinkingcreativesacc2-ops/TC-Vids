#!/usr/bin/env python3
"""Render the Artec Pest Control 9:16 ad: frames piped to ffmpeg, plus a synth sound bed."""
import json, math, random, subprocess, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
DUR = 27.0
N = int(DUR * FPS)
FONT = "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf"
FONT_B = "/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf"
random.seed(7)

# Scene boundaries (seconds), from the voiceover word timings
SWEEP = (11.25, 11.95)

GREEN = (30, 147, 59)      # #1e933b, from artecpestcontrol.com
GREEN_D = (8, 52, 22)
BLUE = (32, 77, 160)       # #204da0, from artecpestcontrol.com
YELLOW = (250, 204, 21)
RED = (239, 68, 68)
WHITE = (255, 255, 255)

words = json.load(open("words.json"))

_font_cache = {}
def font(size, path=FONT):
    k = (size, path)
    if k not in _font_cache:
        _font_cache[k] = ImageFont.truetype(path, size)
    return _font_cache[k]

def ease_out_back(x):
    x = max(0.0, min(1.0, x)); c1 = 1.70158; c3 = c1 + 1
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2

def ease_out(x):
    x = max(0.0, min(1.0, x)); return 1 - (1 - x) ** 3

_txt_cache = {}
def text_img(txt, size, fill, path=FONT, stroke=0, stroke_fill=(0, 0, 0), maxw=980):
    k = (txt, size, fill, path, stroke, stroke_fill)
    if k in _txt_cache:
        return _txt_cache[k]
    f = font(size, path)
    while f.getlength(txt) > maxw and size > 20:
        size -= 4; f = font(size, path)
    bb = f.getbbox(txt, stroke_width=stroke)
    im = Image.new("RGBA", (bb[2] - bb[0] + 20, bb[3] - bb[1] + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.text((10 - bb[0], 10 - bb[1]), txt, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
    _txt_cache[k] = im
    return im

def paste_pop(frame, im, cx, cy, t, t0, dur=0.35, alpha=1.0):
    """Pop-in text image centred at (cx, cy) starting at t0."""
    if t < t0:
        return
    s = ease_out_back((t - t0) / dur)
    if s <= 0.01:
        return
    w, h = max(1, int(im.width * s)), max(1, int(im.height * s))
    im2 = im.resize((w, h), Image.LANCZOS)
    if alpha < 1:
        a = im2.getchannel("A").point(lambda v: int(v * alpha)); im2.putalpha(a)
    frame.alpha_composite(im2, (int(cx - w / 2), int(cy - h / 2)))

# ---------------- bug sprite ----------------
def make_bug(sz=110):
    im = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = sz / 2
    leg = (30, 20, 14, 255)
    for i, dy in enumerate((-14, 0, 14)):
        for sgn in (-1, 1):
            x1 = c + sgn * 10; y1 = c + dy
            x2 = c + sgn * 30; y2 = c + dy + (-10 if i == 0 else (4 if i == 1 else 16))
            x3 = c + sgn * 40; y3 = y2 + (-10 if i == 0 else 14)
            d.line([(x1, y1), (x2, y2), (x3, y3)], fill=leg, width=3)
    d.ellipse([c - 14, c - 26, c + 14, c + 30], fill=(74, 40, 22, 255))      # abdomen
    d.ellipse([c - 11, c - 36, c + 11, c - 18], fill=(52, 28, 16, 255))      # thorax
    d.ellipse([c - 7, c - 44, c + 7, c - 32], fill=(36, 20, 12, 255))        # head
    d.line([(c - 3, c - 42), (c - 20, c - 54)], fill=leg, width=2)           # antennae
    d.line([(c + 3, c - 42), (c + 20, c - 54)], fill=leg, width=2)
    d.line([(c, c - 18), (c, c + 28)], fill=(40, 22, 12, 255), width=2)      # wing split
    d.ellipse([c - 8, c - 20, c - 2, c + 6], fill=(140, 90, 60, 120))         # sheen
    return im

BUG = make_bug()
BUG_ROT = {}
def bug_sprite(angle_deg, scale):
    a = int(angle_deg) % 360 // 6 * 6
    k = (a, round(scale, 1))
    if k not in BUG_ROT:
        b = BUG.resize((int(BUG.width * k[1]), int(BUG.height * k[1])), Image.LANCZOS)
        BUG_ROT[k] = b.rotate(-a, resample=Image.BICUBIC, expand=True)
    return BUG_ROT[k]

class Bug:
    def __init__(self, t_spawn):
        self.t_spawn = t_spawn
        edge = random.choice("lrtb")
        self.x = {"l": -60, "r": W + 60}.get(edge, random.uniform(0, W))
        self.y = {"t": -60, "b": H + 60}.get(edge, random.uniform(0, H))
        self.ang = math.atan2(H / 2 + random.uniform(-500, 500) - self.y, W / 2 + random.uniform(-300, 300) - self.x)
        self.speed = random.uniform(140, 320)
        self.scale = random.choice((0.8, 0.9, 1.0, 1.1, 1.2))
        self.pause = 0
    def step(self, dt):
        if self.pause > 0:
            self.pause -= dt; return
        if random.random() < 0.01:
            self.pause = random.uniform(0.2, 0.6)
        self.ang += random.uniform(-0.25, 0.25)
        # steer back toward the screen
        if not (80 < self.x < W - 80 and 80 < self.y < H - 80):
            target = math.atan2(H / 2 - self.y, W / 2 - self.x)
            self.ang += (math.atan2(math.sin(target - self.ang), math.cos(target - self.ang))) * 0.15
        self.x += math.cos(self.ang) * self.speed * dt
        self.y += math.sin(self.ang) * self.speed * dt

def bug_count(t):
    if t < 0.9: return 0
    if t < 3.8: return int(2 + (t - 0.9) / 2.9 * 8)       # a few
    if t < 6.9: return int(10 + (t - 3.8) / 3.1 * 70)     # dozens
    if t < 9.55: return 14                                 # let the photos read
    return 80

bugs = []

# ---------------- backgrounds ----------------
yy, xx = np.mgrid[0:H, 0:W]
rr = np.sqrt(((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H * 0.45) / (H * 0.6)) ** 2)
VIG = np.clip(1 - rr ** 1.6 * 0.85, 0.12, 1)[..., None]

def dark_bg(t, red=0.0):
    base = np.array([28, 24, 22], float) * (0.85 + 0.15 * math.sin(t * 23) * (random.random() > 0.9))
    base = base + np.array([110, 0, 0]) * red
    img = (VIG * base).astype(np.uint8)
    return Image.fromarray(np.dstack([img, np.full((H, W, 1), 255, np.uint8)]).squeeze(), "RGBA")

GRAD = np.zeros((H, W, 3), np.uint8)
for c in range(3):
    GRAD[..., c] = np.linspace(GREEN[c] * 0.85, GREEN_D[c] * 0.55, H)[:, None]
CLEAN = Image.fromarray(GRAD, "RGB").convert("RGBA")
# soft light blob
glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
ImageDraw.Draw(glow).ellipse([-200, 100, W + 200, 1200], fill=(60, 200, 100, 70))
CLEAN.alpha_composite(glow.filter(ImageFilter.GaussianBlur(160)))

def draw_house(frame, cx, cy, s, t, t0):
    p = ease_out_back((t - t0) / 0.45)
    if p <= 0: return
    s *= p
    d = ImageDraw.Draw(frame)
    roof = [(cx - 190 * s, cy - 10 * s), (cx, cy - 190 * s), (cx + 190 * s, cy - 10 * s)]
    d.polygon(roof, fill=WHITE)
    d.rectangle([cx - 140 * s, cy - 20 * s, cx + 140 * s, cy + 170 * s], fill=WHITE)
    d.rounded_rectangle([cx - 38 * s, cy + 55 * s, cx + 38 * s, cy + 170 * s], radius=int(10 * s), fill=GREEN)
    d.rectangle([cx - 115 * s, cy + 15 * s, cx - 65 * s, cy + 65 * s], fill=YELLOW)
    d.rectangle([cx + 65 * s, cy + 15 * s, cx + 115 * s, cy + 65 * s], fill=YELLOW)
    # heart above
    hp = ease_out_back((t - t0 - 0.3) / 0.4)
    if hp > 0:
        hs = 46 * hp; hx, hy = cx + 150 * s, cy - 170 * s
        d.ellipse([hx - hs, hy - hs * 0.8, hx, hy + hs * 0.2], fill=RED)
        d.ellipse([hx, hy - hs * 0.8, hx + hs, hy + hs * 0.2], fill=RED)
        d.polygon([(hx - hs * 0.97, hy - hs * 0.15), (hx + hs * 0.97, hy - hs * 0.15), (hx, hy + hs * 1.1)], fill=RED)

def draw_check_line(frame, txt, cy, t, t0):
    if t < t0: return
    p = ease_out((t - t0) / 0.35)
    x0 = int(-200 + p * 290)
    d = ImageDraw.Draw(frame)
    d.ellipse([x0, cy - 42, x0 + 84, cy + 42], fill=YELLOW)
    d.line([(x0 + 20, cy + 2), (x0 + 37, cy + 20), (x0 + 66, cy - 18)], fill=GREEN_D, width=11, joint="curve")
    im = text_img(txt, 64, WHITE, FONT_B, maxw=800)
    a = im.copy(); a.putalpha(a.getchannel("A").point(lambda v: int(v * p)))
    frame.alpha_composite(a, (x0 + 110, int(cy - im.height / 2)))

# ---------------- captions ----------------
CHUNKS = []
cur = []
for w in words:
    cur.append(w)
    if len(cur) == 3 or w[0].endswith((".", "?", ",", "...")):
        CHUNKS.append(cur); cur = []
if cur: CHUNKS.append(cur)

def draw_caption(frame, t, y):
    chunk = None
    for i, c in enumerate(CHUNKS):
        end = CHUNKS[i + 1][0][1] if i + 1 < len(CHUNKS) else DUR
        if c[0][1] - 0.05 <= t < min(end, c[-1][2] + 0.6):
            chunk = c; break
    if not chunk: return
    f = font(62, FONT)
    toks = [w[0].upper() for w in chunk]
    widths = [f.getlength(x) for x in toks]
    space = 22
    total = sum(widths) + space * (len(toks) - 1)
    x = (W - total) / 2
    d = ImageDraw.Draw(frame)
    pad = 26
    d.rounded_rectangle([x - pad, y - 18, x + total + pad, y + 86], radius=24, fill=(0, 0, 0, 150))
    for (wtxt, ws, we), tok, wd in zip(chunk, toks, widths):
        active = ws - 0.03 <= t
        col = YELLOW if (ws - 0.03 <= t < we + 0.08) else (WHITE if active else (255, 255, 255, 110))
        d.text((x, y), tok, font=f, fill=col, stroke_width=4, stroke_fill=(0, 0, 0))
        x += wd + space

# ---------------- website images ----------------
IMG = "site_img/"
def cover(path, w, h):
    im = Image.open(path).convert("RGB")
    s = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    l = (im.width - w) // 2; tp = (im.height - h) // 2
    return im.crop((l, tp, l + w, tp + h))

# (start, file, label, focal x 0..1)
PESTS = [(6.9, "hero-carousel_1.jpg", "ROACHES", 0.4), (7.5, "hero-carousel_2.jpg", "RATS", 0.75),
         (7.95, "hero-carousel_3.jpg", "ANTS", 0.5), (8.45, "hero-carousel_5.jpg", "EVEN SKUNKS", 0.55)]
_pest_cache = {}
def _pest_src(f, fx):
    if f not in _pest_cache:
        im = Image.open(IMG + f).convert("RGB")       # 1920x900 -> scale to height 2112 (zoom room)
        s = 2112 / im.height
        im = im.resize((int(im.width * s), 2112), Image.LANCZOS)
        cx = int(im.width * fx); l = max(0, min(im.width - 1188, cx - 594))
        _pest_cache[f] = im.crop((l, 0, l + 1188, 2112))
    return _pest_cache[f]

def pest_photo(t):
    if not (PESTS[0][0] <= t < 9.55): return None
    cur = [p for p in PESTS if p[0] <= t][-1]
    t0, f, label, fx = cur
    src = _pest_src(f, fx)
    z = 1.1 - 0.1 * min(1, (t - t0) / 1.2)            # punch-in zoom
    w, h = int(W * z), int(H * z)
    im = src.resize((w, h), Image.BILINEAR).crop(((w - W) // 2, (h - H) // 2, (w - W) // 2 + W, (h - H) // 2 + H))
    arr = np.asarray(im).astype(float) * (VIG * 0.9 + 0.1)
    arr[..., 0] = np.minimum(255, arr[..., 0] * 1.12)  # slight red, uneasy grade
    frame = Image.fromarray(arr.astype(np.uint8)).convert("RGBA")
    if t - t0 < 0.06:                                  # flash on each cut
        frame = Image.blend(frame, Image.new("RGBA", frame.size, (255, 255, 255, 255)), 0.5)
    paste_pop(frame, text_img(label, 170, WHITE, stroke=9, stroke_fill=(150, 0, 0)), W / 2, 560, t, t0, 0.22)
    return frame

TRUCK = cover(IMG + "about-img.jpg", 940, 597).convert("RGBA")
_m = Image.new("L", TRUCK.size, 0); ImageDraw.Draw(_m).rounded_rectangle([0, 0, *TRUCK.size], radius=40, fill=255)
TRUCK.putalpha(_m)
BADGES = [Image.open(IMG + f).convert("RGBA").resize((200, 150), Image.LANCZOS) for f in ("google-5-star-review.jpg", "yelp-5-star-review.jpg")]
for bimg in BADGES:
    m = Image.new("L", bimg.size, 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, *bimg.size], radius=18, fill=255); bimg.putalpha(m)
ICONS = [Image.open(IMG + f"icons_{n}-control.png").convert("RGBA") for n in ("cockroach", "rodent", "ant", "spider", "bed-bug", "fly")]

def paste_card(frame, im, cx, cy, t, t0, dur=0.45, slide=0):
    if t < t0: return
    p = ease_out((t - t0) / dur)
    s = 0.85 + 0.15 * ease_out_back((t - t0) / dur)
    w, h = int(im.width * s), int(im.height * s)
    im2 = im.resize((w, h), Image.LANCZOS)
    if p < 1:
        im2.putalpha(im2.getchannel("A").point(lambda v: int(v * p)))
    sh = Image.new("RGBA", (w + 60, h + 60), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([30, 40, w + 30, h + 40], radius=40, fill=(0, 0, 0, int(110 * p)))
    frame.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18)), (int(cx - w / 2 - 30), int(cy - h / 2 - 30 + slide * (1 - p))))
    frame.alpha_composite(im2, (int(cx - w / 2), int(cy - h / 2 + slide * (1 - p))))

# ---------------- frame ----------------
def render(i):
    t = i / FPS
    dt = 1 / FPS
    shake = (0, 0)

    if t < SWEEP[1]:
        red = 0.0
        if 9.55 <= t < SWEEP[0]:
            red = 0.35 + 0.35 * max(0, math.sin((t - 9.55) * 7))
        frame = dark_bg(t, red)
        photo = pest_photo(t)
        if photo is not None:
            frame = photo
        while len(bugs) < bug_count(t):
            bugs.append(Bug(t))
        del bugs[bug_count(t):]
        for b in bugs:
            b.step(dt)
            spr = bug_sprite(math.degrees(b.ang) + 90, b.scale)
            frame.alpha_composite(spr, (int(b.x - spr.width / 2), int(b.y - spr.height / 2)))
        if 9.58 <= t < 10.0:
            k = (10.0 - t) * 40; shake = (random.uniform(-k, k), random.uniform(-k, k))
    else:
        frame = CLEAN.copy()

    # sweep transition: clean green world wipes down from the top
    if SWEEP[0] <= t < SWEEP[1]:
        p = ease_out((t - SWEEP[0]) / (SWEEP[1] - SWEEP[0]))
        edge = int(p * (H + 200))
        clean = CLEAN.crop((0, 0, W, max(1, edge)))
        frame.alpha_composite(clean, (0, 0))
        d = ImageDraw.Draw(frame)
        d.rectangle([0, edge - 14, W, edge + 14], fill=YELLOW)
        bugs[:] = [b for b in bugs if b.y > edge + 40]

    # ----- scene text -----
    if t < 3.85:
        paste_pop(frame, text_img("HEAR THAT?", 150, WHITE, stroke=6), W / 2, 560, t, 0.0)
        if t >= 2.95:
            blink = 1.0 if int(t * 4) % 2 == 0 else 0.55
            paste_pop(frame, text_img("2:00 AM", 190, RED, stroke=6), W / 2, 820, t, 2.95, alpha=blink)
    elif t < 6.9:
        paste_pop(frame, text_img("FOR EVERY 1 YOU SEE...", 92, WHITE, stroke=6), W / 2, 520, t, 3.88)
        paste_pop(frame, text_img("DOZENS", 230, YELLOW, stroke=8), W / 2, 760, t, 4.98)
        paste_pop(frame, text_img("ARE HIDING", 120, WHITE, stroke=6), W / 2, 960, t, 5.8)
    elif 9.55 <= t < SWEEP[0]:
        paste_pop(frame, text_img("DON'T WAIT", 200, WHITE, stroke=10, stroke_fill=(120, 0, 0)), W / 2, 640, t, 9.58, 0.25)
        paste_pop(frame, text_img("FOR A FULL-BLOWN", 80, WHITE, stroke=5), W / 2, 850, t, 10.1)
        paste_pop(frame, text_img("INFESTATION", 150, RED, stroke=7), W / 2, 990, t, 10.8)
    elif SWEEP[0] <= t < 17.8:
        paste_card(frame, TRUCK, W / 2, 450, t, 11.55, slide=80)
        paste_pop(frame, text_img("ARTEC PEST CONTROL", 96, WHITE), W / 2, 850, t, 11.6)
        draw_check_line(frame, "Licensed & insured", 1010, t, 12.7)
        draw_check_line(frame, "5-star rated", 1140, t, 13.7)
        if t >= 14.0:
            for k, bimg in enumerate(BADGES):
                paste_card(frame, bimg, 735 + k * 215, 1140, t, 14.0 + k * 0.15, 0.3)
        draw_check_line(frame, "24/7 across the Bay Area", 1270, t, 15.3)
    elif 17.8 <= t < 20.5:
        paste_pop(frame, text_img("PROTECTION FROM", 84, WHITE), W / 2, 330, t, 17.8)
        for k, ic in enumerate(ICONS):
            cx = W / 2 + (k % 3 - 1) * 300; cy = 620 + (k // 3) * 330
            disc = Image.new("RGBA", (260, 260), (0, 0, 0, 0))
            ImageDraw.Draw(disc).ellipse([0, 0, 259, 259], fill=WHITE)
            disc.alpha_composite(ic.resize((185, 210), Image.LANCZOS), (37, 25))
            paste_pop(frame, disc, cx, cy, t, 17.85 + k * 0.1, 0.35)
        paste_pop(frame, text_img("SAFE, ECO-FRIENDLY", 96, YELLOW), W / 2, 1200, t, 18.3)
        paste_pop(frame, text_img("OPTIONS FOR YOUR HOME", 72, WHITE), W / 2, 1320, t, 19.4)
    elif t >= 20.5:
        paste_pop(frame, text_img("ARTEC PEST CONTROL", 84, WHITE), W / 2, 330, t, 20.5)
        paste_pop(frame, text_img("CALL NOW", 190, WHITE), W / 2, 540, t, 20.6)
        if t >= 20.9:
            p = ease_out_back((t - 20.9) / 0.4)
            pulse = 1 + 0.04 * math.sin((t - 21.3) * 6) if t > 21.3 else 1
            bw, bh = 960 * p * pulse, 190 * p * pulse
            d = ImageDraw.Draw(frame); cy = 790
            d.rounded_rectangle([W / 2 - bw / 2, cy - bh / 2 + 12, W / 2 + bw / 2, cy + bh / 2 + 12], radius=int(95 * p), fill=(0, 0, 0, 90))
            d.rounded_rectangle([W / 2 - bw / 2, cy - bh / 2, W / 2 + bw / 2, cy + bh / 2], radius=int(95 * p), fill=YELLOW)
            if p > 0.6:
                im = text_img("(408) 498-PEST", 112, GREEN_D, maxw=900)
                frame.alpha_composite(im, (int(W / 2 - im.width / 2), int(cy - im.height / 2)))
        paste_pop(frame, text_img("24/7 LIVE SUPPORT", 74, YELLOW), W / 2, 1000, t, 21.6)
        paste_pop(frame, text_img("Santa Clara  ·  San Mateo  ·  Alameda", 50, WHITE, FONT_B), W / 2, 1095, t, 22.2)
        paste_pop(frame, text_img("artecpestcontrol.com", 58, WHITE, FONT_B), W / 2, 1220, t, 23.0)

    draw_caption(frame, t, 1560)

    if shake != (0, 0):
        frame = frame.transform(frame.size, Image.AFFINE, (1, 0, shake[0], 0, 1, shake[1]))
    # fade in / out
    out = frame.convert("RGB")
    if t < 0.25 or t > DUR - 0.4:
        k = min(t / 0.25, (DUR - t) / 0.4)
        out = Image.blend(Image.new("RGB", out.size), out, max(0, min(1, k)))
    return out

# ---------------- sound bed ----------------
def sound_bed(path):
    sr = 44100
    t = np.arange(int(DUR * sr)) / sr
    out = np.zeros_like(t)
    # creepy drone + heartbeat until the sweep
    dark = t < SWEEP[0]
    trem = 0.6 + 0.4 * np.sin(2 * np.pi * 3.1 * t)
    out += dark * trem * (0.10 * np.sin(2 * np.pi * 55 * t) + 0.06 * np.sin(2 * np.pi * 58.3 * t) + 0.03 * np.sin(2 * np.pi * 110.5 * t))
    rng = np.random.default_rng(1)
    noise = rng.standard_normal(len(t))
    # scratching: bursts of high-passed noise
    scratch = np.convolve(noise, [1, -1], "same") * 0.025
    env = ((np.sin(2 * np.pi * 7 * t) > 0.3) & (t > 0.8) & (t < 3.8)).astype(float)
    out += scratch * env
    # heartbeat that speeds up
    for bt in np.concatenate([np.arange(3.8, 6.9, 0.62), np.arange(9.55, 11.2, 0.42)]):
        for off, amp in ((0, 0.5), (0.16, 0.3)):
            s = int((bt + off) * sr); n = int(0.18 * sr)
            if s + n < len(out):
                tt = np.arange(n) / sr
                out[s:s + n] += amp * np.sin(2 * np.pi * 50 * tt) * np.exp(-tt * 28)
    # hits on each pest photo cut
    for ct in (6.9, 7.5, 7.95, 8.45):
        s = int(ct * sr); n = int(0.35 * sr); tt = np.arange(n) / sr
        out[s:s + n] += 0.45 * np.sin(2 * np.pi * (90 - 50 * tt) * tt) * np.exp(-tt * 12) + 0.08 * noise[s:s + n] * np.exp(-tt * 30)
    # impact on DON'T WAIT
    s = int(9.6 * sr); n = int(0.8 * sr); tt = np.arange(n) / sr
    out[s:s + n] += 0.7 * np.sin(2 * np.pi * (70 - 30 * tt) * tt) * np.exp(-tt * 6)
    # whoosh for the sweep
    s = int((SWEEP[0] - 0.35) * sr); n = int(1.0 * sr); tt = np.arange(n) / sr
    wh = np.cumsum(noise[s:s + n]); wh = wh - np.convolve(wh, np.ones(40) / 40, "same")
    out[s:s + n] += 0.05 * wh * np.sin(np.pi * tt / tt[-1]) ** 2
    # bright pad (C major add9) after the sweep
    bright = np.clip((t - SWEEP[1]) / 0.8, 0, 1)
    pad = sum(np.sin(2 * np.pi * f * t) for f in (261.63, 329.63, 392.0, 587.33)) / 4
    pulse = 0.75 + 0.25 * np.sin(2 * np.pi * 2 * t)  # gentle rhythmic pulse
    bass = 0.5 * np.sin(2 * np.pi * 130.81 * t) * (0.5 + 0.5 * (np.sin(2 * np.pi * 2 * t) > 0))
    out += bright * 0.07 * (pad * pulse + bass * 0.5)
    # sparkle on CTA
    for st in (11.6, 20.9):
        s = int(st * sr); n = int(0.6 * sr); tt = np.arange(n) / sr
        out[s:s + n] += 0.12 * (np.sin(2 * np.pi * 1568 * tt) + np.sin(2 * np.pi * 2093 * tt)) * np.exp(-tt * 7)
    fade = np.clip((DUR - t) / 0.6, 0, 1)
    out = np.clip(out * fade, -1, 1)
    with wave.open(path, "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((out * 32767 * 0.8).astype(np.int16).tobytes())

if __name__ == "__main__":
    sound_bed("bed.wav")
    proc = subprocess.Popen([
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-i", "voice.mp3", "-i", "bed.wav",
        "-filter_complex", "[1:a]adelay=0|0,volume=1.0[v];[2:a]volume=0.9[b];[v][b]amix=inputs=2:duration=longest:normalize=0,loudnorm=I=-14:TP=-1.0[a]",
        "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-t", str(DUR), "-movflags", "+faststart",
        "artec_ad_9x16.mp4"], stdin=subprocess.PIPE)
    for i in range(N):
        proc.stdin.write(render(i).tobytes())
    proc.stdin.close(); proc.wait()
    print("done")
