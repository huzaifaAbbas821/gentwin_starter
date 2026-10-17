"""Properties of air, diesel and exhaust gas, used by Module 2 (heat split) and Module 3 (temperatures).

Heat capacities come from the NIST Chemistry WebBook Shomate equations for N2, O2, CO2 and H2O.
Diesel is treated as 86.25% carbon and 13.75% hydrogen by mass, with the spec-sheet heating value.
"""
import numpy as np

_trapz = getattr(np, "trapezoid", None) or np.trapz  # numpy 2 renamed trapz

LHV_KJ_PER_KG = 42780.0       # spec-sheet lower heating value
RHO_FUEL_KG_PER_L = 0.8389    # spec-sheet fuel density
CARBON, HYDROGEN = 0.8625, 0.1375
LATENT_KJ_PER_KG_WATER = 2442.0   # heat of condensing water vapour at 25 C
R_UNIVERSAL = 8.314462            # kJ/kmol/K
T_REF_K = 298.15                  # 25 C reference for exhaust heat

MOLAR_MASS = {"N2": 28.0134, "O2": 31.9988, "CO2": 44.0095, "H2O": 18.0153}
SHOMATE = {  # (T_low, T_high, (A, B, C, D, E)); cp in J/mol/K with t = T/1000
    "N2": [(100, 500, (28.98641, 1.853978, -9.647459, 16.63537, 0.000117)),
           (500, 2000, (19.50583, 19.88705, -8.598535, 1.369784, 0.527601))],
    "O2": [(100, 700, (31.32234, -20.23531, 57.86644, -36.50624, -0.007374)),
           (700, 2000, (30.03235, 8.772972, -3.988133, 0.788313, -0.741599))],
    "CO2": [(298, 1200, (24.99735, 55.18696, -33.69137, 7.948387, -0.136638))],
    "H2O": [(500, 1700, (30.09200, 6.832514, 6.793435, -2.534480, 0.082139))],
}


def _cp_molar(species, T):
    T = np.asarray(T, dtype=float)
    ranges = SHOMATE[species]
    out = np.zeros_like(T)
    for i, (lo, hi, (A, B, C, D, E)) in enumerate(ranges):
        mask = T <= hi if i < len(ranges) - 1 else np.ones_like(T, dtype=bool)
        if i > 0:
            mask &= T > ranges[i - 1][1]
        t = T / 1000.0
        out = np.where(mask, A + B * t + C * t**2 + D * t**3 + E / t**2, out)
    return out


def water_per_kg_fuel():
    return HYDROGEN * MOLAR_MASS["H2O"] / 2.016


def exhaust_mass_fractions(air_fuel_ratio):
    """Mass fractions of N2, O2, CO2, H2O in the exhaust for a given air-fuel ratio (kg air / kg fuel)."""
    afr = air_fuel_ratio
    co2 = CARBON * MOLAR_MASS["CO2"] / 12.011
    h2o = water_per_kg_fuel()
    o2_used = CARBON * MOLAR_MASS["O2"] / 12.011 + HYDROGEN * 15.9994 / 2.016
    kg = {"N2": 0.7686 * afr, "O2": 0.2314 * afr - o2_used, "CO2": co2, "H2O": h2o}
    total = sum(kg.values())
    return {k: v / total for k, v in kg.items()}


def gas_constant(air_fuel_ratio):
    """Specific gas constant of the exhaust (kJ/kg/K)."""
    y = exhaust_mass_fractions(air_fuel_ratio)
    return R_UNIVERSAL * sum(y[s] / MOLAR_MASS[s] for s in y)


def cp_exhaust(air_fuel_ratio, T_k):
    """Heat capacity of the exhaust (kJ/kg/K) at temperature T_k."""
    y = exhaust_mass_fractions(air_fuel_ratio)
    return sum(y[s] * _cp_molar(s, T_k) / MOLAR_MASS[s] for s in y)


def exhaust_heat_per_kg(air_fuel_ratio, T_k, n=120):
    """Heat carried by 1 kg of exhaust above 25 C (kJ/kg), integrating cp from 25 C to T_k."""
    Ts = np.linspace(T_REF_K, T_k, n)
    return float(_trapz(cp_exhaust(air_fuel_ratio, Ts), Ts))


def air_mass_flow(m3_per_min, T_k=T_REF_K, p_kpa=100.0):
    """Air volume flow at the inlet (m3/min) -> kg/s."""
    return m3_per_min / 60.0 * p_kpa / (0.287058 * T_k)


# ---- fast, vectorised version for large simulations (fault dataset) ----
_AFR_GRID = np.geomspace(14.0, 400.0, 80)
_T_GRID = np.arange(T_REF_K, 1600.0, 2.0)
_H_TABLE = None


def _h_table():
    """Heat per kg above 25 C, tabulated over air-fuel ratio x temperature."""
    global _H_TABLE
    if _H_TABLE is None:
        tab = np.empty((len(_AFR_GRID), len(_T_GRID)))
        for i, afr in enumerate(_AFR_GRID):
            cp = cp_exhaust(afr, _T_GRID)
            tab[i] = np.concatenate([[0.0], np.cumsum(0.5 * (cp[1:] + cp[:-1]) * np.diff(_T_GRID))])
        _H_TABLE = tab
    return _H_TABLE


def exhaust_temp_fast(heat_kj_per_kg, air_fuel_ratio):
    """Inverse of exhaust_heat_per_kg for arrays: temperature (K) whose heat above 25 C equals heat_kj_per_kg."""
    h = np.asarray(heat_kj_per_kg, dtype=float)
    afr = np.clip(np.asarray(air_fuel_ratio, dtype=float), _AFR_GRID[0], _AFR_GRID[-1])
    h, afr = np.broadcast_arrays(h, afr)
    tab = _h_table()
    j = np.clip(np.searchsorted(_AFR_GRID, afr) - 1, 0, len(_AFR_GRID) - 2)
    w = (np.log(afr) - np.log(_AFR_GRID[j])) / (np.log(_AFR_GRID[j + 1]) - np.log(_AFR_GRID[j]))
    out = np.empty(h.shape)
    for k in np.unique(j):
        m = j == k
        t_lo = np.interp(h[m], tab[k], _T_GRID)
        t_hi = np.interp(h[m], tab[k + 1], _T_GRID)
        out[m] = (1 - w[m]) * t_lo + w[m] * t_hi
    return out
