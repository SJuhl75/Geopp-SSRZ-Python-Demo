#!/usr/bin/env python3
"""
Find free European NTRIP stations from known free services
"""

import urllib.request
import socket
import math
from datetime import datetime
from threading import Thread, Lock
import queue
import threading

# Known free/open NTRIP services
FREE_SERVICES = {
    'FRANCAIS': {
        'host': 'igs-ip.net',
        'countries': ['FRA'],
        'note': 'French IGS stations'
    },
    'ITALIA_ASI': {
        'host':  'euref-ip.asi.it',
        'countries': ['ITA'],
        'note': 'Italian Space Agency (ASI)'
    },
    'BELGIUM_ROB': {
        'host': 'euref-ip.be',
        'countries': ['BEL'],
        'note':  'Royal Observatory of Belgium'
    },
    'OESTERREICH': {
        'host':  'igs-ip.net',
        'countries': ['AUT'],
        'note': 'Austrian stations'
    },
    'SCHWEIZ': {
        'host': 'igs-ip.net',
        'countries': ['CHE'],
        'note': 'Swiss Swisstopo stations'
    },
    'RTK2GO_GLOBAL': {
        'host': 'rtk2go.com',
        'countries': None,  # All countries
        'note': 'Global free NTRIP service'
    }
}

def get_stations_from_source(host):
    """Fetch stations from a source"""
    try:
        url = "http://" + host + ":2101/"
        
        request = urllib.request.Request(url)
        request.add_header('User-Agent', 'Mozilla/5.0')
        
        with urllib.request.urlopen(request, timeout=5) as response:
            data = response.read().decode('utf-8', errors='ignore')
            
            stations = []
            
            for line in data.split('\n'):
                line = line.strip()
                
                if not line. startswith('STR;'):
                    continue
                
                try:
                    parts = line.split(';')
                    
                    if len(parts) >= 11:
                        mount = parts[1]
                        country = parts[8]
                        lat = float(parts[9])
                        lon = float(parts[10])
                        
                        stations.append({
                            'mount': mount,
                            'country': country,
                            'lat': lat,
                            'lon': lon,
                            'host': host
                        })
                
                except: 
                    pass
            
            return stations
    
    except Exception as e: 
        return []

def test_ntrip_data(host, port, mount, timeout=2):
    """Test if station streams data"""
    result = {'status': 'TIMEOUT', 'bytes': 0}
    
    def do_test():
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            
            sock.connect((host, port))
            
            request = "GET /" + mount + " HTTP/1.1\r\n"
            request += "Host: " + host + "\r\n"
            request += "User-Agent: rtklib/2.4.3\r\n"
            request += "Ntrip-Version:  Ntrip/2.0\r\n"
            request += "Connection: close\r\n\r\n"
            
            sock.sendall(request.encode())
            
            response = b""
            data_bytes = 0
            header_done = False
            
            try:
                while len(response) < 10000:
                    data = sock.recv(4096)
                    if not data:
                        break
                    
                    response += data
                    
                    if not header_done:
                        if b'\r\n\r\n' in response:
                            header_done = True
                            sep_idx = response.find(b'\r\n\r\n')
                            data_bytes = len(response) - sep_idx - 4
                        elif b'\n\n' in response:
                            header_done = True
                            sep_idx = response.find(b'\n\n')
                            data_bytes = len(response) - sep_idx - 2
            
            except socket.timeout:
                pass
            
            sock.close()
            
            response_str = response.decode('utf-8', errors='ignore')
            first_line = response_str.split('\n')[0]
            
            if "200" not in first_line:
                if "401" in first_line:
                    result['status'] = 'AUTH'
                elif "404" in first_line:
                    result['status'] = 'NOT_FOUND'
                else:
                    result['status'] = 'ERROR'
                return
            
            if data_bytes > 100: 
                result['status'] = 'OK_DATA'
                result['bytes'] = data_bytes
            elif data_bytes > 10:
                result['status'] = 'PARTIAL'
                result['bytes'] = data_bytes
            else:
                result['status'] = 'AUTH'
        
        except socket.timeout:
            result['status'] = 'TIMEOUT'
        except ConnectionRefusedError:
            result['status'] = 'REFUSED'
        except Exception: 
            result['status'] = 'ERROR'
    
    thread = threading.Thread(target=do_test, daemon=True)
    thread.start()
    thread.join(timeout=timeout + 1)
    
    return result['status'], result['bytes']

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
print("FREE European NTRIP Stations Finder")
print("="*90 + "\n")

# Gather stations from all European sources
all_stations = []
sources_tested = set()

print("Fetching from European NTRIP sources.. .\n")

for service_name, service_info in FREE_SERVICES.items():
    host = service_info['host']
    countries = service_info['countries']
    note = service_info['note']
    
    if host in sources_tested:
        continue
    
    sources_tested.add(host)
    
    print(f"  {service_name:20} ({host:20}) - {note}")
    
    stations = get_stations_from_source(host)
    
    if stations:
        # Filter by country if specified
        if countries: 
            filtered = [s for s in stations if s['country'] in countries]
        else:
            filtered = stations
        
        print(f"    Found:  {len(filtered)} stations\n")
        all_stations.extend(filtered)
    else:
        print(f"    Connection failed\n")

print("="*90)
print(f"Total European stations:  {len(all_stations)}\n")

# Group by country
by_country = {}
for s in all_stations:
    c = s['country']
    if c not in by_country: 
        by_country[c] = []
    by_country[c].append(s)

print("Stations by country:")
for country in sorted(by_country.keys()):
    print(f"  {country}:  {len(by_country[country])}")

print("\n" + "="*90)
print("Testing stations for actual data streaming...")
print("="*90 + "\n")

# Test all stations
working_by_country = {}
results = {}

tested = 0
for station in all_stations:
    tested += 1
    if tested % 50 == 0:
        print(f"  Tested {tested}/{len(all_stations)}")
    
    status, bytes_recv = test_ntrip_data(station['host'], 2101, station['mount'], timeout=1.5)
    
    if status == 'OK_DATA':
        country = station['country']
        if country not in working_by_country:
            working_by_country[country] = []
        working_by_country[country].append({**station, 'bytes': bytes_recv})
    
    if status not in results:
        results[status] = 0
    results[status] += 1

print(f"\n  Total tested: {tested}")

print("\n" + "="*90)
print("RESULTS:")
print("="*90 + "\n")

for status in ['OK_DATA', 'PARTIAL', 'AUTH', 'NOT_FOUND', 'TIMEOUT', 'ERROR']:
    if status in results and results[status] > 0:
        icon = "✅" if status == "OK_DATA" else "⚠️ " if status == "PARTIAL" else "❌"
        print(f"{icon} {status:20}:  {results[status]:4}")

print()

if not working_by_country:
    print("⚠️  No completely free stations found\n")
    
    print("But you can use these European services:")
    print()
    print("🇫🇷 FRANCE - IGN (Institut National de l'Information Géographique)")
    print("   Website: https://igs. ign.fr/")
    print("   Often has free or low-cost NTRIP access for EU")
    print()
    print("🇮🇹 ITALY - ASI (Italian Space Agency)")
    print("   Website: https://www.asi.it/")
    print("   EUREF network with Italian coverage")
    print()
    print("🇧🇪 BELGIUM - ROB (Royal Observatory)")
    print("   Website: https://www.epncb. oma.be/")
    print("   EUREF network - may have free options")
    print()
    print("🇦🇹 AUSTRIA - Bundesamt für Eichenwesen und Vermessung")
    print("   Website: https://www.bev.gv.at/")
    print("   Often free for EU residents")
    print()
    print("🇨🇭 SWITZERLAND - Swisstopo")
    print("   Website: https://www.swisstopo.admin.ch/")
    print("   May offer free services")
    print()
    print("🌍 GLOBAL - RTK2Go (Community project)")
    print("   Website:  https://rtk2go.com/")
    print("   100% FREE, anyone can submit stations")
    print()
    exit()

print("FREE Stations working by country:\n")

STGT_LAT = 48.77
STGT_LON = 9.18

all_working = []
for country in sorted(working_by_country.keys()):
    stations = working_by_country[country]
    print(f"🟢 {country}:  {len(stations)} stations")
    
    # Sort by distance
    for_country = sorted(stations, key=lambda s: distance(STGT_LAT, STGT_LON, s['lat'], s['lon']))
    
    closest = for_country[0]
    d = distance(STGT_LAT, STGT_LON, closest['lat'], closest['lon'])
    
    print(f"   Closest: {closest['mount']} ({int(d)} km)")
    print(f"   ntrip://{closest['host']}: 2101/{closest['mount']}")
    print()
    
    all_working.extend(stations)

# Top 5 closest overall
print("="*90)
print("TOP 5 FREE Stations closest to Stuttgart:")
print("="*90 + "\n")

sorted_all = sorted(all_working, key=lambda s: distance(STGT_LAT, STGT_LON, s['lat'], s['lon']))

for i, station in enumerate(sorted_all[: 5], 1):
    d = distance(STGT_LAT, STGT_LON, station['lat'], station['lon'])
    print(f"{i}. {station['mount']: 20} ({station['country']}) - {int(d):4} km")
    print(f"   ntrip://{station['host']}:2101/{station['mount']}")
    print()

best = sorted_all[0]
print("="*90)
print("RTKRCV CONFIGURATION (Closest Free Station):")
print("="*90 + "\n")

print("rtkrcv> set inpstr1-type ntripc")
print("rtkrcv> set inpstr1-format rtcm3")
print(f"rtkrcv> set inpstr1-path {best['host']}:2101/{best['mount']}")
print("rtkrcv> restart")
print("rtkrcv> stream\n")