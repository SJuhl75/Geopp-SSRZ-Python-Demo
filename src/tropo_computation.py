"""
    ---------------------------------------------------------------------------
    Copyright (C) 2020 Francesco Darugna <fd@geopp.de>  Geo++ GmbH,
                       Jannes B. Wübbena <jw@geopp.de>  Geo++ GmbH.
    A list of all the historical SSRZ Python Demonstrator contributors in
    CREDITS.info
    The first author has received funding from the European Union's
    Horizon 2020 research and innovation programme under the
    Marie Sklodowska-Curie Grant Agreement No 722023.
    ---------------------------------------------------------------------------

    This program is free software: you can redistribute it and/or modify
    it under the terms of the GNU Affero General Public License as published
    by the Free Software Foundation, either version 3 of the License, or
    (at your option) any later version.

    This program is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU Affero General Public License for more details.

    You should have received a copy of the GNU Affero General Public License
    along with this program.  If not, see <https://www.gnu.org/licenses/>.
    ---------------------------------------------------------------------------
    ***************************************************************************
    Description:
    the tropospheric ratio w.r.t. the model is computed using the coefficients
    read from the SSRZ messages. The ratio is then multiplied by the
    model (UNB3) and the mapping function (GVMF) to get the slant tropospheric
    delay.
    ***************************************************************************
    Remark:
    concerning the grid troposphere, an inverse distance weighting (IDW)
    method is considered  as simple reference. The user can choose more
    sophisticated methods depending on the application.
"""

from ast import Try
import numpy as np
import tropo_model
import space_time_trafo as trafo
import interp_module as interp


class TropoComputation:
    """ Class to compute tropospheric delay based on the SSR messages.
        UNB3 model, Vienna Global Mapping Functions.

    """

    def __init__(self, epoch, ssr, rec_llh, el, doy, tropo_type, comp,
                 comp_index, md=None, f_dbg=None):
        """
            *******************************************************************
            Class of methods to compute tropospheric influences for a receiver
            location of a specific tropospheric component (e.g., dry).

            Input:
                - epoch      : epoch considered for the computation
                - ssr        : decoded ssr messages
                - rec        : receiver position ellipsoidal coordinates
                               (lat, lon, hgt)
                - cc         : index of the component considered
                - el         : elevation [rad]
                - doy        : day of year
                - tropo_type : type of tropospheric correction
                - comp       : tropospheric component (e.g., dry)
                - comp_index : tropo component index
        """
        if md is not None:
            self.md = md
        else:
            self.md = None
        self.ssr = ssr
        self.rec_llh = rec_llh
        self.cc = comp_index
        self.doy = doy
        # Mapping improvement extension
        if comp == "m":
            self.tropo = self.compute_mapping_improvement(el)
            return
        # compute the UNB3 model with 2 components: dry[0] and wet[1]
        doy = int(doy)
        model = tropo_model.get_model_troposphere(rec_llh, doy, f_dbg)
        self.model_dry_zenith = model[0]
        self.model_wet_zenith = model[1]
        # apply global mapping function
        zd = np.pi/2 - el
        lat_rad = np.deg2rad(self.rec_llh[0])
        lon_rad = np.deg2rad(self.rec_llh[1])
        [gmfh, gmfw] = tropo_model.compute_gmf(doy, lat_rad, lon_rad,
                                               self.rec_llh[2],
                                               zd)
        self.gmfh = gmfh
        self.gmfw = gmfw

        dgb_tp_h = '{:>3s}'.format("key")
        dgb_tp_h += ',{:>8s}'.format("epoch[s]")
        dgb_tp_h += ',{:>12s},{:>12s},{:>12s}'.format(
            "lat[deg]", "lon[deg]", "h[m]")
        dgb_tp_h += ',{:>12s},{:>10s},{:>1s}'.format("el[deg]", "doy", "c")
        dgb_tp_h += ',{:>9s}'.format("ZTDmodel")
        dgb_tp_h += ',{:>9s}'.format("gmf")
        dgb_tp_h += ',{:>9s}'.format("STDmodel")
        dgb_tp_h += ',{:>9s}'.format("scaleFa")
        dgb_tp_h += ',{:>9s}'.format("SSI [m]")

        dgb_tp = '{:3s}'
        dgb_tp += ',{:8.1f}'
        dgb_tp += ',{:12.7f},{:12.7f},{:12.5f}'
        dgb_tp += ',{:12.8f},{:10.5f},{:1s}'
        dgb_tp += ',{:9.5}'
        dgb_tp += ',{:9.5}'
        dgb_tp += ',{:9.5}'
        dgb_tp += ',{:9.5}'
        dgb_tp += ',{:9.5}'

        model_tot_slant = model[0] * gmfh + model[1] * gmfw
        self.model_tot_slant = model_tot_slant
        if tropo_type == 'rt':
            # compute regional tropo effect
            tropo_ratio = self.compute_rt()
        elif tropo_type == 'grt':
            # compute grid regional tropo effect
            tropo_ratio = self.compute_grt()
        elif tropo_type is None:
            return
        self.scale_factor = tropo_ratio
        # compute the value in meters
        if comp == 'd':
            self.tropo = gmfh * model[0] * tropo_ratio
        elif comp == 'w':
            self.tropo = gmfw * model[1] * tropo_ratio
            if f_dbg is not None and tropo_type == "grt":
                print(dgb_tp.format('GRT', epoch,
                                    rec_llh[0], rec_llh[1], rec_llh[2],
                                    np.rad2deg(el), doy, comp,
                                    model[1],
                                    gmfw,
                                    model[1]*gmfw,
                                    tropo_ratio,
                                    self.tropo), file=f_dbg)
        elif comp == "t":
            self.tropo = model_tot_slant * tropo_ratio

    def compute_rt(self):
        """ Method to compute the regional troposphere
        """
        # ground point coordinates
        gpo_llh = self.ssr.gpo_llh
        # compute lat, lon, hgt difference between receiver and ground point
        dlat = np.deg2rad(self.rec_llh[0] - gpo_llh[0])
        dlon = np.deg2rad(self.rec_llh[1] - gpo_llh[1])
        dhgt = self.rec_llh[2] - gpo_llh[2]
        # define horizontal and vertical correlation lengths
        corr_hor = 500e3  # [m]
        corr_ver = 2e3    # [m]
        # scale for the correlation length and the longitude
        # according to the latitude
        dN = dlat * 6378135.0 / corr_hor
        dE = dlon * np.cos(np.deg2rad(gpo_llh[0])) * 6378135.0 / corr_hor
        dh = dhgt / corr_ver
        # load coefficients
        a_coeff = self.ssr.coeff[self.cc]
        # Consider the metadata tag for different coefficient pattern
        if self.ssr.md_tag == 2:
            # ------------------------- Box pattern ---------------------------
            # set max order per lat, lon, hgt
            max_order_lat = self.ssr.max_order_lat
            max_order_lon = self.ssr.max_order_lon
            max_order_hgt = self.ssr.max_order_hgt
            # define the list of ii and jj in the coefficient of
            # the ssrz corrections
            # based on Table 3.6 of the SSRZ document and Figure 3.
            # example: a00      a10      a01      a20      a11      a02
            ll_list = np.array([0, 0, 1, 1, 2, 2])
            mm_list = np.array([0, 1, 0, 1, 0, 1])
            # adjust the lists to the order for latitute and longitude
            ll_list_adj = ll_list[np.where((ll_list <= max_order_lat) &
                                           (mm_list <= max_order_lon))]
            mm_list_adj = mm_list[np.where((ll_list <= max_order_lat) &
                                           (mm_list <= max_order_lon))]
            rt = 0
            nn = 0  # number of parameters
            # initialize chebyshev polynomials
            # Remark: the construction is assuming that max_order_hgt is 1
            for kk in range(max_order_hgt):
                cp_dlat = []
                for ll in range(max_order_lat):
                    cp_dlat.append([])
                    cp_dlon = []
                    for mm in range(max_order_lon):
                        if ((ll + mm <= max_order_lat + max_order_lon) &
                            (nn <= max_order_hgt * max_order_lat *
                             max_order_lon)):
                            cp_dlon.append([])
                            cp_dlat[ll] = self.compute_chebyshev_poly(ll, dN,
                                                                      cp_dlat)
                            cp_dlon[mm] = self.compute_chebyshev_poly(mm, dE,
                                                                      cp_dlon)
                            # find the correct index for the a coefficient
                            ii = np.where(((ll_list_adj == ll) &
                                           (mm_list_adj == mm)))[0][0]
                            a_lm = a_coeff[ii]
                            rt += a_lm * (dh ** kk) * cp_dlat[ll] * cp_dlon[mm]
                            nn += 1
        else:
            # ----------------------- Triangle pattern ------------------------
            max_order_hor = self.ssr.max_hor[self.cc]
            max_order_hgt = self.ssr.max_hgt[self.cc]
            # define the list of ii and jj in the coefficient of
            # the ssrz corrections
            # based on Table 3.6 of the SSRZ document and Figure 3.
            # example: a00      a10      a01      a20      a11      a02
            ll_list = np.array([0, 0, 1, 0, 1, 2, 0, 1, 2, 3])
            mm_list = np.array([0, 1, 0, 2, 1, 0, 3, 2, 1, 0])
            # adjust the lists to the order for latitute and longitude
            ll_list_adj = ll_list[np.where((ll_list <= max_order_hor) &
                                           (mm_list <= max_order_hor))]
            mm_list_adj = mm_list[np.where((ll_list <= max_order_hor) &
                                           (mm_list <= max_order_hor))]
            rt = 0
            nn = 0  # number of parameters
            # initialize chebyshev polynomials
            # Remark: the construction is assuming that max_order_hgt is 1
            for kk in range(max_order_hgt + 1):
                cp_dlat = []
                for ll in range(max_order_hor + 1):
                    cp_dlat.append([])
                    cp_dlon = []
                    for mm in range(max_order_hor + 1 - ll):
                        cp_dlon.append([])
                        cp_dlat[ll] = self.compute_chebyshev_poly(ll, dN,
                                                                  cp_dlat)
                        cp_dlon[mm] = self.compute_chebyshev_poly(mm, dE,
                                                                  cp_dlon)
                        # find the correct index for the a coefficient
                        ii = np.where(((ll_list_adj == ll) &
                                       (mm_list_adj == mm)))[0][0]
                        a_lm = a_coeff[ii]
                        rt += a_lm * (dh ** kk) * cp_dlat[ll] * cp_dlon[mm]
                        nn += 1
        return rt

    def compute_chebyshev_poly(self, ii, x, cheb_poly):
        """ Recursive formulation for Chebyshev polynomials.
        Input:
            ii: index
            x : value
            cheb_poly: polynomial
        Output:
            computed ii value of the polynomial
        """
        if ii == 0:
            t = 1
        elif ii == 1:
            t = x
        elif ii == 2:
            t = 2 * x ** 2 - 1
        else:
            t = 2 * x * cheb_poly[ii-1] - cheb_poly[ii-2]

        return t

    def compute_grt(self):
        """ Method to compute the influence of the gridded troposphere
            for the user location through interpolation based on IDW.
            Be aware that the grid is a ratio relative to the Saastamoinen
            model, therefore independent from the height.
        """
        import sys
        # get gridded troposphere
        data = self.ssr.grid_values[self.cc]
        # get grid llh from metadata - ONLY for the specific grid at cc (component index)
        grid_list = self.ssr.md_grid.grid_blk_list
        lat = []
        lon = []
        hgt = []
        # Extract ONLY the specific grid at cc, not all grids
        chain_blk = grid_list[self.cc].chain_blk
        for jj in range(len(chain_blk)):  # loop over the number of chains in this grid
            lat = np.append(lat, chain_blk[jj].lat)
            lon = np.append(lon, chain_blk[jj].lon)
            hgt = np.append(hgt, chain_blk[jj].hgt)

        # define rerefence for the local coordinates
        lat0 = self.rec_llh[0]
        lon0 = self.rec_llh[1]
        hei0 = self.rec_llh[2]
        # query point for the interpolation
        latq = self.rec_llh[0]
        lonq = self.rec_llh[1]
        heiq = self.rec_llh[2]
        [x0, y0, z0] = trafo.ell2cart(lat0, lon0, hei0)
        # Import DEBUG_COORD_TRACE flag
        try:
            import do_ssrz_demo
            debug_coord_trace = getattr(do_ssrz_demo, 'DEBUG_COORD_TRACE', False)
        except (ImportError, AttributeError):
            debug_coord_trace = False
        if debug_coord_trace:
            print(f"[GRT-COORD-TRACE] Reference point: lat0={lat0:.6f}°, lon0={lon0:.6f}°, h0={hei0:.1f}m", file=sys.stderr, flush=True)
            print(f"[GRT-COORD-TRACE] Reference ECEF: X0={x0:.3f}m, Y0={y0:.3f}m, Z0={z0:.3f}m", file=sys.stderr, flush=True)
        
        E = []
        N = []
        lat_deg = []
        lon_deg = []
        for ii in range(len(lat)):
            lat_pt = np.rad2deg(lat[ii])
            lon_pt = np.rad2deg(lon[ii])
            lat_deg.append(lat_pt)
            lon_deg.append(lon_pt)
            [x, y, z] = trafo.ell2cart(lat_pt, lon_pt, hei0)
            dx = x - x0
            dy = y - y0
            dz = z - z0
            north = (-dx * np.sin(np.deg2rad(lat_pt)) *
                     np.cos(np.deg2rad(lon_pt)) - dy *
                     np.sin(np.deg2rad(lat_pt)) *
                     np.sin(np.deg2rad(lon_pt)) +
                     dz * np.cos(np.deg2rad(lat_pt)))
            east = (-dx * np.sin(np.deg2rad(lon_pt)) +
                    dy * np.cos(np.deg2rad(lon_pt)))
            E = np.append(E, east)
            N = np.append(N, north)
            if ii < 3 and debug_coord_trace:  # Show first 3 conversions for verification
                print(f"[GRT-COORD-TRACE] Grid[{ii}]: lat={lat_pt:.6f}°, lon={lon_pt:.6f}° -> ECEF: X={x:.3f}, Y={y:.3f}, Z={z:.3f} -> dX={dx:.3f}, dY={dy:.3f}, dZ={dz:.3f} -> E={east:.3f}, N={north:.3f}", file=sys.stderr, flush=True)
        # define the query point in the local system
        [xq, yq, zq] = trafo.ell2cart(latq, lonq, heiq)
        dxq = xq - x0
        dyq = yq - y0
        dzq = zq - z0
        northq = (-dxq * np.sin(np.deg2rad(latq)) *
                  np.cos(np.deg2rad(lonq)) - dyq *
                  np.sin(np.deg2rad(latq)) *
                  np.sin(np.deg2rad(lonq)) + dzq *
                  np.cos(np.deg2rad(latq)))
        eastq = (-dxq * np.sin(np.deg2rad(lonq)) +
                 dyq * np.cos(np.deg2rad(lonq)))
        query = np.array([[eastq, northq]])
        # grid creation - MATCH grid points to DATA VALUES (exclude NaN) by proximity
        # Extract all grid points first
        all_E = np.array(E)
        all_N = np.array(N)
        
        # IMPORTANT: Filter out NaN values from data BEFORE matching to grid points
        valid_mask = ~np.isnan(data)
        valid_data = data[valid_mask]
        n_valid_data = len(valid_data)
        n_grid_points = len(all_E)
        
        #print(f"[GRT-INTERP-MATCH] Filtering NaN values: {len(data) - n_valid_data} NaN filtered out, keeping {n_valid_data} valid data values", file=sys.stderr, flush=True)
        #print(f"[GRT-INTERP-MATCH] Matching {n_valid_data} VALID data values to {n_grid_points} grid points by spatial proximity", file=sys.stderr, flush=True)
        
        if n_grid_points < n_valid_data:
            # Not enough grid points for all valid data values - use what we have
            print(f"[GRT-INTERP-MATCH] WARNING: Fewer grid points ({n_grid_points}) than valid data values ({n_valid_data}), using all available", file=sys.stderr, flush=True)
            grid_en = np.array([[all_E[ii], all_N[ii]] for ii in range(n_grid_points)])
            matched_data = valid_data[:n_grid_points]
        elif n_grid_points == n_valid_data:
            # Exact match - use all points in order
            grid_en = np.array([[all_E[ii], all_N[ii]] for ii in range(n_grid_points)])
            matched_data = valid_data
        else:
            # More grid points than valid data values - select nearest points
            # Import CALC_QUERY_POINT flag to determine selection method
            try:
                import do_ssrz_demo
                calc_query_point = getattr(do_ssrz_demo, 'CALC_QUERY_POINT', True)
            except (ImportError, AttributeError):
                calc_query_point = True  # Default to query point selection
            
            if calc_query_point:
                # SELECT BY DISTANCE TO QUERY POINT (user location)
                distances_to_point = np.sqrt((all_E - query[0][0])**2 + (all_N - query[0][1])**2)
                selection_method = "query-point"
            else:
                # SELECT BY DISTANCE TO GRID CENTROID (densest cluster)
                centroid_E = np.nanmean(all_E)
                centroid_N = np.nanmean(all_N)
                distances_to_point = np.sqrt((all_E - centroid_E)**2 + (all_N - centroid_N)**2)
                selection_method = "centroid"
            
            # Select indices of closest n_valid_data grid points
            closest_grid_indices = np.argsort(distances_to_point)[:n_valid_data]
            closest_grid_indices = np.sort(closest_grid_indices)  # Keep original order
            
            # Extract the selected grid points by their indices
            grid_en = np.array([[all_E[idx], all_N[idx]] for idx in closest_grid_indices])
            # Use only the valid data values
            matched_data = valid_data
            print(f"[GRT-INTERP-MATCH] Selected {n_valid_data} closest grid points from {n_grid_points} available by {selection_method} (CALC_QUERY_POINT={calc_query_point}) (grid indices: {closest_grid_indices})", file=sys.stderr, flush=True)
        
        # directions - calculate from matched grid points
        directions = np.array([[grid_en[i][0] - query[0][0],
                                grid_en[i][1] - query[0][1]] for i in range(len(grid_en))])
        distances = []
        for ii in range(len(directions)):
            distances = np.append(distances, np.linalg.norm(directions[ii]))
        # compute 2D interpolation
        # Check if there's any valid data to interpolate
        if len(matched_data) == 0:
            print(f"[GRT-INTERP-DEBUG] grid_idx={grid_idx} sat_idx={sat_idx} | Original data: {len(data)} | Valid data: {len(matched_data)} | SKIPPING INTERPOLATION - no valid data | Query: {query}", file=sys.stderr, flush=True)
            print(f"[GRT-INTERP-DETAIL] Query point: lat={latq:.6f}°, lon={lonq:.6f}° (E, N)=({query[0][0]:.6e}, {query[0][1]:.6e}) m", file=sys.stderr, flush=True)
            return np.nan
        
        values = np.array([[matched_data[ii]] for ii in range(len(matched_data))])
        interpolation = interp.Interpolator2D(grid_en, values)
        
        # DETAILED DEBUG: Show grid points and values (all valid, no NaN)
        print(f"[GRT-INTERP-DETAIL] Query point: lat={latq:.6f}°, lon={lonq:.6f}° (E, N)=({query[0][0]:.6e}, {query[0][1]:.6e}) m", file=sys.stderr, flush=True)
        print(f"[GRT-INTERP-DETAIL] Grid points and corresponding VALID data values (NaN filtered out):", file=sys.stderr, flush=True)
        
        # Calculate distances for all matched points to track min/max
        all_distances = []
        for idx in range(len(grid_en)):
            dist_to_query = np.sqrt((grid_en[idx][0] - query[0][0])**2 + (grid_en[idx][1] - query[0][1])**2)
            all_distances.append(dist_to_query)
            # Find original grid index in all_E/all_N for this matched point
            orig_idx = None
            for orig in range(len(all_E)):
                if np.isclose(all_E[orig], grid_en[idx][0]) and np.isclose(all_N[orig], grid_en[idx][1]):
                    orig_idx = orig
                    break
            #if orig_idx is not None:
            #    print(f"[GRT-INTERP-DETAIL]   [{idx:2d}] grid_orig[{orig_idx:2d}] | lat_deg={lat_deg[orig_idx]:10.6f}° lon_deg={lon_deg[orig_idx]:11.6f}° | E={grid_en[idx][0]:12.6e} N={grid_en[idx][1]:12.6e} | data={matched_data[idx]:10.6f} | dist={dist_to_query:.6e}", file=sys.stderr, flush=True)
            #else:
            #    print(f"[GRT-INTERP-DETAIL]   [{idx:2d}] [orig unknown] | E={grid_en[idx][0]:12.6e} N={grid_en[idx][1]:12.6e} | data={matched_data[idx]:10.6f} | dist={dist_to_query:.6e}", file=sys.stderr, flush=True)
        
        # Summary of selection range with grid coordinate bounds
        if len(all_distances) > 0:
            min_dist = np.min(all_distances)
            max_dist = np.max(all_distances)
            mean_dist = np.mean(all_distances)
            # Calculate grid coordinate bounds from selected points
            selected_lats = []
            selected_lons = []
            for idx in range(len(grid_en)):
                for orig in range(len(all_E)):
                    if np.isclose(all_E[orig], grid_en[idx][0]) and np.isclose(all_N[orig], grid_en[idx][1]):
                        selected_lats.append(lat_deg[orig])
                        selected_lons.append(lon_deg[orig])
                        break
            if selected_lats and selected_lons:
                min_lat, max_lat = np.min(selected_lats), np.max(selected_lats)
                min_lon, max_lon = np.min(selected_lons), np.max(selected_lons)
                grid_id = grid_list[self.cc].id
                print(f"[GRT-INTERP-DETAIL] SELECTION RANGE: grid_id={grid_id} | min_dist={min_dist:.6e} m, max_dist={max_dist:.6e} m, mean_dist={mean_dist:.6e} m, span={max_dist-min_dist:.6e} m | grid_lat={min_lat:.4f}°...{max_lat:.4f}°, grid_lon={min_lon:.4f}°...{max_lon:.4f}°", file=sys.stderr, flush=True)
            else:
                grid_id = grid_list[self.cc].id
                print(f"[GRT-INTERP-DETAIL] SELECTION RANGE: grid_id={grid_id} | min_dist={min_dist:.6e} m, max_dist={max_dist:.6e} m, mean_dist={mean_dist:.6e} m, span={max_dist-min_dist:.6e} m", file=sys.stderr, flush=True)
        # Import DEBUG_IDW from do_ssrz_demo module
        try:
            import do_ssrz_demo
            debug_idw = getattr(do_ssrz_demo, 'DEBUG_IDW', False)
        except (ImportError, AttributeError):
            debug_idw = False
        interpolation.IDW(query, debug=debug_idw)
        tropo_ratio_interp = interpolation.results

        return tropo_ratio_interp

    def compute_mapping_improvement(self, elevation):
        """
            The method computes the mapping improvement for a given elevation.
        """
        try:
            max_order_hor = self.ssr.max_hor[self.cc]
            max_order_hgt = self.ssr.max_hgt[self.cc]
        except AttributeError:
            print("Warning: metadata message is missing. MF set to NaN.")
            mfi = np.nan
            return mfi
        max_el = self.md.md_gr.md_block.reg_tropo.blk[0].cff[self.cc].max_el
        # Transform to rad
        max_el = np.deg2rad(max_el)
        if elevation > max_el:
            mfi = 0.0
        else:
            mfi = 0.0
            coeff = self.ssr.coeff[self.cc]
            # Normalized elevation
            epsilon = (max_el - elevation) / max_el
            # Scaled difference between rover and ground point height
            hgt_gpo = self.md.md_gr.md_block.reg_tropo.blk[0].hgt_gpo
            hgt = self.rec_llh[2]
            dh = (hgt - hgt_gpo) * 1.0e-3
            # define the list of ii and jj in the coefficient of
            # the ssrz corrections
            # based on Table 3.6 of the SSRZ document and Figure 3.
            # example: a00      a10      a01      a20      a11      a02
            p_list = np.array([0, 0, 1, 0, 1, 2, 0, 1, 2, 3])
            q_list = np.array([0, 1, 0, 2, 1, 0, 3, 2, 1, 0])
            for p in range(max_order_hgt + 1):
                for q in range(max_order_hor + 1):
                    # find the correct index for the a coefficient
                    ii = np.where(((p_list == p) &
                                   (q_list == q)))[0][0]
                    mfi += (coeff[ii] * (1.0 - np.cos(epsilon * np.pi / 2.0)) *
                            epsilon ** q * dh ** p)
        return mfi
