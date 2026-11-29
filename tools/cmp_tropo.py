import re
import sys

py_file = sys.argv[1] if len(sys.argv) > 1 else '/tmp/py_tropo_all.txt'
cpp_file = sys.argv[2] if len(sys.argv) > 2 else '/tmp/cpp_tropo_all.txt'

py = []
cur = None
for line in open(py_file):
    if line.startswith('ZM004 grid_id='):
        cur = int(re.match(r'ZM004 grid_id=(\d+)', line).group(1))
    elif line.strip().startswith('comp='):
        m = re.match(r'\s*comp=(\w) n=(\d+) min=(-?[\d.]+) max=(-?[\d.]+) mean=(-?[\d.]+)', line)
        py.append((cur, m.group(1), int(m.group(2)), float(m.group(3)),
                   float(m.group(4)), float(m.group(5))))

cpp = []
for line in open(cpp_file):
    m = re.match(r'ZM004 grid=(\d+) t=(\d+) comp=(\w) n=(\d+) min=(-?[\d.]+) max=(-?[\d.]+) mean=(-?[\d.]+) m', line)
    if m:
        cpp.append((int(m.group(1)), m.group(3), int(m.group(4)), float(m.group(5)),
                    float(m.group(6)), float(m.group(7))))

print('python frames: %d, cpp frames: %d' % (len(py), len(cpp)))

j = 0
bad = 0
skipped = []
maxdiff = 0.0
for i, c in enumerate(cpp):
    # resync: frames missing on either side (e.g. CRC errors in C++)
    while j < len(py) and c[:3] != py[j][:3] and j + 1 < len(py) and c[:3] == py[j + 1][:3]:
        skipped.append(py[j][:3])
        j += 1
    if j >= len(py):
        print('no python frame left at cpp[%d]' % i)
        break
    p = py[j]
    if c[:3] != p[:3]:
        print('MISMATCH cpp[%d]=%s py[%d]=%s' % (i, c[:3], j, p[:3]))
        bad += 1
    else:
        for k in range(3, 6):
            d = abs(c[k] - p[k])
            maxdiff = max(maxdiff, d)
            if d > 1e-5:
                print('VALUE cpp[%d]=%s py=%s' % (i, c[3:], p[3:]))
                bad += 1
                break
    j += 1

print('compared: %d, mismatches: %d, max |diff|: %.2e' % (min(len(cpp), j), bad, maxdiff))
print('skipped python frames (not decoded by cpp):', skipped)
