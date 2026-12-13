"""Compare radius searches with and without a five-character Geohash index."""

import argparse
import math
import random
from dataclasses import dataclass
from time import perf_counter

EARTH_KM = 6371.0088
BASE32 = "0123456789bcdefghjkmnpqrstuvwxyz"
PRECISION = 5
LON_BITS = (5 * PRECISION + 1) // 2
LAT_BITS = 5 * PRECISION // 2
LON_CELLS = 1 << LON_BITS
LAT_CELLS = 1 << LAT_BITS
LON_STEP = 360 / LON_CELLS
LAT_STEP = 180 / LAT_CELLS


@dataclass(frozen=True)
class Point:
    id: int
    lat: float
    lon: float


def wrap_lon(lon):
    return (lon + 180) % 360 - 180


def cells_for_point(lat, lon):
    row = min(LAT_CELLS - 1, math.floor((lat + 90) / LAT_STEP))
    column = math.floor((wrap_lon(lon) + 180) / LON_STEP) % LON_CELLS
    return row, column


def geohash(row, column):
    bits = 0
    for offset in range(LON_BITS - 1, -1, -1):
        bits = (bits << 1) | ((column >> offset) & 1)
        if offset > 0:
            bits = (bits << 1) | ((row >> (offset - 1)) & 1)
    return "".join(BASE32[(bits >> shift) & 31] for shift in range(20, -1, -5))


def covering_coordinates(lat, lon, radius_km):
    """Return cells intersecting a bounding box around the spherical search cap."""
    angular_radius = radius_km / EARTH_KM
    latitude_delta = math.degrees(angular_radius)
    south = max(-90, lat - latitude_delta)
    north = min(90, lat + latitude_delta)
    first_row, _ = cells_for_point(south, lon)
    last_row, _ = cells_for_point(north, lon)
    if south == -90 or north == 90:
        first_column, last_column = 0, LON_CELLS - 1
    else:
        ratio = math.sin(angular_radius) / math.cos(math.radians(lat))
        longitude_delta = math.degrees(math.asin(min(1, ratio)))
        center = wrap_lon(lon)
        first_column = math.floor((center - longitude_delta + 180) / LON_STEP)
        last_column = math.floor((center + longitude_delta + 180) / LON_STEP)
    for row in range(first_row, last_row + 1):
        for column in range(first_column, last_column + 1):
            yield row, column % LON_CELLS


def covering_cells(lat, lon, radius_km):
    return (geohash(row, column) for row, column in covering_coordinates(lat, lon, radius_km))


def distance_km(lat, lon, point):
    lat_delta = math.radians(point.lat - lat)
    lon_delta = math.radians(wrap_lon(point.lon - lon))
    term = math.sin(lat_delta / 2) ** 2
    term += (
        math.cos(math.radians(lat))
        * math.cos(math.radians(point.lat))
        * math.sin(lon_delta / 2) ** 2
    )
    return 2 * EARTH_KM * math.asin(math.sqrt(min(1, term)))


def build_index(points):
    index = {}
    for point in points:
        key = geohash(*cells_for_point(point.lat, point.lon))
        index.setdefault(key, []).append(point)
    return index


def matches(points, lat, lon, radius_km):
    return {point.id for point in points if distance_km(lat, lon, point) <= radius_km}


def indexed_search(index, lat, lon, radius_km):
    candidates = [
        point
        for key in covering_cells(lat, lon, radius_km)
        for point in index.get(key, ())
    ]
    return matches(candidates, lat, lon, radius_km), len(candidates)


def verify_boundary():
    lat = 28.6139
    _, column = cells_for_point(lat, 77.209)
    boundary = -180 + (column + 1) * LON_STEP
    lon = boundary - 0.00001
    points = [Point(1, lat, boundary + 0.00001)]
    index = build_index(points)
    same_cell = index.get(geohash(*cells_for_point(lat, lon)), ())
    if matches(same_cell, lat, lon, 0.1):
        raise RuntimeError("Boundary demo did not cross a Geohash cell")
    found, _ = indexed_search(index, lat, lon, 0.1)
    if found != matches(points, lat, lon, 0.1) or found != {1}:
        raise RuntimeError("Indexed search missed a neighboring-cell match")


def sample_points(lat, lon, count):
    rng = random.Random(42)
    return [
        Point(
            i,
            rng.uniform(max(-90, lat - 0.25), min(90, lat + 0.25)),
            wrap_lon(lon + rng.uniform(-0.25, 0.25)),
        )
        for i in range(count)
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--points", type=int, default=100_000)
    parser.add_argument("--lat", type=float, default=28.6139)
    parser.add_argument("--lon", type=float, default=77.2090)
    parser.add_argument("--radius-km", type=float, default=2.0)
    args = parser.parse_args()
    if args.points < 1 or not (-90 <= args.lat <= 90 and -180 <= args.lon <= 180):
        parser.error("Provide at least one point and valid latitude/longitude.")
    if not 0 < args.radius_km <= 100:
        parser.error("Use a radius greater than 0 and at most 100 km for this demo.")

    points = sample_points(args.lat, args.lon, args.points)
    start = perf_counter()
    index = build_index(points)
    build_ms = (perf_counter() - start) * 1000

    start = perf_counter()
    full = matches(points, args.lat, args.lon, args.radius_km)
    scan_ms = (perf_counter() - start) * 1000

    start = perf_counter()
    indexed, checked = indexed_search(index, args.lat, args.lon, args.radius_km)
    search_ms = (perf_counter() - start) * 1000

    if full != indexed:
        raise RuntimeError(
            f"Searches disagree ({len(full - indexed)} missing, {len(indexed - full)} extra)"
        )
    verify_boundary()

    print(f"Search center ({args.lat}, {args.lon}), radius {args.radius_km:g} km")
    print(f"Index build    {build_ms:9.2f} ms  ({len(index):,} occupied cells)")
    print(f"Full scan      {scan_ms:9.2f} ms  ({len(points):,} distance checks)")
    print(f"Indexed search {search_ms:9.2f} ms  ({checked:,} distance checks)")
    print(f"Matched {len(full):,} points in both searches.")
    print("Boundary check passed. A same-cell-only lookup would miss the match.")


if __name__ == "__main__":
    main()
