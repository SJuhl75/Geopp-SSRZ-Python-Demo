#!/usr/bin/env python3
"""
Unit tests and debugging for consolidated satellite position calculation.

Uses actual RTKLIB cache values as ground truth to identify calculation errors
in the consolidated helper function.
"""

import sys
import math
import numpy as np

sys.path.insert(0, '/home/stefan/DEV/Geopp-SSRZ-Python-Demo/src')

from coordinate_utils import compute_satellite_position_from_gps_ephemeris


# ============================================================================
# ACTUAL RTKLIB CACHE VALUES (from test output)
# ============================================================================

RTKLIB_SATELLITES = {
    'G04': {
        'x_mm': 21.822,  # Megameters
        'y_mm': 3.262,
        'z_mm': 14.942,
        'dt': 0.0,
        'az': 180.9,
        'el': 70.5,
    },
    'G06': {
        'x_mm': None,  # Not in current output
        'y_mm': None,
        'z_mm': None,
        'dt': None,
        'az': 308.6,
        'el': 27.1,
    },
    'G09': {
        'x_mm': None,
        'y_mm': None,
        'z_mm': None,
        'dt': None,
        'az': 211.9,
        'el': 34.2,
    },
}

# ============================================================================
# EPHEMERIS DATA (from debug output)
# ============================================================================

GPS_EPHEMERIS = {
    'G04': {
        'sqrt_a': 5153.6,
        'e': 0.0063845704,
        'm0': 0.4050141703,
        'delta_n': 1.27e-09,
        'omega0': -0.5283369138,
        'i0': 0.3159967805,
        'omega': 0.3837363166,
        'omegadot': -2.55e-09,
        'cuc': 4.05e-06,
        'cus': 6.72e-06,
        'crc': 2.67e+02,
        'crs': 8.02e+01,
        'cic': -1.29e-07,
        'cis': 1.86e-09,
        'idot': 1.15e-10,
        'toe': 345600.0,  # Same as observation time in this test
    },
    'G06': {
        'sqrt_a': 5153.6,
        'e': 0.016954,
        'm0': -0.445808,
        'delta_n': 0.0,
        'omega0': -0.894027,
        'i0': 0.306813,
        'omega': -0.264870,
        'omegadot': -0.000000,
        'cuc': 0.0,
        'cus': 0.0,
        'crc': 0.0,
        'crs': 0.0,
        'cic': 0.0,
        'cis': 0.0,
        'idot': 0.0,
        'toe': 345600.0,
    },
}

# ============================================================================
# OBSERVATION TIME
# ============================================================================

GPS_WEEK = 2404
GPS_SOW = 345600.0  # Seconds of week
EPH_WEEK = 2404


def detailed_kepler_debug(sat_name, eph_dict, gps_time_sec, eph_week, gps_week):
    """
    Detailed step-by-step Kepler calculation with logging.
    This mimics the consolidated helper function but with detailed output.
    """
    print(f"\n{'='*80}")
    print(f"DETAILED DEBUG: {sat_name}")
    print(f"{'='*80}")
    
    # GPS constants
    mu = 3.986004418e14  # m^3/s^2
    omega_e_dot = 7.2921151467e-5  # rad/s
    
    print(f"\nInput Parameters:")
    print(f"  sat_name={sat_name}")
    print(f"  gps_time_sec={gps_time_sec} s (SOW)")
    print(f"  eph_week={eph_week}")
    print(f"  gps_week={gps_week}")
    
    # Extract ephemeris elements
    sqrt_a = eph_dict['sqrt_a']
    e = eph_dict['e']
    m0 = eph_dict['m0']
    delta_n = eph_dict['delta_n']
    omega0 = eph_dict['omega0']
    i0 = eph_dict['i0']
    omega = eph_dict['omega']
    omegadot = eph_dict['omegadot']
    toe = eph_dict['toe']
    
    print(f"\nEphemeris Elements:")
    print(f"  sqrt_a={sqrt_a:.1f} m (semi-major axis sqrt)")
    print(f"  e={e:.10f} (eccentricity)")
    print(f"  m0={m0:.10f} rad (mean anomaly at toe)")
    print(f"  delta_n={delta_n:.2e} rad/s (mean motion correction)")
    print(f"  omega0={omega0:.10f} rad (RAAN at toe)")
    print(f"  i0={i0:.10f} rad (inclination)")
    print(f"  omega={omega:.10f} rad (argument of perigee)")
    print(f"  omegadot={omegadot:.2e} rad/s (RAAN rate)")
    print(f"  toe={toe:.1f} s (time of ephemeris)")
    
    # Compute absolute GPS times
    gps_time_absolute = gps_week * 604800.0 + gps_time_sec
    toe_absolute = eph_week * 604800.0 + toe
    
    print(f"\nGPS Time Calculations:")
    print(f"  gps_time_absolute = {gps_week} * 604800 + {gps_time_sec} = {gps_time_absolute:.0f} s")
    print(f"  toe_absolute = {eph_week} * 604800 + {toe:.0f} = {toe_absolute:.0f} s")
    
    # Week wraparound check
    dt_before_wrap = gps_time_absolute - toe_absolute
    print(f"  dt_before_wrap = {dt_before_wrap:.0f} s")
    
    if dt_before_wrap < -302400:
        toe_absolute -= 604800
        print(f"  -> Week wraparound: toe too far in future, adjusting backwards")
    elif dt_before_wrap > 302400:
        toe_absolute += 604800
        print(f"  -> Week wraparound: toe too far in past, adjusting forwards")
    
    dt = gps_time_absolute - toe_absolute
    print(f"  dt = {dt:.1f} s (time offset from ephemeris transmission)")
    
    if abs(dt) > 7200:
        print(f"  ✗ ERROR: dt > 7200s, ephemeris too old, would return None")
        return None
    
    # Semi-major axis
    a = sqrt_a ** 2
    print(f"\nSemi-Major Axis:")
    print(f"  a = sqrt_a^2 = {sqrt_a}^2 = {a:.1f} m")
    
    # Mean motion
    n0 = math.sqrt(mu / (a**3))
    n = n0 + delta_n
    print(f"\nMean Motion:")
    print(f"  n0 = sqrt(mu/a^3) = sqrt({mu:.3e}/{a**3:.3e}) = {n0:.2e} rad/s")
    print(f"  n = n0 + delta_n = {n0:.2e} + {delta_n:.2e} = {n:.2e} rad/s")
    
    # Mean anomaly at observation time
    M = m0 + n * dt
    M_wrapped = math.fmod(M + 2*math.pi, 2*math.pi)
    print(f"\nMean Anomaly:")
    print(f"  M = m0 + n*dt = {m0:.10f} + {n:.2e}*{dt:.1f} = {M:.10f} rad")
    print(f"  M (wrapped) = {M_wrapped:.10f} rad")
    
    # Solve Kepler's equation
    E = M_wrapped
    print(f"\nKepler Equation Solution (E = M + e*sin(E)):")
    print(f"  Starting with E_0 = {E:.10f} rad")
    
    for iteration in range(10):
        E_new = M_wrapped + e * math.sin(E)
        delta_E = E_new - E
        print(f"  Iteration {iteration}: E = {E_new:.10f}, ΔE = {delta_E:.2e}")
        if abs(delta_E) < 1e-12:
            print(f"  -> Converged after {iteration} iterations")
            break
        E = E_new
    
    E_final = E
    
    # True anomaly
    nu = 2 * math.atan2(
        math.sqrt(1 + e) * math.sin(E_final/2),
        math.sqrt(1 - e) * math.cos(E_final/2)
    )
    print(f"\nTrue Anomaly:")
    print(f"  ν = 2*atan2(sqrt(1+e)*sin(E/2), sqrt(1-e)*cos(E/2))")
    print(f"  ν = {nu:.10f} rad")
    
    # Argument of latitude
    phi = nu + omega
    print(f"\nArgument of Latitude:")
    print(f"  φ = ν + ω = {nu:.10f} + {omega:.10f} = {phi:.10f} rad")
    
    # Perturbation corrections - COMPUTE THESE, don't hardcode to zero!
    cuc = eph_dict.get('cuc', 0)
    cus = eph_dict.get('cus', 0)
    crc = eph_dict.get('crc', 0)
    crs = eph_dict.get('crs', 0)
    cic = eph_dict.get('cic', 0)
    cis = eph_dict.get('cis', 0)
    
    delta_u = cus * math.sin(2*phi) + cuc * math.cos(2*phi)
    delta_r = crs * math.sin(2*phi) + crc * math.cos(2*phi)
    delta_i = cis * math.sin(2*phi) + cic * math.cos(2*phi)
    print(f"\nPerturbation Corrections:")
    print(f"  Δu = cus*sin(2φ) + cuc*cos(2φ) = {cus:.2e}*sin({2*phi:.4f}) + {cuc:.2e}*cos({2*phi:.4f}) = {delta_u:.2e}")
    print(f"  Δr = crs*sin(2φ) + crc*cos(2φ) = {crs:.2e}*sin({2*phi:.4f}) + {crc:.2e}*cos({2*phi:.4f}) = {delta_r:.2e}")
    print(f"  Δi = cis*sin(2φ) + cic*cos(2φ) = {cis:.2e}*sin({2*phi:.4f}) + {cic:.2e}*cos({2*phi:.4f}) = {delta_i:.2e}")
    
    # Corrected values
    u = phi + delta_u
    r = a * (1 - e * math.cos(E_final)) + delta_r
    idot = eph_dict.get('idot', 0)
    i = i0 + delta_i + idot * dt
    print(f"\nCorrected Orbital Elements:")
    print(f"  u = φ + Δu = {phi:.10f} + {delta_u:.2e} = {u:.10f} rad")
    print(f"  r = a*(1 - e*cos(E)) + Δr = {a:.1f}*(1 - {e:.10f}*cos({E_final:.10f})) + {delta_r:.2e} = {r:.1f} m")
    print(f"  i = i0 + Δi + idot*dt = {i0:.10f} + {delta_i:.2e} + {idot:.2e}*{dt:.1f} = {i:.10f} rad")
    
    # RAAN (CRITICAL CALCULATION)
    Omega = omega0 + (omegadot - omega_e_dot) * dt
    print(f"\nRAAn (Omega) - CRITICAL:")
    print(f"  Ω = ω0 + (dω/dt - ω_e)*dt")
    print(f"  Ω = {omega0:.10f} + ({omegadot:.2e} - {omega_e_dot:.2e})*{dt:.1f}")
    print(f"  Ω = {omega0:.10f} + {(omegadot - omega_e_dot)*dt:.10f}")
    print(f"  Ω = {Omega:.10f} rad")
    
    # Orbital plane coordinates
    x_orb = r * math.cos(u)
    y_orb = r * math.sin(u)
    print(f"\nOrbital Plane Coordinates:")
    print(f"  x_orb = r*cos(u) = {r:.1f}*cos({u:.10f}) = {x_orb:.1f} m")
    print(f"  y_orb = r*sin(u) = {r:.1f}*sin({u:.10f}) = {y_orb:.1f} m")
    
    # ECEF coordinates
    cos_Omega = math.cos(Omega)
    sin_Omega = math.sin(Omega)
    cos_i = math.cos(i)
    sin_i = math.sin(i)
    
    sat_x = x_orb * cos_Omega - y_orb * sin_Omega * cos_i
    sat_y = x_orb * sin_Omega + y_orb * cos_Omega * cos_i
    sat_z = y_orb * sin_i
    
    print(f"\nECEF Transformation:")
    print(f"  cos(Ω)={cos_Omega:.10f}, sin(Ω)={sin_Omega:.10f}")
    print(f"  cos(i)={cos_i:.10f}, sin(i)={sin_i:.10f}")
    print(f"  x = x_orb*cos(Ω) - y_orb*sin(Ω)*cos(i)")
    print(f"    = {x_orb:.1f}*{cos_Omega:.10f} - {y_orb:.1f}*{sin_Omega:.10f}*{cos_i:.10f}")
    print(f"    = {sat_x:.1f} m")
    print(f"  y = x_orb*sin(Ω) + y_orb*cos(Ω)*cos(i)")
    print(f"    = {x_orb:.1f}*{sin_Omega:.10f} + {y_orb:.1f}*{cos_Omega:.10f}*{cos_i:.10f}")
    print(f"    = {sat_y:.1f} m")
    print(f"  z = y_orb*sin(i)")
    print(f"    = {y_orb:.1f}*{sin_i:.10f}")
    print(f"    = {sat_z:.1f} m")
    
    return sat_x, sat_y, sat_z


def test_satellite_position(sat_name, gps_week, gps_sow, eph_week):
    """Test a single satellite position computation."""
    
    print(f"\n\n{'#'*80}")
    print(f"# TEST: {sat_name}")
    print(f"{'#'*80}")
    
    eph_dict = GPS_EPHEMERIS.get(sat_name)
    if not eph_dict:
        print(f"No ephemeris data for {sat_name}")
        return
    
    rtklib_data = RTKLIB_SATELLITES.get(sat_name)
    
    # Get detailed debug output
    debug_result = detailed_kepler_debug(sat_name, eph_dict, gps_sow, eph_week, gps_week)
    
    if debug_result is None:
        print("\n✗ Debug calculation returned None")
        return
    
    debug_x, debug_y, debug_z = debug_result
    
    # Call the actual helper function
    print(f"\n{'='*80}")
    print(f"CALLING CONSOLIDATED HELPER FUNCTION")
    print(f"{'='*80}")
    
    result = compute_satellite_position_from_gps_ephemeris(
        eph_dict, gps_sow, eph_week=eph_week, gps_week=gps_week
    )
    
    if result is None:
        print("✗ Helper function returned None")
        return
    
    helper_x, helper_y, helper_z = result
    
    print(f"\nHelper function result:")
    print(f"  x = {helper_x:.1f} m = {helper_x/1e6:.3f} Mm")
    print(f"  y = {helper_y:.1f} m = {helper_y/1e6:.3f} Mm")
    print(f"  z = {helper_z:.1f} m = {helper_z/1e6:.3f} Mm")
    
    print(f"\nDebug calculation result:")
    print(f"  x = {debug_x:.1f} m = {debug_x/1e6:.3f} Mm")
    print(f"  y = {debug_y:.1f} m = {debug_y/1e6:.3f} Mm")
    print(f"  z = {debug_z:.1f} m = {debug_z/1e6:.3f} Mm")
    
    if abs(helper_x - debug_x) < 1 and abs(helper_y - debug_y) < 1 and abs(helper_z - debug_z) < 1:
        print(f"\n✓ Helper function matches debug calculation")
    else:
        print(f"\n✗ MISMATCH between helper and debug!")
        print(f"  ΔX = {helper_x - debug_x:.1f} m")
        print(f"  ΔY = {helper_y - debug_y:.1f} m")
        print(f"  ΔZ = {helper_z - debug_z:.1f} m")
    
    # Compare against RTKLIB
    if rtklib_data and rtklib_data['x_mm'] is not None:
        rtklib_x = rtklib_data['x_mm'] * 1e6
        rtklib_y = rtklib_data['y_mm'] * 1e6
        rtklib_z = rtklib_data['z_mm'] * 1e6
        
        print(f"\n{'='*80}")
        print(f"COMPARISON WITH RTKLIB REFERENCE")
        print(f"{'='*80}")
        
        print(f"\nRTKLIB values:")
        print(f"  x = {rtklib_x:.1f} m = {rtklib_data['x_mm']:.3f} Mm")
        print(f"  y = {rtklib_y:.1f} m = {rtklib_data['y_mm']:.3f} Mm")
        print(f"  z = {rtklib_z:.1f} m = {rtklib_data['z_mm']:.3f} Mm")
        
        dx = helper_x - rtklib_x
        dy = helper_y - rtklib_y
        dz = helper_z - rtklib_z
        
        print(f"\nDifferences (VRS - RTKLIB):")
        print(f"  ΔX = {dx:.1f} m = {dx/1e6:.3f} Mm")
        print(f"  ΔY = {dy:.1f} m = {dy/1e6:.3f} Mm")
        print(f"  ΔZ = {dz:.1f} m = {dz/1e6:.3f} Mm")
        
        distance_error = math.sqrt(dx**2 + dy**2 + dz**2)
        print(f"  Distance error = {distance_error:.1f} m = {distance_error/1e6:.3f} Mm")
        
        if distance_error < 1000:  # < 1 km
            print(f"\n✓ GOOD: Error < 1 km")
        elif distance_error < 10000:  # < 10 km
            print(f"\n⚠ WARNING: Error 1-10 km")
        else:
            print(f"\n✗ BAD: Error > 10 km")


if __name__ == '__main__':
    # Test all satellites with available data
    for sat in ['G04', 'G06']:
        test_satellite_position(sat, GPS_WEEK, GPS_SOW, EPH_WEEK)
    
    print(f"\n\n{'='*80}")
    print("SUMMARY")
    print(f"{'='*80}")
    print("\nCheck above for detailed step-by-step calculations and comparisons.")
