#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "compliance-checker>=6.0",
# ]
# ///
"""Run IOOS compliance-checker (CF / ACDD) on a NetCDF or Zarr v3 dataset.

Outputs native ``compliance-checker`` reports (default: ``text`` and ``html``)
with no custom CLI formatting.

Supports:
  - NetCDF files (``.nc``) directly
  - Zarr v3 consolidated metadata files (``zarr.json`` / ``*.zarr.json``)
  - Zarr v3 directories (``*.zarr`` containing ``zarr.json``)

For Zarr v3 inputs (which netCDF4's NCZarr backend does not yet read natively),
the script builds a lightweight temporary NetCDF4 metadata proxy from the
consolidated ``zarr.json`` and runs ``compliance-checker`` on it.

Uses PEP 723 inline script metadata so it can be run directly with ``uv``:

    uv run scripts/maintenance/check_metadata_compliance.py \\
        data/AK_cook_inlet/b1_daily/AK_cook_inlet.wpto_high_res_tidal.b1_vap.20050107.000000.v1.0.0.nc

    uv run scripts/maintenance/check_metadata_compliance.py \\
        data/AK_southeast/b1_vap_zarr/AK_southeast.doe_h2o_high_res_tidal.b1_vap.v1.1.0.zarr.json

Optional flags:
    -t / --test cf:1.10 -t acdd:1.3   Checker suites to run (default: cf:1.10, acdd:1.3)
    -c / --criteria normal           Strictness: lenient | normal | strict (default: normal)
    -f / --format text -f html       Output formats: text, html, json, json_new (default: text, html)
    -v / --verbose 1                 Native checker verbosity: 0, 1, or 2 (default: 1)
    -o / --output-base PATH          Base output path without extension
                                     (default: <dataset_dir>/<stem>.compliance_report)
    --check-exit-code                Exit with code 1 if compliance-checker returns failed
"""

import argparse
import json
import sys
import tempfile
from pathlib import Path

import netCDF4
import numpy as np
from compliance_checker.runner import CheckSuite, ComplianceChecker

DEFAULT_TESTS = ["cf:1.10", "acdd:1.3"]
DEFAULT_FORMATS = ["text", "html"]
FORMAT_EXTENSIONS = {
    "text": ".txt",
    "html": ".html",
    "json": ".json",
    "json_new": ".json",
}


def _coerce_nc_attr(value: object) -> object:
    """Coerce a JSON attribute value into a type netCDF4 accepts."""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, dict):
        return json.dumps(value)
    if isinstance(value, list):
        if not value:
            return ""
        if all(isinstance(v, bool) for v in value):
            return np.asarray([int(v) for v in value], dtype=np.int8)
        if all(isinstance(v, (int, float)) for v in value):
            return np.asarray(value)
        return [str(v) for v in value]
    return value


def _parse_zarr_fill_value(fill_value: object, dtype: object) -> object:
    """Convert a Zarr v3 JSON fill_value to a netCDF4-compatible fill_value."""
    if fill_value is None or dtype is str:
        return None
    if isinstance(fill_value, str):
        special = {"NaN": np.nan, "Infinity": np.inf, "-Infinity": -np.inf}
        if fill_value in special:
            return np.dtype(dtype).type(special[fill_value])
        return None
    return np.dtype(dtype).type(fill_value)


def _zarr_dtype_to_nc(zarr_dtype: str) -> object:
    """Map a Zarr v3 data_type name to a netCDF4/NumPy dtype."""
    if zarr_dtype == "string":
        return str
    if zarr_dtype == "bool":
        return np.int8
    return np.dtype(zarr_dtype)


def build_nc_proxy_from_zarr_json(zarr_json_path: Path, nc_out_path: Path) -> None:
    """Build a lightweight NetCDF4 metadata proxy from Zarr v3 consolidated metadata."""
    meta = json.loads(zarr_json_path.read_text())
    if meta.get("zarr_format") != 3 or "consolidated_metadata" not in meta:
        raise ValueError(
            f"{zarr_json_path} does not look like a Zarr v3 consolidated zarr.json"
        )

    arrays = meta["consolidated_metadata"].get("metadata", {})
    dims: set[str] = set()
    for arr_meta in arrays.values():
        if arr_meta.get("node_type") != "array":
            continue
        for dim_name in arr_meta.get("dimension_names") or []:
            if dim_name:
                dims.add(dim_name)

    with netCDF4.Dataset(nc_out_path, "w", format="NETCDF4") as ds:
        for k, v in (meta.get("attributes") or {}).items():
            if v is not None:
                ds.setncattr(k, _coerce_nc_attr(v))

        # Use size 1 per dimension so the metadata proxy stays tiny and fast.
        for dim_name in sorted(dims):
            ds.createDimension(dim_name, 1)

        for var_name, arr_meta in arrays.items():
            if arr_meta.get("node_type") != "array":
                continue
            nc_dtype = _zarr_dtype_to_nc(arr_meta["data_type"])
            var_dims = tuple(arr_meta.get("dimension_names") or ())
            fill_val = _parse_zarr_fill_value(arr_meta.get("fill_value"), nc_dtype)

            create_kwargs = {}
            if fill_val is not None:
                create_kwargs["fill_value"] = fill_val

            var = ds.createVariable(var_name, nc_dtype, var_dims, **create_kwargs)
            for k, v in (arr_meta.get("attributes") or {}).items():
                if k == "_FillValue" or v is None:
                    continue
                var.setncattr(k, _coerce_nc_attr(v))


def resolve_zarr_json(input_path: Path) -> Path | None:
    """Return the Zarr v3 zarr.json path if input_path is a Zarr store or JSON."""
    if input_path.is_dir():
        candidate = input_path / "zarr.json"
        if candidate.is_file():
            return candidate
        return None
    if input_path.suffix == ".json":
        return input_path
    return None


def default_output_base(input_path: Path) -> Path:
    """Compute default report base path (without extension) alongside the dataset."""
    name = input_path.name
    for suffix in (".zarr.json", ".zarr", ".json", ".nc"):
        if name.endswith(suffix):
            stem = name[: -len(suffix)]
            break
    else:
        stem = input_path.stem
    return input_path.parent / f"{stem}.compliance_report"


def run_checks(
    nc_path: Path,
    tests: list[str],
    criteria: str,
    formats: list[str],
    output_base: Path,
    verbose: int,
) -> tuple[bool, list[Path]]:
    check_suite = CheckSuite()
    check_suite.load_all_available_checkers()

    output_base.parent.mkdir(parents=True, exist_ok=True)
    if len(formats) == 1:
        out_path = Path(f"{output_base}{FORMAT_EXTENSIONS[formats[0]]}")
        out_arg = str(out_path)
    else:
        # ComplianceChecker strips the last extension when writing multiple formats.
        out_arg = f"{output_base}.out"

    passed, _errors = ComplianceChecker.run_checker(
        str(nc_path),
        tests,
        verbose=verbose,
        criteria=criteria,
        output_filename=out_arg,
        output_format=formats,
    )

    written_files = [Path(f"{output_base}{FORMAT_EXTENSIONS[fmt]}") for fmt in formats]
    return passed, written_files


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run IOOS compliance-checker (CF/ACDD) on a NetCDF or Zarr v3 dataset."
    )
    parser.add_argument(
        "dataset",
        type=Path,
        help="Path to NetCDF (.nc), Zarr v3 (.zarr dir), or consolidated zarr.json",
    )
    parser.add_argument(
        "-t",
        "--test",
        action="append",
        dest="tests",
        help="Compliance test suite to run (repeatable; default: cf:1.10, acdd:1.3)",
    )
    parser.add_argument(
        "-c",
        "--criteria",
        choices=["lenient", "normal", "strict"],
        default="normal",
        help="Checker strictness criteria (default: normal)",
    )
    parser.add_argument(
        "-f",
        "--format",
        action="append",
        dest="formats",
        choices=["text", "html", "json", "json_new"],
        help="Output format(s) from compliance-checker (repeatable; default: text, html)",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        type=int,
        choices=[0, 1, 2],
        default=1,
        help="Native compliance-checker verbosity level (default: 1)",
    )
    parser.add_argument(
        "-o",
        "--output-base",
        type=Path,
        default=None,
        help="Base output path without extension (default: alongside input dataset)",
    )
    parser.add_argument(
        "--check-exit-code",
        action="store_true",
        help="Exit with code 1 if compliance-checker reports non-compliant",
    )
    args = parser.parse_args()

    if not args.dataset.exists():
        sys.exit(f"Dataset not found: {args.dataset}")

    tests = args.tests or DEFAULT_TESTS
    formats = args.formats or DEFAULT_FORMATS
    output_base = args.output_base or default_output_base(args.dataset)
    zarr_json_path = resolve_zarr_json(args.dataset)

    with tempfile.TemporaryDirectory() as tmpdir:
        if zarr_json_path is not None:
            nc_path = Path(tmpdir) / f"{output_base.name.removesuffix('.compliance_report')}.zarr.nc"
            build_nc_proxy_from_zarr_json(zarr_json_path, nc_path)
        else:
            nc_path = args.dataset

        passed, written_files = run_checks(
            nc_path=nc_path,
            tests=tests,
            criteria=args.criteria,
            formats=formats,
            output_base=output_base,
            verbose=args.verbose,
        )

    for path in written_files:
        print(f"Saved: {path}")

    if args.check_exit_code and not passed:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
