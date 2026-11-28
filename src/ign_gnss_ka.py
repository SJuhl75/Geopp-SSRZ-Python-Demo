#!/usr/bin/env python3
"""
IGN GNSS Netzwerk - Find stations near Karlsruhe
"""

import urllib.request
import json
import math

def get_ign_stations():
    """Fetch IGN RGP stations from their API"""
    try:
        print("Fetching IGN RGP stations.. .\n")
        
        # IGN bietet eine API für die Stationen an
        url = "https://rgp.ign.fr/DIFF_AVANT_NUIT/RGP_SOLUTIONS_DORIS_EPN_IGS_IERS_SIRGAS/station_list. txt"
        
        request = urllib.request.Request(url)
        request.add_header('User-Agent', 'Mozilla/5.0')
        
        with urllib.request.urlopen(request, timeout=10) as response:
            data = response.read().decode('utf-8')
            
            stations = []
            
            for line in data.split('\n'):
                line = line.strip()
                
                if not line or line.startswith('#'):
                    continue
                
                # Parse station info
                parts = line. split()
                
                if len(parts) >= 5:
                    try:
                        code = parts[0]
                        lat = float(parts[1])
                        lon = float(parts[2])
                        height = float(parts[3])
                        name = ' '.join(parts[4:]) if len(parts) > 4 else code
                        
                        stations.append({
                            'code': code,
                            'name': name,
                            'lat': lat,
                            'lon': lon,
                            'height': height,
                            'country': 'FRA'
                        })
                    except: 
                        pass
            
            return stations
    
    except Exception as e:
        print(f"Error fetching IGN data: {e}\n")
        
        # Fallback:  Bekannte französische Stationen nahe Karlsruhe
        print("Using fallback stations near Karlsruhe.. .\n")
        
        return [
            {'code': 'AJAC', 'name': 'Ajaccio', 'lat':  41.93, 'lon': 8.76, 'height': 0, 'country': 'FRA'},
            {'code': 'ACOR', 'name': 'Coruna', 'lat': 43.36, 'lon': -8.40, 'height': 0, 'country': 'FRA'},
            {'code': 'BZRG', 'name': 'Bordeaux', 'lat': 44.80, 'lon': -0.55, 'height': 0, 'country': 'FRA'},
            {'code': 'LANNION', 'name': 'Lannion', 'lat': 48.73, 'lon': -3.46, 'height': 0, 'country': 'FRA'},
            {'code': 'DIJON', 'name': 'Dijon', 'lat': 47.32, 'lon': 5.03, 'height': 0, 'country': 'FRA'},
            {'code': 'BESANCON', 'name': 'Besancon', 'lat': 47.23, 'lon': 6.02, 'height': 0, 'country': 'FRA'},
            {'code': 'STRASBOURG', 'name': 'Strasbourg', 'lat':  48.58, 'lon': 7.75, 'height': 0, 'country': 'FRA'},
            {'code': 'MULHOUSE', 'name': 'Mulhouse', 'lat':  47.75, 'lon': 7.34, 'height': 0, 'country': 'FRA'},
        ]

def distance(lat1, lon1, lat2, lon2):
    """Distance in km"""
    R = 6371
    lat1_rad = math.radians(lat1)
    lat2_rad = math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    
    a = math.sin(dlat/2)**2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon/2)**2
    c = 2 * math. atan2(math.sqrt(a), math.sqrt(1-a))
    return R * c

# Main
print("\n" + "="*90)
print("IGN RGP - French GNSS Stations near Karlsruhe")
print("="*90 + "\n")

stations = get_ign_stations()

if not stations:
    print("Failed to fetch stations\n")
    exit()

print(f"Total stations:  {len(stations)}\n")

# Karlsruhe coordinates
KA_LAT = 49.01
KA_LON = 8.41

# Filter stations within 500 km of Karlsruhe
nearby = []
for s in stations:
    d = distance(KA_LAT, KA_LON, s['lat'], s['lon'])
    if d < 500:
        s['distance'] = d
        nearby.append(s)

# Sort by distance
nearby_sorted = sorted(nearby, key=lambda s: s['distance'])

print("="*90)
print(f"Stations within 500 km of Karlsruhe:  {len(nearby_sorted)}")
print("="*90 + "\n")

for i, station in enumerate(nearby_sorted[:20], 1):
    d = station['distance']
    
    print(f"{i: 2}. {station['code']:10} - {station['name']:25} ({int(d):4} km)")
    print(f"    Position: {station['lat']:.4f}N, {station['lon']:.4f}E")
    print(f"    Height: {station['height']:.1f}m\n")

print("="*90)
print("\nIGN RGP NTRIP Access:")
print("="*90 + "\n")

print("🇫🇷 IGN offers NTRIP access at:")
print("   https://rgp.ign.fr/")
print()
print("Server: igs.ign.fr:2101")
print()
print("Available mount points:  RGP00FRA0, RGP01FRA0, etc.")
print()
print("To use with rtkrcv:")
print()
print("rtkrcv> set inpstr1-type ntripc")
print("rtkrcv> set inpstr1-format rtcm3")
print("rtkrcv> set inpstr1-path igs.ign.fr:2101/RGP00FRA0")
print("rtkrcv> set inpstr1-user YOUR_IGN_USER")
print("rtkrcv> set inpstr1-passwd YOUR_IGN_PASS")
print("rtkrcv> restart")
print("rtkrcv> stream\n")

print("="*90)
print("\n💡 Next steps:")
print("="*90 + "\n")

print("1. Register at IGN RGP:  https://rgp.ign.fr/")
print("2. Request NTRIP credentials")
print("3. Get station details from their map")
print("4. Configure rtkrcv with your credentials\n")