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
"""
import math
import numpy as np
from numpy import linalg as LA
import sys
import space_time_trafo as trafo
import interp_module as interp
import pierce_point as pp
import pierce_point_origin as ppo


class IonoComputation:
    def __init__(self, ssr, epoch, state, rec, system, prn, f1,
                 iono_type, week=None, ephemeris=None, md=None,
                 el_ellips=None, gsi_ppo=None, rsi_ppo=None):
        """
        Class with methods to compute ionospheric influence on a receiver
        location for a particular satellite and for a specific frequency.
        ***********************************************************************
        Description:
        the class IonoComputation includes methods to compute the STEC
        for a satellite + frequency for a specific receiver location.
        It takes in input the ssrz ionospheric message.
        Depending on the iono type, different functional models
        are considered (either spherical harmonics or chebyshev).
        The satellite and receiver positions are passed to the PiercePoint class,
        which computes pierce point parameters, but for the gridded iono.
        The gridded iono (iono type 'gri') is interpolated using a IDW method
        using the 'interp_module' module.
        Input:
            - epoch     : epoch considered for the computation
            - state     : satellite state vector
            - rec       : receiver position
            - system    : GNSS system involved
            - ID        : ID of the satellite considered
            - f1        : frequency considered
            - iono_type : ionosphere type (e.g. 'gvi' or 'rsi')
            - week      : GPS week
            - ephemeris : set of ephemeris from navigation data
            - md        : metadata
            - el_ellips : elippsoidal elevation
            - gsi_ppo   : global satellite-dependent PPO

        """
        print(f"[IONO-INIT-DEBUG] Initializing IonoComputation for {prn} | iono_type={iono_type} | f1={f1/1e6:.3f} MHz", file=sys.stderr, flush=True)
        
        if md is None:
            self.md = None
        else:
            self.md = md
        self.system = system
        self.prn = prn
        self.ssr = ssr
        self.ephemeris = ephemeris
        self.epoch = epoch
        self.sv_xyz = state[0:3]
        self.rec_xyz = rec['cartesian']
        self.rec_llh = rec['ellipsoidal']
        self.re = trafo.Constants().re
        self.omega_e = trafo.Constants().omega_e     # [rad/s]
        self.system = system
        self.gsi_ppo = gsi_ppo
        self.rsi_ppo = rsi_ppo
        self.layers = 1       # Currently, hard-coded value
        self.stec_corr_f1 = 0
        self.stec = 0
        self.strg = ''
        # Additional debugging logs for prn and inputs
        #print("Debug: prn =", prn)
        #print("Debug: Inputs to IonoComputation - epoch:", epoch, ", state:", state, ", rec:", rec, ", system:", system)
        # select the type of iono parameter to compute
        if iono_type == 'gvi':
            iono = ssr
            # global ionosphere based on spherical harmonics
            for ll in range(iono.n_layer):  # always 1 here
                self.height = iono.hgt
                self.sh_deg = iono.deg
                self.sh_ord = iono.ord
                self.c = iono.cos_coeff
                self.s = iono.sin_coeff

                [lat_sph, lon_sph, height_sph,
                 el, az, psi_pp,
                 lambda_pp, phi_pp,
                 sf, sun_shift, lon_s,
                 p_nm, p_cos, p_sin, m, n,
                 vtec] = self.compute_global_iono()
                stec = vtec * sf
                self.stec += stec
                self.stec_corr_f1 += 40.3 * 1.0e16 / (f1 * f1) * stec
                self.strg = "".join([self.strg, '### SV pos/vel for SV ', prn, ' at ',
                                     f'{epoch}',
                                     ': ', '{:16.4f}'.format(state[0]), '   ',
                                     '{:16.4f}'.format(state[1]), '   ',
                                     '{:16.4f}'.format(
                                         state[2]), ' [m]', '   ',
                                     '{:9.4f}'.format(state[3]), '   ',
                                     '{:9.4f}'.format(state[4]), '   ',
                                     '{:9.4f}'.format(
                                         state[5]), ' [m/s]', '\n',
                                     'PPt at t=',
                                     f'{epoch}', '(sun shift= ',
                                     '{:11.8f}'.format(
                                         sun_shift * 180 / np.pi),
                                     ' deg)', ' \n',
                                     'PPt from Ref phi_R= ',
                                     '{:11.8f}'.format(lat_sph * 180 / np.pi),
                                     ' lam_R=',
                                     '{:11.8f}'.format(lon_sph * 180 / np.pi),
                                     ' rE+hR= ',
                                     '{:10.3f}'.format(height_sph + 6370000),
                                     '(spherical!)', '\n',
                                     'PPt from Ref to SV at elev= ',
                                     '{:11.8f}'.format(el * 180 / np.pi),
                                     ' azim ',
                                     '{:11.8f}'.format(az * 180 / np.pi),
                                     '(spherical!)', '\n',
                                     'PPt psi_pp= ',
                                     '{:11.8f}'.format(psi_pp * 180 / np.pi),
                                     ' phi_pp ',
                                     '{:11.8f}'.format(phi_pp * 180 / np.pi),
                                     ' lam_pp ',
                                     '{:11.8f}'.format(
                                         lambda_pp * 180 / np.pi),
                                     ' lon_S ',
                                     '{:11.8f}'.format(lon_s * 180 / np.pi),
                                     ' rE+hI: ',
                                     '{:10.3f}'.format(
                                         self.height * 1000 + 6370000),
                                     '\n'
                                     'Pnm : '])
                # Lagrange Polynomials
                for o in range(len(p_nm)):
                    m_ind = int(m[o])
                    n_ind = int(n[o])
                    self.strg = "".join([self.strg, 'P(', f'{n_ind}', ',',
                                         f'{m_ind}', ')=',
                                         '{:7.4f}'.format(p_nm[o]), '; '])
                # Cosines
                self.strg = "".join([self.strg, '\n', 'Pcos: '])
                for o in range(len(p_cos)):
                    m_ind = int(m[o])
                    n_ind = int(n[o])
                    self.strg = "".join([self.strg, 'P(', f'{n_ind}', ',',
                                         f'{m_ind}', ')=',
                                         '{:7.4f}'.format(p_cos[o]), '; '])
                # Sines
                self.strg = "".join([self.strg, '\n', 'Psin: '])
                for o in range(len(p_sin)):
                    m_ind = int(m[o])
                    n_ind = int(n[o])
                    self.strg = "".join([self.strg, 'P(', f'{n_ind}', ',',
                                         f'{m_ind}', ')=',
                                         '{:7.4f}'.format(p_sin[o]), '; '])
                self.strg = "".join([self.strg, '\n',
                                     'Sum VTEC=',
                                     '{:6.3f}'.format(vtec),
                                     '[TECU]', ',', ' sf=',
                                     '{:6.3f}'.format(sf),
                                     ',', 'STEC=',
                                     '{:6.3f}'.format(stec),
                                     '[TECU]', '\n',
                                     'SSR_VTEC: SV', prn,
                                     ' Have SSR VTEC Iono slant influence: ',
                                     '{:6.3f}'.format(stec), '[TECU]',
                                     '{:6.3f}'.format(self.stec_corr_f1),
                                     '[m-L1]', '\n'])
        # ------------------------Global or Regional STEC ---------------------
        elif ((iono_type == 'gsi') | (iono_type == 'rsi')):
            # find the correct gnss and satellite indeces
            sv_array = self.ssr.sv_array
            isys = np.nan
            sat_list = []
            #print("Debug: iono_type='gsi' or 'rsi', prn =", prn)
            #print("Debug: sv_array =", sv_array)
            for isys, sat_list in enumerate(sv_array):
            #    print(f"Debug: Processing sv_array[{isys}] = {sat_list}")
                # Ensure sat_list is not empty before accessing elements
                if not sat_list or len(sat_list) == 0:
                    print(f"Warning: sat_list at index {isys} is empty. Skipping.")
                    continue
                
                # Check if sat_list[0] exists and has the expected structure
                if len(sat_list[0]) > 0:
                    #print(f"Debug: sat_list[0][0] = {sat_list[0][0]}, prn[0] = {prn[0]}")
                    if sat_list[0][0] == prn[0]:
                        #print(f"Debug: Found matching sat_list at isys={isys}")
                        break
                else:
                    print(f"Warning: sat_list[0] is empty at index {isys}.")
            isat = np.nan
            for isat, sat in enumerate(sat_list):
                if sat == prn:
                    break
            # global or regional satellite-dependent ionosphere
            layer_hgt = ssr.layer_hgt
            if ssr.n_order > 0:
                max_order = ssr.n_order - 1
            else:
                max_order = ssr.n_order
            if iono_type == 'gsi':
                a_coeff = ssr.gsi_coeff
                gpo = None
            else:
                a_coeff = ssr.coeff
                gpo = [ssr.gpo_lat, ssr.gpo_lon, ssr.gpo_hgt]
            nc_max = ssr.tot_coeff
            # PPO phi and lambda
            if not self.rsi_ppo:
                self.rsi_ppo = ppo.PiercePointOrigin(prn, gpo[0], gpo[1],
                                                     gpo[2], ssr.gpo_update,
                                                     layer_hgt)
            # get phi and lambda of the currently valid ppo
            [phi_ppo, lambda_ppo,
             height] = self.rsi_ppo.get_rsi_ppo(week, epoch, system,
                                                ephemeris)
            lon_ppo = lambda_ppo  # lon_s_ppo
            # get PP coordinates
            [psi_pp, lon_pp,
             phi_pp, sf_pp,
             sun_shift_pp,
             lon_s_pp] = self.compute_receiver_pierce_point(layer_hgt)
            # time difference between current and last PPO update epoch
            dt = ((week - self.rsi_ppo.last_update_week) *
                  604800) + (epoch - self.rsi_ppo.last_update_epoch)
            # compute dN and dE based on phi and lambda of PPO and PP and dt
            [dN_pp, dE_pp] = self.compute_dne_ppo_pp(phi_ppo, lon_ppo,
                                                     phi_pp, lon_pp,
                                                     dt, 'rsi')
            vtec = self.compute_sat_vtec(a_coeff, max_order, nc_max, isys,
                                         isat, dN_pp, dE_pp)
            # compute stec
            self.stec = sf_pp * vtec
            # compute stec for f1 frequency
            self.stec_corr_f1 = 40.3e16 / (f1 * f1) * self.stec
        # ---------------------------- Global STEC ----------------------------
        elif iono_type == 'gri':
            # gridded ionosphere
            if len(self.ssr.grid_values) == 0.0:
                vtec = np.nan
            else:
                # find the correct gnss and satellite indeces
                sv_array = self.ssr.sv_array
                isys = np.nan
                sat_list = []
                #print("Debug: iono_type='gri', prn =", prn)
                #print("Debug: sv_array =", sv_array)
                for isys, sat_list in enumerate(sv_array):
                    #print(f"Debug: Processing sv_array[{isys}] = {sat_list}")
                    # Check if sat_list is empty
                    if not sat_list or len(sat_list) == 0:
                        #print(f"Warning: sat_list at index {isys} is empty. Skipping.")
                        continue
                    
                    # Check if sat_list[0] exists and has the expected structure
                    #if len(sat_list[0]) > 0:
                        #print(f"Debug: sat_list[0][0] = {sat_list[0][0]}, prn[0] = {prn[0]}")
                    #    if sat_list[0][0] == prn[0]:
                            #print(f"Debug: Found matching sat_list at isys={isys}")
                    #        break
                    #else:
                        #print(f"Warning: sat_list[0] is empty at index {isys}.")
                
                isat = np.nan
                for isat, sat in enumerate(sat_list):
                    if sat == prn:
                        break
                if np.isnan(isys) or np.isnan(isat):
                    # no satellite
                    vtec = np.nan
                else:
                    vtec = self.compute_gri(isys, isat)
            # the gridded ionosphere is defined at the station height.
            # As a consequence, the slant factor is 1/sin(el)
            sf = 1.0 / np.sin(el_ellips)
            iono_pp = self.compute_receiver_pierce_point(400)
            sf = iono_pp[3]
            self.stec = sf * vtec
            self.stec_corr_f1 = 40.3e16 / (f1 * f1) * self.stec

    def __str__(self):
        return self.strg

# =============================================================================
#                       Legendre polynomials computation
# =============================================================================
    def compute_legendre_poly(self, deg, order, lat_pp, lon_s):
        """ Recursive Legendre polynomials computation
        """
        x = np.sin(lat_pp)
        # ------ Calculate Legendre polynomials with recursive algorithm ---- #
        max_val = np.max([order, deg])
        nmax = int(max_val + 1)
        p = np.zeros((nmax, nmax))
        p[0][0] = 1.0
        for m in range(1, nmax, 1):
            p[m][m] = (2 * m - 1) * np.sqrt((1 - x * x)) * p[m - 1][m - 1]

        for m in range(1, nmax - 1, 1):
            p[m + 1][m] = (2 * x + 1) * x * p[m][m]

        for m in range(0, nmax, 1):
            for n in range(m + 1, nmax, 1):
                p[n][m] = 1 / (n - m) * ((2 * n - 1) * x * p[n - 1][m] -
                                         (n + m - 1) * p[n - 2][m])
        # ----------- Compute associated Legendre polynomials Nnm ----------- #
        p_nm = []
        p_cos = []
        p_sin = []

        m_ind = []
        n_ind = []
        # Loop
        for n in range(0, nmax, 1):
            mmax = int(np.min([n, order])) + 1
            for m in range(0, mmax, 1):
                s2 = (((2 * n + 1) * math.factorial(n - m)) /
                      (math.factorial(n + m)))
                if (m == 0):
                    n_nm = np.sqrt(1 * s2) * p[n][m]
                else:
                    n_nm = np.sqrt(2 * s2) * p[n][m]
                # Ploynomials computation
                p_nm = np.append(p_nm, n_nm)
                p_cos = np.append(p_cos, n_nm * np.cos(m * lon_s))
                p_sin = np.append(p_sin, n_nm * np.sin(m * lon_s))
                m_ind = np.append(m_ind, m)
                n_ind = np.append(n_ind, n)

        return (p_nm, p_cos, p_sin, m_ind, n_ind)

# =============================================================================
#                           VTEC computation
# =============================================================================
    def compute_vtec_legendre(self, order, degree, c_nm, s_nm, p_cos, p_sin):
        """Computation of the VTEC
        """
        # Initialize variables
        vtec = 0
        nmax = int(degree + 1)
        ii = 0
        # Loop
        for n in range(0, nmax, 1):
            mmax = int(np.min([n, order])) + 1
            for m in range(0, mmax, 1):
                tot_1 = 0
                tot_2 = 0
                if m == 0:
                    tot_1 = c_nm[m][0][n] * p_cos[ii]
                else:
                    tot_2 = (c_nm[m][0][n] * p_cos[ii] +
                             s_nm[m - 1][0][n - 1] *
                             p_sin[ii])
                # Update VTEC and index
                vtec += tot_1 + tot_2
                ii += 1

        return vtec

# =============================================================================
#                        Global ionospheric corrections
# =============================================================================
    def compute_global_iono(self):
        """ Computation of IONO correction per satellite
        """
        # Initialize variables
        c_nm = []
        s_nm = []
        c_print = np.array(self.c)
        s_print = np.array(self.s)
        order = self.sh_ord
        deg = self.sh_deg
        nc = len(self.c)
        ns = len(self.s)
        h = self.height * 1e3
        index = 0
        # Loop over order for cosines
        for ii in range(int(order) + 1):
            c_nm.append([])
            if index < nc:
                c2append = np.concatenate((np.zeros(ii),
                                           c_print[index:index +
                                                   (int(deg) +
                                                    1 - ii)]), axis=0)
                c_nm[ii].append(c2append)
            index = index + (int(deg) + 1 - ii)
        # Loop over order for sines
        index = 0
        for jj in range(int(order)):
            s_nm.append([])
            if index < ns:
                s2append = np.concatenate((np.zeros(jj),
                                           s_print[index:index +
                                           (int(deg) - jj)]), axis=0)
                s_nm[jj].append(s2append)
            index = index + (int(deg) - jj)
        # ******************************************************************* #
        #                                                                     #
        #                       Pierce Point computation                      #
        #                                                                     #
        # ******************************************************************* #
        # apply spin correction
        xyz_spin = pp.compute_spin_corr(self.sv_xyz, self.rec_xyz)
        # compute spherical coordinates
        [lat_sph, lon_sph, height_sph] = pp.compute_xyz2sph(self.rec_xyz)
        # compute az and el using spherical coordinates
        [az, el] = trafo.compute_az_el(xyz_spin, self.rec_xyz, lat_sph, lon_sph)
        # compute pierce point
        [psi_pp, lambda_pp,
         phi_pp, sf,
         sun_shift, lon_s] = pp.compute_pp(lat_sph, lon_sph, height_sph,
                                           el, az, self.epoch, h)
        # compute Legendre polynomials
        [p_nm, p_cos, p_sin,
         m, n] = IonoComputation.compute_legendre_poly(self, deg, order,
                                                       phi_pp, lon_s)
        # compute vtec
        vtec = IonoComputation.compute_vtec_legendre(self, order, deg, c_nm,
                                                     s_nm, p_cos, p_sin)

        return (lat_sph, lon_sph, height_sph, el, az, psi_pp,
                lambda_pp, phi_pp,
                sf, sun_shift, lon_s, p_nm, p_cos, p_sin, m, n, vtec)

    # =========================================================================
    #                  Satellite-depenendent ionospheric vtec
    # =========================================================================
    def compute_sat_vtec(self, a_coeff, max_order, nc_max, idx_gnss, idx_sat,
                         dN, dE):
        """
            Computation of satellite dependent VTEC for both gsi and rsi.
            The computation is based on  Chebyshev polynomials.
            The a_coeff in input are not considered to be already in
            the correct order of application.
            Recursive formulation for Chebyshev polynomials
            if ii == 0:
                t = 1
            elif ii == 1:
                t = x
            elif ii == 2:
                t = 2 * x ** 2 - 1
            else:
                t = 2 * x * cheb_poly[ii-1] - cheb_poly[ii-2]
        """
        # define the list of ii and jj in the coeff of the ssrz corrections
        if nc_max == 1:
            ii_list = np.array([0])
            jj_list = np.array([0])
        elif nc_max == 3:
            ii_list = np.array([0, 0, 1])
            jj_list = np.array([0, 1, 0])
        elif nc_max == 4:
            ii_list = np.array([0, 0, 1, 1])
            jj_list = np.array([0, 1, 0, 1])
        elif nc_max == 5:
            ii_list = np.array([0, 0, 1, 0, 2])
            jj_list = np.array([0, 1, 0, 2, 0])
        elif nc_max == 6:
            ii_list = np.array([0, 0, 1, 0, 1, 2])
            jj_list = np.array([0, 1, 0, 2, 1, 0])
        else:
            ii_list = []
            jj_list = []
        vtec = 0
        # initialize chebyshev polynomials
        cp_dN = []
        cp = []
        nc = 0  # initialize number of coefficients
        for ii in range(max_order + 1):
            cp_dN.append([])
            cp_dE = []
            cp.append([])
            for jj in range(max_order + 1):
                if ((ii + jj <= max_order) & (nc <= nc_max)):
                    cp[ii].append([])
                    cp_dE.append([])
                    cp_dN[ii] = self.compute_chebyshev_poly(ii, dN, cp_dN)
                    cp_dE[jj] = self.compute_chebyshev_poly(jj, dE, cp_dE)
                    # find the correct index for the a coefficient
                    kk = np.where(((ii_list == ii) & (jj_list == jj)))[0][0]
                    try:
                        a_ij = a_coeff[kk][idx_gnss][idx_sat]
                    except IndexError:
                        print(kk, idx_gnss, idx_sat)
                    vtec += a_ij * cp_dN[ii] * cp_dE[jj]
                    cp[ii][jj] = cp_dN[ii] * cp_dE[jj]
                    nc += 1
        return vtec

    # =========================================================================
    #                       Method for recursive Cheb poly
    # =========================================================================
    def compute_chebyshev_poly(self, ii, x, cheb_poly):
        """ Recursive formulation for Chebyshev polynomials
        """
        if ii == 0:
            t = 1
        elif ii == 1:
            t = x
        elif ii == 2:
            t = 2 * x ** 2 - 1
        else:
            t = 2 * x * cheb_poly[ii - 1] - cheb_poly[ii - 2]

        return t

    # =========================================================================
    #                          Compute Receiver Pierce Point
    # =========================================================================
    def compute_receiver_pierce_point(self, layer_hgt):
        """ Computation of Pierce Point between receiver antenna (rec_xyz) and
            and satellite (sv_xyz) at layer height (layer_hgt).
        """
        # height needs to be in meter, but the input h is in km
        h = layer_hgt * 1e3
        # apply spin correction
        xyz_spin = pp.compute_spin_corr(self.sv_xyz, self.rec_xyz)
        # compute spherical coordinates
        [lat_sph, lon_sph, height_sph] = pp.compute_xyz2sph(self.rec_xyz)
        # compute az and el using spherical coordinates
        [az, el] = trafo.compute_az_el(xyz_spin, self.rec_xyz, lat_sph, lon_sph)
        # compute pierce point
        [psi_pp, lambda_pp,
         phi_pp, sf_pp,
         sun_shift_pp, lon_s_pp] = pp.compute_pp(lat_sph, lon_sph, height_sph,
                                                 el, az, self.epoch, h)
        lon_pp = lambda_pp  # lon_s_pp
        return psi_pp, lon_pp, phi_pp, sf_pp, sun_shift_pp, lon_s_pp

    # =========================================================================
    #                       Compute dN and dE from PPO and PP
    # =========================================================================
    def compute_dne_ppo_pp(self, phi_ppo, lon_ppo, phi_pp, lon_pp,
                           dt, iono_type):
        """
        Method to compute NOrth, East differences from PPO and PP
        """
        # correct for Earth rotation in time dt
        lon_pp += (dt / 43200.0) * np.pi
        # get unit vector of pierce point
        e_pp = trafo.compute_sph2xyz(1.0, phi_pp, lon_pp)
        # get unit vector of pierce point origin
        e_ppo = trafo.compute_sph2xyz(1.0, phi_ppo, lon_ppo)
        # North Pole unit vector
        e_np = np.array([0., 0., 1.])
        n = np.cross(e_np, e_ppo) / LA.norm(np.cross(e_np, e_ppo))
        # Distance npp of the rover pierce point PP to the meridian plane
        # through PPO
        n_pp = np.dot(n, e_pp)
        # Angular distance of the PP from the meridian plane through PPO
        dE_pp_t = np.arcsin(n_pp)
        # Negative longitude of PP in the transversal system
        e_f = (e_pp - n_pp * n) / LA.norm(e_pp - n_pp * n)
        n_bar = np.cross(e_f, e_ppo) / LA.norm(np.cross(e_f, e_ppo))
        # consider the sign change of the latitude at the equator
        if np.dot(n_bar, n) > 0:
            dN_pp_t = +np.arcsin(LA.norm(np.cross(e_f, e_ppo)))
        else:
            dN_pp_t = -np.arcsin(LA.norm(np.cross(e_f, e_ppo)))
        if iono_type == 'rsi':
            scale_dist = 6.37
            dN_pp = dN_pp_t * scale_dist
            dE_pp = dE_pp_t * scale_dist
        elif iono_type == 'gsi':
            # it uses a stereographic projection of the transversal system
            dN_pp = 2 * np.tan(dN_pp_t / 2)
            dE_pp = 2 * np.tan(dE_pp_t / 2)

        return dN_pp, dE_pp

    # =========================================================================
    #              Compute gridded ionosphere using IDW interpolation
    # =========================================================================
    def compute_gri(self, ii, jj):
        """ Method to compute the influence of the gridded ionosphere
            for the user location through interpolation based on IDW.
        """
        # Save original indices before they get shadowed by loops
        grid_idx = ii
        sat_idx = jj
        
        # get gridded ionosphere DATA - comes from SSR message decoded grid values
        data = self.ssr.grid_values[ii][jj]
        # Count NaN values in data
        n_valid = np.sum(~np.isnan(data))
        n_nan = np.sum(np.isnan(data))
        print(f"[GRI-DATA-SOURCE] Data from SSR message: grid_values[{grid_idx}][{sat_idx}] | Total: {len(data)} values | Valid: {n_valid} | NaN: {n_nan}", file=sys.stderr, flush=True)
        
        # get grid llh from metadata - ONLY for the specific grid at grid_idx
        grid_list = self.ssr.md_grid.grid_blk_list
        lat = []
        lon = []
        hgt = []
        # Extract ONLY the specific grid at grid_idx, not all grids
        chain_blk = grid_list[grid_idx].chain_blk
        for jj in range(len(chain_blk)):  # loop over the number of chains in this grid
            lat = np.append(lat, chain_blk[jj].lat)
            lon = np.append(lon, chain_blk[jj].lon)
            hgt = np.append(hgt, chain_blk[jj].hgt)
        # define rerefence for the local coordinates
        lat0 = self.rec_llh[0]
        lon0 = self.rec_llh[1]
        # query point for the interpolation
        latq = self.rec_llh[0]
        lonq = self.rec_llh[1]
        hei0 = self.rec_llh[2]
        [x0, y0, z0] = trafo.ell2cart(lat0, lon0, hei0)
        # Import DEBUG_COORD_TRACE flag
        try:
            import do_ssrz_demo
            debug_coord_trace = getattr(do_ssrz_demo, 'DEBUG_COORD_TRACE', False)
        except (ImportError, AttributeError):
            debug_coord_trace = False
        if debug_coord_trace:
            print(f"[GRI-COORD-TRACE] Reference point: lat0={lat0:.6f}°, lon0={lon0:.6f}°, h0={hei0:.1f}m", file=sys.stderr, flush=True)
            print(f"[GRI-COORD-TRACE] Reference ECEF: X0={x0:.3f}m, Y0={y0:.3f}m, Z0={z0:.3f}m", file=sys.stderr, flush=True)
        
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
                     np.cos(np.deg2rad(lon_pt)) -
                     dy * np.sin(np.deg2rad(lat_pt)) *
                     np.sin(np.deg2rad(lon_pt)) +
                     dz * np.cos(np.deg2rad(lat_pt)))
            east = (-dx * np.sin(np.deg2rad(lon_pt)) +
                    dy * np.cos(np.deg2rad(lon_pt)))
            E = np.append(E, east)
            N = np.append(N, north)
            if ii < 3 and debug_coord_trace:  # Show first 3 conversions for verification
                print(f"[GRI-COORD-TRACE] Grid[{ii}]: lat={lat_pt:.6f}°, lon={lon_pt:.6f}° -> ECEF: X={x:.3f}, Y={y:.3f}, Z={z:.3f} -> dX={dx:.3f}, dY={dy:.3f}, dZ={dz:.3f} -> E={east:.3f}, N={north:.3f}", file=sys.stderr, flush=True)
        # define the query point in the local system
        [xq, yq, zq] = trafo.ell2cart(latq, lonq, 0.0)
        dxq = xq - x0
        dyq = yq - y0
        dzq = zq - z0
        northq = (-dxq * np.sin(np.deg2rad(latq)) * np.cos(np.deg2rad(lonq)) -
                  dyq * np.sin(np.deg2rad(latq)) * np.sin(np.deg2rad(lonq)) +
                  dzq * np.cos(np.deg2rad(latq)))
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
        
        #print(f"[GRI-INTERP-MATCH] Filtering NaN values: {len(data) - n_valid_data} NaN filtered out, keeping {n_valid_data} valid data values", file=sys.stderr, flush=True)
        #print(f"[GRI-INTERP-MATCH] Matching {n_valid_data} VALID data values to {n_grid_points} grid points by spatial proximity", file=sys.stderr, flush=True)
        
        if n_grid_points < n_valid_data:
            # Not enough grid points for all valid data values - use what we have
            print(f"[GRI-INTERP-MATCH] WARNING: Fewer grid points ({n_grid_points}) than valid data values ({n_valid_data}), using all available", file=sys.stderr, flush=True)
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
            print(f"[GRI-INTERP-MATCH] Selected {n_valid_data} closest grid points from {n_grid_points} available by {selection_method} (CALC_QUERY_POINT={calc_query_point}) (grid indices: {closest_grid_indices})", file=sys.stderr, flush=True)
        
        # directions - calculate from matched grid points
        directions = np.array([[grid_en[i][0] - query[0][0],
                                grid_en[i][1] - query[0][1]] for i in range(len(grid_en))])
        distances = []
        for ii in range(len(directions)):
            distances = np.append(distances, np.linalg.norm(directions[ii]))
        # compute 2D interpolation
        # Check if there's any valid data to interpolate
        if len(matched_data) == 0:
            print(f"[GRI-INTERP-DEBUG] grid_idx={grid_idx} sat_idx={sat_idx} | Original data: {len(data)} | Valid data: {len(matched_data)} | SKIPPING INTERPOLATION - no valid data | Query: {query}", file=sys.stderr, flush=True)
            print(f"[GRI-INTERP-DETAIL] Query point: lat={latq:.6f}°, lon={lonq:.6f}° (E, N)=({query[0][0]:.6e}, {query[0][1]:.6e}) m", file=sys.stderr, flush=True)
            return np.nan
        
        values = np.array([[matched_data[ii]] for ii in range(len(matched_data))])
        print(f"[GRI-INTERP-DEBUG] grid_idx={grid_idx} sat_idx={sat_idx} | Original data: {len(data)} | Valid data: {len(matched_data)} | Grid points matched: {len(grid_en)} | Values shape: {values.shape} | Query: {query}", file=sys.stderr, flush=True)
        
        # DETAILED DEBUG: Show grid points and values (all valid, no NaN)
        print(f"[GRI-INTERP-DETAIL] Query point: lat={latq:.6f}°, lon={lonq:.6f}° (E, N)=({query[0][0]:.6e}, {query[0][1]:.6e}) m", file=sys.stderr, flush=True)
        #print(f"[GRI-INTERP-DETAIL] Grid points and corresponding VALID data values (NaN filtered out):", file=sys.stderr, flush=True)
        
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
            #    print(f"[GRI-INTERP-DETAIL]   [{idx:2d}] grid_orig[{orig_idx:2d}] | lat_deg={lat_deg[orig_idx]:10.6f}° lon_deg={lon_deg[orig_idx]:11.6f}° | E={grid_en[idx][0]:12.6e} N={grid_en[idx][1]:12.6e} | data={matched_data[idx]:10.6f} | dist={dist_to_query:.6e}", file=sys.stderr, flush=True)
            #else:
            #    print(f"[GRI-INTERP-DETAIL]   [{idx:2d}] [orig unknown] | E={grid_en[idx][0]:12.6e} N={grid_en[idx][1]:12.6e} | data={matched_data[idx]:10.6f} | dist={dist_to_query:.6e}", file=sys.stderr, flush=True)
        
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
                grid_id = grid_list[grid_idx].id
                print(f"[GRI-INTERP-DETAIL] SELECTION RANGE: grid_id={grid_id} | min_dist={min_dist:.6e} m, max_dist={max_dist:.6e} m, mean_dist={mean_dist:.6e} m, span={max_dist-min_dist:.6e} m | grid_lat={min_lat:.4f}°...{max_lat:.4f}°, grid_lon={min_lon:.4f}°...{max_lon:.4f}°", file=sys.stderr, flush=True)
            else:
                grid_id = grid_list[grid_idx].id
                print(f"[GRI-INTERP-DETAIL] SELECTION RANGE: grid_id={grid_id} | min_dist={min_dist:.6e} m, max_dist={max_dist:.6e} m, mean_dist={mean_dist:.6e} m, span={max_dist-min_dist:.6e} m", file=sys.stderr, flush=True)
        
        interpolation = interp.Interpolator2D(grid_en, values)
        # Import DEBUG_IDW from do_ssrz_demo module
        try:
            import do_ssrz_demo
            debug_idw = getattr(do_ssrz_demo, 'DEBUG_IDW', False)
        except (ImportError, AttributeError):
            debug_idw = False
        interpolation.IDW(query, debug=debug_idw)
        vtec_interp = interpolation.results
        print(f"[GRI-INTERP-DEBUG] Result: {vtec_interp}", file=sys.stderr, flush=True)

        return vtec_interp
