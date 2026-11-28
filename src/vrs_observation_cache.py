"""
Thread-safe observation cache for VRS server.

Instead of queueing observations in a buffer (causing staleness),
this cache holds the LATEST observations from each constellation.
NTRIP server queries this cache on-demand to get fresh data.

This decouples generation (always producing fresh data) from transmission
(NTRIP server pulls when ready), eliminating queueing delays.
"""

import threading
from typing import Dict, List, Tuple, Optional
from datetime import datetime, timezone


class ObservationCache:
    """Thread-safe cache of latest observations by constellation."""
    
    def __init__(self):
        """Initialize observation cache."""
        self.lock = threading.RLock()
        
        # Cache structure: {constellation: (gps_week, gps_sow, satellites_list, timestamp)}
        # satellites_list: [(sat_id, elev, azim, cnr), ...]
        self.observations = {
            'GPS': None,
            'GLONASS': None,
            'GALILEO': None,
        }
        
        # RTCM message cache: Pre-synthesized RTCM messages from generator
        # Structure: {constellation: {'mt1001': bytes, 'mt1002': bytes, 'mt1010': bytes, 'mt1012': bytes, 'timestamp': float, 'gps_week': int, 'gps_sow': float}}
        # Avoids re-synthesizing in server loop (was causing multiple calls with different times)
        self.rtcm_messages = {
            'GPS': None,      # {'mt1001': bytes, 'mt1002': bytes, ...}
            'GLONASS': None,  # {'mt1010': bytes, 'mt1012': bytes, ...}
        }
        
        # Metadata
        self.last_update_time = None
        self.update_count = 0
    
    def update_observations(self, constellation: str, gps_week: int, gps_sow: float, 
                           satellites: List[Tuple[int, float, float, Optional[float]]]) -> None:
        """
        Update cache with latest observations for a constellation.
        
        This REPLACES any previous observations for this constellation.
        Latest data always overwrites older data.
        
        Args:
            constellation: 'GPS', 'GLONASS', or 'GALILEO'
            gps_week: GPS week number
            gps_sow: GPS seconds of week
            satellites: List of (sat_id, elevation_deg, azimuth_deg, cnr_dBHz)
        """
        if constellation not in self.observations:
            return
        
        with self.lock:
            self.observations[constellation] = {
                'gps_week': gps_week,
                'gps_sow': gps_sow,
                'satellites': satellites,
                'timestamp': datetime.now(timezone.utc).timestamp(),
            }
            self.last_update_time = datetime.now(timezone.utc).timestamp()
            self.update_count += 1
    
    def update_rtcm_messages(self, constellation: str, gps_week: int, gps_sow: float,
                           mt_messages: Dict[str, bytes]) -> None:
        """
        Cache pre-synthesized RTCM messages from generator.
        
        Server will relay these instead of re-synthesizing, avoiding multiple 
        synthesis calls with different GPS times.
        
        Args:
            constellation: 'GPS' or 'GLONASS'
            gps_week: GPS week number
            gps_sow: GPS seconds of week (CRITICAL: same as observations time)
            mt_messages: Dict of {message_type: bytes}, e.g., {'mt1002': b'...', 'mt1010': b'...'}
        """
        if constellation not in self.rtcm_messages:
            return
        
        with self.lock:
            self.rtcm_messages[constellation] = {
                'gps_week': gps_week,
                'gps_sow': gps_sow,
                'messages': mt_messages,  # {' mt1001': bytes, 'mt1002': bytes, ...}
                'timestamp': datetime.now(timezone.utc).timestamp(),
            }
    
    def get_rtcm_messages(self, constellation: str = None) -> Dict:
        """
        Get cached RTCM messages without re-synthesizing.
        
        Returns:
            Dict with message type keys ('mt1001', 'mt1002', etc.) and bytes values
            Or empty dict if no messages cached
        """
        with self.lock:
            if constellation and constellation in self.rtcm_messages:
                cached = self.rtcm_messages[constellation]
                if cached:
                    return cached.get('messages', {})
            return {}
    
    def get_rtcm_gps_time(self, constellation: str = None) -> Optional[Tuple[int, float]]:
        """Get GPS time associated with cached RTCM messages."""
        with self.lock:
            if constellation and constellation in self.rtcm_messages:
                cached = self.rtcm_messages[constellation]
                if cached:
                    return (cached.get('gps_week'), cached.get('gps_sow'))
            return None

    
    def get_observations(self, constellation: str = None) -> Dict:
        """
        Get current observations from cache.
        
        Args:
            constellation: Specific constellation ('GPS', 'GLONASS', 'GALILEO'),
                         or None to get all constellations
        
        Returns:
            Dict with current observations, or empty dict if none available
        """
        with self.lock:
            if constellation:
                return self.observations.get(constellation) or {}
            else:
                return {
                    k: v for k, v in self.observations.items() 
                    if v is not None
                }
    
    def get_all_observations_merged(self) -> Optional[Tuple[int, float, List]]:
        """
        Get all available observations merged from all constellations.
        Uses GPS time as reference (most recent GPS observation).
        
        IMPORTANT: Always use GPS time as reference, NOT "newest" timestamp.
        If we use "newest updated" (by wall clock), GLONASS observations
        updated 10 sec earlier will appear to have age=10 even though they're
        at the same GPS time. This causes RTKLIB to show "age of differential=10"
        for GLONASS while GPS shows age=0.
        
        Returns:
            (gps_week, gps_sow, merged_satellites_list) or None if no data
        """
        with self.lock:
            available = {
                k: v for k, v in self.observations.items()
                if v is not None
            }
            
            if not available:
                return None
            
            # ALWAYS use GPS time as reference (NOT newest wall-clock update)
            # This ensures all constellations show same GPS time = same age of differential
            gps_obs = available.get('GPS')
            if gps_obs:
                # GPS available - use its time
                gps_week = gps_obs['gps_week']
                gps_sow = gps_obs['gps_sow']
            else:
                # No GPS - fall back to any available constellation
                first_obs = next(iter(available.values()))
                gps_week = first_obs['gps_week']
                gps_sow = first_obs['gps_sow']
            
            # Merge all satellites from all constellations
            merged_sats = []
            for obs in available.values():
                merged_sats.extend(obs['satellites'])
            
            return gps_week, gps_sow, merged_sats
    
    def get_age_ms(self) -> Optional[float]:
        """
        Get age of latest observation in cache (milliseconds).
        
        Returns:
            Age in milliseconds, or None if no observations
        """
        with self.lock:
            if self.last_update_time is None:
                return None
            
            current_time = datetime.now(timezone.utc).timestamp()
            age_seconds = current_time - self.last_update_time
            return age_seconds * 1000
    
    def get_stats(self) -> Dict:
        """Get cache statistics."""
        with self.lock:
            total_sats = 0
            count_by_constellation = {}
            
            for constellation, obs in self.observations.items():
                if obs is not None:
                    sat_count = len(obs['satellites'])
                    count_by_constellation[constellation] = sat_count
                    total_sats += sat_count
            
            return {
                'satellites_by_constellation': count_by_constellation,
                'total_satellites': total_sats,
                'age_ms': self.get_age_ms(),
                'update_count': self.update_count,
                'last_update': self.last_update_time,
            }


# Global cache instance
_observation_cache = None
_cache_lock = threading.Lock()


def get_observation_cache() -> ObservationCache:
    """Get or create the global observation cache."""
    global _observation_cache
    if _observation_cache is None:
        with _cache_lock:
            if _observation_cache is None:
                _observation_cache = ObservationCache()
    return _observation_cache
