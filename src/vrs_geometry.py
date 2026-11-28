"""
Virtual Reference Station (VRS) Geometry Calculator

This module handles:
1. VRS position calculation (triangle centroid around target coordinates)
2. VRS coordinate system management
3. Triangle definition and validation

Target: 49.0589°N, 8.791°E (Mannheim area, Germany - RTKRCV precise position)
Height: 253.8m WGS84 ellipsoidal height
"""

import math
import numpy as np
from typing import Tuple, Dict

# Target reference location (Mannheim, Germany)
TARGET_LAT = 49.0589    # RTKRCV actual position (previously 49 + 4/60 = 49.0667)
TARGET_LON = 8.791      # RTKRCV actual position (previously 8 + 48/60 = 8.8)
TARGET_HEIGHT = 253.8   # RTKRCV actual position (previously 100.0)

# Triangle size around target (approximately 50 km sides for German region)
# Using equilateral triangle centered on target
TRIANGLE_RADIUS = 25000  # meters from center to vertex

# WGS84 constants
WGS84_A = 6378137.0      # Semi-major axis
WGS84_E2 = 0.00669438    # First eccentricity squared
WGS84_E = math.sqrt(WGS84_E2)


def meters_per_degree_lat(lat_deg: float) -> float:
    """
    Calculate meters per degree of latitude at given latitude.
    
    Args:
        lat_deg: Latitude in decimal degrees
        
    Returns:
        Meters per degree of latitude
    """
    lat_rad = math.radians(lat_deg)
    M = WGS84_A * (1 - WGS84_E2) / (1 - WGS84_E2 * math.sin(lat_rad)**2)**(3/2)
    return M / (180 / math.pi)


def meters_per_degree_lon(lat_deg: float) -> float:
    """
    Calculate meters per degree of longitude at given latitude.
    
    Args:
        lat_deg: Latitude in decimal degrees
        
    Returns:
        Meters per degree of longitude
    """
    lat_rad = math.radians(lat_deg)
    N = WGS84_A / math.sqrt(1 - WGS84_E2 * math.sin(lat_rad)**2)
    return (N * math.cos(lat_rad)) / (180 / math.pi)


def create_triangle_vertices(
    center_lat: float,
    center_lon: float,
    radius_meters: float = TRIANGLE_RADIUS,
    rotation_deg: float = 0.0
) -> Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]]:
    """
    Create an equilateral triangle centered at given location.
    
    Args:
        center_lat: Center latitude (decimal degrees)
        center_lon: Center longitude (decimal degrees)
        radius_meters: Distance from center to each vertex (meters)
        rotation_deg: Rotation angle of triangle (degrees, 0 = one vertex north)
        
    Returns:
        Tuple of 3 vertices: ((lat1, lon1), (lat2, lon2), (lat3, lon3))
    """
    m_per_lat = meters_per_degree_lat(center_lat)
    m_per_lon = meters_per_degree_lon(center_lat)
    
    # Three vertices of equilateral triangle (120° apart)
    vertices = []
    for i in range(3):
        angle_deg = rotation_deg + i * 120
        angle_rad = math.radians(angle_deg)
        
        # Offset in meters
        dx = radius_meters * math.sin(angle_rad)
        dy = radius_meters * math.cos(angle_rad)
        
        # Convert to lat/lon
        lat = center_lat + dy / m_per_lat
        lon = center_lon + dx / m_per_lon
        
        vertices.append((lat, lon))
    
    return tuple(vertices)


def triangle_centroid(
    vertices: Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]]
) -> Tuple[float, float]:
    """
    Calculate centroid (geometric center) of a triangle.
    
    Args:
        vertices: Tuple of 3 vertices: ((lat1, lon1), (lat2, lon2), (lat3, lon3))
        
    Returns:
        Centroid coordinates: (lat, lon) in decimal degrees
    """
    lat1, lon1 = vertices[0]
    lat2, lon2 = vertices[1]
    lat3, lon3 = vertices[2]
    
    centroid_lat = (lat1 + lat2 + lat3) / 3.0
    centroid_lon = (lon1 + lon2 + lon3) / 3.0
    
    return (centroid_lat, centroid_lon)


class VRSGeometry:
    """
    Manages VRS geometry and position calculations.
    """
    
    def __init__(
        self,
        target_lat: float = TARGET_LAT,
        target_lon: float = TARGET_LON,
        target_height: float = TARGET_HEIGHT,
        triangle_radius: float = TRIANGLE_RADIUS,
        triangle_rotation: float = 0.0
    ):
        """
        Initialize VRS geometry.
        
        Args:
            target_lat: Target latitude (decimal degrees)
            target_lon: Target longitude (decimal degrees)
            target_height: Target height above ellipsoid (meters)
            triangle_radius: Triangle radius from center to vertex (meters)
            triangle_rotation: Triangle rotation angle (degrees)
        """
        self.target_lat = target_lat
        self.target_lon = target_lon
        self.target_height = target_height
        self.triangle_radius = triangle_radius
        self.triangle_rotation = triangle_rotation
        
        # Calculate triangle vertices
        self.vertices = create_triangle_vertices(
            target_lat,
            target_lon,
            triangle_radius,
            triangle_rotation
        )
        
        # Calculate centroid
        self.vrs_lat, self.vrs_lon = triangle_centroid(self.vertices)
        self.vrs_height = target_height  # Use same height as target
        
    def get_vrs_position(self) -> Tuple[float, float, float]:
        """
        Get VRS position (latitude, longitude, height).
        
        Returns:
            Tuple: (lat_deg, lon_deg, height_m)
        """
        return (self.vrs_lat, self.vrs_lon, self.vrs_height)
    
    def get_vrs_position_dict(self) -> Dict[str, float]:
        """
        Get VRS position as dictionary.
        
        Returns:
            Dictionary with keys: lat, lon, height
        """
        return {
            'lat': self.vrs_lat,
            'lon': self.vrs_lon,
            'height': self.vrs_height
        }
    
    def get_triangle_vertices(self) -> Tuple[Dict, Dict, Dict]:
        """
        Get triangle vertices as dictionaries.
        
        Returns:
            Tuple of 3 dicts with keys: lat, lon
        """
        return tuple(
            {'lat': lat, 'lon': lon}
            for lat, lon in self.vertices
        )
    
    def get_triangle_area_km2(self) -> float:
        """
        Calculate triangle area in km².
        
        Returns:
            Area in square kilometers
        """
        # For equilateral triangle: Area = (sqrt(3)/4) * side²
        # side = radius * sqrt(3) for equilateral triangle inscribed in circle
        side_m = self.triangle_radius * math.sqrt(3)
        area_m2 = (math.sqrt(3) / 4) * (side_m ** 2)
        return area_m2 / 1e6  # Convert to km²
    
    def get_triangle_info(self) -> Dict:
        """
        Get complete triangle information.
        
        Returns:
            Dictionary with triangle details
        """
        return {
            'target': {
                'lat': self.target_lat,
                'lon': self.target_lon,
                'height': self.target_height,
                'location': 'Mannheim area, Germany'
            },
            'vrs': {
                'lat': self.vrs_lat,
                'lon': self.vrs_lon,
                'height': self.vrs_height
            },
            'triangle': {
                'vertices': [
                    {'lat': v[0], 'lon': v[1]} for v in self.vertices
                ],
                'radius_meters': self.triangle_radius,
                'area_km2': self.get_triangle_area_km2(),
                'rotation_deg': self.triangle_rotation
            }
        }
    
    def __str__(self) -> str:
        """String representation of VRS geometry."""
        info = self.get_triangle_info()
        result = f"""
VRS Geometry Information:
========================
Target Location:
  Latitude:  {info['target']['lat']:.6f}° ({info['target']['location']})
  Longitude: {info['target']['lon']:.6f}°
  Height:    {info['target']['height']:.1f} m

Virtual Reference Station (Triangle Centroid):
  Latitude:  {info['vrs']['lat']:.6f}°
  Longitude: {info['vrs']['lon']:.6f}°
  Height:    {info['vrs']['height']:.1f} m

Triangle Configuration:
  Radius (center to vertex): {info['triangle']['radius_meters']:.0f} m
  Rotation angle:            {info['triangle']['rotation_deg']:.1f}°
  Approximate area:          {info['triangle']['area_km2']:.1f} km²
  
Triangle Vertices:
"""
        for i, v in enumerate(info['triangle']['vertices'], 1):
            result += f"  Vertex {i}: ({v['lat']:.6f}°, {v['lon']:.6f}°)\n"
        result += "(Centroid of vertices is the VRS location)\n"
        return result


# Module-level convenience functions
def get_default_vrs_position() -> Tuple[float, float, float]:
    """
    Get the default VRS position (triangle centroid around Mannheim).
    
    Returns:
        Tuple: (lat, lon, height)
    """
    vrs = VRSGeometry()
    return vrs.get_vrs_position()


def print_vrs_info():
    """Print VRS geometry information to stdout."""
    vrs = VRSGeometry()
    print(vrs)


if __name__ == '__main__':
    # Test the VRS geometry calculation
    vrs = VRSGeometry()
    print(vrs)
    
    print("\nVRS Position:")
    lat, lon, height = vrs.get_vrs_position()
    print(f"  Latitude:  {lat:.8f}°")
    print(f"  Longitude: {lon:.8f}°")
    print(f"  Height:    {height:.1f} m")
    
    print("\nTriangle Vertices:")
    for i, (lat, lon) in enumerate(vrs.vertices, 1):
        print(f"  Vertex {i}: {lat:.8f}°, {lon:.8f}°")
    
    print(f"\nTriangle Area: {vrs.get_triangle_area_km2():.2f} km²")
    print(f"Distance from target to VRS: ~0 m (centroid of triangle)")
