#!/usr/bin/env python3
"""
Satellite Comparison Debugging Tool

Exports satellite elevation/azimuth data from:
1. VRS Observation Generator (OSR-computed positions)
2. RTKLIB receiver (actual observations at rover)

Enables side-by-side comparison to diagnose elevation/azimuth discrepancies.
"""

import csv
import json
import sys
from datetime import datetime
from typing import Dict, List, Tuple, Optional
import threading
import time


class VRSSatelliteDebugger:
    """Export VRS-computed satellite geometry to CSV for debugging."""
    
    def __init__(self, output_dir: str = '.'):
        """
        Initialize VRS satellite debugger.
        
        Args:
            output_dir: Directory to write CSV files
        """
        self.output_dir = output_dir
        self.vrs_satellites = {}  # {epoch_key: [(prn, el, az, cnr, constellation)]}
        self.lock = threading.RLock()
        self.csv_file = None
        self.csv_writer = None
        
        # Open CSV file for continuous writing
        self._init_csv('vrs_satellites_debug.csv')
    
    def _init_csv(self, filename: str):
        """Initialize CSV file for writing satellite data."""
        try:
            filepath = f"{self.output_dir}/{filename}"
            self.csv_file = open(filepath, 'w', newline='', buffering=1)  # Line buffering
            self.csv_writer = csv.writer(self.csv_file)
            
            # Write header
            self.csv_writer.writerow([
                'timestamp',
                'gps_week',
                'gps_sow',
                'constellation',
                'prn',
                'elevation_deg',
                'azimuth_deg',
                'cnr_dbhz',
                'description'
            ])
            self.csv_file.flush()
            print(f"[VRS-DEBUG] Opened CSV: {filepath}", file=sys.stderr, flush=True)
        except Exception as e:
            print(f"[VRS-DEBUG] Failed to open CSV: {e}", file=sys.stderr, flush=True)
    
    def log_satellite_geometry(self, 
                               gps_week: int,
                               gps_sow: float,
                               constellation: str,
                               satellites: List[Tuple]):
        """
        Log satellite geometry from VRS calculation.
        
        Args:
            gps_week: GPS week number
            gps_sow: GPS seconds of week
            constellation: 'GPS', 'GLONASS', 'Galileo', 'BeiDou'
            satellites: List of (prn, elevation_deg, azimuth_deg, cnr) tuples
        """
        if not self.csv_writer or not satellites:
            return
        
        timestamp = datetime.utcnow().isoformat()
        epoch_key = f"{gps_week}_{gps_sow:.1f}"
        
        with self.lock:
            try:
                for prn, el_deg, az_deg, cnr in satellites:
                    self.csv_writer.writerow([
                        timestamp,
                        gps_week,
                        f"{gps_sow:.2f}",
                        constellation,
                        int(prn),
                        f"{el_deg:.2f}",
                        f"{az_deg:.2f}",
                        f"{cnr:.2f}",
                        f"VRS-computed"
                    ])
                
                self.csv_file.flush()
                
                # Store in memory for comparison
                if epoch_key not in self.vrs_satellites:
                    self.vrs_satellites[epoch_key] = []
                
                for prn, el_deg, az_deg, cnr in satellites:
                    self.vrs_satellites[epoch_key].append({
                        'prn': int(prn),
                        'el': el_deg,
                        'az': az_deg,
                        'cnr': cnr,
                        'constellation': constellation,
                        'source': 'VRS'
                    })
            
            except Exception as e:
                print(f"[VRS-DEBUG] Error writing satellite data: {e}", file=sys.stderr, flush=True)
    
    def close(self):
        """Close CSV file."""
        if self.csv_file:
            try:
                self.csv_file.close()
                print(f"[VRS-DEBUG] Closed CSV file", file=sys.stderr, flush=True)
            except:
                pass


class RTKLIBSatelliteDebugger:
    """Extract and export RTKLIB satellite observations to CSV."""
    
    def __init__(self, output_dir: str = '.'):
        """
        Initialize RTKLIB satellite debugger.
        
        Args:
            output_dir: Directory to write CSV files
        """
        self.output_dir = output_dir
        self.rtklib_satellites = {}  # {epoch_key: [(prn, el, az, cnr, constellation)]}
        self.lock = threading.RLock()
        self.csv_file = None
        self.csv_writer = None
        
        # Open CSV file for continuous writing
        self._init_csv('rtklib_satellites_debug.csv')
    
    def _init_csv(self, filename: str):
        """Initialize CSV file for writing satellite data."""
        try:
            filepath = f"{self.output_dir}/{filename}"
            self.csv_file = open(filepath, 'w', newline='', buffering=1)  # Line buffering
            self.csv_writer = csv.writer(self.csv_file)
            
            # Write header
            self.csv_writer.writerow([
                'timestamp',
                'gps_week',
                'gps_sow',
                'constellation',
                'prn',
                'elevation_deg',
                'azimuth_deg',
                'cnr_dbhz',
                'solution_status',
                'description'
            ])
            self.csv_file.flush()
            print(f"[RTKLIB-DEBUG] Opened CSV: {filepath}", file=sys.stderr, flush=True)
        except Exception as e:
            print(f"[RTKLIB-DEBUG] Failed to open CSV: {e}", file=sys.stderr, flush=True)
    
    def log_satellite_observations(self,
                                   gps_week: int,
                                   gps_sow: float,
                                   constellation: str,
                                   satellites: List[Tuple],
                                   solution_status: str = 'unknown'):
        """
        Log satellite observations from RTKLIB.
        
        Args:
            gps_week: GPS week number
            gps_sow: GPS seconds of week
            constellation: 'GPS', 'GLONASS', 'Galileo', 'BeiDou'
            satellites: List of (prn, elevation_deg, azimuth_deg, cnr) tuples
            solution_status: RTKLIB solution status (e.g., 'single', 'float', 'fixed')
        """
        if not self.csv_writer or not satellites:
            return
        
        timestamp = datetime.utcnow().isoformat()
        epoch_key = f"{gps_week}_{gps_sow:.1f}"
        
        with self.lock:
            try:
                for prn, el_deg, az_deg, cnr in satellites:
                    self.csv_writer.writerow([
                        timestamp,
                        gps_week,
                        f"{gps_sow:.2f}",
                        constellation,
                        int(prn),
                        f"{el_deg:.2f}",
                        f"{az_deg:.2f}",
                        f"{cnr:.2f}",
                        solution_status,
                        f"RTKLIB-received"
                    ])
                
                self.csv_file.flush()
                
                # Store in memory for comparison
                if epoch_key not in self.rtklib_satellites:
                    self.rtklib_satellites[epoch_key] = []
                
                for prn, el_deg, az_deg, cnr in satellites:
                    self.rtklib_satellites[epoch_key].append({
                        'prn': int(prn),
                        'el': el_deg,
                        'az': az_deg,
                        'cnr': cnr,
                        'constellation': constellation,
                        'solution_status': solution_status,
                        'source': 'RTKLIB'
                    })
            
            except Exception as e:
                print(f"[RTKLIB-DEBUG] Error writing satellite data: {e}", file=sys.stderr, flush=True)
    
    def close(self):
        """Close CSV file."""
        if self.csv_file:
            try:
                self.csv_file.close()
                print(f"[RTKLIB-DEBUG] Closed CSV file", file=sys.stderr, flush=True)
            except:
                pass


class SatelliteComparison:
    """Compare VRS and RTKLIB satellite data for debugging discrepancies."""
    
    @staticmethod
    def generate_comparison_report(vrs_debugger: VRSSatelliteDebugger,
                                   rtklib_debugger: RTKLIBSatelliteDebugger,
                                   output_file: str = 'satellite_comparison.json'):
        """
        Generate comparison report between VRS and RTKLIB data.
        
        Args:
            vrs_debugger: VRS satellite debugger instance
            rtklib_debugger: RTKLIB satellite debugger instance
            output_file: Path to output JSON comparison report
        """
        report = {
            'timestamp': datetime.utcnow().isoformat(),
            'epochs': []
        }
        
        # Find common epochs
        vrs_epochs = set(vrs_debugger.vrs_satellites.keys())
        rtklib_epochs = set(rtklib_debugger.rtklib_satellites.keys())
        common_epochs = sorted(vrs_epochs & rtklib_epochs)
        
        for epoch_key in common_epochs:
            vrs_sats = vrs_debugger.vrs_satellites[epoch_key]
            rtklib_sats = rtklib_debugger.rtklib_satellites[epoch_key]
            
            # Index by PRN for comparison
            vrs_by_prn = {s['prn']: s for s in vrs_sats}
            rtklib_by_prn = {s['prn']: s for s in rtklib_sats}
            
            epoch_report = {
                'epoch': epoch_key,
                'satellites': []
            }
            
            # Compare satellites present in both datasets
            common_prns = set(vrs_by_prn.keys()) & set(rtklib_by_prn.keys())
            
            for prn in sorted(common_prns):
                vrs_sat = vrs_by_prn[prn]
                rtklib_sat = rtklib_by_prn[prn]
                
                el_diff = vrs_sat['el'] - rtklib_sat['el']
                az_diff = vrs_sat['az'] - rtklib_sat['az']
                
                # Normalize azimuth difference to [-180, 180]
                if az_diff > 180:
                    az_diff -= 360
                elif az_diff < -180:
                    az_diff += 360
                
                sat_comparison = {
                    'prn': prn,
                    'constellation': vrs_sat['constellation'],
                    'vrs': {
                        'elevation': f"{vrs_sat['el']:.2f}",
                        'azimuth': f"{vrs_sat['az']:.2f}",
                        'cnr': f"{vrs_sat['cnr']:.2f}"
                    },
                    'rtklib': {
                        'elevation': f"{rtklib_sat['el']:.2f}",
                        'azimuth': f"{rtklib_sat['az']:.2f}",
                        'cnr': f"{rtklib_sat['cnr']:.2f}"
                    },
                    'difference': {
                        'elevation_deg': f"{el_diff:.2f}",
                        'azimuth_deg': f"{az_diff:.2f}"
                    }
                }
                
                # Flag large discrepancies
                if abs(el_diff) > 5.0 or abs(az_diff) > 10.0:
                    sat_comparison['flag'] = 'LARGE_DISCREPANCY'
                
                epoch_report['satellites'].append(sat_comparison)
            
            # Summary statistics
            if common_prns:
                el_diffs = [abs(vrs_by_prn[p]['el'] - rtklib_by_prn[p]['el']) for p in common_prns]
                az_diffs = [abs(vrs_by_prn[p]['az'] - rtklib_by_prn[p]['az']) for p in common_prns]
                
                # Normalize azimuth differences
                az_diffs_norm = []
                for prn in common_prns:
                    az_diff = vrs_by_prn[prn]['az'] - rtklib_by_prn[prn]['az']
                    if az_diff > 180:
                        az_diff -= 360
                    elif az_diff < -180:
                        az_diff += 360
                    az_diffs_norm.append(abs(az_diff))
                
                epoch_report['summary'] = {
                    'common_satellites': len(common_prns),
                    'vrs_only_satellites': len(set(vrs_by_prn.keys()) - set(rtklib_by_prn.keys())),
                    'rtklib_only_satellites': len(set(rtklib_by_prn.keys()) - set(vrs_by_prn.keys())),
                    'elevation_discrepancy': {
                        'mean_abs_diff_deg': f"{sum(el_diffs)/len(el_diffs):.2f}",
                        'max_diff_deg': f"{max(el_diffs):.2f}",
                        'min_diff_deg': f"{min(el_diffs):.2f}"
                    },
                    'azimuth_discrepancy': {
                        'mean_abs_diff_deg': f"{sum(az_diffs_norm)/len(az_diffs_norm):.2f}",
                        'max_diff_deg': f"{max(az_diffs_norm):.2f}",
                        'min_diff_deg': f"{min(az_diffs_norm):.2f}"
                    }
                }
            
            report['epochs'].append(epoch_report)
        
        # Write report
        try:
            with open(output_file, 'w') as f:
                json.dump(report, f, indent=2)
            print(f"[SAT-COMP] Comparison report written to {output_file}", file=sys.stderr, flush=True)
        except Exception as e:
            print(f"[SAT-COMP] Failed to write comparison report: {e}", file=sys.stderr, flush=True)
        
        return report
    
    @staticmethod
    def print_summary(vrs_debugger: VRSSatelliteDebugger,
                      rtklib_debugger: RTKLIBSatelliteDebugger):
        """Print summary of discrepancies."""
        vrs_epochs = set(vrs_debugger.vrs_satellites.keys())
        rtklib_epochs = set(rtklib_debugger.rtklib_satellites.keys())
        common_epochs = sorted(vrs_epochs & rtklib_epochs)
        
        if not common_epochs:
            print(f"[SAT-COMP] No common epochs found for comparison", file=sys.stderr, flush=True)
            return
        
        print(f"\n[SAT-COMP] ===== SATELLITE COMPARISON SUMMARY =====", file=sys.stderr, flush=True)
        print(f"[SAT-COMP] Common epochs: {len(common_epochs)}", file=sys.stderr, flush=True)
        
        all_el_diffs = []
        all_az_diffs = []
        large_discrepancies = []
        
        for epoch_key in common_epochs[-5:]:  # Last 5 epochs
            vrs_sats = vrs_debugger.vrs_satellites[epoch_key]
            rtklib_sats = rtklib_debugger.rtklib_satellites[epoch_key]
            
            vrs_by_prn = {s['prn']: s for s in vrs_sats}
            rtklib_by_prn = {s['prn']: s for s in rtklib_sats}
            common_prns = set(vrs_by_prn.keys()) & set(rtklib_by_prn.keys())
            
            print(f"\n[SAT-COMP] Epoch {epoch_key}: {len(common_prns)} common satellites", file=sys.stderr, flush=True)
            
            for prn in sorted(common_prns):
                vrs_sat = vrs_by_prn[prn]
                rtklib_sat = rtklib_by_prn[prn]
                
                el_diff = vrs_sat['el'] - rtklib_sat['el']
                az_diff = vrs_sat['az'] - rtklib_sat['az']
                
                # Normalize azimuth
                if az_diff > 180:
                    az_diff -= 360
                elif az_diff < -180:
                    az_diff += 360
                
                all_el_diffs.append(abs(el_diff))
                all_az_diffs.append(abs(az_diff))
                
                flag = ""
                if abs(el_diff) > 5.0 or abs(az_diff) > 10.0:
                    flag = " *** LARGE DISCREPANCY ***"
                    large_discrepancies.append({
                        'epoch': epoch_key,
                        'prn': prn,
                        'el_diff': el_diff,
                        'az_diff': az_diff
                    })
                
                print(f"[SAT-COMP]   PRN {prn:3d}: el_diff={el_diff:+6.2f}° az_diff={az_diff:+7.2f}°{flag}", file=sys.stderr, flush=True)
        
        # Statistics
        if all_el_diffs:
            print(f"\n[SAT-COMP] Overall Statistics:", file=sys.stderr, flush=True)
            print(f"[SAT-COMP]   Elevation discrepancy: mean={sum(all_el_diffs)/len(all_el_diffs):.2f}° max={max(all_el_diffs):.2f}°", file=sys.stderr, flush=True)
            print(f"[SAT-COMP]   Azimuth discrepancy:   mean={sum(all_az_diffs)/len(all_az_diffs):.2f}° max={max(all_az_diffs):.2f}°", file=sys.stderr, flush=True)
        
        if large_discrepancies:
            print(f"\n[SAT-COMP] LARGE DISCREPANCIES DETECTED:", file=sys.stderr, flush=True)
            for disc in large_discrepancies:
                print(f"[SAT-COMP]   Epoch {disc['epoch']}, PRN {disc['prn']:3d}: el={disc['el_diff']:+.2f}° az={disc['az_diff']:+.2f}°", file=sys.stderr, flush=True)
        
        print(f"\n[SAT-COMP] CSV files: vrs_satellites_debug.csv, rtklib_satellites_debug.csv", file=sys.stderr, flush=True)
        print(f"[SAT-COMP] Comparison report: satellite_comparison.json", file=sys.stderr, flush=True)


# Global instances for easy access
_vrs_debugger = None
_rtklib_debugger = None


def get_vrs_satellite_debugger(output_dir: str = '.') -> VRSSatelliteDebugger:
    """Get or create global VRS satellite debugger instance."""
    global _vrs_debugger
    if _vrs_debugger is None:
        _vrs_debugger = VRSSatelliteDebugger(output_dir)
    return _vrs_debugger


def get_rtklib_satellite_debugger(output_dir: str = '.') -> RTKLIBSatelliteDebugger:
    """Get or create global RTKLIB satellite debugger instance."""
    global _rtklib_debugger
    if _rtklib_debugger is None:
        _rtklib_debugger = RTKLIBSatelliteDebugger(output_dir)
    return _rtklib_debugger
