import getpass
import json
import os
import platform
import re
import socket
import subprocess
import textwrap

from datetime import datetime, timezone
from urllib.parse import urlparse

import numpy as np
import pandas as pd

from tidal_fvcom.citation_manager import format_references, format_standard_citation
from tidal_fvcom import gis_boundary_manager

WORD_WRAP_WIDTH = 80


def parse_model_forcing_configuration(original_attrs):
    """
    Parse model forcing configuration from FVCOM original_attrs string.
    """
    result = {
        "included": [],
        "excluded": [],
        "summary_text": "",
        "description_text": "",
    }

    # Split into lines for simple parsing
    lines = original_attrs.split("\n")

    for line in lines:
        # River forcing
        if ":River_Forcing" in line:
            if "THERE ARE NO RIVERS" in line:
                result["excluded"].append("river forcing")
            elif "THERE ARE" in line and "RIVERS" in line:
                # Rivers are included, reference the original attribute
                result["included"].append(
                    "river forcing (see global attribute `original_River_Forcing` for complete list)"
                )

        # Groundwater forcing
        elif ":GroundWater_Forcing" in line:
            if "OFF" in line:
                result["excluded"].append("groundwater forcing")

        # Surface heat forcing
        elif ":Surface_Heat_Forcing" in line:
            if "OFF" in line:
                result["excluded"].append("surface heat forcing")

        # Surface wind forcing
        elif ":Surface_Wind_Forcing" in line:
            if "OFF" in line:
                result["excluded"].append("surface wind forcing")

        # Precipitation/evaporation forcing
        elif ":Surface_PrecipEvap_Forcing" in line:
            if "OFF" in line:
                result["excluded"].append("precipitation and evaporation forcing")

    # Generate summary text (concise)
    # Build a single sentence: "According to the model configuration, explicitly included is/are X and explicitly excluded are Y."
    included_text = ""
    excluded_text = ""

    if result["included"]:
        # Use "is" for singular, "are" for plural
        verb = "is" if len(result["included"]) == 1 else "are"
        included_text = f"explicitly included {verb} {', '.join(result['included'])}"

    if result["excluded"]:
        excluded_text = f"explicitly excluded are {', '.join(result['excluded'])}"

    # Combine into single sentence
    if included_text and excluded_text:
        result["summary_text"] = (
            f"According to the model configuration, {included_text} and {excluded_text}."
        )
    elif included_text:
        result["summary_text"] = (
            f"According to the model configuration, {included_text}."
        )
    elif excluded_text:
        result["summary_text"] = (
            f"According to the model configuration, {excluded_text}."
        )
    else:
        # Should not happen, but handle gracefully
        result["summary_text"] = (
            "According to the model configuration, no forcing information available."
        )

    # Generate description text (same as summary for now)
    result["description_text"] = result["summary_text"]

    return result


def get_system_info():
    """Get detailed system information."""
    try:
        return {
            "hostname": socket.gethostname(),
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "python_version": platform.python_version(),
        }

    except Exception as e:
        print(f"Error getting system info: {e}")
        return None


def get_history_string():
    """Generate a detailed history string with all system information."""
    try:
        username = getpass.getuser()
        timestamp = datetime.now(timezone.utc).isoformat()
        sys_info = get_system_info()

        if sys_info:
            system_details = (
                f"on {sys_info['hostname']} "
                f"(OS: {sys_info.get('os_name', sys_info['system'])}, "
                f"Kernel: {sys_info['release']}, "
                f"Architecture: {sys_info['machine']}, "
                f"Processor: {sys_info['processor']}, "
                f"Python: {sys_info['python_version']})"
            )
        else:
            system_details = ""

        return f"Ran by {username} {system_details} at {timestamp}"
    except Exception as e:
        print(f"Error generating history string: {e}")
        return None


def run_git_command(command):
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=True,
            shell=True,  # Note: Be careful with shell=True in production code
        )
        return result.stdout.strip()
    except subprocess.CalledProcessError as e:
        print(f"Git command failed: {e}")
        return None


def extract_git_repo_versioning(remote_name="public", repository_url=None):
    try:
        # Get the current commit SHA
        sha = run_git_command("git rev-parse HEAD")
        if not sha:
            raise ValueError("Could not get commit SHA")

        if repository_url:
            origin_url = repository_url.rstrip("/")
        else:
            # Get the remote URL
            origin_url = run_git_command(f"git config --get remote.{remote_name}.url")
            if not origin_url:
                raise ValueError(f"Could not get remote {remote_name} URL")

            # Handle different URL formats
            if origin_url.startswith("git@"):
                # Convert SSH format to HTTPS
                # Handles both github.com and custom domains like github.nlr.gov
                ssh_parts = origin_url.split("@")[1].split(":")
                domain = ssh_parts[0]
                path = ssh_parts[1]
                if path.endswith(".git"):
                    path = path[:-4]
                origin_url = f"https://{domain}/{path}"
            elif origin_url.startswith("https://"):
                # Already in HTTPS format, just remove .git if present
                if origin_url.endswith(".git"):
                    origin_url = origin_url[:-4]

        # Create the full URL with commit SHA
        code_url = f"{origin_url}/tree/{sha}"

        # Validate the URL structure
        try:
            parsed_url = urlparse(code_url)
            if not all([parsed_url.scheme, parsed_url.netloc, parsed_url.path]):
                raise ValueError("Invalid URL structure")
        except Exception:
            raise ValueError(f"Invalid URL generated: {code_url}")

        return {"code_url": code_url, "code_version": sha}
    except Exception as e:
        print(f"Error getting git info: {e}")
        return None


def compute_geospatial_bounds(ds, config, location, crs_string=None):
    """
    Compute geospatial bounds and related quantities from an xarray dataset
    with an unstructured grid.

    This function delegates to gis_boundary_manager.compute_mesh_boundary()
    which extracts the actual exterior boundary polygon from the triangular
    mesh connectivity, rather than just computing a simple bounding box.

    Parameters
    ----------
    ds : xarray.Dataset
        Input dataset containing latitude and longitude coordinates.
        Must have units specified for both coordinates.
    config : dict
        Configuration dictionary
    location : str or dict
        Location key or location configuration dict
    crs_string : str, optional
        The coordinate reference system string. If None, will attempt to
        read from ds.attrs['geospatial_bounds_crs']

    Returns
    -------
    dict
        Dictionary containing computed geospatial quantities following ACDD conventions.
        For unstructured grids, resolution fields are left as None since there is no
        uniform targeted spacing.

    Raises
    ------
    ValueError
        If required units are missing from coordinates
        If CRS string is not available in either input parameter or dataset attributes
    """
    # Delegate to gis_boundary_manager which handles:
    # - Extracting boundary from triangular mesh
    # - IDL normalization for Aleutian Islands
    # - Caching results
    return gis_boundary_manager.compute_mesh_boundary(ds, config, location, crs_string)


def convert_fvcom_history_to_iso_datetime(history_string: str) -> str:
    """
    Convert a string containing date and time information from xarray history attribute
    to ISO format datetime string using pandas.

    Args:
        history_string (str): Input string containing date and time information
            Example: "model started at: 28/02/2024   14:16"

    Returns:
        str: ISO format datetime string (YYYY-MM-DDTHH:MM:SS)

    Raises:
        ValueError: If date or time cannot be extracted from the input string
    """
    # Regular expressions for various date formats
    date_patterns = [
        r"(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})",  # DD/MM/YYYY or DD-MM-YYYY
        r"(\d{4})[/-](\d{1,2})[/-](\d{1,2})",  # YYYY/MM/DD or YYYY-MM-DD
    ]

    # Regular expression for time format
    time_pattern = r"(\d{1,2})[:]?(\d{2})(?:[:]?(\d{2}))?"

    # Extract date
    date_match = None
    date_format = None

    for pattern in date_patterns:
        match = re.search(pattern, history_string)
        if match:
            date_match = match
            # Determine if it's YYYY first or last
            if len(match.group(3)) == 4:  # DD/MM/YYYY format
                date_format = "%d/%m/%Y"
                date_str = f"{match.group(1)}/{match.group(2)}/{match.group(3)}"
            elif len(match.group(1)) == 4:  # YYYY/MM/DD format
                date_format = "%Y/%m/%d"
                date_str = f"{match.group(1)}/{match.group(2)}/{match.group(3)}"
            else:  # DD/MM/YY format
                date_format = "%d/%m/%y"
                date_str = f"{match.group(1)}/{match.group(2)}/{match.group(3)}"
            break

    if not date_match:
        raise ValueError("Could not extract date from input string")

    # Extract time
    time_match = re.search(time_pattern, history_string)
    if not time_match:
        raise ValueError("Could not extract time from input string")

    # Process time components
    hour, minute = time_match.groups()[:2]
    second = time_match.group(3) if time_match.group(3) else "00"
    time_str = f"{hour}:{minute}:{second}"

    # Combine date and time
    datetime_str = f"{date_str} {time_str}"

    try:
        # Use pandas to parse and convert to ISO format
        timestamp = pd.to_datetime(datetime_str, format=f"{date_format} %H:%M:%S")
        return timestamp.isoformat()
    except ValueError as e:
        raise ValueError(f"Invalid date/time components: {str(e)}")


def compute_modification_dates(ds):
    """
    Get date-related attributes for an xarray Dataset.
    Uses 'history' or 'date_created' field for date_created,
    and current timestamp for modifications.

    Parameters:
    ds (xarray.Dataset): Input dataset to extract dates from

    Returns:
    dict: Dictionary of attribute names and their values

    Raises:
    ValueError: If neither 'history' nor 'date_created' attributes exist
    """
    result = {}

    # Try to get date_created from either history or existing date_created
    if "date_created" in ds.attrs:
        result["date_created"] = ds.attrs["date_created"]
    elif "history" in ds.attrs:
        history = ds.attrs["history"]
        result["date_created"] = convert_fvcom_history_to_iso_datetime(history)
    else:
        raise ValueError(
            "Neither 'history' nor 'date_created' attributes found in dataset"
        )

    # Get current time in UTC
    now = datetime.now(timezone.utc)
    current_time_str = now.isoformat()

    # Add remaining attributes
    result["date_modified"] = current_time_str
    result["date_metadata_modified"] = current_time_str

    return result


def compute_vertical_attributes(ds):
    """
    Compute vertical attributes for an FVCOM dataset with sigma layers.

    Parameters:
    ds (xarray.Dataset): Input dataset containing bathymetry and sigma layer variables

    Returns:
    dict: Dictionary of vertical attribute names and their values
    """
    vertical_attrs = {}

    # Get bathymetry values from both h and h_center
    h_values = []
    h_var = None
    if "h" in ds:
        h_values.extend(ds.h.values)
        h_var = ds.h
    if "h_center" in ds:
        h_values.extend(ds.h_center.values)
        if h_var is None:
            h_var = ds.h_center

    # Get units and positive direction from bathymetry attributes if available
    if h_var is not None:
        vertical_attrs["geospatial_vertical_units"] = h_var.attrs.get("units", None)
        vertical_attrs["geospatial_vertical_positive"] = h_var.attrs.get(
            "positive", None
        )
    else:
        vertical_attrs["geospatial_vertical_units"] = None
        vertical_attrs["geospatial_vertical_positive"] = None

    # Get maximum water level from zeta if available
    max_elevation = 0  # Default to 0 if no zeta
    if "zeta" in ds:
        max_elevation = float(np.nanmax(ds.zeta.values))

    if h_values:
        # Maximum depth is the deepest bathymetry point
        max_depth = float(np.nanmax(h_values))
        # Minimum is surface (including maximum water elevation)
        min_depth = -max_elevation  # Negative because depth is positive down

        vertical_attrs["geospatial_vertical_min"] = min_depth
        vertical_attrs["geospatial_vertical_max"] = max_depth
    else:
        vertical_attrs["geospatial_vertical_min"] = None
        vertical_attrs["geospatial_vertical_max"] = None

    # Compute vertical resolution if we have sigma layer information
    if "siglay_center" in ds:
        # Get number of sigma layers
        n_layers = ds.siglay_center.shape[0]

        vertical_attrs["geospatial_vertical_resolution"] = (
            f"Variable ({n_layers} sigma layers)"
        )
    else:
        vertical_attrs["geospatial_vertical_resolution"] = None

    # Set CRS based on sigma coordinates
    if "siglay_center" in ds and "standard_name" in ds.siglay_center.attrs:
        vertical_attrs["geospatial_bounds_vertical_crs"] = ds.siglay_center.attrs[
            "standard_name"
        ]
    else:
        vertical_attrs["geospatial_bounds_vertical_crs"] = None

    # Set vertical origin based on zeta standard_name if available
    if "zeta" in ds and "standard_name" in ds.zeta.attrs:
        if ds.zeta.attrs["standard_name"] == "sea_surface_height_above_geoid":
            vertical_attrs["geospatial_vertical_origin"] = "geoid"
        else:
            vertical_attrs["geospatial_vertical_origin"] = None
    else:
        vertical_attrs["geospatial_vertical_origin"] = None

    return vertical_attrs


def validate_attribute_changes(
    ds, new_attrs, allowed_changing_keys, geospatial_degree_tolerance=0.0001
):
    """
    Validate that only allowed global attributes are being changed in the dataset.
    Parameters:
    -----------
    ds : xarray.Dataset
        The original dataset with current attributes
    new_attrs : dict
        Dictionary of new attributes to be added/updated
    allowed_changing_keys : list
        List of attribute names that are allowed to change
    geospatial_degree_tolerance : float, optional
        Tolerance for comparing geospatial attributes that can be converted to floats.
        Default is 0.0001 degrees.
    Returns:
    --------
    bool
        True if all changes are valid
    Raises:
    -------
    ValueError
        If attributes that are not in allowed_changing_keys are being modified,
        or if geospatial attributes differ by more than the tolerance
    KeyError
        If new_attrs contains keys that don't exist and aren't in allowed_changing_keys
    """
    # Define the geospatial bounds attributes that need tolerance checking
    geospatial_bounds_attrs = {
        "geospatial_lat_max",
        "geospatial_lat_min",
        "geospatial_lon_max",
        "geospatial_lon_min",
    }

    current_attrs = ds.attrs
    changing_keys = []

    for key, new_value in new_attrs.items():
        if key in current_attrs:
            # Special case for geospatial bounds attributes
            if key in geospatial_bounds_attrs:
                try:
                    old_val = float(current_attrs[key])
                    new_val = float(new_value)
                    difference = abs(old_val - new_val)
                    if difference > geospatial_degree_tolerance:
                        if key in allowed_changing_keys:
                            error_msg = (
                                f"Geospatial bounds attribute '{key}' change exceeds tolerance:\n"
                                f"  Existing value: {old_val}\n"
                                f"  New value: {new_val}\n"
                                f"  Difference: {difference}\n"
                                f"  Maximum allowed difference: {geospatial_degree_tolerance}"
                            )
                            raise ValueError(error_msg)
                        changing_keys.append(key)
                    continue
                except (ValueError, TypeError):
                    pass

            # Special case for geospatial_bounds (POLYGON string)
            elif key == "geospatial_bounds":
                try:
                    # Extract coordinates from the POLYGON string
                    def extract_coords(polygon_str):
                        coords_str = polygon_str.split("((")[1].split("))")[0]
                        coords_pairs = coords_str.split(",")
                        coords = []
                        for pair in coords_pairs:
                            lon, lat = map(float, pair.strip().split())
                            coords.append((lon, lat))
                        return coords

                    old_coords = extract_coords(current_attrs[key])
                    new_coords = extract_coords(new_value)

                    # Check if coordinates are within tolerance
                    if len(old_coords) != len(new_coords):
                        changing_keys.append(key)
                    else:
                        for (old_lon, old_lat), (new_lon, new_lat) in zip(
                            old_coords, new_coords
                        ):
                            if (
                                abs(old_lon - new_lon) > geospatial_degree_tolerance
                                or abs(old_lat - new_lat) > geospatial_degree_tolerance
                            ):
                                if key in allowed_changing_keys:
                                    error_msg = (
                                        f"Geospatial bounds POLYGON coordinates change exceeds tolerance:\n"
                                        f"  Old coordinates: {old_coords}\n"
                                        f"  New coordinates: {new_coords}\n"
                                        f"  Maximum allowed difference: {geospatial_degree_tolerance}"
                                    )
                                    raise ValueError(error_msg)
                                changing_keys.append(key)
                                break
                    continue
                except (ValueError, TypeError, IndexError):
                    pass

            # General case for other geospatial attributes
            elif "geospatial" in key.lower():
                try:
                    old_val = float(current_attrs[key])
                    new_val = float(new_value)
                    difference = abs(old_val - new_val)
                    if difference > geospatial_degree_tolerance:
                        if key in allowed_changing_keys:
                            error_msg = (
                                f"Geospatial attribute '{key}' change exceeds tolerance:\n"
                                f"  Existing value: {old_val}\n"
                                f"  New value: {new_val}\n"
                                f"  Difference: {difference}\n"
                                f"  Maximum allowed difference: {geospatial_degree_tolerance}"
                            )
                            raise ValueError(error_msg)
                        changing_keys.append(key)
                    continue
                except (ValueError, TypeError):
                    pass

            # Normal comparison for non-geospatial attributes
            if current_attrs[key] != new_value:
                changing_keys.append(key)
        else:
            # New key being added
            changing_keys.append(key)

    # Find unauthorized changes
    unauthorized_changes = set(changing_keys) - set(allowed_changing_keys)
    if unauthorized_changes:
        error_msg = (
            f"Attempting to modify restricted attributes: {sorted(unauthorized_changes)}\n"
            f"Only these attributes can be modified: {sorted(allowed_changing_keys)}"
        )
        raise ValueError(error_msg)
    return True


def compute_file_hash(filepath):
    """Compute SHA-256 hash of a file in chunks to handle large files efficiently.

    Args:
        filepath (str): Path to the file to hash

    Returns:
        str: Hexadecimal string of the SHA-256 hash
    """
    import hashlib

    sha256_hash = hashlib.sha256()
    with open(filepath, "rb") as f:
        # Read in 64kb chunks for memory efficiency with large files
        for byte_block in iter(lambda: f.read(65536), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()


def create_file_metadata(path):
    """Create metadata dictionary for a single file including hash.

    Args:
        path (str): Path to the file

    Returns:
        dict: Dictionary containing filename, path and hash information
    """
    return {
        "filename": os.path.basename(path),
        "path": path,
        "hash": {"algorithm": "SHA-256", "value": compute_file_hash(path)},
    }


def process_input_files(input_files):
    return [create_file_metadata(path) for path in input_files]


def create_input_history_dict(
    ds, data_level, input_files, input_ds_is_original_model_output=False
):
    """Create or update the source files dictionary with file metadata.

    Args:
        ds (xarray.Dataset): The dataset containing existing attributes
        data_level (str): The data level identifier
        input_files (list): List of input file paths
        input_ds_is_original_model_output (bool): Flag indicating if this is original model output

    Returns:
        str: JSON string containing the source files dictionary
    """
    processed_files = process_input_files(input_files)

    if input_ds_is_original_model_output:
        input_history_dict = {
            data_level: processed_files,
        }
    else:
        input_history_dict = json.loads(ds.attrs["input_history_json"])
        input_history_dict[data_level] = processed_files

    return json.dumps(input_history_dict, indent=2, ensure_ascii=False)


def standardize_dataset_global_attrs(
    ds,
    config,
    location,
    data_level,
    input_files,
    input_ds_is_original_model_output=False,
    coordinate_reference_system_string=None,
):
    print("Getting repo info...")
    code_metadata = extract_git_repo_versioning(
        repository_url=config.get("code", {}).get("repository_url")
    )

    config_global_attrs = config["global_attributes"]
    version = f"v{config['dataset']['version']}"

    print("Computing geospatial bounds...")
    geospatial_bounds = compute_geospatial_bounds(
        ds, config, location, coordinate_reference_system_string
    )

    # Add the WKT boundary as a data variable instead of in global attributes
    # This keeps the lengthy polygon string out of the attribute noise
    print("Adding mesh boundary WKT variable...")
    import xarray as xr

    ds["meta_mesh_exterior_boundary_wkt"] = xr.DataArray(
        geospatial_bounds["geospatial_bounds"],
        attrs={
            "long_name": "Mesh Exterior Boundary in WKT Format",
            "description": (
                "Well-Known Text (WKT) representation of the exterior boundary polygon "
                "of the unstructured triangular mesh. This polygon defines the outer "
                "extent of the model domain."
            ),
            "format": "OGC Well-Known Text (WKT)",
            "geometry_type": "POLYGON",
            "crs": geospatial_bounds["geospatial_bounds_crs"],
        },
    )

    print("Computing modification dates...")
    modification_dates = compute_modification_dates(ds)

    print("Computing vertical attributes...")
    vertical_attributes = compute_vertical_attributes(ds)

    # Number of terrain-following sigma layers in this model grid. This varies by
    # location (10 at most sites, 9 at AK Southeast), so derive it from the data
    # rather than hardcoding it in the description text below.
    if "sigma_layer" in ds.sizes:
        n_sigma_layers = int(ds.sizes["sigma_layer"])
    elif "siglay_center" in ds:
        n_sigma_layers = int(ds.siglay_center.shape[0])
    elif "siglay" in ds:
        n_sigma_layers = int(ds.siglay.shape[0])
    else:
        n_sigma_layers = None

    print("Parsing model forcing configuration...")
    forcing_config = parse_model_forcing_configuration(location["original_attrs"])

    # Use json to encode source files as a dict of lists of source files to track provenance
    # print("Computing input_history_json...")
    # if len(input_files) > 0:
    #     input_history_json = create_input_history_dict(
    #         ds, data_level, input_files, input_ds_is_original_model_output
    #     )
    # else:
    input_history_json = None

    # Global attributes that will be recorded in the output dataset in `attrs` (attributes). These metadata are
    # used to record data provenance information (e.g., location, institution, etc),
    # construct datastream and file names (i.e., location_id, dataset_name, qualifier,
    # temporal, and data_level attributes), as well as provide metadata that is useful for
    # data users (e.g., title, description, ... ).
    standardized_attributes = {
        # Source: ACDD
        # A comma-separated list of the conventions that are followed by the dataset.
        # For files that follow this version of ACDD, include the string 'ACDD-1.3'.
        "Conventions": config_global_attrs["Conventions"],
        # Source: ACDD
        # A place to acknowledge various types of support for the project that produced this data.
        "acknowledgement": config_global_attrs["acknowledgement"],
        # Source: Global
        # Where the code is hosted.
        "code_url": code_metadata["code_url"],
        # Source: Global
        # Attribute that will be recorded automatically by the pipeline. A warning will be raised
        # if this is set in the config file. The code_version attribute reads the 'CODE_VERSION'
        # environment variable or parses the git history to determine the version of the code.
        "code_version": config["code"]["version"],
        # Source: IOOS
        # Country of the person or organization that operates a platform or network,
        # which collected the observation data.
        "creator_country": config_global_attrs["creator_country"],
        # Source: ACDD, IOOS
        # The email address of the person (or other creator type specified by the creator_type
        # attribute) principally responsible for creating this data.
        "creator_email": config_global_attrs["creator_email"],
        # Source: ACDD, IOOS
        # The institution of the creator; should uniquely identify the creator's institution.
        # This attribute's value should be specified even if it matches the value of
        # publisher_institution, or if creator_type is institution.
        "creator_institution": config_global_attrs["creator_institution"],
        # Source: IOOS
        # URL for the institution that collected the data. For clarity, it is recommended
        # that this field is specified even if the creator_type is institution and a
        # creator_url is provided.
        "creator_institution_url": config_global_attrs["creator_institution_url"],
        # Source: ACDD
        # The name of the person (or other creator type specified by the creator_type
        # attribute) principally responsible for creating this data.
        "creator_name": config_global_attrs["creator_name"],
        # Source: IOOS
        # IOOS classifier (https://mmisw.org/ont/ioos/sector) that best describes
        # the platform (network) operator's societal sector.
        "creator_sector": config_global_attrs["creator_sector"],
        # Source: IOOS
        # State or province of the person or organization that collected the data.
        "creator_state": config_global_attrs["creator_state"],
        # Source: ACDD
        # Specifies type of creator with one of the following: 'person', 'group',
        # 'institution', or 'position'. If this attribute is not specified, the
        # creator is assumed to be a person.
        "creator_type": config_global_attrs["creator_type"],
        # Source: ACDD, IOOS
        # The URL of the person (or other creator type specified by the creator_type
        # attribute) principally responsible for creating this data.
        "creator_url": config_global_attrs["creator_url"],
        # Source: ACDD
        # The name of any individuals, projects, or institutions that contributed to
        # the creation of this data.
        "contributor_name": config_global_attrs["contributor_name"],
        # Source: ACDD
        # The role of any individuals, projects, or institutions that contributed to
        # the creation of this data.
        "contributor_role": config_global_attrs["contributor_role"],
        # Source: IOOS
        # The URL of the controlled vocabulary used for the contributor_role attribute.
        # The default is "https://vocab.nerc.ac.uk/collection/G04/current/".
        "contributor_role_vocabulary": config_global_attrs[
            "contributor_role_vocabulary"
        ],
        # Source: IOOS
        # The URL of the individuals or institutions that contributed to the creation
        # of this data.
        "contributor_url": config_global_attrs["contributor_url"],
        # Source: Global
        # A string used to indicate the level of processing of the output data. It should be
        # formatted as a letter followed by a number. Typical values for this include:
        # a1 - data is ingested (no qc), b1 - data is ingested and quality checks applied,
        # c1 (or higher) - one or more a* or b* datastreams used to create a higher-level
        # data product. Only lowercase alphanumeric characters are allowed.
        "data_level": data_level,
        # Source: Global
        # A string used to identify the data being produced. Ideally resembles a shortened
        # lowercase version of the title. Only lowercase alphanumeric characters and '_'
        # are allowed.
        "dataset_name": f"{config['dataset']['name']}.{location['output_name'].lower()}.{version}",
        # Source: Global
        # Typically used as a label that uniquely identifies this data product from any
        # other data product. For file-based storage systems, the datastream attribute
        # is typically used to generate directory structures.
        # :datastream = cpr.wave_stats.c1 ;
        "datastream": f"{config['dataset']['name']}.{location['output_name'].lower()}.{data_level}.{version}",
        # Source: Global, ACDD
        # A user-friendly description of the dataset. It should provide enough context
        # about the data for new users to quickly understand how the data can be used.
        # ORIGINAL VERSION:
        # "description": textwrap.fill(
        #     f"""
        # High Resolution Tidal Hindcast (US_tidal) dataset for {location["label"]}, a strategically selected U.S. coastal location
        # with significant tidal energy potential, part of the standardized US Tidal hindcast dataset. Funded by the
        # U.S. Department of Energy, Hydropower and Hydrokinetic Office (H2O)
        # Marine Energy Resource Assessment and Characterization project and developed by Pacific Northwest National Laboratory (PNNL)
        # and National Laboratory of the Rockies (NLR) following IEC TC 114 best practices.
        # This dataset contains 1 year ({location["start_date_utc"]} to {location["end_date_utc"]}) of {location["temporal_resolution"]}
        # resolved eastward sea water velocity (u) [m/s], northward sea water velocity (v) [m/s], surface elevation [m] from NAVD88,
        # and calculated values including sea water speed [m/s], sea water velocity to direction [deg clockwise from true north], power density [W/m²],
        # layer depths [m] below surface, and total depth [m] from surface across 10 vertical sigma layers.
        # PNNL used {config["model_specification"]["model_version"]}, a finite volume coastal ocean model, to generate data and
        # validated data against available Acoustic Doppler Current Profiler (ADCP) measurements as described in
        # {location["citation"]}. NLR performed data standardization, documentation, and publication using its Kestrel
        # HPC to produce full fidelity and summarized data products using software available at {code_metadata["code_url"]}.
        # The model uses an unstructured triangular 3d layered mesh topology with 10 vertical coordinate (sigma) layers that adjust dynamically with
        # tides. Model results are computed at volume centroids with coordinates in WGS84 (EPSG:4326) format. Boundary
        # conditions incorporate 12 tidal constituents from OSU TPXO tide model. Atmospheric forcing is provided
        # by ERA5/CFSv2 wind data. This dataset meets IEC 62600-201 Stage 1 tidal resource analysis standards, with
        # most tidal energy areas having grid resolution under 500 meters as required. Users should verify local grid
        # resolution for specific analysis requirements.
        # """,
        #     width=WORD_WRAP_WIDTH,
        # ),
        "description": textwrap.fill(
            f"""
High-resolution tidal energy resource hindcast for {location["label"]}, developed under the U.S. Department of Energy Hydropower and
Hydrokinetic Office Marine Energy Resource Assessment and Characterization project following {format_standard_citation("iec_62600_201")}. This hindcast
provides one year ({location["start_date_utc"]} to {location["end_date_utc"]}) of {location["temporal_resolution"]} resolved model output
including eastward sea water velocity (u) [m/s], northward sea water velocity (v) [m/s], sea surface elevation [m] relative to NAVD88,
sea water speed [m/s], sea water velocity to direction [degrees clockwise from true north], kinetic power density [W/m²], layer depths
below surface [m], and total water column depth [m] across {n_sigma_layers} vertical sigma layers. Pacific Northwest National Laboratory generated
hindcast results using {config["model_specification"]["model_version"]}, a finite volume coastal ocean model with an unstructured
triangular mesh topology. The model employs {n_sigma_layers} terrain-following sigma coordinate layers that adjust dynamically with tidal elevation,
where layer thickness varies proportionally to total water depth. Model outputs are computed at volume centroids that use WGS84 (EPSG:4326)
to define the X and Y coordinates and Z coordinates are calculated relative to NAVD88. Boundary conditions incorporate 12 tidal constituents from the OSU TPXO global tide model. {forcing_config["description_text"]}
Model validation against available Acoustic Doppler Current Profiler (ADCP) measurements is documented in {location["citation"]}
The National Laboratory of the Rockies performed data standardization, quality control, and publication using Kestrel HPC resources and
software available at {code_metadata["code_url"]}. This dataset meets Stage 1 requirements* defined by {format_standard_citation("iec_62600_201")}
for investigating the scale and attributes of the tidal energy resource to assess the feasibility of constructing tidal energy arrays,
with spatial resolution predominantly under 500 meters in areas of significant tidal energy potential. *Stage 1 compliance applies where
grid resolution is under 500 meters, predominantly in areas of significant tidal energy potential.
""".strip(),
            width=WORD_WRAP_WIDTH,
            break_long_words=False,
            break_on_hyphens=False,
        ),
        # Source: Global
        # The DOI that has been registered for this dataset, if applicable.
        "doi": config_global_attrs["doi"],
        # Source: Global, ACDD, IOOS
        # Omitted: CF featureType applies only to Discrete Sampling Geometries
        # (point/station observations), not 3D UGRID unstructured mesh models.
        # https://cfconventions.org/Data/cf-conventions/cf-conventions-1.14/cf-conventions.html#_features_and_feature_types
        # "featureType": config_global_attrs["featureType"],
        # Source: ACDD
        # Describes the data's 2D or 3D geospatial extent in OGC's Well-Known Text (WKT)
        # Geometry format. The actual WKT polygon is stored in the meta_mesh_exterior_boundary_wkt
        # variable to reduce attribute noise.
        "geospatial_bounds": "See meta_mesh_exterior_boundary_wkt variable for actual boundary polygon",
        # Source: ACDD
        # The coordinate reference system (CRS) of the point coordinates in the
        # geospatial_bounds attribute.
        "geospatial_bounds_crs": geospatial_bounds["geospatial_bounds_crs"],
        # Source: ACDD
        # Describes a simple upper latitude limit; Geospatial_lat_max specifies the
        # northernmost latitude covered by the dataset.
        "geospatial_lat_max": geospatial_bounds["geospatial_lat_max"],
        # Source: ACDD
        # Describes a simple lower latitude limit; Geospatial_lat_min specifies the
        # southernmost latitude covered by the dataset.
        "geospatial_lat_min": geospatial_bounds["geospatial_lat_min"],
        # Source: ACDD
        # Units for the latitude axis described in 'geospatial_lat_min' and
        # 'geospatial_lat_max' attributes.
        "geospatial_lat_units": geospatial_bounds["geospatial_lat_units"],
        # Source: ACDD
        # Information about the targeted spacing of points in latitude.
        "geospatial_lat_resolution": geospatial_bounds["geospatial_lat_resolution"],
        # Source: ACDD
        # Describes a simple longitude limit; geospatial_lon_max specifies the
        # easternmost longitude covered by the dataset.
        "geospatial_lon_max": geospatial_bounds["geospatial_lon_max"],
        # Source: ACDD
        # Describes a simple longitude limit; geospatial_lon_min specifies the
        # westernmost longitude covered by the dataset.
        "geospatial_lon_min": geospatial_bounds["geospatial_lon_min"],
        # Source: ACDD
        # Units for the longitude axis described in 'geospatial_lon_min' and
        # 'geospatial_lon_max' attributes.
        "geospatial_lon_units": geospatial_bounds["geospatial_lon_units"],
        # Source: ACDD
        # Information about the targeted spacing of points in longitude.
        "geospatial_lon_resolution": geospatial_bounds["geospatial_lon_resolution"],
        # Source: ACDD
        # The vertical coordinate reference system (CRS) for the Z axis of the point
        # coordinates in the geospatial_bounds attribute.
        "geospatial_bounds_vertical_crs": vertical_attributes[
            "geospatial_bounds_vertical_crs"
        ],
        # Source: ACDD
        # Describes the numerically larger vertical limit.
        "geospatial_vertical_max": vertical_attributes["geospatial_vertical_max"],
        # Source: ACDD
        # Describes the numerically smaller vertical limit.
        "geospatial_vertical_min": vertical_attributes["geospatial_vertical_min"],
        # Source: ACDD
        # Describes the vertical origin
        "geospatial_vertical_origin": vertical_attributes["geospatial_vertical_origin"],
        # Source: ACDD
        # One of 'up' or 'down'. If up, vertical values are interpreted as 'altitude'.
        # If down, vertical values are interpreted as 'depth'.
        "geospatial_vertical_positive": vertical_attributes[
            "geospatial_vertical_positive"
        ],
        # Source: ACDD
        # Information about the targeted vertical spacing of points.
        "geospatial_vertical_resolution": vertical_attributes[
            "geospatial_vertical_resolution"
        ],
        # Source: ACDD
        # Units for the vertical axis.
        # "geospatial_vertical_units": "meters",
        "geospatial_vertical_units": vertical_attributes["geospatial_vertical_units"],
        # Source: Global
        # Attribute that will be recorded automatically by the pipeline.
        "history": get_history_string(),  # "Ran by jmcvey3 at 2024-03-28T15:41:04.600578",
        # Source: ACDD, IOOS
        # An identifier for the data set, provided by and unique within its naming
        # authority. The combination of the 'naming_authority' and the 'id' should
        # be globally unique.
        "id": f"{location['output_name']}.{config['dataset']['name']}.v{config['dataset']['version']}",
        # Source: IOOS
        # URL for background information about this dataset.
        "infoURL": config_global_attrs["infoURL"],
        # Source: CF, ACDD
        # Institution where the original data was produced.
        "institution": config_global_attrs["institution"],
        # Source: Global
        "inputs": str(input_files),
        "input_history_json": input_history_json,
        # Source: ACDD
        # Name of the contributing instrument(s) or sensor(s) used to create this
        # data set or product.
        "instrument": None,
        # Source: ACDD
        # Controlled vocabulary for the names used in the 'instrument' attribute.
        "instrument_vocabulary": None,
        # Source: ACDD
        # A comma-separated list of key words and/or phrases.
        "keywords": config_global_attrs["keywords"],
        # Source: ACDD
        # If you are using a controlled vocabulary for the words/phrases in your
        # 'keywords' attribute, this is the unique name or identifier of the
        # vocabulary from which keywords are taken.
        "keywords_vocabulary": None,
        # Source: ACDD, IOOS
        # Provide the URL to a standard or specific license, enter 'Freely
        # Distributed' or 'None', or describe any restrictions to data access
        # and distribution in free text.
        "license": config_global_attrs["license"],
        # Source: Global
        # A label or acronym for the location where the data were obtained from.
        # Only alphanumeric characters and '_' are allowed.
        # "location_id": "cpr",
        # "make_model": "Sofar Spotter2",
        # Source: ACDD, IOOS
        # The organization that provides the initial id for the dataset.
        # "naming_authority": "gov.pnnl.sequim",
        "naming_authority": config_global_attrs["naming_authority"],
        # Source: ACDD, IOOS
        # Name of the platform(s) that supported the sensor data used to create this
        # data set or product.
        # "platform": "wave_buoy",
        # Source: IOOS
        # An optional, short identifier for the platform, if the data provider
        # prefers to define an id that differs from the dataset identifier.
        # "platform_id": None,
        # Source: IOOS
        # A descriptive, long name for the platform used in collecting the data.
        # "platform_name": None,
        # Source: ACDD, IOOS
        # Controlled vocabulary for the names used in the 'platform' attribute.
        # "platform_vocabulary": "http://mmisw.org/ont/ioos/platform",
        # Source: Global
        # Optional attribute used to cite other data, algorithms, etc. as needed.
        "references": f"{location['citation']} {format_references(['iec_62600_201'])}",
        # Source: Global
        # An optional string which distinguishes these data from other datasets
        # produced by the same instrument.
        # "qualifier": None,
        # Source: Global
        # An optional string which describes the temporal resolution of the data.
        "temporal": location["temporal_resolution"],
        # Source: ACDD
        # The data type, as derived from Unidata's Common Data Model Scientific Data types.
        # "cdm_data_type": None,
        # Source: ACDD
        # Miscellaneous information about the data, not captured elsewhere.
        "comment": config_global_attrs["comment"],
        # Source: ACDD
        # The date on which this version of the data was created.
        "date_created": modification_dates["date_created"],
        # Source: ACDD
        # The date on which this data was formally issued.
        "date_issued": config["dataset"]["issue_date"],
        # Source: ACDD
        # The date on which the metadata was last modified.
        "date_metadata_modified": modification_dates["date_metadata_modified"],
        # Source: ACDD
        # The date on which the data was last modified.
        "date_modified": modification_dates["date_modified"],
        # Source: ACDD
        # A URL that gives the location of more complete metadata.
        "metadata_link": config_global_attrs["metadata_link"],
        # Source: ACDD
        # A textual description of the processing (or quality control) level
        # of the data.
        "processing_level": data_level,
        # Source: ACDD
        # Version identifier of the data file or product as assigned by the
        # data creator.
        "product_version": config["dataset"]["version"],
        # Source: ACDD
        # The overarching program(s) of which the dataset is a part.
        "program": config_global_attrs["program"],
        # Source: ACDD
        # The name of the project(s) principally responsible for originating
        # this data.
        "project": config_global_attrs["project"],
        # Source: ACDD
        # A paragraph describing the dataset, analogous to an abstract for a paper.
        # ORIGINAL VERSION:
        # "summary": textwrap.fill(
        #     f"""
        # High Resolution Tidal Hindcast dataset for {location["label"]}, part of the standardized US Tidal hindcast
        # dataset funded by the U.S. Department of Energy, Hydropower and Hydrokinetic Office (H2O)
        # Marine Energy Resource Assessment and Characterization project and developed by Pacific Northwest National Laboratory (PNNL)
        # and National Laboratory of the Rockies (NLR). This dataset
        # supports theoretical and technical resource potential assessments, providing foundational data for practical
        # assessments that incorporate engineering, economic, environmental, and regulatory constraints. Designed to meet IEC 62600-201
        # Stage 1 standards, this publicly accessible dataset supports commercial development, policy analysis, environmental
        # planning, and research applications. This 3D dataset captures tidal energy throughout the water column with
        # 10 depth layers spanning from surface to seafloor, with layer thickness varying proportionally to total water depth.
        # The dataset provides 1 year of {location["temporal_resolution"]} model results of
        # eastward velocity (u) [m/s], northward velocity (v) [m/s], surface elevation [m] from NAVD88, and calculated
        # variables of speed [m/s], flow direction [deg clockwise from true north], power density [W/m²], layer
        # depths [m] below surface, and total depth [m] from surface from {location["start_date_utc"]} to {location["end_date_utc"]}.
        # """,
        #     width=WORD_WRAP_WIDTH,
        # ),
        "summary": textwrap.fill(
            f"""
High-resolution tidal energy resource hindcast for {location["label"]}, developed by Pacific Northwest National Laboratory (PNNL)
and National Laboratory of the Rockies (NLR) under the U.S. Department of Energy Hydropower and Hydrokinetic Office Marine Energy
Resource Assessment and Characterization project. Provides one year ({location["start_date_utc"]} to {location["end_date_utc"]}) of
{location["temporal_resolution"]} three-dimensional hindcast model results including velocity components (u, v) [m/s], surface
elevation [m] from NAVD88, and derived quantities (speed, direction, power density) across {n_sigma_layers} depth layers spanning the water column.
This dataset meets {format_standard_citation("iec_62600_201")} Stage 1 requirements for regional-scale tidal resource
characterization, evaluating the feasibility of developing tidal energy projects by quantifying the available undisturbed resource
across the study area.
""".strip(),
            width=WORD_WRAP_WIDTH,
            break_long_words=False,
            break_on_hyphens=False,
        ),
        # Source: IOOS
        # Country of the person or organization that distributes the data.
        "publisher_country": config_global_attrs["publisher_country"],
        # Source: ACDD, IOOS
        # The email address of the person responsible for publishing the data file
        # or product to users.
        "publisher_email": config_global_attrs["publisher_email"],
        # Source: ACDD, IOOS
        # The institution of the publisher.
        "publisher_institution": config_global_attrs["publisher_institution"],
        # Source: ACDD
        # The name of the person responsible for publishing the data file or
        # product to users.
        "publisher_name": config_global_attrs["publisher_name"],
        # Source: IOOS
        # State or province of the person or organization that distributes the data.
        "publisher_state": config_global_attrs["publisher_state"],
        # Source: ACDD
        # Specifies type of publisher with one of the following: 'person', 'group',
        # 'institution', or 'position'.
        "publisher_type": config_global_attrs["publisher_type"],
        # Source: ACDD, IOOS
        # The URL of the person responsible for publishing the data file or product
        # to users.
        "publisher_url": config_global_attrs["publisher_url"],
        # Source: ACDD
        # The method of production of the original data. If it was model-generated,
        # source should name the model and its version.
        "source": config["model_specification"]["model_version"],
        "title": f"{config['dataset']['label']} for {location['label']}",
    }

    if len(input_files) > 0:
        standardized_attributes["inputs"] = str(input_files)
        standardized_attributes["input_history_json"] = input_history_json

    # Remove key/value pairs where the value is None
    print("Cleaning up attributes...")
    standardized_attributes = {
        k: v for k, v in standardized_attributes.items() if v is not None
    }

    print("Cleaning up attributes...")
    if input_ds_is_original_model_output is True:
        original_attributes = {
            f"original_{key}": value for key, value in ds.attrs.items()
        }

        print("Updating standardized attributes...")
        standardized_attributes.update(original_attributes)

    else:
        allowed_changing_keys = [
            "code_url",
            "data_level",
            "datastream",
            "history",
            "id",
            "inputs",
            "input_history_json",
            "temporal",
            "date_modified",
            "date_metadata_modified",
            "processing_level",
            # Surface elevation, `zeta`, changes for each dataset resulting in a change to this attribute
            "geospatial_vertical_min",
            "geospatial_vertical_max",
        ]

        # Raise an error if there are unexpected attribute changes
        # print("Validating attribute changes...")
        # validate_attribute_changes(ds, standardized_attributes, allowed_changing_keys)

    print("Setting attributes..")
    ds.attrs = standardized_attributes

    print("Returning new dataset...")
    return ds


if __name__ == "__main__":
    # print(standardize_dataset_global_attrs(None, None, None, "a1"))
    import xarray as xr
    from pathlib import Path
    from tidal_fvcom.config import config
    from tidal_fvcom import coord_manager
    from compliance_checker.runner import ComplianceChecker, CheckSuite

    nc_file = Path("data/00_raw/MD_AIS_west_hrBathy_0240.nc")
    print(f"Reading {nc_file} into ds...")
    ds = xr.open_dataset(nc_file, decode_times=False)
    print(ds.attrs)

    # std_coords = coord_manager.standardize_fvcom_coords(ds, None)
    # ds["latc"].values = std_coords["lat_centers"]
    # ds["lonc"].values = std_coords["lon_centers"]
    # ds["lat"].values = std_coords["lat_corners"]
    # ds["lon"].values = std_coords["lon_corners"]

    ds = ds.rename(
        {
            "lat": "lat_node",
            "lon": "lon_node",
            "latc": "lat_center",
            "lonc": "lon_center",
        }
    )

    print(f"Standardizing attrs from {nc_file.name} into ds...")
    ds = standardize_dataset_global_attrs(
        ds,
        config,
        config["location_specification"]["cook_inlet"],
        "a1",
        [str(nc_file)],
        input_ds_is_original_model_output=True,
        coordinate_reference_system_string="CRS_String",
    )

    # Save the modified dataset
    output_file = Path("../data/00_raw/MD_AIS_west_hrBathy_0240_standardized.nc")
    print(f"Saving standardized dataset to {output_file}...")
    ds.to_netcdf(output_file)
    print("Dataset saved!")

    # Check compliance
    print("\n" + "=" * 60)
    print("RUNNING CF COMPLIANCE CHECK")
    print("=" * 60)

    import json

    # Load all available checker classes
    check_suite = CheckSuite()
    check_suite.load_all_available_checkers()

    # Run cf checks
    path = str(output_file)
    checker_names = ["cf"]
    verbose = 1
    criteria = "normal"
    output_filename = "../data/00_raw/compliance_report.json"
    output_format = "json"

    return_value, errors = ComplianceChecker.run_checker(
        path,
        checker_names,
        verbose,
        criteria,
        output_filename=output_filename,
        output_format=output_format,
    )

    # Open the JSON output and get the compliance scores
    with open(output_filename, "r") as fp:
        cc_data = json.load(fp)
        cf_results = cc_data[checker_names[0]]
        scored = cf_results["scored_points"]
        possible = cf_results["possible_points"]

        print("\n" + "=" * 60)
        print("COMPLIANCE ANALYSIS")
        print("=" * 60)
        print(f"Overall Score: {scored}/{possible} ({scored / possible * 100:.1f}%)")
        print(
            f"Issues: {cf_results['high_count']} High Priority, {cf_results['medium_count']} Medium Priority"
        )

        # Show issues that lost points
        high_issues = [
            item
            for item in cf_results["high_priorities"]
            if item["value"][0] < item["value"][1]
        ]
        med_issues = [
            item
            for item in cf_results["medium_priorities"]
            if item["value"][0] < item["value"][1]
        ]

        if high_issues:
            print(f"\nHigh Priority Issues ({len(high_issues)}):")
            for issue in high_issues:
                points_lost = issue["value"][1] - issue["value"][0]
                print(f"  • {issue['name']}: -{points_lost} points")
                if issue["msgs"]:
                    for msg in issue["msgs"][:2]:  # Show first 2 messages
                        print(f"    - {msg}")
                    if len(issue["msgs"]) > 2:
                        print(f"    ... and {len(issue['msgs']) - 2} more")

        if med_issues:
            print(f"\nMedium Priority Issues ({len(med_issues)}):")
            for issue in med_issues:
                points_lost = issue["value"][1] - issue["value"][0]
                print(f"  • {issue['name']}: -{points_lost} points")
                if issue["msgs"]:
                    for msg in issue["msgs"]:
                        print(f"    - {msg}")

        print("\n" + "=" * 60)
        print("SUMMARY")
        print("=" * 60)
        print(f"Score: {scored}/{possible} ({scored / possible * 100:.1f}%)")
        print(f"Status: {'Passed' if not return_value else 'Failed'}")
        print(f"Points to gain: {possible - scored}")

    # Clean up the JSON report file
    Path(output_filename).unlink()

    # Clean up - delete the temporary output file
    print(f"\nCleaning up: deleting {output_file}...")
    output_file.unlink()
    print("Temporary file deleted!")

    print("Done!")

    # Close the dataset
    ds.close()
