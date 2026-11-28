"""
Virtual Reference Station (VRS) Correction Interpolator

This module handles interpolation of gridded corrections (ionosphere, troposphere)
from SSRZ ZM003-ZM007 messages to a specific VRS location.

Uses existing interpolation infrastructure:
- pierce_point.py for ionospheric pierce point calculation
- interp_module.py for spatial interpolation
- vrs_geometry.py for VRS position management
"""

import numpy as np
from typing import Dict, List, Tuple, Optional
from datetime import datetime
import logging

# Configure logging
logger = logging.getLogger(__name__)


class VRSCorrectionBuffer:
    """
    Stores and manages gridded corrections for VRS interpolation.
    Buffers latest corrections by type and constellation.
    """
    
    def __init__(self, max_history: int = 3):
        """
        Initialize VRS correction buffer.
        
        Args:
            max_history: Number of epochs to keep in history (for temporal interpolation)
        """
        self.max_history = max_history
        self.corrections = {
            'iono_grid': [],      # ZM003: Gridded ionosphere
            'tropo_grid': [],     # ZM004: Gridded troposphere
            'sat_iono': [],       # ZM005: Satellite-dependent regional iono
            'tropo_regional': [], # ZM007: Regional troposphere
            'vtec': [],           # ZM006: Global VTEC
        }
        self.timestamps = []
        
    def add_gridded_iono(self, grid_data: Dict, timestamp: datetime):
        """
        Add gridded ionosphere correction (ZM003).
        
        Args:
            grid_data: Dictionary with grid points and values
                      Expected keys: 'grid_points' (list of (lat,lon)), 'values' (array)
            timestamp: Time of correction
        """
        self.corrections['iono_grid'].append(grid_data)
        if len(self.corrections['iono_grid']) > self.max_history:
            self.corrections['iono_grid'].pop(0)
        
    def add_gridded_tropo(self, grid_data: Dict, timestamp: datetime):
        """
        Add gridded troposphere correction (ZM004).
        
        Args:
            grid_data: Dictionary with grid points and values
            timestamp: Time of correction
        """
        self.corrections['tropo_grid'].append(grid_data)
        if len(self.corrections['tropo_grid']) > self.max_history:
            self.corrections['tropo_grid'].pop(0)
    
    def add_sat_iono(self, sat_data: Dict, timestamp: datetime):
        """
        Add satellite-dependent regional ionosphere (ZM005).
        
        Args:
            sat_data: Dictionary with satellite corrections
            timestamp: Time of correction
        """
        self.corrections['sat_iono'].append(sat_data)
        if len(self.corrections['sat_iono']) > self.max_history:
            self.corrections['sat_iono'].pop(0)
    
    def get_latest_corrections(self) -> Dict:
        """
        Get most recent corrections of each type.
        
        Returns:
            Dictionary with latest correction of each type (or None if unavailable)
        """
        return {
            'iono_grid': self.corrections['iono_grid'][-1] if self.corrections['iono_grid'] else None,
            'tropo_grid': self.corrections['tropo_grid'][-1] if self.corrections['tropo_grid'] else None,
            'sat_iono': self.corrections['sat_iono'][-1] if self.corrections['sat_iono'] else None,
            'tropo_regional': self.corrections['tropo_regional'][-1] if self.corrections['tropo_regional'] else None,
        }


class VRSCorrectionInterpolator:
    """
    Interpolates gridded corrections to a specific VRS location.
    """
    
    def __init__(self, vrs_lat: float, vrs_lon: float, vrs_height: float):
        """
        Initialize interpolator for VRS location.
        
        Args:
            vrs_lat: VRS latitude (decimal degrees)
            vrs_lon: VRS longitude (decimal degrees)
            vrs_height: VRS height above ellipsoid (meters)
        """
        self.vrs_lat = vrs_lat
        self.vrs_lon = vrs_lon
        self.vrs_height = vrs_height
        self.buffer = VRSCorrectionBuffer()
        
    def interpolate_gridded_value(
        self,
        grid_points: List[Tuple[float, float]],
        grid_values: np.ndarray,
        target_lat: float,
        target_lon: float,
        method: str = 'linear'
    ) -> Optional[float]:
        """
        Interpolate value from grid to target location.
        
        Uses inverse-distance-weighting (IDW) or linear interpolation.
        
        Args:
            grid_points: List of (lat, lon) grid point coordinates
            grid_values: Array of values at grid points
            target_lat: Target latitude (decimal degrees)
            target_lon: Target longitude (decimal degrees)
            method: Interpolation method ('idw', 'linear', 'nearest')
            
        Returns:
            Interpolated value at target location, or None if no valid data
        """
        if not grid_points or len(grid_values) == 0:
            return None
        
        # Convert to numpy arrays for calculation
        grid_points = np.array(grid_points)
        grid_values = np.array(grid_values).flatten()
        
        if len(grid_points) == 0:
            return None
        
        # Calculate distances to all grid points
        distances = np.sqrt(
            (grid_points[:, 0] - target_lat)**2 +
            (grid_points[:, 1] - target_lon)**2
        )
        
        # Check for exact match
        min_dist = np.min(distances)
        if min_dist < 1e-6:  # Within ~0.1 meters
            idx = np.argmin(distances)
            return float(grid_values[idx])
        
        if method == 'nearest':
            idx = np.argmin(distances)
            return float(grid_values[idx])
        
        elif method == 'idw':
            # Inverse Distance Weighting
            # Weight inversely proportional to distance
            weights = 1.0 / distances
            weights /= np.sum(weights)  # Normalize
            interpolated = np.sum(grid_values * weights)
            return float(interpolated)
        
        elif method == 'linear':
            # Simple linear interpolation using closest 3-4 points
            n_neighbors = min(4, len(grid_points))
            closest_indices = np.argsort(distances)[:n_neighbors]
            closest_distances = distances[closest_indices]
            closest_values = grid_values[closest_indices]
            
            # IDW for simple linear case
            if np.any(closest_distances < 1e-6):
                return float(closest_values[0])
            
            weights = 1.0 / closest_distances
            weights /= np.sum(weights)
            interpolated = np.sum(closest_values * weights)
            return float(interpolated)
        
        return None
    
    def get_vrs_iono_correction(
        self,
        elevation_deg: float = 45.0,
        azimuth_deg: float = 0.0
    ) -> Optional[float]:
        """
        Get ionospheric correction at VRS location.
        
        Args:
            elevation_deg: Satellite elevation angle (degrees)
            azimuth_deg: Satellite azimuth angle (degrees)
            
        Returns:
            Ionospheric correction in meters, or None if unavailable
        """
        corrections = self.buffer.get_latest_corrections()
        
        if corrections['iono_grid'] is None:
            logger.debug("No gridded ionosphere correction available")
            return None
        
        grid_data = corrections['iono_grid']
        
        # Extract grid points and values
        if 'grid_points' not in grid_data or 'values' not in grid_data:
            logger.warning("Malformed gridded iono data")
            return None
        
        # Interpolate to VRS location
        iono_delay = self.interpolate_gridded_value(
            grid_data['grid_points'],
            grid_data['values'],
            self.vrs_lat,
            self.vrs_lon,
            method='idw'
        )
        
        if iono_delay is not None:
            # Mapping function to account for elevation angle
            # Simple: slant_delay = vertical_delay / cos(zenith_angle)
            zenith_angle = 90.0 - elevation_deg
            zenith_rad = np.radians(zenith_angle)
            if zenith_angle < 85:  # Avoid singularity near horizon
                slant_delay = iono_delay / np.cos(zenith_rad)
                return slant_delay
        
        return iono_delay
    
    def get_vrs_tropo_correction(
        self,
        elevation_deg: float = 45.0
    ) -> Optional[float]:
        """
        Get tropospheric correction at VRS location.
        
        Args:
            elevation_deg: Satellite elevation angle (degrees)
            
        Returns:
            Tropospheric correction in meters, or None if unavailable
        """
        corrections = self.buffer.get_latest_corrections()
        
        if corrections['tropo_grid'] is None:
            logger.debug("No gridded troposphere correction available")
            return None
        
        grid_data = corrections['tropo_grid']
        
        if 'grid_points' not in grid_data or 'values' not in grid_data:
            logger.warning("Malformed gridded tropo data")
            return None
        
        # Interpolate to VRS location
        tropo_delay = self.interpolate_gridded_value(
            grid_data['grid_points'],
            grid_data['values'],
            self.vrs_lat,
            self.vrs_lon,
            method='idw'
        )
        
        if tropo_delay is not None:
            # Mapping function for troposphere
            zenith_angle = 90.0 - elevation_deg
            zenith_rad = np.radians(zenith_angle)
            if zenith_angle < 85:
                slant_delay = tropo_delay / np.cos(zenith_rad)
                return slant_delay
        
        return tropo_delay
    
    def get_vrs_combined_correction(
        self,
        elevation_deg: float = 45.0,
        azimuth_deg: float = 0.0
    ) -> Dict[str, Optional[float]]:
        """
        Get combined ionosphere + troposphere corrections at VRS.
        
        Args:
            elevation_deg: Satellite elevation angle (degrees)
            azimuth_deg: Satellite azimuth angle (degrees)
            
        Returns:
            Dictionary with 'iono', 'tropo', 'combined' corrections in meters
        """
        iono = self.get_vrs_iono_correction(elevation_deg, azimuth_deg)
        tropo = self.get_vrs_tropo_correction(elevation_deg)
        
        combined = None
        if iono is not None and tropo is not None:
            combined = iono + tropo
        elif iono is not None:
            combined = iono
        elif tropo is not None:
            combined = tropo
        
        return {
            'iono': iono,
            'tropo': tropo,
            'combined': combined,
            'elevation': elevation_deg,
            'azimuth': azimuth_deg
        }
    
    def update_from_ssrz_message(self, msg_type: int, msg_content: Dict, timestamp: datetime):
        """
        Update correction buffer from SSRZ message.
        
        Args:
            msg_type: SSRZ message type (e.g., 4090)
            msg_content: Decoded message content (varies by subtype)
            timestamp: Time of message
        """
        # Extract grid data from message if available
        # This will be called by main processing loop after SSRZ decoder
        
        # Placeholder - actual implementation depends on SSRZ message structure
        logger.debug(f"Updated corrections from SSRZ message type {msg_type}")


class VRSCorrectionProvider:
    """
    High-level interface for VRS correction provision.
    Manages interpolator and provides corrections for synthetic observations.
    """
    
    def __init__(self, vrs_lat: float, vrs_lon: float, vrs_height: float):
        """
        Initialize VRS correction provider.
        
        Args:
            vrs_lat: VRS latitude (decimal degrees)
            vrs_lon: VRS longitude (decimal degrees)
            vrs_height: VRS height above ellipsoid (meters)
        """
        self.vrs_lat = vrs_lat
        self.vrs_lon = vrs_lon
        self.vrs_height = vrs_height
        self.vrs_alt = vrs_height  # Alias for observation module compatibility
        self.interpolator = VRSCorrectionInterpolator(vrs_lat, vrs_lon, vrs_height)
        self.last_update = None
        self._vrs_ecef = None  # Cached ECEF coordinates
        
    @property
    def vrs_ecef(self) -> np.ndarray:
        """Get VRS position in ECEF coordinates"""
        if self._vrs_ecef is None:
            self._vrs_ecef = self._llh_to_ecef(self.vrs_lat, self.vrs_lon, self.vrs_height)
        return self._vrs_ecef
    
    @staticmethod
    def _llh_to_ecef(lat: float, lon: float, alt: float) -> np.ndarray:
        """Convert WGS84 lat/lon/alt to ECEF coordinates"""
        WGS84_A = 6378137.0
        WGS84_E2 = 6.69437999014e-3
        
        lat_rad = np.radians(lat)
        lon_rad = np.radians(lon)
        
        N = WGS84_A / np.sqrt(1 - WGS84_E2 * np.sin(lat_rad)**2)
        
        x = (N + alt) * np.cos(lat_rad) * np.cos(lon_rad)
        y = (N + alt) * np.cos(lat_rad) * np.sin(lon_rad)
        z = (N * (1 - WGS84_E2) + alt) * np.sin(lat_rad)
        
        return np.array([x, y, z])
    
    @staticmethod
    def _ecef_to_llh(ecef: np.ndarray) -> Tuple[float, float, float]:
        """Convert ECEF to lat/lon/alt"""
        WGS84_A = 6378137.0
        WGS84_E2 = 6.69437999014e-3
        
        x, y, z = ecef
        lon_rad = np.arctan2(y, x)
        p = np.sqrt(x**2 + y**2)
        lat_rad = np.arctan2(z, p * (1 - WGS84_E2))
        N = WGS84_A / np.sqrt(1 - WGS84_E2 * np.sin(lat_rad)**2)
        alt = p / np.cos(lat_rad) - N
        
        return np.degrees(lat_rad), np.degrees(lon_rad), alt
        
    def get_correction_for_satellite(
        self,
        sat_id: int,
        elevation_deg: float,
        azimuth_deg: float
    ) -> Dict[str, Optional[float]]:
        """
        Get correction for a specific satellite at VRS.
        
        Args:
            sat_id: Satellite ID/PRN
            elevation_deg: Satellite elevation angle (degrees)
            azimuth_deg: Satellite azimuth angle (degrees)
            
        Returns:
            Dictionary with corrections and metadata
        """
        correction = self.interpolator.get_vrs_combined_correction(
            elevation_deg,
            azimuth_deg
        )
        
        correction['sat_id'] = sat_id
        correction['timestamp'] = self.last_update
        
        return correction
    
    def update_corrections(self, msg_type: int, msg_content: Dict, timestamp: datetime):
        """
        Update internal correction buffers.
        
        Args:
            msg_type: Message type identifier
            msg_content: Message content
            timestamp: Message timestamp
        """
        self.interpolator.update_from_ssrz_message(msg_type, msg_content, timestamp)
        self.last_update = timestamp


if __name__ == '__main__':
    # Test interpolator
    from vrs_geometry import get_default_vrs_position
    
    logging.basicConfig(level=logging.DEBUG)
    
    # Get default VRS position
    vrs_lat, vrs_lon, vrs_height = get_default_vrs_position()
    print(f"VRS Position: {vrs_lat:.6f}°, {vrs_lon:.6f}°, {vrs_height:.1f}m")
    
    # Create interpolator
    interpolator = VRSCorrectionInterpolator(vrs_lat, vrs_lon, vrs_height)
    print(f"Interpolator created for VRS at {vrs_lat:.6f}°, {vrs_lon:.6f}°")
    
    # Create provider
    provider = VRSCorrectionProvider(vrs_lat, vrs_lon, vrs_height)
    print(f"Correction provider initialized")
    
    # Example correction request (will be None until corrections are loaded)
    test_correction = provider.get_correction_for_satellite(
        sat_id=1,
        elevation_deg=45.0,
        azimuth_deg=180.0
    )
    print(f"\nTest correction request:")
    print(f"  Satellite: {test_correction['sat_id']}")
    print(f"  Elevation: {test_correction['elevation']}°")
    print(f"  Azimuth: {test_correction['azimuth']}°")
    print(f"  Iono correction: {test_correction['iono']}")
    print(f"  Tropo correction: {test_correction['tropo']}")
    print(f"  Combined: {test_correction['combined']}")
