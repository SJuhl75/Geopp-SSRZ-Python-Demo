#!/usr/bin/env python3
"""
VRS Log Analyzer - View and analyze /tmp/VRS.log
"""

import sys
import os
from datetime import datetime


def show_log_stats():
    """Show statistics about the VRS log file."""
    log_file = "/tmp/VRS.log"
    
    if not os.path.exists(log_file):
        print(f"Log file not found: {log_file}")
        return
    
    try:
        with open(log_file, 'r') as f:
            lines = f.readlines()
        
        # Count message types
        message_types = {}
        for line in lines:
            if '[' in line:
                start = line.find('[')
                end = line.find(']', start)
                if start >= 0 and end > start:
                    msg_type = line[start+1:end]
                    message_types[msg_type] = message_types.get(msg_type, 0) + 1
        
        # Stats
        file_size = os.path.getsize(log_file)
        
        print("=" * 80)
        print("VRS LOG FILE STATISTICS")
        print("=" * 80)
        print(f"Log file: {log_file}")
        print(f"File size: {file_size:,} bytes ({file_size/1024:.1f} KB)")
        print(f"Total lines: {len(lines):,}")
        print()
        
        if message_types:
            print("Message Type Counts:")
            print("-" * 80)
            for msg_type in sorted(message_types.keys(), key=lambda x: -message_types[x]):
                count = message_types[msg_type]
                pct = (count / len(lines)) * 100
                print(f"  {msg_type:30s}: {count:6,d} messages ({pct:5.1f}%)")
        
        print()
        print("First 5 messages:")
        print("-" * 80)
        for line in lines[:5]:
            print(f"  {line.rstrip()}")
        
        print()
        print("Last 5 messages:")
        print("-" * 80)
        for line in lines[-5:]:
            print(f"  {line.rstrip()}")
        
    except Exception as e:
        print(f"Error reading log file: {e}")


def show_filtered_log(filter_str):
    """Show lines matching a filter string."""
    log_file = "/tmp/VRS.log"
    
    if not os.path.exists(log_file):
        print(f"Log file not found: {log_file}")
        return
    
    try:
        with open(log_file, 'r') as f:
            lines = f.readlines()
        
        matches = [line.rstrip() for line in lines if filter_str.upper() in line.upper()]
        
        print(f"Messages matching '{filter_str}': {len(matches)}")
        print("=" * 80)
        for line in matches[:50]:  # Show first 50
            print(line)
        
        if len(matches) > 50:
            print(f"... and {len(matches) - 50} more messages")
    
    except Exception as e:
        print(f"Error reading log file: {e}")


def main():
    """Main entry point."""
    if len(sys.argv) > 1:
        filter_str = " ".join(sys.argv[1:])
        show_filtered_log(filter_str)
    else:
        show_log_stats()


if __name__ == "__main__":
    main()
