from pathlib import Path
import sys, json, math, os
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor
from PIL import ImageFont
import cv2 as cv
import numpy as np
from urllib.request import urlopen
import time

cv.setNumThreads(4)
job = json.loads(Path(sys.argv[1]).read_text(encoding="utf8"))
style = job["style"]
data = job["data"]
names = job["names"]
coords = job["coordinates"]
W, H, FPS = 1080, 1920, 30
# Place the longitude seam inside the largest unvisited gap.
longitudes = sorted(x[1] % 360 for x in coords)
pairs = list(zip(longitudes, longitudes[1:] + [longitudes[0] + 360]))
lo, hi = max(pairs, key=lambda p: p[1] - p[0])
seam = (hi + lo) / 2


def project(lat, lon):
    lat = max(-85.05, min(85.05, lat))
    return (
        np.array(
            [
                ((lon - seam) % 360 + seam + 180) / 360,
                (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2,
            ]
        )
        * 32768
    )


centers = [project(*p) for p in coords]
flights = [(project(*p), project(*q), date) for p, q, date in job["flights"]]


def region(lat, lon):
    d = [
        math.hypot(lat - a, ((lon - b + 180) % 360 - 180) * math.cos(math.radians(lat)))
        * 111.2
        for a, b in coords
    ]
    return int(np.argmin(d)) if min(d) < style["city_radius_km"] * 1.24 else None


def canonical(z, x, y):
    return z, x % (1 << z), min(max(0, y), (1 << z) - 1)


def path(z, x, y):
    z, x, y = canonical(z, x, y)
    return Path(job["cache"]) / f"tile_cache_esri_z{z}" / f"{z}_{x}_{y}.jpg"


def fetch(t):
    z, x, y = t
    f = path(*t)
    if f.exists() and cv.imread(str(f)) is not None:
        return
    f.parent.mkdir(exist_ok=True, parents=True)
    for i in range(4):
        try:
            with urlopen(
                f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                timeout=15,
            ) as r:
                b = r.read()
            assert cv.imdecode(np.frombuffer(b, np.uint8), 1).shape == (256, 256, 3)
            f.write_bytes(b)
            return
        except Exception as e:
            if i == 3:
                raise
            time.sleep(i + 1)


def ease(t):
    t = max(0, min(1, t))
    return t * t * t * (10 + t * (-15 + 6 * t))


def mix(a, b, t):
    return a + (b - a) * t


def camera(center, z, angle):
    s = 2 ** (z - 7)
    r = math.radians(angle)
    A = s * np.array([[math.cos(r), -math.sin(r)], [math.sin(r), math.cos(r)]])
    return np.column_stack((A, [540, 905] - A @ center))


def screen(M, p):
    return np.asarray(p) @ M[:, :2].T + M[:, 2]


# Cached masks keep text sharp at export resolution.
@lru_cache(128)
def mask(txt, size, weight):
    for candidate in [
        "/System/Library/Fonts/Avenir Next.ttc",
        "DejaVuSans-Bold.ttf" if weight < 5 else "DejaVuSans.ttf",
        "arialbd.ttf" if weight < 5 else "arial.ttf",
    ]:
        try:
            f = ImageFont.truetype(
                candidate, size, index=weight if candidate.endswith(".ttc") else 0
            )
            break
        except OSError:
            pass
    else:
        f = ImageFont.load_default(size=size)
    m = f.getmask(txt, mode="L")
    return np.array(m, dtype="uint8").reshape(m.size[::-1])


white = (245, 249, 252)
gold = tuple(style["gold_bgr"])
mint = tuple(style["mint_bgr"])


def label(img, txt, x, y, size, weight=2, color=white, alpha=1, align="left"):
    if alpha <= 0:
        return
    m = mask(txt, size, weight)
    max_width = (690 if y == 151 else W - x - 24) if align == "left" else x - 20
    if m.shape[1] > max_width:
        m = cv.resize(
            m,
            (max_width, max(1, round(m.shape[0] * max_width / m.shape[1]))),
            interpolation=cv.INTER_AREA,
        )
    h, w = m.shape
    x = int(x - {"left": 0, "center": w / 2, "right": w}[align])
    y = int(y - h / 2)
    assert x >= 0 and x + w <= W and y >= 0 and y + h <= H, (txt, x, y, w)
    roi = img[y : y + h, x : x + w]
    a = m[:, :, None].astype("float32") * (alpha / 255)
    roi[:] = roi * (1 - a) + a * np.array(color, dtype="float32")


def rule(img, x, y, w, color, opacity=1, h=3):
    roi = img[y : y + h, x : x + w]
    if roi.size:
        roi[:] = roi * (1 - opacity) + np.array(color) * opacity


def shade(img):
    cv.multiply(img, gradient, dst=img, scale=1 / 255)


y = np.arange(H)
falloff = np.interp(
    y, [0, 160, 490, 1080, 1380, 1640, 1919], [0.19, 0.38, 0.97, 0.97, 0.47, 0.16, 0.12]
)
gradient = np.broadcast_to(
    (255 * falloff).astype("uint8")[:, None, None], (H, W, 3)
).copy()


def credit(img):
    label(
        img,
        "Imagery © Esri, Maxar, Earthstar Geographics   •   Cities © GeoNames",
        70,
        1842,
        21,
        5,
        white,
        0.78,
    )


def lines(img, pts, color, width):
    cv.polylines(
        img, [np.rint(pts * 16).astype(np.int32)], False, color, width, cv.LINE_AA, 4
    )
