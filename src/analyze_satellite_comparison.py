#!/usr/bin/env python3
"""
Satellite Comparison Analysis Tool

Analyzes CSV files from VRS and RTKLIB satellite debuggers,
providing side-by-side comparison and visualization.

Usage:
  python analyze_satellite_comparison.py --vrs vrs_satellites_debug.csv --rtklib rtklib_satellites_debug.csv
"""

import csv
import sys
import argparse
import json
from pathlib import Path
from typing import Dict, List, Tuple
from collections import defaultdict
from datetime import datetime


class SatelliteComparisonAnalyzer:
    """Analyze satellite data from VRS and RTKLIB CSVs."""
    
    def __init__(self):
        """Initialize analyzer."""
        self.vrs_data = {}      # {epoch_key: {prn: {el, az, cnr, const}}}
        self.rtklib_data = {}   # {epoch_key: {prn: {el, az, cnr, const}}}
    
    def load_vrs_csv(self, filepath: str):
        """Load VRS satellite data from CSV."""
        print(f"[ANALYSIS] Loading VRS data from {filepath}...", file=sys.stderr, flush=True)
        
        try:
            with open(filepath, 'r') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    if not row.get('prn'):
                        continue
                    
                    epoch_key = f"{row['gps_week']}_{float(row['gps_sow']):.1f}"
                    
                    if epoch_key not in self.vrs_data:
                        self.vrs_data[epoch_key] = {}
                    
                    prn = int(row['prn'])
                    self.vrs_data[epoch_key][prn] = {
                        'el': float(row['elevation_deg']),
                        'az': float(row['azimuth_deg']),
                        'cnr': float(row['cnr_dbhz']),
                        'const': row['constellation']
                    }
            
            print(f"[ANALYSIS] Loaded {len(self.vrs_data)} epochs from VRS CSV", file=sys.stderr, flush=True)
        except Exception as e:
            print(f"[ANALYSIS] Error loading VRS CSV: {e}", file=sys.stderr, flush=True)
    
    def load_rtklib_csv(self, filepath: str):
        """Load RTKLIB satellite data from CSV."""
        print(f"[ANALYSIS] Loading RTKLIB data from {filepath}...", file=sys.stderr, flush=True)
        
        try:
            with open(filepath, 'r') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    if not row.get('prn'):
                        continue
                    
                    epoch_key = f"{row['gps_week']}_{float(row['gps_sow']):.1f}"
                    
                    if epoch_key not in self.rtklib_data:
                        self.rtklib_data[epoch_key] = {}
                    
                    prn = int(row['prn'])
                    self.rtklib_data[epoch_key][prn] = {
                        'el': float(row['elevation_deg']),
                        'az': float(row['azimuth_deg']),
                        'cnr': float(row['cnr_dbhz']),
                        'const': row['constellation']
                    }
            
            print(f"[ANALYSIS] Loaded {len(self.rtklib_data)} epochs from RTKLIB CSV", file=sys.stderr, flush=True)
        except Exception as e:
            print(f"[ANALYSIS] Error loading RTKLIB CSV: {e}", file=sys.stderr, flush=True)
    
    def analyze(self) -> Dict:
        """Perform comparison analysis."""
        report = {
            'timestamp': datetime.utcnow().isoformat(),
            'summary': {},
            'epochs': [],
            'satellites': {}
        }
        
        # Find common epochs
        vrs_epochs = set(self.vrs_data.keys())
        rtklib_epochs = set(self.rtklib_data.keys())
        common_epochs = sorted(vrs_epochs & rtklib_epochs)
        
        print(f"[ANALYSIS] Comparing {len(common_epochs)} common epochs...", file=sys.stderr, flush=True)
        
        if not common_epochs:
            print(f"[ANALYSIS] No common epochs found!", file=sys.stderr, flush=True)
            return report
        
        # Aggregated statistics
        all_el_diffs = []
        all_az_diffs = []
        satellite_discrepancies = defaultdict(list)
        
        # Analyze each epoch
        for epoch_key in common_epochs:
            vrs_sats = self.vrs_data[epoch_key]
            rtklib_sats = self.rtklib_data[epoch_key]
            
            common_prns = set(vrs_sats.keys()) & set(rtklib_sats.keys())
            
            epoch_analysis = {
                'epoch': epoch_key,
                'common_satellites': len(common_prns),
                'vrs_only': len(set(vrs_sats.keys()) - set(rtklib_sats.keys())),
                'rtklib_only': len(set(rtklib_sats.keys()) - set(vrs_sats.keys())),
                'satellites': []
            }
            
            # Analyze common satellites
            for prn in sorted(common_prns):
                vrs_sat = vrs_sats[prn]
                rtklib_sat = rtklib_sats[prn]
                
                el_diff = vrs_sat['el'] - rtklib_sat['el']
                az_diff = vrs_sat['az'] - rtklib_sat['az']
                
                # Normalize azimuth difference
                while az_diff > 180:
                    az_diff -= 360
                while az_diff < -180:
                    az_diff += 360
                
                all_el_diffs.append(el_diff)
                all_az_diffs.append(az_diff)
                
                sat_analysis = {
                    'prn': prn,
                    'constellation': vrs_sat['const'],
                    'vrs_el': f"{vrs_sat['el']:.2f}",
                    'rtklib_el': f"{rtklib_sat['el']:.2f}",
                    'el_diff': f"{el_diff:+.2f}",
                    'vrs_az': f"{vrs_sat['az']:.2f}",
                    'rtklib_az': f"{rtklib_sat['az']:.2f}",
                    'az_diff': f"{az_diff:+.2f}",
                    'flag': ''
                }
                
                # Flag large discrepancies
                if abs(el_diff) > 5.0 or abs(az_diff) > 10.0:
                    sat_analysis['flag'] = 'LARGE'
                    satellite_discrepancies[prn].append({
                        'epoch': epoch_key,
                        'el_diff': el_diff,
                        'az_diff': az_diff
                    })
                
                epoch_analysis['satellites'].append(sat_analysis)
            
            report['epochs'].append(epoch_analysis)
        
        # Summary statistics
        if all_el_diffs:
            import statistics
            report['summary'] = {
                'total_epochs': len(common_epochs),
                'total_comparisons': len(all_el_diffs),
                'elevation': {
                    'mean_diff_deg': f"{statistics.mean(all_el_diffs):.3f}",
                    'median_diff_deg': f"{statistics.median(all_el_diffs):.3f}",
                    'stdev_deg': f"{statistics.stdev(all_el_diffs):.3f}" if len(all_el_diffs) > 1 else "N/A",
                    'max_abs_diff_deg': f"{max(abs(d) for d in all_el_diffs):.2f}",
                    'min_abs_diff_deg': f"{min(abs(d) for d in all_el_diffs):.2f}"
                },
                'azimuth': {
                    'mean_diff_deg': f"{statistics.mean(all_az_diffs):.3f}",
                    'median_diff_deg': f"{statistics.median(all_az_diffs):.3f}",
                    'stdev_deg': f"{statistics.stdev(all_az_diffs):.3f}" if len(all_az_diffs) > 1 else "N/A",
                    'max_abs_diff_deg': f"{max(abs(d) for d in all_az_diffs):.2f}",
                    'min_abs_diff_deg': f"{min(abs(d) for d in all_az_diffs):.2f}"
                }
            }
        
        # Satellite-specific analysis
        for prn in sorted(satellite_discrepancies.keys()):
            discrepancies = satellite_discrepancies[prn]
            if discrepancies:
                el_diffs = [d['el_diff'] for d in discrepancies]
                az_diffs = [d['az_diff'] for d in discrepancies]
                
                report['satellites'][f'PRN{prn}'] = {
                    'occurrences': len(discrepancies),
                    'el_diffs': [f"{d:.2f}" for d in el_diffs],
                    'az_diffs': [f"{d:.2f}" for d in az_diffs]
                }
        
        return report
    
    def print_summary(self, report: Dict):
        """Print analysis summary to console."""
        print(f"\n{'='*80}", file=sys.stderr, flush=True)
        print(f"SATELLITE COMPARISON ANALYSIS", file=sys.stderr, flush=True)
        print(f"{'='*80}\n", file=sys.stderr, flush=True)
        
        if report.get('summary'):
            summary = report['summary']
            print(f"Summary Statistics:", file=sys.stderr, flush=True)
            print(f"  Total Epochs: {summary.get('total_epochs', 'N/A')}", file=sys.stderr, flush=True)
            print(f"  Total Comparisons: {summary.get('total_comparisons', 'N/A')}", file=sys.stderr, flush=True)
            print(f"\nElevation Discrepancy:", file=sys.stderr, flush=True)
            for key, val in summary.get('elevation', {}).items():
                print(f"  {key}: {val}", file=sys.stderr, flush=True)
            print(f"\nAzimuth Discrepancy:", file=sys.stderr, flush=True)
            for key, val in summary.get('azimuth', {}).items():
                print(f"  {key}: {val}", file=sys.stderr, flush=True)
        
        # Print large discrepancies
        if report.get('satellites'):
            print(f"\n{'='*80}", file=sys.stderr, flush=True)
            print(f"SATELLITES WITH LARGE DISCREPANCIES:", file=sys.stderr, flush=True)
            print(f"{'='*80}\n", file=sys.stderr, flush=True)
            
            for prn_name, sat_data in sorted(report['satellites'].items()):
                print(f"{prn_name}: {sat_data['occurrences']} occurrences", file=sys.stderr, flush=True)
                el_diffs = [float(d) for d in sat_data['el_diffs']]
                az_diffs = [float(d) for d in sat_data['az_diffs']]
                print(f"  El range: {min(el_diffs):.2f}° to {max(el_diffs):.2f}°", file=sys.stderr, flush=True)
                print(f"  Az range: {min(az_diffs):.2f}° to {max(az_diffs):.2f}°", file=sys.stderr, flush=True)
        
        # Print sample epoch comparison
        if report.get('epochs'):
            print(f"\n{'='*80}", file=sys.stderr, flush=True)
            print(f"SAMPLE EPOCH COMPARISON (Last Epoch):", file=sys.stderr, flush=True)
            print(f"{'='*80}\n", file=sys.stderr, flush=True)
            
            epoch = report['epochs'][-1]
            print(f"Epoch {epoch['epoch']}:", file=sys.stderr, flush=True)
            print(f"  Common satellites: {epoch['common_satellites']}", file=sys.stderr, flush=True)
            print(f"  VRS only: {epoch['vrs_only']}", file=sys.stderr, flush=True)
            print(f"  RTKLIB only: {epoch['rtklib_only']}", file=sys.stderr, flush=True)
            print(f"\n{'PRN':>4} {'Const':>7} {'VRS El':>8} {'RTK El':>8} {'ΔEl':>7} {'VRS Az':>8} {'RTK Az':>8} {'ΔAz':>7} {'Flag':>8}", file=sys.stderr, flush=True)
            print(f"{'-'*80}", file=sys.stderr, flush=True)
            
            for sat in epoch['satellites']:
                print(f"{sat['prn']:>4d} {sat['constellation']:>7} {sat['vrs_el']:>8} {sat['rtklib_el']:>8} {sat['el_diff']:>7} {sat['vrs_az']:>8} {sat['rtklib_az']:>8} {sat['az_diff']:>7} {sat['flag']:>8}", file=sys.stderr, flush=True)


def main():
    """Command-line interface."""
    parser = argparse.ArgumentParser(description='Analyze satellite comparison data')
    # Support both positional and named arguments
    parser.add_argument('vrs', nargs='?', help='VRS CSV file')
    parser.add_argument('rtklib', nargs='?', help='RTKLIB CSV file')
    parser.add_argument('--vrs', dest='vrs_arg', help='VRS CSV file (named argument)')
    parser.add_argument('--rtklib', dest='rtklib_arg', help='RTKLIB CSV file (named argument)')
    parser.add_argument('--output', default='satellite_comparison_analysis.json', help='Output JSON file')
    
    args = parser.parse_args()
    
    # Use positional or named arguments (prefer positional if provided)
    vrs_file = args.vrs or args.vrs_arg
    rtklib_file = args.rtklib or args.rtklib_arg
    
    if not vrs_file or not rtklib_file:
        parser.print_help()
        print(f"\n[ERROR] VRS and RTKLIB CSV files are required", file=sys.stderr)
        sys.exit(1)
    
    # Replace args with corrected values for downstream code
    args.vrs = vrs_file
    args.rtklib = rtklib_file
    
    # Check files exist
    if not Path(args.vrs).exists():
        print(f"[ANALYSIS] Error: VRS file not found: {args.vrs}", file=sys.stderr, flush=True)
        sys.exit(1)
    
    if not Path(args.rtklib).exists():
        print(f"[ANALYSIS] Error: RTKLIB file not found: {args.rtklib}", file=sys.stderr, flush=True)
        sys.exit(1)
    
    # Analyze
    analyzer = SatelliteComparisonAnalyzer()
    analyzer.load_vrs_csv(args.vrs)
    analyzer.load_rtklib_csv(args.rtklib)
    
    report = analyzer.analyze()
    analyzer.print_summary(report)
    
    # Write JSON report
    try:
        with open(args.output, 'w') as f:
            json.dump(report, f, indent=2)
        print(f"\n[ANALYSIS] Report written to {args.output}", file=sys.stderr, flush=True)
    except Exception as e:
        print(f"[ANALYSIS] Error writing report: {e}", file=sys.stderr, flush=True)


if __name__ == '__main__':
    main()
