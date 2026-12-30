import math
import numpy as np
from datetime import datetime
from geonamescache import GeonamesCache


def parse_latlng(s: str):
    parts = s.replace("°", "").split(",")
    return float(parts[0].strip()), float(parts[1].strip())


def parse_iso(s: str) -> float:
    return datetime.fromisoformat(s).timestamp()


def parse(data, year):
    segs = [
        s
        for s in data.get("semanticSegments", [])
        if s.get("startTime", "").startswith(year)
    ]
    segs.sort(key=lambda s: parse_iso(s["startTime"]))

    activities = []
    paths = []
    visits = []
    trips = []
    days = set()
    mode_km = {}

    for s in segs:
        st_str = s["startTime"]
        et_str = s["endTime"]
        st = parse_iso(st_str)
        et = parse_iso(et_str)
        days.add(st_str[:10])

        if "activity" in s:
            a = s["activity"]
            mode = a.get("topCandidate", {}).get("type", "UNKNOWN")
            dist_m = float(a.get("distanceMeters", 0) or 0)
            mode_km[mode] = mode_km.get(mode, 0.0) + dist_m / 1000.0
            start_ll = a.get("start", {}).get("latLng")
            end_ll = a.get("end", {}).get("latLng")
            if start_ll and end_ll:
                lat1, lng1 = parse_latlng(start_ll)
                lat2, lng2 = parse_latlng(end_ll)
                activities.append(
                    {
                        "st": st,
                        "et": et,
                        "date": st_str[:10],
                        "mode": mode,
                        "dist_m": dist_m,
                        "lat1": lat1,
                        "lng1": lng1,
                        "lat2": lat2,
                        "lng2": lng2,
                    }
                )

        if "timelinePath" in s:
            pts = []
            for pt in s["timelinePath"]:
                lat, lng = parse_latlng(pt["point"])
                t = parse_iso(pt["time"])
                pts.append([lat, lng, t])
            if pts:
                paths.append({"st": st, "et": et, "pts": pts})

        if "visit" in s:
            tc = s["visit"].get("topCandidate", {})
            ll = tc.get("placeLocation", {}).get("latLng")
            if ll:
                lat, lng = parse_latlng(ll)
                visits.append(
                    {
                        "st": st,
                        "et": et,
                        "date": st_str[:10],
                        "lat": lat,
                        "lng": lng,
                        "type": tc.get("semanticType", "UNKNOWN"),
                    }
                )

        if "timelineMemory" in s and "trip" in s["timelineMemory"]:
            trips.append(
                {
                    "st": st,
                    "et": et,
                    "start_date": st_str[:10],
                    "end_date": et_str[:10],
                    "dist_km": s["timelineMemory"]["trip"].get(
                        "distanceFromOriginKms", 0
                    ),
                }
            )

    return dict(
        activities=sorted(activities, key=lambda a: a["st"]),
        visits=visits,
        paths=paths,
        days_count=len(days),
        visits_count=len(visits),
        total_km=round(sum(mode_km.values()), 1),
        first=min(parse_iso(s["startTime"]) for s in segs),
        last=max(parse_iso(s["endTime"]) for s in segs),
        offsets=[
            (
                parse_iso(s["startTime"]),
                int(datetime.fromisoformat(s["startTime"]).utcoffset().total_seconds()),
            )
            for s in segs
        ],
    )


def distance(p, q):
    return (
        math.hypot(
            p[0] - q[0],
            ((p[1] - q[1] + 180) % 360 - 180)
            * math.cos(math.radians((p[0] + q[0]) / 2)),
        )
        * 111.2
    )


def build(raw, year, style):
    data = parse(raw, year)
    A = data["activities"]
    if not A:
        raise SystemExit(
            "This year has no mapped activities. Choose another year or export a device with recorded movement."
        )

    def point(a, j):
        return (a["lat" + j], a["lng" + j])

    radius = float(style["city_radius_km"])
    # Learn the most frequently visited districts before assigning airports.
    votes = {}
    for v in data["visits"]:
        p = v["lat"], v["lng"]
        votes.setdefault(tuple(round(x, 1) for x in p), []).append(p)
    anchors = []
    for group in sorted(votes.values(), key=len, reverse=True):
        p = tuple(np.median(group, axis=0))
        if len(group) >= 2 and all(distance(p, q) > radius * 1.45 for q in anchors):
            anchors.append(p)

    def identify(p, force=False):
        if anchors:
            i = min(range(len(anchors)), key=lambda i: distance(p, anchors[i]))
            if distance(p, anchors[i]) < radius * 1.24:
                return i
        if force:
            anchors.append(p)
            return len(anchors) - 1

    current = identify(point(A[0], "1"), True)
    stops = []
    arrival = [0]
    flights = []
    pending = None

    def depart(k, end, dest):
        nonlocal current, pending
        stops.append([current, k])
        arrival.append(end)
        current = dest
        pending = None

    for i, a in enumerate(A):
        p, q = point(a, "1"), point(a, "2")
        flying = a["mode"] == "FLYING"
        if flying and distance(p, q) < 10 and i + 1 < len(A):
            nxt = point(A[i + 1], "1")
            if distance(p, nxt) > 100 and 0 <= A[i + 1]["st"] - a["et"] < 86400:
                print(
                    "Inferred incomplete flight endpoint from next activity on",
                    a["date"],
                )
                q = nxt
        if flying and distance(p, q) > 10:
            src = identify(p, True)
            if src != current and pending is not None and pending < i:
                depart(pending, i, src)
            flights.append((p, q, i))
            depart(i, i + 1, identify(q, True))
            continue
        dst = identify(q)
        if dst == current:
            pending = None
            continue
        if pending is None:
            pending = i
        dwell = A[i + 1]["st"] - a["et"] if i + 1 < len(A) else data["last"] - a["et"]
        if dst is None and (
            dwell > 10800 or i == len(A) - 1 or A[i + 1]["mode"] == "FLYING"
        ):
            dst = identify(q, True)
        if dst is not None and dst != current:
            # Require an actual stop, or successive local movements, to avoid motorway chapters.
            if (
                dwell >= 7200
                or i == len(A) - 1
                or (dwell >= 1800 and identify(point(A[i + 1], "2")) == dst)
                or A[i + 1]["mode"] == "FLYING"
            ):
                depart(pending, i + 1, dst)
    stops.append([current, len(A)])
    ids = list(dict.fromkeys(c for c, k in stops))
    centers = [anchors[c] for c in ids]
    cities = list(GeonamesCache(min_city_population=1000).get_cities().values())
    lat = np.array([v["latitude"] for v in cities])
    lon = np.array([v["longitude"] for v in cities])
    pop = np.array([v["population"] for v in cities])
    names = []
    countries = set()
    for x, y in centers:
        d = (
            np.hypot(lat - x, ((lon - y + 180) % 360 - 180) * math.cos(math.radians(x)))
            * 111.2
        )
        score = (
            d
            - np.where((pop > 1000000) & (d < 27), 11, 0)
            - 6.5 * np.log10(np.maximum(pop, 1))
        )
        town = cities[int(np.argmin(score))]
        countries.add(town["countrycode"])
        name = town["name"] if d.min() < 75 else "Stop " + str(len(names) + 1)
        names.append(style["city_names"].get(name, name))
    if len(countries) == 1 and style["title"] == "MY JOURNEY":
        style["title"] = (
            GeonamesCache().get_countries()[next(iter(countries))]["name"].upper()
        )
    seen = set()
    for i, (c, k) in enumerate(stops):
        count = k - arrival[i]
        seconds = style["return_seconds"] if c in seen else style["city_seconds"]
        zoom = style["city_zoom"] - (1 if c in seen else 0)
        if count > 80:
            seconds += 1.8
        if (
            i
            and i < len(stops) - 1
            and count == 0
            and A[k]["mode"] == "FLYING"
            and A[k - 1]["mode"] == "FLYING"
        ):
            zoom = None
            seconds = 0.7
        stops[i] = [ids.index(c), k, zoom, seconds]
        seen.add(c)
    return dict(
        data=data,
        style=style,
        year=year,
        names=names,
        coordinates=centers,
        stops=stops,
        arrival=arrival,
        flights=flights,
    )
