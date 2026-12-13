"""Renders the Mini App backdrop: a calm winter night with misty snow mountains. Original, generated from noise."""
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 1440, 2200
rng = np.random.default_rng(7)
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)


def rgb(h):
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def blend(img, colour, alpha):
    a = np.clip(alpha, 0, 1)[..., None]
    return img * (1 - a) + colour * a


def noise(cx, cy):
    """Smooth value noise, cx by cy cells over the canvas, 0..1."""
    g = (rng.random((cy, cx)) * 255).astype(np.uint8)
    return np.asarray(Image.fromarray(g).resize((W, H), Image.BICUBIC), np.float32) / 255


def fbm(cx, cy, octaves=5):
    out, amp, total = 0, 1.0, 0
    for o in range(octaves):
        out = out + amp * noise(cx * 2 ** o, cy * 2 ** o)
        total += amp
        amp *= .5
    return out / total


def ridge(base, height, peaks, rough, seed):
    r = np.random.default_rng(seed)
    x = np.arange(W, dtype=np.float32)
    line = np.zeros(W, np.float32)
    amp, n = 1.0, peaks
    for _ in range(7):
        pts = r.random(n + 1)
        line += amp * np.interp(x, np.linspace(0, W - 1, n + 1), pts)
        amp *= rough
        n *= 2
    line = (line - line.min()) / (line.max() - line.min())
    return base - line * height


# sky
stops = [(0, "050a17"), (.30, "0a1530"), (.52, "14294c"), (.66, "2a4a72"), (1, "2a4a72")]
img = np.stack([np.interp(yy / H, [s for s, _ in stops], [rgb(c)[i] for _, c in stops]) for i in range(3)], -1).astype(np.float32)

# aurora: two soft, slanted veils
for colour, centre, width, strength, phase in [("3fd1b8", .30, .055, .17, 0.0), ("6f7cf0", .385, .075, .15, 2.1)]:
    path = centre * H + 130 * np.sin(xx / W * 4.2 + phase) - (xx / W) * 150
    band = np.exp(-((yy - path) / (width * H)) ** 2)
    streak = smooth(.35, .75, fbm(28, 3, 4))
    img = blend(img, rgb(colour), band * (.35 + .65 * streak) * strength)

# stars
for _ in range(900):
    x, y = rng.integers(2, W - 3), int(rng.random() ** 1.4 * H * .55)
    a = (rng.random() ** 3) * .9 + .1
    size = 1 if rng.random() < .93 else 2
    img[y:y + size, x:x + size] = img[y:y + size, x:x + size] * (1 - a) + rgb("e8f1ff") * a

# a distant moon: a small disc and a wide faint bloom
d = np.hypot(xx - W * .73, yy - H * .235)
img = blend(img, rgb("9fbbe6"), np.exp(-(d / 260) ** 2) * .22 + np.exp(-(d / 70) ** 2) * .30)
img = blend(img, rgb("eef5ff"), smooth(31, 28, d) * .95)

# mountain layers, far to near: (base, height, peaks, rough, seed, rock, snow, snow strength, mist)
layers = [
    (.700, .150, 4, .52, 11, "2b4a73", "a9c4e4", .75, "41658f"),
    (.755, .140, 5, .54, 23, "1b3558", "7f9fc6", .65, "34567f"),
    (.815, .095, 4, .50, 37, "112441", "4f6f98", .45, "25426a"),
]
grain_rock = fbm(46, 70, 5)
for base, height, peaks, rough, seed, rock, snow, power, mist in layers:
    top = ridge(base * H, height * H, peaks, rough, seed)
    mask = np.clip(yy - top[None, :] + .5, 0, 1)
    depth = yy - top[None, :]
    # light comes from the moon (upper right): slopes facing it are brighter
    slope = np.convolve(np.gradient(top), np.ones(21) / 21, mode="same")
    lit = np.clip(.62 + slope[None, :] * .55, .15, 1)
    # snow breaks up into gullies further down
    gully = fbm(90, 26, 4)
    cover = np.exp(-np.maximum(depth, 0) / (height * H * .42)) * smooth(.30, .72, gully * .65 + grain_rock * .55 - depth / (height * H * 4))
    cover = np.maximum(cover, smooth(14, 2, depth) * .85)
    body = blend(np.zeros_like(img) + rgb(rock), rgb(snow), cover * lit * power * 1.25)
    body = body + ((grain_rock - .5) * 16)[..., None]
    body = blend(body, rgb(mist), smooth(height * H * .25, height * H * .95, depth) * .92)
    img = img * (1 - mask[..., None]) + body * mask[..., None]


def forest(img, base, wave, seed, colour, count, lo, hi, mist):
    """A distant conifer belt: hundreds of small irregular trees."""
    r = np.random.default_rng(seed)
    top = ridge(base * H, wave * H, 3, .45, seed)
    s = 2
    layer = Image.new("L", (W * s, H * s), 0)
    draw = ImageDraw.Draw(layer)
    for x in np.sort(r.uniform(-20, W + 20, count)):
        ground = top[int(np.clip(x, 0, W - 1))] + r.uniform(0, 18)
        h = r.uniform(lo, hi)
        tiers = 9
        pts_l, pts_r = [], []
        for t in range(1, tiers + 1):
            y = ground - h + h * t / tiers
            half = h * .20 * (t / tiers) * r.uniform(.8, 1.25)
            pts_l.append(((x - half) * s, y * s))
            pts_l.append(((x - half * .45) * s, (y - h / tiers * .25) * s))
            pts_r.append(((x + half * r.uniform(.8, 1.2)) * s, y * s))
            pts_r.append(((x + half * .45) * s, (y - h / tiers * .25) * s))
        pts_l = sorted(pts_l, key=lambda p: p[1])
        pts_r = sorted(pts_r, key=lambda p: p[1], reverse=True)
        draw.polygon([(x * s, (ground - h) * s), *pts_l, *pts_r], fill=255)
    mask = np.asarray(layer.resize((W, H), Image.LANCZOS), np.float32) / 255
    mask = np.maximum(mask, np.clip(yy - top[None, :] - 10, 0, 1))
    body = blend(np.zeros_like(img) + rgb(colour), rgb(mist), smooth(10, 150, yy - top[None, :]) * .75)
    return img * (1 - mask[..., None]) + body * mask[..., None]


img = forest(img, .862, .030, 5, "0e2038", 520, 28, 74, "1d3759")
img = forest(img, .915, .035, 9, "081427", 300, 55, 150, "10223d")

# foreground snow field, kept dim so the navigation stays readable
top = ridge(.962 * H, .030 * H, 3, .40, 51)
mask = np.clip((yy - top[None, :]) / 2, 0, 1)
field = blend(np.zeros_like(img) + rgb("6d8cb4"), rgb("1b2f4e"), smooth(0, 90, yy - top[None, :]))
field += ((fbm(60, 90, 4) - .5) * 14)[..., None]
img = img * (1 - mask[..., None]) + field * mask[..., None]

# drifting mist between the layers
haze = fbm(5, 16, 4)
for centre, strength in [(.765, .22), (.845, .26)]:
    band = np.exp(-((yy - centre * H) / (H * .022)) ** 2)
    img = blend(img, rgb("6c8cb8"), band * smooth(.3, .8, haze) * strength)

img += rng.normal(0, 1.1, (H, W))[..., None]  # dithering: no banding in the dark gradients
out = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
out.save(sys.argv[1], "WEBP", quality=82, method=6)
if len(sys.argv) > 2:
    out.resize((W // 2, H // 2), Image.LANCZOS).save(sys.argv[2])
