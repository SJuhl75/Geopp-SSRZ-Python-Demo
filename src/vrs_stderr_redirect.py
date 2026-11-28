"""
VRS Log File Handler
Implements a tee-like output that writes to both stderr and /tmp/VRS.log
"""

import sys
from datetime import datetime


class VRSLogFile:
    """Tee-like file that writes to both stderr and a log file."""
    
    def __init__(self, log_file="/tmp/VRS.log"):
        """Initialize the tee output."""
        self.stderr = sys.stderr
        try:
            self.log_file = open(log_file, 'w', buffering=1)  # Line buffered
            self.is_open = True
        except Exception as e:
            print(f"[VRS-LOG-ERROR] Failed to open {log_file}: {e}", file=sys.stderr, flush=True)
            self.log_file = None
            self.is_open = False
    
    def write(self, message):
        """Write to both stderr and log file."""
        # Always write to stderr
        self.stderr.write(message)
        
        # Also write to log file if it's open
        if self.is_open and self.log_file:
            try:
                self.log_file.write(message)
            except Exception:
                # If write fails, just continue to stderr
                pass
    
    def flush(self):
        """Flush both outputs."""
        self.stderr.flush()
        if self.is_open and self.log_file:
            try:
                self.log_file.flush()
            except Exception:
                pass
    
    def close(self):
        """Close the log file."""
        if self.is_open and self.log_file:
            try:
                self.log_file.close()
                self.is_open = False
            except Exception:
                pass
    
    def __del__(self):
        """Ensure file is closed on deletion."""
        self.close()
    
    def isatty(self):
        """Check if underlying stderr is a TTY."""
        return self.stderr.isatty()


def configure_vrs_stderr(log_file="/tmp/VRS.log"):
    """
    Configure sys.stderr to tee output to both terminal and log file.
    All print(..., file=sys.stderr) calls will now write to both places.
    """
    try:
        vrs_log = VRSLogFile(log_file)
        sys.stderr = vrs_log
        print(f"[VRS-LOG] Redirecting output to {log_file}", file=sys.stderr, flush=True)
        return vrs_log
    except Exception as e:
        print(f"[VRS-LOG-ERROR] Failed to configure stderr redirection: {e}")
        return None
