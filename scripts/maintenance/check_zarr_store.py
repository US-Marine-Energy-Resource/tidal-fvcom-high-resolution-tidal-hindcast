"""High level structure check of a b1_vap Zarr store (metadata only, light).

Reads zarr.json files and counts chunk files. No array data is loaded, so it
is safe on a login node. Run it while the build is going or after finalize.

Usage:
    python scripts/maintenance/check_zarr_store.py southeast_alaska
"""

import argparse
import json
import math
import os
import sys
from pathlib import Path

import h5py

from tidal_fvcom.config import config
from tidal_fvcom import file_manager

PLAN_FILENAME = "zarr_build_plan.json"
COMPLETE_MARKER = "zarr_build_complete.json"


def count_files(path):
    # A 0-d array keeps its single chunk as a file named c, not a directory.
    if os.path.isfile(path):
        return 1
    return sum(len(files) for _, _, files in os.walk(path))


def first_b1_variables(vap_dir):
    first = sorted(Path(vap_dir).glob("*.nc"))[0]
    with h5py.File(first, "r") as f:
        return first.name, set(f.keys())


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("location", choices=list(config["location_specification"]))
    args = parser.parse_args()

    loc = config["location_specification"][args.location]
    store = file_manager.get_zarr_store_path(config, loc, create=False)
    build_dir = file_manager.get_zarr_build_dir(config, loc, create=False)
    problems = []

    print(f"store: {store}")
    if not (store / "zarr.json").exists():
        sys.exit("FAIL: no zarr.json at the store root")
    root = json.loads((store / "zarr.json").read_text())
    print(f"zarr_format: {root.get('zarr_format')}  global attrs: {len(root.get('attributes', {}))}")

    plan = json.loads((build_dir / PLAN_FILENAME).read_text())
    markers = len(list((build_dir / "blocks").glob("*.json")))
    done = (build_dir / COMPLETE_MARKER).exists()
    print(f"write blocks done: {markers}/{plan['n_tasks']}  finalize marker: {done}")

    arrays = {}
    for child in sorted(store.iterdir()):
        meta = child / "zarr.json"
        if child.is_dir() and meta.exists():
            arrays[child.name] = json.loads(meta.read_text())

    planned = set(plan["variables"]) | {"time"}
    for name in sorted(planned - set(arrays)):
        problems.append(f"missing array: {name}")
    for name in sorted(set(arrays) - planned):
        problems.append(f"unplanned array: {name}")

    n_time = plan["timeline"]["n_time"]
    covered = sum(f["n_time"] for f in plan["files"])
    print(f"\ntimeline: {n_time} steps from {plan['timeline']['start']}")
    print(f"b1 files cover {covered} steps, {n_time - covered} steps stay fill value")
    print(f"\n{'variable':<28}{'shape':<26}{'dtype':<10}{'chunks':<18}{'written':>12}")
    for name, meta in arrays.items():
        shape = tuple(meta["shape"])
        chunks = tuple(meta["chunk_grid"]["configuration"]["chunk_shape"])
        expected = math.prod(math.ceil(s / c) for s, c in zip(shape, chunks)) if shape else 1
        written = count_files(store / name / "c") if (store / name / "c").exists() else 0
        print(f"{name:<28}{str(shape):<26}{meta['data_type']:<10}{str(chunks):<18}{written:>6}/{expected:<5}")
        if name in plan["variables"]:
            p = plan["variables"][name]
            if list(shape) != p["shape"]:
                problems.append(f"{name}: shape {shape} != plan {p['shape']}")
            if list(meta.get("dimension_names") or []) != p["dims"]:
                problems.append(f"{name}: dims {meta.get('dimension_names')} != plan {p['dims']}")
            if written > expected:
                problems.append(f"{name}: {written} chunk files > {expected} expected")
        if "time" in meta.get("dimension_names", []) and shape and shape[0] != n_time:
            problems.append(f"{name}: time length {shape[0]} != {n_time}")

    b1_name, b1_vars = first_b1_variables(file_manager.get_vap_output_dir(config, loc))
    stored = set(arrays) | {"face", "node", "sigma_layer", "sigma_level", "face_node_index"}
    absent = sorted(b1_vars - set(arrays) - {"face", "node"})
    print(f"\nsource {b1_name}: {len(b1_vars)} variables, {len(arrays)} arrays in store")
    if absent:
        print(f"in b1 file but not in store (dimension/coordinate names are expected): {absent}")

    print()
    if problems:
        print(f"{len(problems)} problem(s):")
        for p in problems:
            print(f"  - {p}")
        sys.exit(1)
    print("structure OK (written counts are partial until all blocks finish)")


if __name__ == "__main__":
    main()
