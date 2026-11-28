#!/usr/bin/env python3
"""
BKG BRDC Broadcast Ephemeris Downloader & Parser
Downloads the latest broadcast ephemeris (updated every 15 minutes)
from https://igs.bkg.bund.de/root_ftp/NTRIP/BRDC/brdc_last.rnx.Z

This file contains ephemeris from all GNSS systems globally.
"""

import urllib.request
import urllib.error
import subprocess
import os
import sys
import tempfile
from datetime import datetime

class BRDCEphemerisDownloader:
    def __init__(self):
        self.url = "https://igs.bkg.bund.de/root_ftp/NTRIP/BRDC/brdc_last.rnx.Z"
        self.output_dir = "brdc_data"
        self.test_data_dir = "../test_data"  # Location for final RINEX file
        self.temp_dir = tempfile.mkdtemp()
        
        os.makedirs(self.output_dir, exist_ok=True)
        os.makedirs(self.test_data_dir, exist_ok=True)
    
    def download(self):
        """Download the latest BRDC RINEX navigation file"""
        try:
            print(f"[HTTPS] Downloading {self.url}")
            print(f"[HTTPS] This file is updated every 15 minutes globally")
            
            local_file = os.path.join(self.temp_dir, "brdc_last.rnx.Z")
            
            urllib.request.urlretrieve(self.url, local_file)
            
            size_mb = os.path.getsize(local_file) / (1024 * 1024)
            print(f"[HTTPS] ✓ Downloaded ({size_mb:.2f} MB)")
            
            return local_file
            
        except Exception as e:
            print(f"[ERROR] Download failed: {e}")
            return None
    
    def decompress(self, file_path):
        """Decompress .Z file (UNIX compress format) and save to test_data"""
        try:
            print(f"[DECOMP] Decompressing {os.path.basename(file_path)}...", end=' ', flush=True)
            
            # Use uncompress command
            result = subprocess.run(
                ['uncompress', '-c', file_path],
                capture_output=True,
                timeout=30
            )
            
            if result.returncode == 0:
                rnx_file = os.path.join(self.test_data_dir, "brdc_last.rnx")
                with open(rnx_file, 'wb') as f:
                    f.write(result.stdout)
                
                size_mb = os.path.getsize(rnx_file) / (1024 * 1024)
                print(f"✓ ({size_mb:.2f} MB)")
                print(f"[OUTPUT] Saved to {rnx_file}")
                return rnx_file
            else:
                print(f"✗ uncompress failed")
                # Fallback: try with Python gzip (some .Z files may be gzip compressed)
                try:
                    import gzip
                    with gzip.open(file_path, 'rb') as f:
                        data = f.read()
                    rnx_file = os.path.join(self.test_data_dir, "brdc_last.rnx")
                    with open(rnx_file, 'wb') as f:
                        f.write(data)
                    size_mb = os.path.getsize(rnx_file) / (1024 * 1024)
                    print(f"✓ ({size_mb:.2f} MB, via gzip fallback)")
                    print(f"[OUTPUT] Saved to {rnx_file}")
                    return rnx_file
                except:
                    return None
                    
        except Exception as e:
            print(f"✗ Error: {e}")
            return None
    
    def parse_rinex_nav(self, rnx_file):
        """
        Parse RINEX Navigation file and extract PRN/ephemeris records.
        RINEX NAV format:
        - Header ends with "END OF HEADER"
        - Each ephemeris record starts with: [system][prn] [year month day hour min sec] [data...]
        """
        nav_records = {
            'G': set(),  # GPS
            'R': set(),  # GLONASS
            'E': set(),  # Galileo
            'C': set()   # BeiDou
        }
        
        latest_timestamp = None
        earliest_timestamp = None
        
        try:
            print(f"[NAV] Parsing {os.path.basename(rnx_file)}...")
            
            with open(rnx_file, 'r', encoding='utf-8', errors='ignore') as f:
                in_header = True
                ephem_records = 0
                
                for line in f:
                    if 'END OF HEADER' in line:
                        in_header = False
                        continue
                    
                    if in_header:
                        continue
                    
                    # Parse ephemeris records
                    # Format: [system][prn] year month day hour min sec ...
                    if len(line) > 3:
                        try:
                            sys_char = line[0]
                            if sys_char in 'GREC':
                                # Extract PRN (positions 1-2, right-aligned)
                                prn_str = line[1:3].strip()
                                if prn_str.isdigit():
                                    prn = int(prn_str)
                                    if 1 <= prn <= 100:
                                        nav_records[sys_char].add(prn)
                                        ephem_records += 1
                                
                                # Extract timestamp (positions 3-22)
                                # Format: " YYYY MM DD HH MM SS.SSSSS"
                                try:
                                    timestamp_str = line[3:22].strip()
                                    parts = timestamp_str.split()
                                    if len(parts) >= 6:
                                        year = int(parts[0])
                                        month = int(parts[1])
                                        day = int(parts[2])
                                        hour = int(parts[3])
                                        minute = int(parts[4])
                                        second = float(parts[5])
                                        
                                        # Create datetime tuple for comparison
                                        ts = (year, month, day, hour, minute, int(second))
                                        
                                        if latest_timestamp is None or ts > latest_timestamp:
                                            latest_timestamp = ts
                                        if earliest_timestamp is None or ts < earliest_timestamp:
                                            earliest_timestamp = ts
                                except (ValueError, IndexError):
                                    pass
                        except (ValueError, IndexError):
                            pass
            
            print(f"[NAV] Found {ephem_records} ephemeris records")
            
            # Print details
            for sys in 'GREC':
                if nav_records[sys]:
                    prns = sorted(nav_records[sys])
                    sys_name = {'G': 'GPS', 'R': 'GLONASS', 'E': 'Galileo', 'C': 'BeiDou'}[sys]
                    print(f"      {sys_name}: {len(prns)} PRNs - {prns[:10]}{' ...' if len(prns) > 10 else ''}")
            
            # Print timestamps
            if latest_timestamp:
                latest_str = f"{latest_timestamp[0]}-{latest_timestamp[1]:02d}-{latest_timestamp[2]:02d} {latest_timestamp[3]:02d}:{latest_timestamp[4]:02d}:{latest_timestamp[5]:02d} UTC"
                print(f"      Latest: {latest_str}")
            
            if earliest_timestamp:
                earliest_str = f"{earliest_timestamp[0]}-{earliest_timestamp[1]:02d}-{earliest_timestamp[2]:02d} {earliest_timestamp[3]:02d}:{earliest_timestamp[4]:02d}:{earliest_timestamp[5]:02d} UTC"
                print(f"      Earliest: {earliest_str}")
            
            return nav_records, latest_timestamp, earliest_timestamp
            
        except Exception as e:
            print(f"[ERROR] Failed to parse RINEX: {e}")
            return None, None, None
    
    def write_summary(self, nav_records, latest_timestamp=None, earliest_timestamp=None, output_file="brdc_ephemeris_summary.txt"):
        """Write ephemeris summary to file"""
        output_path = os.path.join(self.output_dir, output_file)
        
        with open(output_path, 'w') as f:
            f.write("BKG BRDC Broadcast Ephemeris Summary\n")
            f.write("=" * 60 + "\n")
            f.write(f"Generated: {datetime.now().isoformat()}\n")
            f.write(f"Source: https://igs.bkg.bund.de/root_ftp/NTRIP/BRDC/brdc_last.rnx.Z\n")
            f.write(f"Updated: Every 15 minutes (24-hour sliding window)\n\n")
            
            # Timestamp information
            if latest_timestamp:
                latest_str = f"{latest_timestamp[0]}-{latest_timestamp[1]:02d}-{latest_timestamp[2]:02d} {latest_timestamp[3]:02d}:{latest_timestamp[4]:02d}:{latest_timestamp[5]:02d} UTC"
                f.write(f"Latest Ephemeris: {latest_str}\n")
            
            if earliest_timestamp:
                earliest_str = f"{earliest_timestamp[0]}-{earliest_timestamp[1]:02d}-{earliest_timestamp[2]:02d} {earliest_timestamp[3]:02d}:{earliest_timestamp[4]:02d}:{earliest_timestamp[5]:02d} UTC"
                f.write(f"Earliest Ephemeris: {earliest_str}\n")
            
            f.write("\n")
            
            total_prns = 0
            
            for system, label in [('G', 'GPS'), ('R', 'GLONASS'), 
                                 ('E', 'Galileo'), ('C', 'BeiDou')]:
                f.write(f"{label}:\n")
                if nav_records[system]:
                    prns = sorted(nav_records[system])
                    total_prns += len(prns)
                    f.write(f"  PRNs ({len(prns)}): {', '.join([f'{system}{prn}' for prn in prns])}\n")
                else:
                    f.write(f"  No ephemeris available\n")
                f.write("\n")
            
            f.write("=" * 60 + "\n")
            f.write(f"Total PRNs: {total_prns}\n\n")
            
            f.write("EPHEMERIS VALIDITY REFERENCE:\n")
            f.write("-" * 60 + "\n")
            f.write("GPS:     ~4 hours from issue time\n")
            f.write("GLONASS: ~4 hours from issue time\n")
            f.write("Galileo: ~2.5 hours from issue time\n")
            f.write("BeiDou:  ~3 hours from issue time\n\n")
            
            if latest_timestamp:
                latest_str = f"{latest_timestamp[0]}-{latest_timestamp[1]:02d}-{latest_timestamp[2]:02d} {latest_timestamp[3]:02d}:{latest_timestamp[4]:02d}:{latest_timestamp[5]:02d} UTC"
                f.write(f"Latest ephemeris issue time: {latest_str}\n")
                f.write(f"Expected validity: ~2-4 hours from this timestamp\n")
            
            f.write("=" * 60 + "\n")
        
        print(f"\n[OUTPUT] Summary written to {output_path}")
        return output_path
    
    def cleanup(self):
        """Remove temporary files"""
        import shutil
        if os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir)
            print(f"[CLEANUP] Removed temp directory")

def main():
    downloader = BRDCEphemerisDownloader()
    
    try:
        # Download
        print("[STEP 1] Downloading BRDC broadcast ephemeris...")
        compressed_file = downloader.download()
        
        if not compressed_file:
            print("[ERROR] Download failed")
            return 1
        
        # Decompress
        print(f"\n[STEP 2] Decompressing...")
        rnx_file = downloader.decompress(compressed_file)
        
        if not rnx_file:
            print("[ERROR] Decompression failed")
            return 1
        
        # Parse
        print(f"\n[STEP 3] Parsing RINEX Navigation file...")
        nav_records, latest_ts, earliest_ts = downloader.parse_rinex_nav(rnx_file)
        
        if nav_records is None:
            print("[ERROR] Parsing failed")
            return 1
        
        # Write summary
        print(f"\n[STEP 4] Writing summary...")
        downloader.write_summary(nav_records, latest_ts, earliest_ts)
        
        # Print results
        print("\n" + "=" * 60)
        print("EPHEMERIS SUMMARY:")
        print("=" * 60)
        
        total_prns = 0
        for system, label in [('G', 'GPS'), ('R', 'GLONASS'), 
                             ('E', 'Galileo'), ('C', 'BeiDou')]:
            if nav_records[system]:
                prns = sorted(nav_records[system])
                print(f"{label}: {len(prns):2d} PRNs")
                total_prns += len(prns)
            else:
                print(f"{label}: No data")
        
        print("=" * 60)
        print(f"Total: {total_prns} PRNs available\n")
        print("Ready for testing with ntrip_to_rinex_nav_advanced.py")
        
        # Cleanup
        downloader.cleanup()
        
        return 0
        
    except KeyboardInterrupt:
        print("\n[INTERRUPTED] Cleaning up...")
        downloader.cleanup()
        return 1
    except Exception as e:
        print(f"\n[FATAL] {e}")
        downloader.cleanup()
        return 1

if __name__ == "__main__":
    sys.exit(main())
