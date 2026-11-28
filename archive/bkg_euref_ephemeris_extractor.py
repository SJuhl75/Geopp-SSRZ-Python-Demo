#!/usr/bin/env python3
"""
BKG EUREF GNSS Data Downloader & Ephemeris Extractor
Downloads high-resolution RINEX data from BKG EUREF/KARL station via FTP
and extracts navigation/ephemeris information for testing.

Usage:
  python bkg_euref_ephemeris_extractor.py [--day DOY] [--year YEAR] [--hour HOUR]
  
Example (download today's data):
  python bkg_euref_ephemeris_extractor.py
  
Example (download specific Day of Year):
  python bkg_euref_ephemeris_extractor.py --day 017 --year 2026
"""

import gzip
import subprocess
import os
import sys
import argparse
from datetime import datetime, timedelta
import tempfile
import urllib.request
import urllib.error

class BKGEUREFDownloader:
    def __init__(self):
        self.base_url = "https://igs.bkg.bund.de/root_ftp/EUREF/highrate"
        self.output_dir = "bkg_data"
        self.temp_dir = tempfile.mkdtemp()
        
        os.makedirs(self.output_dir, exist_ok=True)
        
    def get_doy(self, date):
        """Calculate Day of Year (1-366)"""
        doy = date.timetuple().tm_yday
        return f"{doy:03d}"
    
    def get_hour_folder(self, hour):
        """Map hour (0-23) to folder letter (a-x)"""
        if hour < 0 or hour > 23:
            raise ValueError("Hour must be 0-23")
        return chr(ord('a') + hour)
    
    def decompress_hatanaka(self, compressed_file):
        """
        Decompress hatanaka-compressed RINEX file using CRX2RNX if available.
        Falls back to treating as regular gzip if CRX2RNX not found.
        """
        try:
            result = subprocess.run(
                ['CRX2RNX', compressed_file],
                capture_output=True,
                timeout=10
            )
            if result.returncode == 0:
                # CRX2RNX creates .rnx file
                rnx_file = compressed_file.replace('.crx', '.rnx').replace('.Z', '')
                if os.path.exists(rnx_file):
                    return rnx_file
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
        
        # Fallback: assume it's gzip (some files may be pre-expanded)
        return compressed_file
    
    def download_rinex(self, year, doy, hour=None):
        """
        Download RINEX data from BKG EUREF for specified Day of Year.
        Structure: /EUREF/highrate/YYYY/DOY/[a-x]/
        By default, downloads last 3 files (45 minutes) from latest hour.
        If hour specified, download just that hour.
        """
        try:
            base_url = f"{self.base_url}/{year}/{doy}"
            
            print(f"[HTTPS] Connecting to {base_url}")
            
            # List directory to find hour folders
            try:
                response = urllib.request.urlopen(base_url, timeout=15)
                html_content = response.read().decode('utf-8', errors='ignore')
            except urllib.error.URLError as e:
                print(f"[ERROR] Failed to access {base_url}: {e}")
                return []
            
            # Parse HTML to find hour directories (a/, b/, c/, ..., x/)
            import re
            dir_pattern = r'href=["\']([a-x]/)["\']'
            hour_dirs = re.findall(dir_pattern, html_content)
            hour_dirs = sorted(set(hour_dirs))  # Remove duplicates and sort
            
            print(f"[HTTPS] Found {len(hour_dirs)} hour directories for DOY {doy}")
            
            # Select hour directory
            if hour is not None:
                hour_folder = self.get_hour_folder(hour)
                selected_hours = [d for d in hour_dirs if hour_folder in d]
                if not selected_hours:
                    print(f"[ERROR] Hour {hour} ({hour_folder}) not found")
                    return []
                hour_dirs = selected_hours
            else:
                # Use latest (last) hour directory
                if hour_dirs:
                    hour_dirs = [hour_dirs[-1]]
                    print(f"[HTTPS] Using latest hour: {hour_dirs[0]}")
            
            if not hour_dirs:
                print("[ERROR] No hour directories found")
                return []
            
            downloaded_files = []
            
            # Download from selected hour directory
            for hour_dir in hour_dirs:
                hour_url = f"{base_url}/{hour_dir}"
                
                try:
                    response = urllib.request.urlopen(hour_url, timeout=15)
                    html_content = response.read().decode('utf-8', errors='ignore')
                except urllib.error.URLError as e:
                    print(f"[HTTPS] Failed to list {hour_dir}: {e}")
                    continue
                
                # Find .gz files in this hour directory
                file_pattern = r'href=["\']([^"\']+\.gz)["\']'
                all_files = re.findall(file_pattern, html_content)
                
                # Filter for KARL00* files only
                files = [f for f in all_files if f.startswith('KARL00')]
                files = sorted(set(files))  # Remove duplicates and sort
                
                print(f"[HTTPS] Found {len(all_files)} files, {len(files)} KARL00* files in {hour_dir}")
                
                # Take last 3 files (45 minutes of 15-minute intervals)
                files_to_download = files[-3:] if len(files) >= 3 else files
                print(f"[HTTPS] Selecting last {len(files_to_download)} KARL00 files (45 minutes)")
                
                for filename in files_to_download:
                    try:
                        file_url = f"{hour_url}{filename}"
                        print(f"[HTTPS] Downloading {hour_dir}{filename}...", end=' ', flush=True)
                        
                        local_file = os.path.join(self.temp_dir, f"{hour_dir.strip('/')}__{filename}")
                        urllib.request.urlretrieve(file_url, local_file)
                        
                        size_kb = os.path.getsize(local_file) / 1024
                        print(f"✓ ({size_kb:.1f} KB)")
                        downloaded_files.append(local_file)
                        
                    except Exception as e:
                        print(f"✗ Failed: {e}")
            
            return downloaded_files
            
        except Exception as e:
            print(f"[ERROR] Connection failed: {e}")
            return []
    
    def decompress_files(self, files):
        """Decompress downloaded files (gzip + hatanaka)"""
        decompressed = []
        
        for file_path in files:
            print(f"[DECOMP] Processing {os.path.basename(file_path)}...", end=' ', flush=True)
            
            try:
                # First gunzip
                if file_path.endswith('.gz'):
                    unzipped = file_path[:-3]
                    with gzip.open(file_path, 'rb') as f_in:
                        with open(unzipped, 'wb') as f_out:
                            f_out.write(f_in.read())
                    os.remove(file_path)
                    file_path = unzipped
                
                # Try to decompress hatanaka .crx files using uncompress command
                if file_path.endswith('.crx'):
                    try:
                        # Try CRX2RNX first
                        result = subprocess.run(
                            ['CRX2RNX', file_path],
                            capture_output=True,
                            timeout=10
                        )
                        if result.returncode == 0:
                            rnx_file = file_path.replace('.crx', '.rnx')
                            if os.path.exists(rnx_file):
                                file_path = rnx_file
                    except (FileNotFoundError, subprocess.TimeoutExpired):
                        # Try GZIP if CRX2RNX not available
                        try:
                            result = subprocess.run(
                                ['gunzip', '-c', file_path],
                                capture_output=True,
                                timeout=10
                            )
                            if result.returncode == 0:
                                rnx_file = file_path.replace('.crx', '.rnx')
                                with open(rnx_file, 'wb') as f:
                                    f.write(result.stdout)
                                os.remove(file_path)
                                file_path = rnx_file
                        except:
                            pass
                
                if os.path.exists(file_path):
                    size_kb = os.path.getsize(file_path) / 1024
                    print(f"✓ ({size_kb:.1f} KB)")
                    decompressed.append(file_path)
                else:
                    print("✗ Decompression failed")
                    
            except Exception as e:
                print(f"✗ Error: {e}")
        
        return decompressed
    
    def extract_nav_records(self, rinex_files):
        """
        Extract PRN/satellite information from RINEX files.
        Parses both headers and observation/navigation records.
        """
        nav_records = {
            'G': set(),  # GPS
            'R': set(),  # GLONASS
            'E': set(),  # Galileo
            'C': set()   # BeiDou
        }
        
        for rinex_file in rinex_files:
            print(f"[NAV] Parsing {os.path.basename(rinex_file)}...")
            
            try:
                with open(rinex_file, 'r', encoding='utf-8', errors='ignore') as f:
                    in_header = True
                    line_count = 0
                    prn_count = 0
                    
                    for line in f:
                        line_count += 1
                        
                        if 'END OF HEADER' in line:
                            in_header = False
                            continue
                        
                        if in_header:
                            # Extract PRNs mentioned in header
                            # Look for "# / TYPES OF OBSERV" or similar
                            continue
                        
                        # Parse observation records
                        # Format: [system][PRN] [time] [data...]
                        if len(line) > 3:
                            try:
                                sys_char = line[0]
                                if sys_char in 'GREC':
                                    # Extract PRN (2-3 characters after system)
                                    prn_str = line[1:3].strip()
                                    if prn_str.isdigit():
                                        prn = int(prn_str)
                                        if 1 <= prn <= 100:  # Reasonable PRN range
                                            nav_records[sys_char].add(prn)
                                            prn_count += 1
                            except (ValueError, IndexError):
                                pass
                    
                    # Print summary
                    print(f"    Lines: {line_count}, PRNs found: {prn_count}")
                    for sys in 'GREC':
                        if nav_records[sys]:
                            prns = sorted(nav_records[sys])
                            print(f"      {sys}: {prns}")
                    
            except Exception as e:
                print(f"    Error reading file: {e}")
        
        # Convert sets to sorted lists for output
        return {sys: sorted(list(prns)) for sys, prns in nav_records.items()}
    
    def write_summary(self, nav_records, output_file="ephemeris_summary.txt"):
        """Write extracted ephemeris data summary to file"""
        output_path = os.path.join(self.output_dir, output_file)
        
        with open(output_path, 'w') as f:
            f.write("BKG EUREF RINEX Data Summary\n")
            f.write("=" * 50 + "\n")
            f.write(f"Generated: {datetime.now().isoformat()}\n")
            f.write(f"Source: BKG EUREF/KARL High-Rate RINEX\n\n")
            
            for system, label in [('G', 'GPS'), ('R', 'GLONASS'), 
                                 ('E', 'Galileo'), ('C', 'BeiDou')]:
                f.write(f"{label}:\n")
                if nav_records[system]:
                    prns = nav_records[system]
                    f.write(f"  PRNs: {', '.join([f'{system}{prn}' for prn in prns])}\n")
                    f.write(f"  Count: {len(prns)}\n")
                else:
                    f.write(f"  No data available\n")
                f.write("\n")
        
        print(f"\n[OUTPUT] Summary written to {output_path}")
        return output_path
    
    def cleanup(self):
        """Remove temporary files"""
        import shutil
        if os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir)
            print(f"[CLEANUP] Removed temp directory: {self.temp_dir}")

def main():
    parser = argparse.ArgumentParser(
        description="Download and extract ephemeris from BKG EUREF GNSS data"
    )
    parser.add_argument('--day', type=str, help='Day of Year (001-366)', 
                       default=None)
    parser.add_argument('--year', type=int, help='Year (default: 2026)', 
                       default=2026)
    parser.add_argument('--hour', type=int, help='Hour (0-23, optional)', 
                       default=None)
    parser.add_argument('--keep-temp', action='store_true', 
                       help='Keep temporary decompressed files')
    
    args = parser.parse_args()
    
    # Calculate DOY if not specified
    if args.day is None:
        today = datetime.now()
        doy = today.strftime('%j')
        year = today.year
        print(f"[MAIN] Using current date: DOY {doy}/{year}")
    else:
        doy = args.day.zfill(3)
        year = args.year
        print(f"[MAIN] Using specified date: DOY {doy}/{year}")
    
    if args.hour is not None:
        print(f"[MAIN] Limiting to hour: {args.hour:02d}:00-{args.hour:02d}:59")
    
    downloader = BKGEUREFDownloader()
    
    try:
        # Download
        print("\n[STEP 1] Downloading files from BKG EUREF...")
        files = downloader.download_rinex(year, doy, args.hour)
        
        if not files:
            print("[ERROR] No files downloaded")
            return 1
        
        # Decompress
        print(f"\n[STEP 2] Decompressing {len(files)} files...")
        decompressed = downloader.decompress_files(files)
        
        if not decompressed:
            print("[ERROR] Decompression failed")
            return 1
        
        # Extract navigation info
        print(f"\n[STEP 3] Extracting ephemeris from {len(decompressed)} files...")
        nav_records = downloader.extract_nav_records(decompressed)
        
        # Write summary
        print(f"\n[STEP 4] Writing summary...")
        downloader.write_summary(nav_records)
        
        # Print results
        print("\n" + "=" * 50)
        print("EPHEMERIS SUMMARY:")
        print("=" * 50)
        
        total_prns = 0
        for system, label in [('G', 'GPS'), ('R', 'GLONASS'), 
                             ('E', 'Galileo'), ('C', 'BeiDou')]:
            if nav_records[system]:
                prns = sorted(nav_records[system].keys())
                print(f"{label}: {len(prns):2d} PRNs - {', '.join([f'{system}{p}' for p in prns][:10])}")
                total_prns += len(prns)
            else:
                print(f"{label}: No data")
        
        print("=" * 50)
        print(f"Total: {total_prns} PRNs available for testing\n")
        
        # Cleanup
        if not args.keep_temp:
            downloader.cleanup()
        else:
            print(f"[INFO] Keeping temporary files in: {downloader.temp_dir}")
        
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
