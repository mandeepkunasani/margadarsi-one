"""GPS TEST CLIENT — for checking the live tracking set-up before real trackers are fitted.

It plays the part of a GPS tracker: it reads the stops of one of YOUR routes (signing in as the transport
manager or admin), then sends positions along those stops to the same ingestion API that real trackers use,
authenticated with a registered GPS device's ID and key. Every point is tagged source="test_client" and the
server refuses test-client points when ENV=production.

Before running:
  1. Transport → GPS devices → Register device (choose the bus) and copy the key.
  2. The driver of that bus starts the trip (driver app → Start trip). Locations are accepted only during a trip.

Example:
  python tools/gps_test_client.py --route R1 --device BUS01-TEST --key gps_xxx --user transport --password Margadarsi@2026
"""
import argparse
import json
import math
import time
import urllib.request
from datetime import datetime, timezone


def call(url, method="GET", body=None, headers=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, method=method,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


def heading(a, b):
    y = math.sin(math.radians(b[1] - a[1])) * math.cos(math.radians(b[0]))
    x = math.cos(math.radians(a[0])) * math.sin(math.radians(b[0])) - math.sin(math.radians(a[0])) * math.cos(math.radians(b[0])) * math.cos(math.radians(b[1] - a[1]))
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def interpolate(path, steps=6):
    out = []
    for a, b in zip(path, path[1:]):
        for i in range(steps):
            t = i / steps
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, heading(a, b)))
    out.append((*path[-1], 0.0))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--route", required=True, help="route number, e.g. R1")
    ap.add_argument("--device", required=True, help="registered GPS device ID")
    ap.add_argument("--key", required=True, help="that device's key")
    ap.add_argument("--user", default="transport")
    ap.add_argument("--password", required=True)
    ap.add_argument("--interval", type=float, default=3.0, help="seconds between points")
    ap.add_argument("--speed", type=float, default=30.0, help="reported speed km/h")
    args = ap.parse_args()

    tok = call(args.url + "/api/auth/login", "POST", {"username": args.user, "password": args.password})["access_token"]
    routes = call(args.url + "/api/transport/routes?page_size=200", headers={"Authorization": f"Bearer {tok}"})["items"]
    route = next((r for r in routes if r["route_number"].lower() == args.route.lower()), None)
    if not route or not route["stops"]:
        raise SystemExit(f"Route {args.route} not found or it has no stops yet (Transport → Route stops).")
    site = call(args.url + "/api/transport/live", headers={"Authorization": f"Bearer {tok}"})["school"]
    stops = [(s["lat"], s["lng"]) for s in route["stops"]]
    start = (stops[0][0] + 0.01, stops[0][1] - 0.005)  # a little before the first stop
    path = [start] + stops + [(site["lat"], site["lng"])]
    print(f"Driving route {route['route_number']} — {len(route['stops'])} stops, then the school.")

    for lat, lng, hd in interpolate(path):
        pt = {"lat": round(lat, 6), "lng": round(lng, 6), "speed": args.speed, "heading": round(hd), "accuracy": 6,
              "timestamp": datetime.now(timezone.utc).isoformat()}
        try:
            r = call(args.url + "/api/transport/gps/ingest", "POST", {"source": "test_client", "points": [pt]},
                     {"X-Device-Id": args.device, "X-Device-Key": args.key})
        except Exception as e:
            print("send failed:", e)
            time.sleep(args.interval)
            continue
        if not r.get("stored"):
            raise SystemExit(f"Not stored: {r.get('note')} — the driver must start the trip first.")
        reached = [k for k, v in (r.get("progress") or {}).items() if v.get("arrive")]
        print(f"{pt['lat']:.5f},{pt['lng']:.5f}  stored · reached: {reached or '-'}")
        time.sleep(args.interval)
    print("Route finished.")


if __name__ == "__main__":
    main()
