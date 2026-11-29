import sys
import json
import math

geojson = '/home/stefan/ssrz/src/Geopp-SSRZ-Python-Demo/ssrz_grid.geojson'

py = []
for feat in json.load(open(geojson))['features']:
    lon, lat = feat['geometry']['coordinates'][:2]
    py.append((lat, lon))

cpp = []
for line in open(sys.argv[1]):
    if line.startswith('GRID,'):
        _, lat, lon, hgt = line.strip().split(',')
        cpp.append((float(lat), float(lon)))

tol = float(sys.argv[2]) if len(sys.argv) > 2 else 2e-4
maxd = 0.0
unmatched = []
for lat, lon in cpp:
    bd = 1e9
    for plat, plon in py:
        d = math.hypot(lat - plat, (lon - plon) * math.cos(math.radians(lat)))
        if d < bd:
            bd = d
    maxd = max(maxd, bd)
    if bd > tol:
        unmatched.append((round(lat, 5), round(lon, 5), round(bd, 6)))

print('python: %d, cpp: %d' % (len(py), len(cpp)))
print('max. Abstand: %.6f deg (~%.1f m)' % (maxd, maxd * 111320))
print('ueber Toleranz %.5f: %d' % (tol, len(unmatched)))
for u in unmatched[:8]:
    print('  ', u)
