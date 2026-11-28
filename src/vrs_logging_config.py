"""
VRS Logging Configuration
Configures Python logging to write VRS debug output to /tmp/VRS.log
"""

import logging
import sys
from datetime import datetime

# Create VRS logger
vrs_logger = None

def configure_vrs_logging(log_file="/tmp/VRS.log"):
    """
    Configure VRS logging to write to a file.
    
    All print(..., file=sys.stderr) statements in VRS code will be redirected
    to the log file and also displayed on stderr.
    """
    global vrs_logger
    
    # Create logger
    vrs_logger = logging.getLogger('VRS')
    vrs_logger.setLevel(logging.DEBUG)
    
    # Remove existing handlers
    vrs_logger.handlers = []
    
    # File handler - writes to /tmp/VRS.log
    try:
        file_handler = logging.FileHandler(log_file, mode='w')
        file_handler.setLevel(logging.DEBUG)
        file_formatter = logging.Formatter(
            '%(asctime)s [%(levelname)s] %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(file_formatter)
        vrs_logger.addHandler(file_handler)
        
        print(f"[VRS-INIT] VRS logging configured to {log_file}", file=sys.stderr, flush=True)
    except Exception as e:
        print(f"[VRS-INIT-ERROR] Failed to configure VRS logging: {e}", file=sys.stderr, flush=True)
    
    return vrs_logger


def get_vrs_logger():
    """Get the VRS logger instance (create if needed)."""
    global vrs_logger
    if vrs_logger is None:
        vrs_logger = configure_vrs_logging()
    return vrs_logger


def log_vrs(message, level='INFO'):
    """Log a VRS message to both file and stderr."""
    logger = get_vrs_logger()
    
    # Also print to stderr for immediate visibility
    print(message, file=sys.stderr, flush=True)
    
    # Log to file
    if logger:
        if level.upper() == 'DEBUG':
            logger.debug(message)
        elif level.upper() == 'INFO':
            logger.info(message)
        elif level.upper() == 'WARNING':
            logger.warning(message)
        elif level.upper() == 'ERROR':
            logger.error(message)
        else:
            logger.info(message)
