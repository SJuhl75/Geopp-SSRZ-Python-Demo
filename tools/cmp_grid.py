import json

geojson = '/home/stefan/ssrz/src/Geopp-SSRZ-Python-Demo/ssrz_grid.geojson'

py = []
for feat in json.load(open(geojson))['features']:
    lon, lat = feat['geometry']['coordinates'][:2]
    py.append((round(lat, 5), round(lon, 5)))

cpp = []
for line in open('/tmp/cpp_out.txt'):
    if line.startswith('GRID,'):
        _, lat, lon, hgt = line.strip().split(',')
        cpp.append((round(float(lat), 5), round(float(lon), 5)))

sp, sc = set(py), set(cpp)
print('python: %d Punkte (%d unique)' % (len(py), len(sp)))
print('cpp   : %d Punkte (%d unique)' % (len(cpp), len(sc)))
print('gemeinsam: %d' % len(sp & sc))
print('nur python: %d %s' % (len(sp - sc), list(sp - sc)[:5]))
print('nur cpp   : %d %s' % (len(sc - sp), list(sc - sp)[:5]))
