"""
Check GEPOS status page for recent incidents and maintenance windows.
https://gepos.sapos.de/status/
"""
import urllib.request
import urllib.error
import re
from datetime import datetime, timedelta
import sys

def check_gepos_status(hours_back=24):
    """
    Check GEPOS status page for recent incidents.
    
    Args:
        hours_back: Check incidents from the last N hours (default 24)
    
    Returns:
        dict with keys: 'status' (str), 'incidents' (list), 'upcoming' (list)
    """
    result = {
        'status': 'UNKNOWN',
        'incidents': [],
        'upcoming': [],
        'error': None
    }
    
    try:
        response = urllib.request.urlopen('https://gepos.sapos.de/status/', timeout=5)
        html = response.read().decode('utf-8')
        
        # Check if service is available
        if 'Instanz ist verfügbar' in html:
            result['status'] = 'AVAILABLE'
        else:
            result['status'] = 'UNKNOWN'
        
        # Parse incidents table
        # Look for patterns like "14.01.2026 13:15 – 14:30 | Unterbrechung Datenströme | Wartungsarbeiten | BEENDET"
        cutoff_time = datetime.now() - timedelta(hours=hours_back)
        
        # Extract table rows with incidents
        # Pattern: DD.MM.YYYY HH:MM – HH:MM | Type | Description | Status
        pattern = r'(\d{1,2}\.\d{1,2}\.[\d\s]{4,5})\s*(?:–|-)\s*(\d{1,2}:\d{2})?.*?\|\s*(.*?)\s*\|\s*(.*?)\s*\|\s*(BEENDET|BEHOBEN|LAUFEND|INFO)'
        
        matches = re.findall(pattern, html)
        now = datetime.now()
        
        for match in matches:
            date_str, time_end, incident_type, description, status = match
            
            # Parse date (handle formats like "14.01.2026" or "01.01.2025 –")
            try:
                # Clean up the date string
                date_str = date_str.strip().replace('\n', '').replace('\r', '')
                date_parts = date_str.split('.')
                
                if len(date_parts) >= 3:
                    day = int(date_parts[0])
                    month = int(date_parts[1])
                    year_str = date_parts[2].strip()
                    year = int(year_str[:4]) if len(year_str) >= 4 else int(year_str)
                    
                    incident_date = datetime(year, month, day)
                    
                    # Check if recent
                    if incident_date >= cutoff_time:
                        incident_info = {
                            'date': incident_date.strftime('%d.%m.%Y'),
                            'type': incident_type.strip(),
                            'description': description.strip(),
                            'status': status.strip()
                        }
                        
                        if status in ['LAUFEND']:
                            result['upcoming'].insert(0, incident_info)
                        else:
                            result['incidents'].append(incident_info)
            except (ValueError, IndexError):
                continue
        
        # Sort by recency
        result['incidents'].sort(key=lambda x: x['date'], reverse=True)
        
    except urllib.error.URLError as e:
        result['error'] = f"Connection error: {e}"
    except urllib.error.HTTPError as e:
        result['error'] = f"HTTP error {e.code}"
    except Exception as e:
        result['error'] = str(e)
    
    return result


def print_gepos_status(hours_back=24):
    """
    Fetch and print GEPOS status information.
    """
    status_info = check_gepos_status(hours_back)
    
    print(f"[GEPOS-STATUS] Service status: {status_info['status']}", file=sys.stderr, flush=True)
    
    if status_info['error']:
        print(f"[GEPOS-STATUS] ⚠ Error checking status: {status_info['error']}", file=sys.stderr, flush=True)
        return
    
    # Print ongoing incidents
    if status_info['upcoming']:
        print(f"[GEPOS-STATUS] ⚠ ONGOING INCIDENTS:", file=sys.stderr, flush=True)
        for incident in status_info['upcoming']:
            print(f"  - {incident['date']}: {incident['type']} - {incident['description']}", 
                  file=sys.stderr, flush=True)
    
    # Print recent incidents
    if status_info['incidents']:
        print(f"[GEPOS-STATUS] ℹ Recent incidents (last {hours_back}h):", file=sys.stderr, flush=True)
        for incident in status_info['incidents'][:5]:  # Show last 5
            print(f"  - {incident['date']}: {incident['type']} ({incident['status']})", 
                  file=sys.stderr, flush=True)
    else:
        print(f"[GEPOS-STATUS] ✓ No recent incidents in the last {hours_back} hours", 
              file=sys.stderr, flush=True)
