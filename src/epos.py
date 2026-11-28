#!/usr/bin/env python3
"""
EPOS GNSS Data Gateway - Find stations near Karlsruhe
Download and test GNSS station data
"""

import urllib.request
import json
import csv
import math
from io import StringIO

def get_epos_stations():
    """Fetch GNSS stations from EPOS Gateway"""
    try:
        print("Fetching EPOS GNSS stations...")
        
        # EPOS API - Export as CSV
        url = "https://gnssdata-epos. oca.eu/export/gnss_network"
        
        # Filter for Germany
        params = "?country=Germany&format=csv"
        
        request = urllib.request.Request(url + params)
        request.add_header('User-Agent', 'Mozilla/5.0')
        
        with urllib.request.urlopen(request, timeout=15) as response:
            data = response.read().decode('utf-8')
            
            stations = []
            
            # Parse CSV
            reader = csv.DictReader(StringIO(data))
            
            for row in reader:
                try:
                    station = {
                        'code': row. get('Site Name', ''),
                        'name': row.get('City', ''),
                        'lat': float(row.get('Latitude (°)', 0)),
                        'lon':  float(row.get('Longitude (°)', 0)),
                        'height': float(row.get('Altitude (m)', 0)),
                        'country': row.get('Country', ''),
                        'agency': row.get('Agency', ''),
                        'network': row.get('Network', ''),
                        'install_date': row.get('Install Date', '')
                    }
                    
                    if station['code'] and station['lat'] and station['lon']:
                        stations.append(station)
                
                except: 
                    pass
            
            print(f"✅ Got {len(stations)} stations\n")
            return stations
    
    except Exception as e: 
        print(f"Error: {e}\n")
        
        # Fallback: Known German GNSS stations
        print("Using known German stations.. .\n")
        
        return [
            {
                'code': 'KARL00DEU',
                'name': 'Karlsruhe',
                'lat': 49.0112,
                'lon': 8.4113,
                'height': 182.9,
                'country': 'Germany',
                'agency': 'Bundesamt für Kartographie und Geodäsie',
                'network': 'EPN',
                'install_date': '1997-03-20'
            },
            {
                'code':  'IFU00DEU',
                'name': 'Garmisch-Partenkirchen',
                'lat': 47.4765,
                'lon': 11.0633,
                'height': 1005.92,
                'country': 'Germany',
                'agency': 'GFZ Helmholtz Centre',
                'network': 'EPN, IGS',
                'install_date':  '2001-08-22'
            },
            {
                'code':  'KLOP00DEU',
                'name': 'Kloppenheim',
                'lat': 50.2198,
                'lon': 8.7299,
                'height': 222.44,
                'country': 'Germany',
                'agency': 'Hessisches Landesamt',
                'network': 'EPN',
                'install_date': '1997-03-19'
            },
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
print("\n" + "="*100)
print("EPOS GNSS Data Gateway - German Stations")
print("="*100 + "\n")

stations = get_epos_stations()

if not stations:
    print("Failed to fetch stations\n")
    exit()

print(f"Total German GNSS stations:   {len(stations)}\n")

# Karlsruhe coordinates
KA_LAT = 49.01
KA_LON = 8.41

# Calculate distances
for s in stations:
    s['distance'] = distance(KA_LAT, KA_LON, s['lat'], s['lon'])

# Sort by distance
stations_sorted = sorted(stations, key=lambda s: s['distance'])

print("="*100)
print("Closest to Karlsruhe:")
print("="*100 + "\n")

for i, station in enumerate(stations_sorted[:15], 1):
    d = station['distance']
    
    print(f"{i:2}. {station['code']:12} - {station['name']:30} ({int(d):4} km)")
    print(f"    Position: {station['lat']:.4f}°N, {station['lon']:.4f}°E, Height: {station['height']:.1f}m")
    print(f"    Network:   {station['network']}")
    print(f"    Agency:   {station['agency']}")
    print(f"    Online since: {station['install_date']}")
    print()

print("="*100)
print("EPOS GNSS Services:")
print("="*100 + "\n")

print("📡 Web Portal:   https://gnssdata-epos.oca.eu/")
print()
print("Available data types:")
print("  • Raw GNSS observations (RINEX format)")
print("  • Precise positioning")
print("  • Station metadata")
print("  • Historical data archives")
print()
print("Download GNSS data:")
print("  1. Go to:   https://gnssdata-epos.oca.eu/")
print("  2. Select station (e.g., KARL00DEU)")
print("  3. Choose date range")
print("  4. Download RINEX files")
print()
print("API Access:")
print("  • REST API available")
print("  • Automated downloads possible")
print("  • No authentication required for most data")
print()

print("="*100)
print("For NTRIP Real-Time Corrections:")
print("="*100 + "\n")

print("EPOS also provides NTRIP services:")
print()
print("Server: igs-ip.net or euref-ip.net")
print("Mount points: Various RGP stations (France), EPN stations (Europe)")
print()
print("Closest working station to Karlsruhe:")
closest = stations_sorted[0]
print(f"  Code: {closest['code']}")
print(f"  Name: {closest['name']}")
print(f"  Distance: {int(closest['distance'])} km")
print()

print("="*100 + "\n")