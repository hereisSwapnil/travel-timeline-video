"""Continuous journey template. Invoked by make.py."""

import subprocess, shutil, os, tempfile
from datetime import datetime, timezone, timedelta
from bisect import bisect_right
from zoneinfo import ZoneInfo
from core import *

A = data["activities"]
first, last = data["first"], data["last"]
stops, arrival = job["stops"], job["arrival"]
tz = ZoneInfo(job["timezone"]) if job["timezone"] else None
offsets_by_time = data["offsets"]
clock = [x[0] for x in offsets_by_time]


def display_time(now):
    delta = offsets_by_time[max(0, bisect_right(clock, now) - 1)][1]
    return datetime.fromtimestamp(now, tz or timezone(timedelta(seconds=delta)))


points = centers + [p for x, y, _ in flights for p in (x, y)]
for x, y, _ in flights:
    points.append((x + y) / 2 + np.array([x[1] - y[1], y[0] - x[0]]) * 0.14)
for a in A:
    for j in ("1", "2"):
        points.append(project(a["lat" + j], a["lng" + j]))
world = (np.max(points, axis=0) + np.min(points, axis=0)) / 2
dx, dy = np.ptp(points, axis=0)
wide = min(11.0, 7 + math.log2(min(695 / max(1, dx), 1100 / max(1, dy))))
for stop in stops:
    if stop[2] is None:
        stop[2] = wide


def stop_center(i):
    c, _, z, _ = stops[i]
    return world if z == wide else centers[c]


def start(i):
    return first if not i else A[arrival[i] - 1]["et"]


def finish(i):
    return A[stops[i][1]]["st"] if i < len(stops) - 1 else last


def smooth(t):
    return t * t * (3 - 2 * t)


def move(p, q, z0, z1, t):
    # Screen-space interpolation keeps lateral velocity low at high magnification.
    u = smooth(t)
    z = mix(z0, z1, u)
    if z0 > z1:
        pos = p + (q - p) * u * 2 ** (z1 - z)
    else:
        pos = q + (p - q) * (1 - u) * 2 ** (z0 - z)
    return pos, z


def schedule():
    for i, (c, k, z, duration) in enumerate(stops):
        p = stop_center(i)
        n = round(duration * FPS)
        a, b = start(i), finish(i)
        if b < a:
            raise SystemExit(
                "Overlapping activity timestamps. Check the selected export."
            )
        # Compress inactive days, reserving time for visible motion.
        times = [a] + [v["et"] for v in A[arrival[i] : k] if a < v["et"] < b] + [b]
        for j in range(n):
            t = j / n
            u = np.interp(min(1, t / 0.88), np.linspace(0, 1, len(times)), times)
            zoom = z if z == wide else z - 0.22 * (1 - smooth(t))
            if not i:
                zoom -= 3.9 * (1 - ease(t / 0.43))
            yield p, zoom, u, i, t, "stay"
        if i == len(stops) - 1:
            break
        q = stop_center(i + 1)
        zn = stops[i + 1][2]
        if zn != wide:
            zn -= 0.22
        flight = any(j == k for _, _, j in flights)
        if flight:
            mid, low = world, wide
            lead = 1.85 if z > wide else 0
            tail = 1.85 if zn > wide else 0
            span = style["flight_seconds"]
        else:
            mid = (p + q) / 2
            dx, dy = abs(q - p)
            low = min(z, zn, 7 + math.log2(min(660 / max(1, dx), 900 / max(1, dy))))
            lead = max(0.52, (z - low) * 0.34)
            tail = max(0.52, (zn - low) * 0.34)
            span = style["ground_seconds"]
        n = round((lead + span + tail) * FPS)
        for j in range(n):
            t = j / n
            s = t * (lead + span + tail)
            if s < lead:
                pos, level = move(p, mid, z, low, s / lead)
            elif s > lead + span:
                pos, level = move(mid, q, low, zn, (s - lead - span) / tail)
            else:
                pos, level = mid, low
            progress = smooth(
                np.clip((s - 0.66 * lead) / (span + 0.34 * (lead + tail)), 0.0, 1.0)
            )
            yield pos, level, mix(b, start(i + 1), progress), i, t, (
                "air" if flight else "land"
            )
    for j in range(225):
        t = j / 224
        pos, level = move(p, world, z, wide, min(1, t / 0.44))
        yield pos, level, last, i, t, "end"


def levels(z):
    hi = max(0, math.floor(z))
    a = ease((z - hi) / 0.45)
    return [(hi, 1)] if hi == 0 or a >= 1 else [(hi, a), (hi - 1, 1 - a)]


def bounds(p, z, level):
    scale = 2 ** (level - 7)
    x, y = p * scale / 256
    r = 2 ** (level - z) / 256
    return (
        level,
        math.floor(x - 540 * r - 0.01),
        math.floor(y - 905 * r - 0.01),
        math.ceil(x + 540 * r + 0.01),
        math.ceil(y + 1015 * r + 0.01),
    )


def prepare_map():
    tasks = set()
    for p, z, *_ in schedule():
        for l, _ in levels(z):
            _, x, y, X, Y = bounds(p, z, l)
            tasks.update(canonical(l, u, v) for u in range(x, X) for v in range(y, Y))
    missing = [key for key in tasks if not path(*key).exists()]
    print(len(tasks), "tiles,", len(missing), "new", flush=True)
    if missing and job["offline"]:
        raise SystemExit("Missing cached imagery for offline rendering")
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(fetch, missing))


if __name__ == "__main__":
    prepare_map()

lut = (
    np.clip(np.arange(256)[:, None] * [0.82, 0.88, 0.86] + [13, 7, 1], 0, 255)
    .astype("uint8")
    .reshape(256, 1, 3)
)


@lru_cache(380)
def tile(l, x, y):
    img = cv.imread(str(path(l, x, y)))
    assert img is not None, (l, x, y)
    return cv.LUT(img, lut)


@lru_cache(4)
def mosaic(l, x, y, X, Y):
    return np.vstack(
        [np.hstack([tile(l, i, j) for i in range(x, X)]) for j in range(y, Y)]
    )


def terrain(p, z, M):
    layers = []
    for l, alpha in levels(z):
        box = bounds(p, z, l)
        T = M.copy()
        T[:, :2] /= 2 ** (l - 7)
        T[:, 2] += T[:, :2] @ (np.array(box[1:3]) * 256)
        layers.append(cv.warpAffine(mosaic(*box), T, (W, H)))
    if len(layers) == 1:
        return layers[0]
    return cv.addWeighted(layers[0], 1 - alpha, layers[1], alpha, 0)


# One immutable path per transfer. Time only changes the visible prefix.
samples = sorted((pt[2], pt[0], pt[1]) for p in data["paths"] for pt in p["pts"])
if not samples:
    # Exports without GPS breadcrumbs still have activity endpoints.
    samples = sorted(
        (a[time_key], a["lat" + j], a["lng" + j])
        for a in A
        if a["mode"] != "FLYING"
        for j, time_key in [("1", "st"), ("2", "et")]
    )
legs = {}
air = {j: (p, q) for p, q, j in flights}
for i, (_, k, _, _) in enumerate(stops[:-1]):
    a, b = finish(i), start(i + 1)
    flying = k in air
    if flying:
        p, q = air[k]
        d = q - p
        bend = 0.24 + 0.035 * (i % 3)
        ctrl = (p + q) / 2 + np.array([-d[1], d[0]]) * bend
        t = np.linspace(0, 1, 181)[:, None]
        pts = p * (1 - t) ** 2 + 2 * ctrl * t * (1 - t) + q * t * t
    else:
        fixes = [(s, lat, lon) for s, lat, lon in samples if a < s < b]
        for v in A[k : arrival[i + 1]]:
            fixes.extend(
                [(v["st"], v["lat1"], v["lng1"]), (v["et"], v["lat2"], v["lng2"])]
            )
        pts = np.array([project(lat, lon) for _, lat, lon in sorted(fixes)])
        pts = (
            cv.approxPolyDP(pts.astype("float32"), 0.07, False)
            .reshape(-1, 2)
            .astype(float)
        )
    if len(pts) < 2 or np.linalg.norm(np.diff(pts, axis=0)) < 1e-8:
        pts = np.array([centers[stops[i][0]], centers[stops[i + 1][0]]])
    distances = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    legs[i] = (a, b, flying, pts, distances / distances[-1])


def prefix(i, now):
    a, b, _, pts, dist = legs[i]
    if now >= b:
        return pts
    u = (now - a) / (b - a)
    j = min(len(pts) - 1, np.searchsorted(dist, u, side="right"))
    head = mix(pts[j - 1], pts[j], (u - dist[j - 1]) / (dist[j] - dist[j - 1]))
    return np.vstack((pts[:j], head))


# Local records advance with the clock. A repeated street keeps its first trace.
local_paths = []
seen = set()
for u, v in zip(samples, samples[1:]):
    if not 0 < v[0] - u[0] <= 1200:
        continue
    if any(a < v[0] <= b for a, b, *_ in legs.values()):
        continue
    p, q = project(*u[1:]), project(*v[1:])
    if not 0.055 < np.linalg.norm(q - p) < 4.5:
        continue
    key = tuple(np.rint(np.r_[p, q] * 7))
    if key in seen:
        continue
    seen.add(key)
    local_paths.append((u[0], v[0], p, q))
times = np.array([v[0] for v in local_paths])
paths = np.array([v[2:] for v in local_paths]).reshape(-1, 2, 2)
visits = sorted(data["visits"], key=lambda v: v["st"])
vt = np.array([v["st"] for v in visits])
vp = np.array([project(v["lat"], v["lng"]) for v in visits]).reshape(-1, 2)
vc = np.array([region(v["lat"], v["lng"]) for v in visits], dtype=object)
dates = np.array([v["date"] for v in visits])
stats = []
for v in A:
    c = region(v["lat1"], v["lng1"])
    if c is not None and c == region(v["lat2"], v["lng2"]) and v["mode"] != "FLYING":
        stats.append((v["et"], c, v["dist_m"] / 1000))


def local(img, M, now, z, p):
    n = np.searchsorted(times, now)
    nearby = np.all(
        np.abs(paths[:n, 0] - p) < (np.array([550, 1025]) * 2 ** (7 - z) + 5), axis=1
    )
    visible = paths[:n][nearby]
    if n and nearby[-1]:
        a, b, x, y = local_paths[n - 1]
        if now < b:
            visible[-1, 1] = mix(x, y, (now - a) / (b - a))
    if len(visible):
        projected = screen(M, visible)
        if z < 10:
            projected = projected[
                np.linalg.norm(projected[:, 1] - projected[:, 0], axis=1) > 0.6
            ]
        strokes = list(np.rint(projected * 16).astype("int32"))
        if strokes:
            cv.polylines(img, strokes, False, (41, 45, 20), 6, cv.LINE_AA, 4)
            cv.polylines(img, strokes, False, mint, 3, cv.LINE_AA, 4)
    if z > 10:
        used = set()
        radius = max(1, round(6 * ease((z - 10) / 1.6)))
        for x, y in np.rint(screen(M, vp[: np.searchsorted(vt, now)])).astype(int):
            if not (0 < x < W and 270 < y < 1450) or (x // 36, y // 36) in used:
                continue
            used.add((x // 36, y // 36))
            cv.circle(img, (x, y), radius + 2, (30, 31, 17), -1, cv.LINE_AA)
            cv.circle(img, (x, y), radius, gold, -1, cv.LINE_AA)


plane = np.array(
    [
        [36, 0],
        [29, 5],
        [9, 6],
        [-9, 34],
        [-15, 34],
        [-9, 6],
        [-26, 4],
        [-32, 13],
        [-36, 13],
        [-34, 0],
        [-36, -13],
        [-32, -13],
        [-26, -4],
        [-9, -6],
        [-15, -34],
        [-9, -34],
        [9, -6],
        [29, -5],
    ]
)
ink = (32, 30, 16)


# Resolve labels in the overview and keep their side stable during zoom.
def placement():
    out = []
    pins = screen(camera(world, wide, 0), centers)
    occupied = [(x - 16, y - 16, x + 16, y + 16) for x, y in pins]
    for p in pins:
        name = names[len(out)]
        w = mask(name, 29, 0).shape[1]
        x, y = p
        choice = None
        for dy in (0, 42, -42, 84, -84):
            for dx in (23, -23):
                l = x + dx - (w if dx < 0 else 0)
                r = l + w
                top = y + dy - 20
                bottom = top + 40
                if l < 20 or r > 1060 or top < 300 or bottom > 1500:
                    continue
                if any(
                    l < R and r > L and top < B and bottom > T
                    for L, T, R, B in occupied
                ):
                    continue
                choice = (dx, dy)
                occupied.append((l, top, r, bottom))
                break
            if choice:
                break
        out.append(choice)
    return out


offsets = placement()


def network(img, M, now, z, small=False):
    visited = {stops[0][0]}
    head = None
    for i, (a, b, fly, pts, _) in legs.items():
        if now <= a:
            break
        active = now < b
        if not active:
            visited.add(stops[i + 1][0])
        route = screen(M, prefix(i, now))
        color = gold if fly else mint
        width = (2 if fly else 1) if small else (8 if active else 5)
        lines(img, route, ink, width + (2 if small else 4))
        lines(img, route, color, width)
        if active:
            head = (route, fly)
    alpha = ease((wide + 1.07 - z) / 0.6)
    for c in sorted(visited):
        x, y = np.rint(screen(M, centers[c])).astype(int)
        if not small and z > max(10, wide + 1.1):
            continue
        r = 4 if small else max(1, round(10 * ease((10 - z) / 1.3)))
        cv.circle(img, (x, y), r + 2, ink, -1, cv.LINE_AA)
        cv.circle(img, (x, y), r, white, -1, cv.LINE_AA)
        if not small and alpha and offsets[c]:
            dx, dy = offsets[c]
            align = "right" if dx < 0 else "left"
            w = mask(names[c], 29, 0).shape[1]
            X = x + dx
            Y = y + dy
            if 10 < X - (w if dx < 0 else 0) < W - w - 10 and 255 < Y < 1520:
                label(img, names[c], X + 2, Y + 2, 29, 0, ink, alpha, align)
                label(img, names[c], X, Y, 29, 0, white, alpha, align)
    if head is not None:
        route, fly = head
        pt = tuple(np.rint(route[-1]).astype(int))
        if fly and not small:
            d = route[-1] - route[-2]
            d = d / max(0.000001, np.linalg.norm(d))
            poly = np.rint(plane @ np.array([d, [-d[1], d[0]]]) + route[-1]).astype(
                "int32"
            )
            cv.polylines(img, [poly], True, ink, 7, cv.LINE_AA)
            cv.fillPoly(img, [poly], white, cv.LINE_AA)
        else:
            r = 5 if small else 12
            cv.circle(img, pt, r + 3, ink, -1, cv.LINE_AA)
            cv.circle(img, pt, r, white, -1, cv.LINE_AA)
    return head is not None


@lru_cache(1)
def overview():
    M = camera(world, wide, 0)
    base = terrain(world, wide, M)[175:1595, 90:990]
    mini = cv.resize(base, (198, 312), interpolation=cv.INTER_AREA)
    mini = cv.convertScaleAbs(mini, alpha=0.58)
    T = M.copy()
    T[:, 2] -= [90, 175]
    T *= np.array([[198 / 900], [312 / 1420]])
    return mini, T


def inset(img, now, z, c):
    a = ease((z - wide - 0.87) / 1.45)
    if not a:
        return
    base, T = overview()
    mini = base.copy()
    if not network(mini, T, now, z, True):
        xy = tuple(np.rint(screen(T, centers[c])).astype(int))
        cv.circle(mini, xy, 8, gold, 2, cv.LINE_AA)
    cv.rectangle(mini, (0, 0), (197, 311), (155, 159, 148), 2)
    roi = img[122:434, 810:1008]
    cv.addWeighted(mini, a, roi, 1 - a, 0, roi)


def frame(spec):
    p, z, now, i, t, kind = spec
    c = stops[i][0]
    M = camera(p, z, 0)
    img = terrain(p, z, M)
    local(img, M, now, z, p)
    network(img, M, now, z)
    shade(img)
    inset(img, now, z, c)
    date = display_time(now)
    label(img, style["title"] + "     /     " + job["year"], 72, 151, 31, 0, gold)
    label(img, date.strftime("%d %b"), 69, 226, 59, 0)
    rule(img, 72, 293, 490, white, 0.36)
    rule(img, 72, 293, round(490 * (now - first) / (last - first)), gold, 1, 4)
    if kind == "stay" and stops[i][3] > 1.4:
        a = ease(t / 0.13) * ease((1 - t) / 0.10)
        label(img, names[c], 65, 1442, 113, 0, white, a)
        rule(img, 73, 1530, 900, white, 0.48 * a, 2)
        selected = (vt <= now) & (vc == c)
        days = len(set(dates[selected]))
        km = sum(d for end, city, d in stats if city == c and end <= now)
        for x, value, unit in [
            (74, str(days), "VISIT DAYS"),
            (365, str(selected.sum()), "VISITS"),
            (643, f"{km:,.1f}", "LOCAL KM"),
        ]:
            label(img, value, x, 1610, 60, 2, white, a)
            label(img, unit, x, 1686, 26, 0, gold, a)
    elif kind in ("air", "land"):
        a = ease(t / 0.12) * ease((1 - t) / 0.14)
        label(img, "From " + names[c], 73, 1540, 42, 5, white, a)
        label(img, names[stops[i + 1][0]], 66, 1640, 87, 0, white, a)
    elif kind == "end":
        a = ease((t - 0.32) / 0.16)
        label(img, f"{data['total_km']:,.1f} km", 66, 1584, 101, 0, white, a)
        label(
            img,
            f"{data['days_count']} days recorded    •    {data['visits_count']} visits",
            74,
            1694,
            43,
            5,
            gold,
            a,
        )
    credit(img)
    return img


def render():
    out = Path(job["output"])
    tmp = out.with_name("." + out.stem + "-" + os.urandom(5).hex() + ".mp4")
    cmd = [
        shutil.which("ffmpeg") or __import__("imageio_ffmpeg").get_ffmpeg_exe(),
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        "1080x1920",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-vf",
        "scale=out_color_matrix=bt709,format=yuv420p",
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "18",
        "-movflags",
        "+faststart",
        str(tmp),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        for j, s in enumerate(schedule()):
            proc.stdin.write(memoryview(frame(s)))
            if j % 500 == 0:
                print(j, flush=True)
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Encoding failed")
    tmp.replace(out)


if __name__ == "__main__":
    if job["preview"]:
        specs = list(schedule())
        indices = np.linspace(0, len(specs) - 1, 10, dtype=int)
        imgs = [
            cv.resize(frame(specs[j]), (270, 480), interpolation=cv.INTER_AREA)
            for j in indices
        ]
        if not cv.imwrite(
            job["output"], np.vstack([np.hstack(imgs[:5]), np.hstack(imgs[5:])])
        ):
            raise SystemExit("Cannot save preview")
    else:
        render()
