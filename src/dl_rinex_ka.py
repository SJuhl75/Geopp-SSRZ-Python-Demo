#!/usr/bin/env python3
"""
Check if CNES PPP-Wizard is accessible via NTRIP
"""

import socket
import base64

def test_cnes_ntrip():
    """Test CNES PPP-Wizard NTRIP connection"""
    
    host = "pppp.cnes.fr"
    port = 2101
    mount_point = "PPP1"  # Common mount point for CNES
    
    print("\n" + "="*70)
    print("Testing CNES PPP-Wizard NTRIP Access")
    print("="*70 + "\n")
    
    print(f"Server: {host}:{port}")
    print(f"Mount point: {mount_point}")
    print()
    
    # Test 1: DNS Resolution
    print("1. DNS Resolution...  ", end="", flush=True)
    try:
        ip = socket.gethostbyname(host)
        print(f"✅ OK ({ip})\n")
    except socket.gaierror as e:
        print(f"❌ FAILED:  {e}\n")
        return False
    
    # Test 2: TCP Connection
    print("2. TCP Connection... ", end="", flush=True)
    try:
        sock = socket.socket(socket. AF_INET, socket. SOCK_STREAM)
        sock.settimeout(3)
        sock.connect((host, port))
        print("✅ Connected\n")
    except Exception as e:
        print(f"❌ FAILED: {e}\n")
        return False
    
    # Test 3: NTRIP Request (without auth)
    print("3. NTRIP Request (no auth)... ")
    
    request = f"GET /{mount_point} HTTP/1.1\r\n"
    request += f"Host:  {host}\r\n"
    request += "User-Agent: rtklib/2.4.3\r\n"
    request += "Ntrip-Version:  Ntrip/2.0\r\n"
    request += "Connection: close\r\n\r\n"
    
    try:
        sock.sendall(request.encode())
        response = sock.recv(1024)
        sock.close()
        
        response_str = response.decode('utf-8', errors='ignore')
        first_line = response_str.split('\n')[0]
        
        print(f"   Response: {first_line}\n")
        
        if "200" in first_line:
            print("   ✅ Server responds with 200 OK - DATA AVAILABLE!\n")
            return True
        elif "401" in first_line: 
            print("   🔐 Server requires authentication\n")
            return "auth_needed"
        elif "404" in first_line: 
            print("   ❌ Mount point not found\n")
            return False
        else:
            print(f"   ⚠️  Unexpected response\n")
            return False
    
    except Exception as e:
        print(f"   ❌ Error: {e}\n")
        return False

def test_cnes_with_auth(username, password):
    """Test CNES with credentials"""
    
    host = "pppp.cnes.fr"
    port = 2101
    mount_point = "PPP1"
    
    print("="*70)
    print("Testing CNES PPP-Wizard with Authentication")
    print("="*70 + "\n")
    
    print(f"Server: {host}:{port}")
    print(f"User: {username}")
    print()
    
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(3)
        sock.connect((host, port))
        
        # Create auth header
        credentials = f"{username}:{password}"
        auth_encoded = base64.b64encode(credentials.encode()).decode()
        
        request = f"GET /{mount_point} HTTP/1.1\r\n"
        request += f"Host: {host}\r\n"
        request += "User-Agent: rtklib/2.4.3\r\n"
        request += "Ntrip-Version:  Ntrip/2.0\r\n"
        request += f"Authorization: Basic {auth_encoded}\r\n"
        request += "Connection: close\r\n\r\n"
        
        sock.sendall(request.encode())
        
        response = b""
        data_bytes = 0
        
        try:
            while len(response) < 5000:
                data = sock.recv(1024)
                if not data:
                    break
                response += data
                
                # Check if we got headers + data
                if b'\r\n\r\n' in response and data_bytes == 0:
                    sep_idx = response.find(b'\r\n\r\n')
                    data_bytes = len(response) - sep_idx - 4
        
        except socket.timeout:
            pass
        
        sock.close()
        
        response_str = response.decode('utf-8', errors='ignore')
        first_line = response_str.split('\n')[0]
        
        print(f"Response: {first_line}\n")
        
        if "200" in first_line: 
            print(f"✅ SUCCESS!  Receiving PPP-K corrections")
            print(f"   Data bytes received: {data_bytes}\n")
            return True
        elif "401" in first_line:
            print("❌ Authentication failed - check credentials\n")
            return False
        else:
            print(f"❌ Error: {first_line}\n")
            return False
    
    except Exception as e: 
        print(f"❌ Connection error: {e}\n")
        return False

# Main
print("\n" + "="*70)
print("CNES PPP-Wizard NTRIP Checker")
print("="*70)

# First test without auth
result = test_cnes_ntrip()

if result is True:
    print("\n✅ CNES PPP-Wizard is PUBLIC and accessible!")
    print("\nConfiguration for rtkrcv:")
    print("-"*70)
    print("rtkrcv> set inpstr1-type ntripc")
    print("rtkrcv> set inpstr1-format rtcm3")
    print("rtkrcv> set inpstr1-path pppp.cnes.fr:2101/PPP1")
    print("rtkrcv> restart")
    print("rtkrcv> stream\n")

elif result == "auth_needed": 
    print("Server requires authentication. Try with credentials:")
    username = input("Username: ").strip()
    password = input("Password: ").strip()
    
    if test_cnes_with_auth(username, password):
        print("Configuration for rtkrcv:")
        print("-"*70)
        print("rtkrcv> set inpstr1-type ntripc")
        print("rtkrcv> set inpstr1-format rtcm3")
        print("rtkrcv> set inpstr1-path pppp.cnes.fr:2101/PPP1")
        print(f"rtkrcv> set inpstr1-user {username}")
        print(f"rtkrcv> set inpstr1-passwd {password}")
        print("rtkrcv> restart")
        print("rtkrcv> stream\n")
else:
    print("❌ CNES PPP-Wizard is not accessible from your location")
    print("\nAlternatives:")
    print("-"*70)
    print("1. Emlid Corrections:   https://emlid.com/corrections")
    print("2. SwiftNav Skylark:   https://www.swiftnav.com/")
    print("3. GREF (Germany):     https://gref.bkg.bund.de/")
    print()