# Geohash Nearby Search

A dependency-free Python proof of concept that compares a full scan with a Geohash index for radius queries.

## Run

```bash
python3 geohash_demo.py
python3 geohash_demo.py --lat 28.6139 --lon 77.2090 --radius-km 2 --points 100000
```

The script generates deterministic synthetic points. It reports index build time separately from query time and checks that both search paths return the same point IDs.

## Search flow

1. Encode each point into a five-character Geohash and group points by cell.
2. Compute a bounding box for the search radius and enumerate every Geohash cell it overlaps.
3. Fetch points from those cells and apply Haversine distance to filter by the exact radius.
4. Compare the result against a full scan.

The built-in boundary check places a match just across a cell edge. Searching only the query point's own cell would miss it. The cover calculation wraps at the antimeridian and handles searches that reach a pole.

## Example benchmark

For the default 2 km query around Delhi, both paths returned **519 matches** on 100,000 synthetic points. The full scan made **100,000** distance checks. The indexed search made **3,096**. Timings vary by machine and exclude index construction, which the script reports separately.

The index is in memory, uses fixed precision, and supports demo queries with radii up to 100 km.

## Interactive frontend

```bash
python3 server.py
```

Open http://127.0.0.1:8765. Click the coordinate map or use its arrow keys to move the search center. Adjust the radius or choose **Try a cell boundary** to see which Geohash cells the Python backend visits. The map samples the plotted locations for readability, while the reported counts use all 100,000 points.
