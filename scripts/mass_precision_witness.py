#!/usr/bin/env python3
"""Recompute the audited borderline masses from their stored NanoAOD constituents."""

import argparse
import json
import math
from pathlib import Path

import awkward as ak
import numpy as np
import uproot
import vector

from coffea_reference import REDIRECTOR, write_json
from compare_events import read_rows

OBJECTS = ("Muon", "Jet", "FatJet")
FIELDS = ("pt", "eta", "phi", "mass")


def double_mass(components):
    vectors = []
    for pt, eta, phi, mass in components:
        z = pt * math.sinh(eta)
        vectors.append((pt * math.cos(phi), pt * math.sin(phi), z, math.hypot(pt, z, mass)))
    x, y, z, e = (math.fsum(column) for column in zip(*vectors, strict=True))
    p_squared = math.fsum((x * x, y * y, z * z))
    m_squared = e * e - p_squared
    return math.sqrt(m_squared), (e * e + p_squared) / m_squared


def coffea_vector_mass(components):
    dtypes = ((np.float32,) * 4, (np.float32,) * 4, (np.float64, *((np.float32,) * 3)),
              (np.float32, np.float32, np.float32, np.int64))
    vectors = [vector.array({name: np.asarray([value], dtype=dtype)
                             for name, value, dtype in zip(FIELDS, values, types, strict=True)})
               for values, types in zip(components, dtypes, strict=True)]
    a, b, c, d = vectors
    return float((a + b + c + d).mass[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path, help="Directory containing the Coffea and core event audit")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    anchor = args.audit / "coffea"
    native = args.audit / "ic-core"
    reference = json.loads((anchor / "receipt.json").read_text())
    candidate = json.loads((native / "receipt.json").read_text())
    expected = read_rows(anchor / "events.jsonl", reference)
    recovered = read_rows(native / "native/events.jsonl", candidate)
    parity = json.loads((native / "events-parity.json").read_text())
    edge = json.loads((native / "bin-migration.json").read_text())
    if parity["differences"] != len(parity["difference_examples"]):
        raise ValueError("The witness requires the complete set of event discrepancies")
    keys = {tuple(key) for key, field in parity["difference_examples"] if field == "mass"}
    keys.update(tuple(row["identity"]) for row in edge["crossings"])
    branches = [f"{object_}_{field}" for object_ in OBJECTS for field in FIELDS]
    branches.extend(("PuppiMET_pt", "PuppiMET_phi", "run", "luminosityBlock", "event"))
    observations = []
    url = REDIRECTOR + "/" + reference["lfn"]
    with uproot.open(url, timeout=25) as source:
        events = source["Events"]
        frames = {entry: events.arrays(branches, entry_start=entry, entry_stop=entry + 1)[0]
                  for entry in sorted({key[1] for key in keys})}
        for key in sorted(keys):
            original = expected[key]
            frame = frames[key[1]]
            if (frame["run"], frame["luminosityBlock"], frame["event"]) != key[2:]:
                raise ValueError(f"NanoAOD entry does not match the audited event {key}")
            indices = {"Muon": original["muons"][0], "Jet": original["jets"][0],
                       "FatJet": original["fatjets"][0]}
            selected = {name: tuple(float(frame[f"{name}_{field}"][index]) for field in FIELDS)
                        for name, index in indices.items()}
            components = (selected["Muon"], selected["FatJet"],
                          (original["jet_pt"][0], *selected["Jet"][1:]),
                          (float(frame["PuppiMET_pt"]), 0.0, float(frame["PuppiMET_phi"]), 0.0))
            mass, condition = double_mass(components)
            observations.append({"identity": key, "coffea_observed_mass": original["mass"],
                                 "native_observed_mass": recovered[key]["mass"], "double_mass": mass,
                                 "coffea_vector_witness_mass": coffea_vector_mass(components),
                                 "squared_mass_cancellation_factor": condition,
                                 "constituents_pt_eta_phi_mass": components})
    write_json(args.output, {"lfn": reference["lfn"], "events": observations,
                             "coffea_vector_numpy_version": np.__version__, "vector_version": vector.__version__,
                             "source_type": str(ak.type(frame))})


if __name__ == "__main__":
    main()
