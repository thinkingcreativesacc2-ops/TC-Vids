#!/usr/bin/env python3
"""Render the Artec Pest Control 9:16 ad: frames piped to ffmpeg, plus a synth sound bed."""
import json, math, random, subprocess, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
DUR = 22.0
N = int(DUR * FPS)
FONT = "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf"
FONT_B = "/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf"
random.seed(7)

# Scene boundaries (seconds), from the voiceover word timings
S_CLEAN = 9.75   # sweep finishes -> clean brand world
SWEEP = (9.55, 10.25)

GREEN = (22, 163, 74)
GREEN_D = (6, 58, 34)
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
    if t < 7.2: return int(10 + (t - 3.8) / 3.4 * 70)     # dozens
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
    GRAD[..., c] = np.linspace(GREEN_D[c] + 10, GREEN_D[c] * 0.4, H)[:, None]
CLEAN = Image.fromarray(GRAD, "RGB").convert("RGBA")
# soft light blob
glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
ImageDraw.Draw(glow).ellipse([-200, 200, W + 200, 1300], fill=(34, 197, 94, 60))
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

# ---------------- frame ----------------
def render(i):
    t = i / FPS
    dt = 1 / FPS
    shake = (0, 0)

    if t < SWEEP[1]:
        red = 0.0
        if 7.25 <= t < 9.6:
            red = 0.35 + 0.35 * max(0, math.sin((t - 7.25) * 7))
        frame = dark_bg(t, red)
        while len(bugs) < bug_count(t):
            bugs.append(Bug(t))
        for b in bugs:
            b.step(dt)
            spr = bug_sprite(math.degrees(b.ang) + 90, b.scale)
            frame.alpha_composite(spr, (int(b.x - spr.width / 2), int(b.y - spr.height / 2)))
        if 7.25 <= t < 7.7:
            k = (7.7 - t) * 40; shake = (random.uniform(-k, k), random.uniform(-k, k))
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
        if t >= 2.7:
            blink = 1.0 if int(t * 4) % 2 == 0 else 0.55
            paste_pop(frame, text_img("2:00 AM", 190, RED, stroke=6), W / 2, 820, t, 2.7, alpha=blink)
    elif t < 7.25:
        paste_pop(frame, text_img("FOR EVERY 1 YOU SEE...", 92, WHITE, stroke=6), W / 2, 520, t, 3.9)
        paste_pop(frame, text_img("DOZENS", 230, YELLOW, stroke=8), W / 2, 760, t, 5.15)
        paste_pop(frame, text_img("ARE HIDING", 120, WHITE, stroke=6), W / 2, 960, t, 5.95)
    elif t < SWEEP[0]:
        paste_pop(frame, text_img("DON'T WAIT", 200, WHITE, stroke=10, stroke_fill=(120, 0, 0)), W / 2, 640, t, 7.28, 0.25)
        paste_pop(frame, text_img("FOR A FULL-BLOWN", 80, WHITE, stroke=5), W / 2, 850, t, 7.8)
        paste_pop(frame, text_img("INFESTATION", 150, RED, stroke=7), W / 2, 990, t, 8.1)
    elif t >= SWEEP[0] and t < 14.3:
        paste_pop(frame, text_img("ARTEC", 240, WHITE), W / 2, 480, t, 9.8)
        paste_pop(frame, text_img("PEST CONTROL", 110, YELLOW), W / 2, 660, t, 10.35)
        draw_check_line(frame, "Finds it at the source", 900, t, 11.0)
        draw_check_line(frame, "Helps keep pests out", 1050, t, 12.6)
    elif 14.3 <= t < 16.6:
        draw_house(frame, W / 2, 640, 1.4, t, 14.35)
        paste_pop(frame, text_img("YOUR HOME.", 140, WHITE), W / 2, 1020, t, 14.7)
        paste_pop(frame, text_img("YOURS AGAIN.", 140, YELLOW), W / 2, 1180, t, 15.4)
    elif t >= 16.6:
        paste_pop(frame, text_img("ARTEC PEST CONTROL", 92, WHITE), W / 2, 380, t, 16.6)
        paste_pop(frame, text_img("BOOK YOUR", 120, WHITE), W / 2, 600, t, 16.7)
        paste_pop(frame, text_img("INSPECTION", 150, YELLOW), W / 2, 760, t, 17.05)
        paste_pop(frame, text_img("TODAY", 150, WHITE), W / 2, 920, t, 17.55)
        if t >= 17.9:
            p = ease_out_back((t - 17.9) / 0.4)
            pulse = 1 + 0.04 * math.sin((t - 17.9) * 6) if t > 18.4 else 1
            bw, bh = 900 * p * pulse, 150 * p * pulse
            d = ImageDraw.Draw(frame)
            cy = 1150
            d.rounded_rectangle([W / 2 - bw / 2, cy - bh / 2 + 10, W / 2 + bw / 2, cy + bh / 2 + 10], radius=int(75 * p), fill=(0, 0, 0, 90))
            d.rounded_rectangle([W / 2 - bw / 2, cy - bh / 2, W / 2 + bw / 2, cy + bh / 2], radius=int(75 * p), fill=YELLOW)
            if p > 0.6:
                im = text_img("artecpestcontrol.com", 68, GREEN_D, FONT_B, maxw=820)
                frame.alpha_composite(im, (int(W / 2 - im.width / 2), int(cy - im.height / 2)))
        if t >= 19.0:
            paste_pop(frame, text_img("Tap to book now  >", 56, WHITE, FONT_B), W / 2, 1300, t, 19.0)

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
    for bt in np.concatenate([np.arange(3.8, 7.2, 0.62), np.arange(7.2, 9.5, 0.42)]):
        for off, amp in ((0, 0.5), (0.16, 0.3)):
            s = int((bt + off) * sr); n = int(0.18 * sr)
            if s + n < len(out):
                tt = np.arange(n) / sr
                out[s:s + n] += amp * np.sin(2 * np.pi * 50 * tt) * np.exp(-tt * 28)
    # impact on DON'T WAIT
    s = int(7.27 * sr); n = int(0.8 * sr); tt = np.arange(n) / sr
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
    for st in (9.85, 17.9):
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
