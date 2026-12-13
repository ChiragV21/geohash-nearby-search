"""Serve the local Geohash visualizer and its JSON search endpoint."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import perf_counter
from urllib.parse import parse_qs, urlsplit

from geohash_demo import (
    LAT_STEP, LON_STEP, build_index, cells_for_point, covering_coordinates,
    geohash, indexed_search, matches, sample_points,
)

LAT, LON = 28.6139, 77.2090
POINTS = sample_points(LAT, LON, 100_000)
INDEX = build_index(POINTS)
PAGE = Path(__file__).with_name("index.html")


def search(lat, lon, radius):
    if not (abs(lat - LAT) <= 0.15 and abs(lon - LON) <= 0.15 and 0.25 <= radius <= 8):
        raise ValueError("Choose a point in the demo area and a radius from 0.25 to 8 km.")

    start = perf_counter()
    full = matches(POINTS, lat, lon, radius)
    scan_ms = (perf_counter() - start) * 1000
    start = perf_counter()
    found, checked = indexed_search(INDEX, lat, lon, radius)
    index_ms = (perf_counter() - start) * 1000
    coordinates = list(covering_coordinates(lat, lon, radius))
    primary = cells_for_point(lat, lon)
    return {
        "samples": [[p.lat, p.lon, p.id in found] for p in POINTS[::40]],
        "hits": [[POINTS[i].lat, POINTS[i].lon] for i in sorted(found)[::max(1, len(found) // 2000)]],
        "cells": [
            {"south": row * LAT_STEP - 90, "west": col * LON_STEP - 180,
             "height": LAT_STEP, "width": LON_STEP, "hash": geohash(row, col),
             "primary": (row, col) == primary}
            for row, col in coordinates
        ],
        "total": len(POINTS), "checked": checked, "matched": len(found),
        "same": found == full, "scanMs": scan_ms, "indexMs": index_ms,
    }


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/":
            self.respond(200, "text/html; charset=utf-8", PAGE.read_bytes())
        elif url.path == "/api/search":
            try:
                params = parse_qs(url.query)
                lat = float(params.get("lat", [LAT])[0])
                lon = float(params.get("lon", [LON])[0])
                radius = float(params.get("radius", [2])[0])
                result = search(lat, lon, radius)
            except ValueError as error:
                self.respond(400, "application/json", json.dumps({"error": str(error)}).encode())
                return
            self.respond(200, "application/json", json.dumps(result).encode())
        else:
            self.send_error(404)

    def respond(self, status, content_type, body):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"Geohash visualizer running at http://127.0.0.1:{args.port}", flush=True)
        server.serve_forever()
