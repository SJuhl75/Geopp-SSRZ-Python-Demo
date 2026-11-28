#!/usr/bin/env python3
"""
RTK2Go - Safe testing (won't trigger IP ban)
"""

import urllib.request
import socket
import math
import getpass
import time
from datetime import datetime

def get_rtk2go_stations():
    """Fetch station list from RTK2Go"""
    try:
        print("Fetching RTK2Go station list...")
        
        url = "http://rtk2go.com:2101/"
        
        request = urllib.request.Request(url)
        request.add_header('User-Agent', 'Mozilla/5.0')
        request.add_header('Ntrip-Version', 'Ntrip/2.0')
        
        with urllib.request.urlopen(request, timeout=15) as response:
            data = response.read().decode('utf-8', errors='ignore')
            
            stations = []
            
            for line in data.split('\n'):
                line = line.strip()
                
                if line. startswith('STR;'):
                    try:
                        parts = line.split(';')
                        
                        if len(parts) >= 11:
                            mount = parts[1]
                            name = parts[2]
                            country = parts[8]
                            lat = float(parts[9])
                            lon = float(parts[10])
                            
                            stations. append({
                                'mount':  mount,
                                'name':  name,
                                'country':  country,
                                'lat':  lat,
                                'lon':  lon,
                                'host': 'rtk2go.com'
                            })
                    
                    except: 
                        pass
            
            print(f"✅ Got {len(stations)} stations\n")
            return stations
    
    except Exception as e: 
        print(f"❌ Error:  {e}\n")
        return []

def test_single_station(host, mount, username, password):
    """Test ONE station safely"""
    try:
        import base64
        
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(3)
        
        sock.connect((host, 2101))
        
        credentials = username + ":" + password
        auth_encoded = base64.b64encode(credentials.encode()).decode()
        
        request = "GET /" + mount + " HTTP/1.1\r\n"
        request += "Host: " + host + "\r\n"
        request += "User-Agent: rtklib/2.4.3\r\n"
        request += "Ntrip-Version: Ntrip/2.0\r\n"
        request += "Authorization: Basic " + auth_encoded + "\r\n"
        request += "Connection: close\r\n\r\n"
        
        sock.sendall(request.encode())
        
        response = sock.recv(4096)
        sock.close()
        
        response_str = response.decode('utf-8', errors='ignore')
        
        if "200" in response_str:
            return "✅ OK"
        elif "401" in response_str:
            return "🔐 Auth Failed"
        elif "404" in response_str:
            return "❌ Not Found"
        else:
            return "❓ Unknown"
    
    except Exception as e: 
        return "❌ Error:  " + str(e)[:30]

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
print("RTK2Go - SAFE Testing (One Station at a Time)")
print("="*90 + "\n")

# Get credentials
print("Enter your RTK2Go credentials:")
username = input("Username:  ").strip()
password = getpass.getpass("Password: ")

if not username or not password:
    print("\n❌ Credentials required!\n")
    exit()

print("\n" + "="*90 + "\n")

stations = get_rtk2go_stations()

if not stations:
    print("Failed to get station list\n")
    exit()

print(f"Total stations: {len(stations)}\n")

# Sort by distance
STGT_LAT = 48.77
STGT_LON = 9.18

stations_sorted = sorted(stations, key=lambda s: distance(STGT_LAT, STGT_LON, s['lat'], s['lon']))

print("="*90)
print("Testing closest 10 stations (safe, one at a time):")
print("="*90 + "\n")

for i, station in enumerate(stations_sorted[:10], 1):
    d = distance(STGT_LAT, STGT_LON, station['lat'], station['lon'])
    
    print(f"{i}.  {station['mount']} ({station['country']}) - {int(d)} km")
    
    result = test_single_station(station['host'], station['mount'], username, password)
    print(f"   {result}")
    print()
    
    # WICHTIG: Pause zwischen Tests um IP-Ban zu vermeiden!
    if i < 10:
        time.sleep(1)

print("="*90 + "\n")