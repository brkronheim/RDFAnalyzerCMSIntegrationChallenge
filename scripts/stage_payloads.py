#!/usr/bin/env python3
"""Stage the CVMFS CMS POG candidate payloads under the upstream IC paths."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path

ERAS = (("2016preVFP", "2016", "_preVFP"), ("2017", "2017", ""), ("2018", "2018", ""))
PAYLOADS = {
    "JEC": ("JME", "jet_jerc"),
    "pileup": ("LUM", "puWeights"),
    "muon_Z": ("MUO", "muon_Z"),
    "btagging": ("BTV", "btagging"),
}
CVMFS = Path("/cvmfs/cms.cern.ch/rsync/cms-nanoAOD/jsonpog-integration/POG")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream_cms", type=Path, help="Writable pinned upstream CMS tree")
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--pog-root", type=Path, default=CVMFS)
    args = parser.parse_args()

    directory = args.upstream_cms / "example_cms/corrections"
    receipt = {"provenance": "CMS POG CVMFS snapshot, published payload hashes unavailable",
               "payloads": {}, "luminosity_masks": {}}
    for era, year, suffix in ERAS:
        for name, (group, source_name) in PAYLOADS.items():
            relative_source = Path(group) / f"{era}_UL/{source_name}.json.gz"
            source = args.pog_root / relative_source
            relative_target = Path("DONT_EXPOSE_CMS_INTERNAL") / year / f"{name}{suffix}.json.gz"
            target = directory / relative_target
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                    raise ValueError(f"Existing staged payload differs: {relative_target}")
            else:
                shutil.copyfile(source, target)
            receipt["payloads"][str(relative_target)] = {
                "sha256": digest, "pog_path": str(relative_source),
            }
    for mask in sorted(directory.glob("Cert_*.txt")):
        receipt["luminosity_masks"][mask.name] = hashlib.sha256(mask.read_bytes()).hexdigest()
    args.receipt.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
