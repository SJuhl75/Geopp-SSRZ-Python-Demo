import sys

sys.path.insert(0, '/home/stefan/ssrz/src/Geopp-SSRZ-Python-Demo/src')
from ssrz_decoder import SSRZDecoder

data = open(sys.argv[1], 'rb').read()
i = 0
md = None
corr = None
counts = {}
errs = {}
frames = 0

while i + 6 <= len(data):
    if data[i] != 0xD3:
        i += 1
        continue
    ln = ((data[i + 1] & 0x03) << 8) | data[i + 2]
    if i + 3 + ln + 3 > len(data):
        break
    payload = data[i + 3:i + 3 + ln]
    if ((payload[0] << 4) | (payload[1] >> 4)) == 4090 and (payload[1] & 0x0F) == 7:
        try:
            dec = SSRZDecoder(payload, ln, md, corr, True, [])
            md = dec.metadata
            corr = dec.corrections
            t = str(getattr(dec, "ssrz_msg_type", "??"))
            counts[t] = counts.get(t, 0) + 1
            frames += 1
        except Exception as e:
            k = type(e).__name__ + ': ' + str(e)[:50]
            errs[k] = errs.get(k, 0) + 1
    i += 3 + ln + 3

print('frames', frames)
for k in sorted(counts):
    print(k, counts[k])
if errs:
    print('errors:')
    for k in sorted(errs):
        print(k, errs[k])
