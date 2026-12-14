"""An explicit common binary64 four-vector arithmetic control."""
import awkward as ak
import numpy as np


def binary64_mass(muons, jets, fatjets, met):
    def vector(pt, eta, phi, mass):
        pt, eta, phi, mass = (ak.values_astype(x, np.float64) for x in (pt, eta, phi, mass))
        z = pt * np.sinh(eta)
        return pt * np.cos(phi), pt * np.sin(phi), z, np.sqrt(pt * pt + z * z + mass * mass)

    def from_object(collection):
        return vector(*(collection[field][:, 0] for field in ('pt', 'eta', 'phi', 'mass')))

    a, b, c = (from_object(collection) for collection in (muons, fatjets, jets))
    zero = ak.zeros_like(met.pt)
    d = vector(met.pt, zero, met.phi, zero)
    x, y, z, energy = ((v1 + v2) + v3 + v4 for v1, v2, v3, v4 in zip(a, b, c, d, strict=True))
    squared = energy * energy - (x * x + y * y + z * z)
    return np.copysign(np.sqrt(np.abs(squared)), squared)
