import shutil

from pathlib import Path

import pyarrow as pa
import geopandas as gpd
import numpy as np
import pandas as pd
import xarray as xr

from shapely.geometry import Point, Polygon, MultiPolygon

from .atlas_element_filter import apply_me_atlas_element_filter
from . import file_manager, file_name_convention_manager, gis_colors_manager, s3_uri_manager
from .variable_registry import ATLAS_COLUMNS, POLYGON_COLUMNS

# Default optimized for Aleutian Islands (~52-55°N latitude)
# At 53°N, 0.0002° ≈ 13 meters (cos(53°) * 111000 * 0.0002 ≈ 13.4m)
# DATELINE_GAP_DEGREES = 0.0002
DATELINE_GAP_DEGREES = 0.0010  # 65 meters?

REVERSE_ATLAS_COLUMN_ORDER = True

GIS_EXPORT_FORMATS = ["geojson", "gpkg", "parquet"]

# TEMPORARY: The colored GeoJSON write crashes with SIGBUS (exit 135) on Kestrel.
# Only the geo parquet gets fill_color columns and the embedded style until that
# is fixed. Restore with: {"geojson", "gpkg", "parquet"}
COLORED_GIS_FORMATS = {"parquet"}


def get_atlas_columns(reverse=REVERSE_ATLAS_COLUMN_ORDER):
    """Return ordered list of atlas column names, optionally reversing non-polygon columns."""
    polygon_set = set(POLYGON_COLUMNS)
    data_keys = [k for k in ATLAS_COLUMNS if k not in polygon_set]
    if reverse:
        data_keys = data_keys[::-1]
    return POLYGON_COLUMNS + data_keys


# def compute_grid_resolution(df):
#     """Compute FVCOM grid resolution as average edge length"""
#
#     # Convert degrees to radians
#     lat1_rad = np.radians(df["element_corner_1_lat"])
#     lon1_rad = np.radians(df["element_corner_1_lon"])
#     lat2_rad = np.radians(df["element_corner_2_lat"])
#     lon2_rad = np.radians(df["element_corner_2_lon"])
#     lat3_rad = np.radians(df["element_corner_3_lat"])
#     lon3_rad = np.radians(df["element_corner_3_lon"])
#
#     # Earth radius in meters (WGS84)
#     R = 6378137.0
#
#     def haversine_vectorized(lat1, lon1, lat2, lon2):
#         """Vectorized haversine distance calculation"""
#         dlat = lat2 - lat1
#         dlon = lon2 - lon1
#         a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
#         c = 2 * np.arcsin(np.sqrt(a))
#         return R * c
#
#     # Calculate three edge lengths
#     edge1 = haversine_vectorized(lat1_rad, lon1_rad, lat2_rad, lon2_rad)
#     edge2 = haversine_vectorized(lat2_rad, lon2_rad, lat3_rad, lon3_rad)
#     edge3 = haversine_vectorized(lat3_rad, lon3_rad, lat1_rad, lon1_rad)
#
#     # Grid resolution as average edge length, units are meters
#     df["vap_grid_resolution"] = (edge1 + edge2 + edge3) / 3
#
#     return df


def compute_max_to_mean_ratio(df):
    # Convert to consistent float64 before division
    # TODO: Fix this in the calculation of these values in the first place
    speed_95th = df["vap_water_column_95th_percentile_sea_water_speed"].astype(
        "float64"
    )
    power_95th = df["vap_water_column_95th_percentile_sea_water_power_density"].astype(
        "float64"
    )

    df["vap_water_column_sea_water_speed_max_to_mean_ratio"] = (
        speed_95th / df["vap_water_column_mean_sea_water_speed"]
    )
    df["vap_water_column_sea_water_power_density_max_to_mean_ratio"] = (
        power_95th / df["vap_water_column_mean_sea_water_power_density"]
    )

    return df


def detect_dateline_violations(df):
    """
    Add a column to detect which triangular elements cross the dateline
    Args:
        df: DataFrame with element_corner_*_lon columns
    Returns:
        DataFrame with added 'crosses_dateline' boolean column
    """

    def check_triangle_dateline_crossing(row):
        """Check if a single triangle crosses the dateline"""
        lons = [
            row["element_corner_1_lon"],
            row["element_corner_2_lon"],
            row["element_corner_3_lon"],
        ]

        # Check all pairs of vertices for longitude jumps > 180°
        for i in range(3):
            for j in range(i + 1, 3):
                if abs(lons[i] - lons[j]) > 180:
                    return True
        return False

    df = df.copy()
    df["row_crosses_dateline"] = df.apply(check_triangle_dateline_crossing, axis=1)
    return df


def split_dateline_triangle_coords(coords, dateline_gap=None):
    """
    Split a triangle that crosses the dateline into multiple polygons
    Preserves original coordinates - uses geometric splitting with small gap at dateline
    Args:
        coords: List of (lon, lat) tuples for triangle vertices
        dateline_gap: Small gap in degrees to add at dateline (default uses DATELINE_GAP_DEGREES)
    Returns:
        List of Polygon objects
    """
    if dateline_gap is None:
        dateline_gap = DATELINE_GAP_DEGREES

    # Remove closing coordinate if present
    if len(coords) > 3 and coords[0] == coords[-1]:
        coords = coords[:-1]

    if len(coords) != 3:
        return [Polygon(coords + [coords[0]])]

    lons = [c[0] for c in coords]
    lats = [c[1] for c in coords]

    # Check if triangle actually crosses dateline
    crosses_dateline = False
    for i in range(3):
        j = (i + 1) % 3
        if abs(lons[i] - lons[j]) > 180:
            crosses_dateline = True
            break

    if not crosses_dateline:
        return [Polygon(coords + [coords[0]])]

    # Find vertices on each side of dateline
    eastern_vertices = []  # lon >= 0 (or lon > 90 to handle edge cases)
    western_vertices = []  # lon < 0 (or lon < -90 to handle edge cases)

    for lon, lat in coords:
        if lon > 90:  # Clearly eastern hemisphere
            eastern_vertices.append((lon, lat))
        elif lon < -90:  # Clearly western hemisphere
            western_vertices.append((lon, lat))
        else:
            # For edge cases near 0°, use original logic
            if lon >= 0:
                eastern_vertices.append((lon, lat))
            else:
                western_vertices.append((lon, lat))

    # Find intersection points where edges cross the dateline
    intersection_lats = []

    for i in range(3):
        j = (i + 1) % 3
        lon1, lat1 = coords[i]
        lon2, lat2 = coords[j]

        if abs(lon2 - lon1) > 180:
            # Calculate intersection latitude at dateline
            if lon1 > 0 and lon2 < 0:  # East to west
                t = (180 - lon1) / ((lon2 + 360) - lon1)
            elif lon1 < 0 and lon2 > 0:  # West to east
                t = (-180 - lon1) / ((lon2 - 360) - lon1)
            else:
                continue

            int_lat = lat1 + t * (lat2 - lat1)
            intersection_lats.append(int_lat)

    if not intersection_lats:
        return [Polygon(coords + [coords[0]])]

    # Create polygons for each hemisphere
    polygons = []

    # Eastern hemisphere polygon
    if eastern_vertices and intersection_lats:
        eastern_coords = list(eastern_vertices)
        # Add intersection points at eastern dateline (with gap)
        for int_lat in intersection_lats:
            eastern_coords.append((180.0 - dateline_gap, int_lat))

        if len(eastern_coords) >= 3:
            # Sort points to form a proper polygon (counterclockwise)
            center_lon = np.mean([c[0] for c in eastern_coords])
            center_lat = np.mean([c[1] for c in eastern_coords])
            eastern_coords.sort(
                key=lambda p: np.arctan2(p[1] - center_lat, p[0] - center_lon)
            )
            eastern_coords.append(eastern_coords[0])  # Close polygon

            # Validate: ensure no longitude spans > 180°
            lons = [c[0] for c in eastern_coords[:-1]]
            if max(lons) - min(lons) <= 180:
                polygons.append(Polygon(eastern_coords))

    # Western hemisphere polygon
    if western_vertices and intersection_lats:
        western_coords = list(western_vertices)
        # Add intersection points at western dateline (with gap)
        for int_lat in intersection_lats:
            western_coords.append((-180.0 + dateline_gap, int_lat))

        if len(western_coords) >= 3:
            # Sort points to form a proper polygon (counterclockwise)
            center_lon = np.mean([c[0] for c in western_coords])
            center_lat = np.mean([c[1] for c in western_coords])
            western_coords.sort(
                key=lambda p: np.arctan2(p[1] - center_lat, p[0] - center_lon)
            )
            western_coords.append(western_coords[0])  # Close polygon

            # Validate: ensure no longitude spans > 180°
            lons = [c[0] for c in western_coords[:-1]]
            if max(lons) - min(lons) <= 180:
                polygons.append(Polygon(western_coords))

    # Fallback: if splitting failed, return original
    return polygons if polygons else [Polygon(coords + [coords[0]])]


def split_dateline_polygons(
    gdf, method="multipolygon", dateline_gap=None, validate_splits=True
):
    """
    Split polygons that cross the international dateline
    Args:
        gdf: GeoDataFrame with polygon geometries and 'row_crosses_dateline' column
        method: 'multipolygon' (creates MultiPolygon geometries) or
                'separate_rows' (creates separate rows for each split polygon)
        dateline_gap: Small gap in degrees to add at dateline (default uses DATELINE_GAP_DEGREES)
        validate_splits: bool, whether to validate split results and report issues
    Returns:
        GeoDataFrame with split polygons (original coordinates preserved, gap added at dateline)
    """
    if dateline_gap is None:
        dateline_gap = DATELINE_GAP_DEGREES

    print(f"Splitting dateline-crossing polygons using method: {method}")
    print(
        f"  Using dateline gap: {dateline_gap}° (≈{dateline_gap * 111000 * 0.6:.0f}m at Aleutian latitude)"
    )

    # Check for the expected column
    if "row_crosses_dateline" not in gdf.columns:
        raise ValueError(
            "GeoDataFrame must have 'row_crosses_dateline' column. Create this column in your input DataFrame before calling create_geo_dataframe()."
        )

    violations = gdf["row_crosses_dateline"].sum()
    total = len(gdf)
    print(
        f"  Found {violations:,} polygons crossing dateline ({violations / total * 100:.2f}%)"
    )

    if violations == 0:
        print("  No dateline crossings found - returning original GeoDataFrame")
        return gdf

    # Tracking for validation
    split_issues = []
    successful_splits = 0

    if method == "multipolygon":

        def split_geometry(row):
            """Split geometry if it crosses dateline, otherwise return original"""
            if not row["row_crosses_dateline"]:
                return row.geometry

            # Get coordinates from polygon
            coords = list(row.geometry.exterior.coords)

            # Split the polygon with gap
            split_polygons = split_dateline_triangle_coords(
                coords, dateline_gap=dateline_gap
            )

            # Validate split results
            if validate_splits:
                nonlocal successful_splits, split_issues
                if len(split_polygons) > 1:
                    successful_splits += 1
                    # Check if any split polygon still crosses dateline
                    for i, poly in enumerate(split_polygons):
                        poly_coords = list(poly.exterior.coords)
                        poly_lons = [c[0] for c in poly_coords[:-1]]
                        if max(poly_lons) - min(poly_lons) > 180:
                            split_issues.append(
                                f"Split polygon {i} still spans >180° longitude"
                            )
                else:
                    split_issues.append(
                        "Triangle splitting failed - no split polygons created"
                    )

            if len(split_polygons) == 1:
                return split_polygons[0]
            else:
                return MultiPolygon(split_polygons)

        gdf_split = gdf.copy()
        gdf_split.geometry = gdf_split.apply(split_geometry, axis=1)

        multipolygons = gdf_split.geometry.apply(
            lambda g: isinstance(g, MultiPolygon)
        ).sum()
        print(f"  Created {multipolygons} MultiPolygon geometries")

    elif method == "separate_rows":
        rows_data = []

        for idx, row in gdf.iterrows():
            if not row["row_crosses_dateline"]:
                # No splitting needed
                rows_data.append((row, row.geometry))
            else:
                # Split this polygon with gap
                coords = list(row.geometry.exterior.coords)
                split_polygons = split_dateline_triangle_coords(
                    coords, dateline_gap=dateline_gap
                )

                # Validate split results
                if validate_splits:
                    if len(split_polygons) > 1:
                        successful_splits += 1
                        # Check if any split polygon still crosses dateline
                        for i, poly in enumerate(split_polygons):
                            poly_coords = list(poly.exterior.coords)
                            poly_lons = [c[0] for c in poly_coords[:-1]]
                            if max(poly_lons) - min(poly_lons) > 180:
                                split_issues.append(
                                    f"Row {idx}, split polygon {i} still spans >180° longitude"
                                )
                    else:
                        split_issues.append(f"Row {idx}: Triangle splitting failed")

                for i, polygon in enumerate(split_polygons):
                    new_row = row.copy()
                    if len(split_polygons) > 1:
                        # Add metadata about the split
                        new_row["split_part"] = i
                        new_row["split_total"] = len(split_polygons)
                    rows_data.append((new_row, polygon))

        # Create new GeoDataFrame
        new_rows = []
        geometries = []
        for row_data, geometry in rows_data:
            new_rows.append(row_data)
            geometries.append(geometry)

        new_df = pd.DataFrame(new_rows)
        gdf_split = gpd.GeoDataFrame(new_df, geometry=geometries, crs=gdf.crs)

        original_crossers = violations
        total_polygons = len(gdf_split)
        split_polygons = len([r for r, g in rows_data if "split_part" in r])

        print(
            f"  Split {original_crossers} triangles into {total_polygons} total polygons"
        )
        print(f"  Added {split_polygons} new split polygon parts")

        gdf_split = gdf_split

    else:
        raise ValueError("method must be 'multipolygon' or 'separate_rows'")

    # Report validation results
    if validate_splits:
        print(f"  Successfully split: {successful_splits}/{violations} triangles")
        if split_issues:
            print(f"  WARNING: {len(split_issues)} split validation issues:")
            for issue in split_issues[:5]:  # Show first 5 issues
                print(f"    - {issue}")
            if len(split_issues) > 5:
                print(f"    ... and {len(split_issues) - 5} more issues")

    return gdf_split


def create_geo_dataframe(df, geometry_type="polygon"):
    """
    Create a GeoDataFrame from FVCOM DataFrame

    Args:
        df: DataFrame with FVCOM data (must have lat_center, lon_center, element_corner_*_lat/lon)
        geometry_type: 'polygon' for triangular elements or 'point' for center points

    Returns:
        GeoDataFrame with appropriate geometry
    """

    print(
        f"Creating GeoDataFrame with {geometry_type} geometry for {len(df)} elements..."
    )

    if geometry_type == "polygon":
        # Create triangular polygons from element corners
        print("  Building polygon geometries from element corners...")

        def make_triangle(row):
            coords = [
                (row["element_corner_1_lon"], row["element_corner_1_lat"]),
                (row["element_corner_2_lon"], row["element_corner_2_lat"]),
                (row["element_corner_3_lon"], row["element_corner_3_lat"]),
                (
                    row["element_corner_1_lon"],
                    row["element_corner_1_lat"],
                ),  # Close triangle
            ]
            return Polygon(coords)

        # Create geometry series first to avoid future warning
        geometry_series = df.apply(make_triangle, axis=1)
        gdf = gpd.GeoDataFrame(df.copy(), geometry=geometry_series)

        # Filter columns used to create geometry that are not needed in the GeoDataFrame
        coord_cols = [
            "element_corner_1_lon",
            "element_corner_1_lat",
            "element_corner_2_lat",
            "element_corner_2_lon",
            "element_corner_3_lat",
            "element_corner_3_lon",
        ]
        existing_cols = [col for col in coord_cols if col in gdf.columns]
        if existing_cols:
            gdf = gdf.drop(existing_cols, axis="columns")

    elif geometry_type == "point":
        # Create points from center coordinates
        print("  Building point geometries from center coordinates...")

        def make_point(row):
            return Point(row["lon_center"], row["lat_center"])

        # Create geometry series first to avoid future warning
        geometry_series = df.apply(make_point, axis=1)
        gdf = gpd.GeoDataFrame(df.copy(), geometry=geometry_series)

    else:
        raise ValueError("geometry_type must be 'polygon' or 'point'")

    # Set coordinate system (WGS84)
    gdf.set_crs(epsg=4326, inplace=True)
    print(f"  GeoDataFrame created successfully with CRS: {gdf.crs}")

    return gdf


def save_geo_dataframe(
    # gdf, output_path, filename_base, formats=["shp", "geojson", "gpkg", "parquet"]
    gdf,
    output_path,
    filename_base,
    formats=GIS_EXPORT_FORMATS,
    # formats=["parquet"],
    enable_gis_colors=True,
):
    """
    Save GeoDataFrame in multiple formats including GeoPackage

    Args:
        gdf: GeoDataFrame to save
        output_path: Directory to save files
        filename_base: Base filename (without extension)
        formats: List of formats to save ['shp', 'geojson', 'gpkg', 'parquet', 'arrow']
    """

    output_path = Path(output_path)
    output_path.mkdir(parents=True, exist_ok=True)

    filename_base = filename_base.replace(".parquet", "")  # Remove .parquet if present

    print(f"Saving GeoDataFrame to {len(formats)} formats: {', '.join(formats)}")
    saved_files = []

    # Check for long column names that will be truncated in shapefile
    long_columns = [col for col in gdf.columns if len(col) > 10]
    if long_columns and "shp" in formats:
        print(
            f"  Warning: {len(long_columns)} column names will be truncated in shapefile format"
        )
        print(f"    Longest columns: {long_columns[:3]}...")

    # Build a colored GDF for formats that support fill_color columns
    # (geojson, parquet). GPKG uses embedded SLD styles on the numeric
    # column instead, so it does not need the extra columns.
    if enable_gis_colors:
        gdf_colored = gis_colors_manager.add_fill_color_columns(gdf.copy())
    else:
        gdf_colored = gdf

    for fmt in formats:
        print(
            f"Planning to make this_output_path from {output_path} and {fmt} with types {type(output_path)} and {type(fmt)}"
        )
        this_output_path = Path(output_path, fmt)
        this_output_path.mkdir(parents=True, exist_ok=True)
        print(f"  Saving {fmt.upper()} format...", end=" ")

        if fmt == "shp":
            filepath = this_output_path / f"{filename_base}.shp"
            gdf.to_file(filepath)
            saved_files.append(filepath)
            print("✓")

        elif fmt == "geojson":
            filepath = this_output_path / f"{filename_base}.geojson"
            geojson_gdf = gdf_colored if "geojson" in COLORED_GIS_FORMATS else gdf
            geojson_gdf.to_file(filepath, driver="GeoJSON")
            saved_files.append(filepath)
            print("✓")

        elif fmt == "gpkg":
            filepath = this_output_path / f"{filename_base}.gpkg"
            gdf.to_file(filepath, driver="GPKG")
            if enable_gis_colors and "gpkg" in COLORED_GIS_FORMATS:
                gis_colors_manager.embed_gpkg_styles(filepath)
            saved_files.append(filepath)
            print("✓")

        elif fmt == "parquet":
            filepath = this_output_path / f"{filename_base}_geo.parquet"
            gdf_colored.to_parquet(filepath)
            if enable_gis_colors:
                gis_colors_manager.embed_kepler_config_in_parquet(filepath, gdf)
            saved_files.append(filepath)
            print("✓")
        elif fmt == "arrow":
            filepath = this_output_path / f"{filename_base}_geo.arrow"
            # Convert to Arrow table and save as IPC format
            gdf_arrow = gdf_colored.copy()
            gdf_arrow["geometry"] = gdf_arrow["geometry"].to_wkb()

            table = pa.Table.from_pandas(gdf_arrow, preserve_index=False)

            with pa.OSFile(str(filepath), "wb") as sink:
                with pa.ipc.new_file(sink, table.schema) as writer:
                    writer.write_table(table)
            saved_files.append(filepath)
            print("✓")

    # Write sidecar JSON files for web map consumers
    if enable_gis_colors:
        gis_colors_manager.write_sidecar_style_json(output_path, gdf_colored)
        gis_colors_manager.write_kepler_config_json(output_path, gdf)

    print(f"Successfully saved {len(saved_files)} files for {filename_base}")
    return saved_files


def convert_tidal_summary_nc_to_dataframe(ds):
    face_vars = []
    sigma_vars = []
    other_vars = []

    for var_name in ds.data_vars:
        dims = ds[var_name].dims
        if len(dims) == 1 and "face" in dims:
            face_vars.append(var_name)
        elif len(dims) == 2 and "sigma_layer" in dims and "face" in dims:
            sigma_vars.append(var_name)
        else:
            other_vars.append(var_name)

    print(f"Face-only variables: {len(face_vars)}")
    print(f"Sigma layer variables: {len(sigma_vars)}")
    print(f"Other variables: {len(other_vars)}")

    print("Creating dataframe with all variables...")

    # Create a dictionary of all data we want to include
    data_dict = {
        "lat_center": ds.lat_center.values,
        "lon_center": ds.lon_center.values,
    }

    # Add element corner coordinates
    print("Adding element corner coordinates...")
    nv = ds.nv.values.T - 1  # Adjust for 0-based indexing if needed

    # Extract corner coordinates
    for i in range(3):  # Each element has 3 corners
        # Get node indices for this corner
        corner_indices = nv[:, i]

        # Add lat/lon for each corner
        data_dict[f"element_corner_{i + 1}_lat"] = ds.lat_node.values[corner_indices]
        data_dict[f"element_corner_{i + 1}_lon"] = ds.lon_node.values[corner_indices]

    # Add face-only variables
    if face_vars:
        print(f"Adding {len(face_vars)} face-only variables...")
        for var_name in face_vars:
            data_dict[var_name] = ds[var_name].values

    # Add sigma layer variables with suffixes
    if sigma_vars:
        print(
            f"Adding {len(sigma_vars)} sigma layer variables with sigma level suffixes..."
        )
        n_sigma = len(ds.sigma_layer)

        for var_name in sigma_vars:
            # if "vap_sigma_depth" in var_name:
            #     # TODO: Fix this
            #     print(f"  Skipping {var_name} - not needed in final output")
            #     continue
            for sigma_idx in range(n_sigma):
                sigma_level = sigma_idx + 1
                column_name = f"{var_name}_sigma_level_{sigma_level}"
                data_dict[column_name] = ds[var_name].values[sigma_idx, :]

    print("Creating dataset...")
    for key, value in data_dict.items():
        print(f"  {key}: {value.shape} ({value.dtype})")

    # Create dataframe all at once
    result_df = pd.DataFrame(data_dict)

    # Add face_id as an 8-digit zero-padded string
    result_df.insert(0, "face_id", result_df.index.map(lambda x: f"{x:08d}"))

    # Grid resolution is now computed during VAP derivation and included in the NC file
    # as vap_grid_resolution, so it will be picked up automatically as a face variable
    result_df = compute_max_to_mean_ratio(result_df)

    print(f"Created dataframe with {result_df.shape[1]} columns")

    return result_df


def convert_nc_summary_to_parquet(
    config, location_key, create_combined_atlas_output=False
):
    location = config["location_specification"][location_key]
    input_path = file_manager.get_yearly_summary_vap_output_dir(config, location)
    output_path = file_manager.get_vap_summary_parquet_dir(config, location)

    # Use glob (not rglob) to avoid recursing into subdirectories
    input_nc_files = sorted(list(input_path.glob("*.nc")))

    # Check for batch files that should have been consolidated
    batch_files = [f for f in input_nc_files if "batch_" in f.name]
    if batch_files:
        raise RuntimeError(
            f"Found {len(batch_files)} unconsolidated batch files in {input_path}. "
            f"Run the consolidation step before converting to parquet. "
            f"Batch files: {[f.name for f in batch_files[:5]]}..."
        )

    dfs = []
    atlas_dfs = []

    is_aleutian = "aleutian" in location["output_name"].lower()
    # split_polygons_that_cross_dateline = is_aleutian
    split_polygons_that_cross_dateline = False

    for nc_file in input_nc_files:
        print(f"\nProcessing NetCDF file: {nc_file.name}")
        ds = xr.open_dataset(nc_file)
        output_df = convert_tidal_summary_nc_to_dataframe(ds)

        # Add S3 and HTTPS URIs for full year time series data (b1_vap_by_point_partition)
        print("Adding full year data URI columns...")
        output_df = s3_uri_manager.add_full_year_uri_columns_vectorized(
            output_df, location, config
        )
        print("  Added columns: full_year_data_s3_uri, full_year_data_https_url")
        print(f"  Example S3 URI: {output_df['full_year_data_s3_uri'].iloc[0][:80]}...")

        if split_polygons_that_cross_dateline is True:
            print("  Detecting dateline crossings...")
            output_df = detect_dateline_violations(output_df)
            num_dateline_crossers = output_df["row_crosses_dateline"].sum()
            print(
                f"  Found {num_dateline_crossers} polygons crossing the dateline ({num_dateline_crossers / len(output_df) * 100:.2f}%)"
            )
            # Remove rows that cross the dateline
            # output_df = output_df[~output_df["row_crosses_dateline"]]

        parsed_name = file_name_convention_manager.DataFileName.from_filename(
            nc_file.name
        )
        date_time_parts = [parsed_name.date, parsed_name.time]

        output_filename = file_name_convention_manager.generate_filename_for_data_level(
            output_df,
            location["output_name"],
            config["dataset"]["name"],
            "b4",
            temporal="year_average",
            ext="parquet",
            static_time=date_time_parts,
            version=config["dataset"]["version"],
        )

        print(f"Saving individual parquet: {output_filename}")
        output_df.to_parquet(Path(output_path, output_filename))

        print("Creating individual GeoDataFrame...")
        geo_output_df = create_geo_dataframe(output_df)

        if split_polygons_that_cross_dateline is True:
            # For Aleutian Islands, we need to split polygons that cross the dateline
            print("  Splitting dateline-crossing polygons...")
            geo_output_df = split_dateline_polygons(
                # geo_output_df, method="separate_rows"
                geo_output_df,
                # method="multipolygon",
                method="separate_rows",
            )

            geo_output_df = geo_output_df.drop(
                columns=["row_crosses_dateline", "split_part", "split_total"],
                errors="ignore",
            )

        print("OUTPUT_PATH:", output_path)
        save_geo_dataframe(
            geo_output_df,
            Path(output_path, "gis"),
            output_filename.replace(".parquet", ""),
            # formats=["parquet"],
        )

        for col in output_df.columns:
            print(f"{col}: {output_df[col].dtype}")

        # Only the b5 atlas data is filtered. b4 and combined outputs keep all faces.
        atlas_df = apply_me_atlas_element_filter(output_df, location)[
            get_atlas_columns()
        ].copy()

        atlas_output_path = file_manager.get_vap_atlas_summary_parquet_dir(
            config, location
        )

        atlas_output_filename = (
            file_name_convention_manager.generate_filename_for_data_level(
                output_df,
                location["output_name"],
                config["dataset"]["name"],
                "b5",
                temporal="year_average",
                ext="parquet",
                static_time=date_time_parts,
                version=config["dataset"]["version"],
            )
        )

        print(f"Saving atlas parquet: {atlas_output_filename}")
        atlas_df.to_parquet(Path(atlas_output_path, atlas_output_filename))

        print("Creating atlas GeoDataFrame...")
        geo_atlas_df = create_geo_dataframe(atlas_df)

        save_geo_dataframe(
            geo_atlas_df,
            Path(atlas_output_path, "gis"),
            atlas_output_filename.replace(".parquet", ""),
            # formats=["geojson", "gpkg", "parquet", "arrow"],
            # formats=["parquet"],
        )

        # Append to lists for combined output
        dfs.append(output_df)
        atlas_dfs.append(atlas_df)
        print(f"Added to combined datasets (Total files processed: {len(dfs)})")

    if create_combined_atlas_output is True:
        # We need to create complete and atlas datasets for all locations
        # To do this we first find all of the complete summary parquet file for each locations
        # and combine them into a single dataframe
        # Then we save a "full" dataset with all columns to the complete directory and a "atlas" dataset with only the atlas columns to the "atlas_subset" directory

        print("\n=== CREATING COMBINED OUTPUTS ===")
        # Calculate number of locations dynamically
        num_locations = len(config["location_specification"])
        print(f"Creating atlas GIS outputs for {num_locations} locations")

        summary_dfs = []

        for location_key, location in config["location_specification"].items():
            summary_parquet_output_path = file_manager.get_vap_summary_parquet_dir(
                config, location
            )

            # We put the gis files is a gis subdirectory, so this should only pick up the parquet file
            # This is easier in pandas than trying to combine gis files
            complete_summary_parquet = sorted(
                list(summary_parquet_output_path.glob("*.parquet"))
            )[0]

            print(f"Processing atlas file: {complete_summary_parquet.name}")
            this_summary_df = pd.read_parquet(complete_summary_parquet)
            this_summary_df["name"] = location["output_name"]
            this_summary_df["label"] = location["label"]
            this_summary_df["location_face_index"] = this_summary_df.index
            summary_dfs.append(this_summary_df)

        # Combine all dataframes
        combined_df = pd.concat(summary_dfs, ignore_index=True)
        combined_df = combined_df.reset_index(drop=True)

        print(
            f"Combined complete dataset: {combined_df.shape[0]} rows, {combined_df.shape[1]} columns"
        )

        geo_combined_df = create_geo_dataframe(combined_df, geometry_type="polygon")

        # Now we need to save the complete dataset

        this_output_path = file_manager.get_combined_vap_atlas(config, location)
        this_complete_output_path = Path("complete", this_output_path)
        this_atlas_output_path = Path("atlas_subset", this_output_path)

        complete_file_name = (
            file_name_convention_manager.generate_filename_for_data_level(
                combined_df,
                f"all_columns_{num_locations}_tidal_locations_atlas",
                config["dataset"]["name"],
                "b7",
                temporal="year_average",
                ext=None,
                version=config["dataset"]["gis_output_version"],
                include_creation_timestamp=True,
                include_dataset_timestamp=False,
            )
        )

        atlas_file_name = file_name_convention_manager.generate_filename_for_data_level(
            combined_df,
            f"atlas_subset_{num_locations}_tidal_locations_atlas",
            config["dataset"]["name"],
            "b7",
            temporal="year_average",
            ext=None,
            version=config["dataset"]["gis_output_version"],
            include_creation_timestamp=True,
            include_dataset_timestamp=False,
        )

        # Archive existing files in complete directory before creating new ones
        complete_archive_dir = this_complete_output_path / "archive"
        if this_complete_output_path.exists():
            existing_complete_files = [
                f
                for f in this_complete_output_path.rglob("*")
                if f.is_file() and "archive" not in f.parts
            ]
            if existing_complete_files:
                complete_archive_dir.mkdir(parents=True, exist_ok=True)
                print(
                    f"Archiving {len(existing_complete_files)} files from {this_complete_output_path}"
                )
                for file_path in existing_complete_files:
                    rel_path = file_path.relative_to(this_complete_output_path)
                    archive_path = complete_archive_dir / rel_path
                    archive_path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(file_path, archive_path)

        # Create and save complete GIS outputs (all columns)
        print("\n=== CREATING COMPLETE GIS OUTPUTS ===")
        print(f"Processing complete dataset with {combined_df.shape[1]} columns...")
        save_geo_dataframe(
            geo_combined_df,
            this_complete_output_path,
            complete_file_name,
            # formats=["geojson", "gpkg", "parquet"],
            # formats=["gpkg", "parquet"],
            # formats=["parquet"],
        )

        # Archive existing files in atlas_subset directory before creating new ones
        atlas_archive_dir = this_atlas_output_path / "archive"
        if this_atlas_output_path.exists():
            existing_atlas_subset_files = [
                f
                for f in this_atlas_output_path.rglob("*")
                if f.is_file() and "archive" not in f.parts
            ]
            if existing_atlas_subset_files:
                atlas_archive_dir.mkdir(parents=True, exist_ok=True)
                print(
                    f"Archiving {len(existing_atlas_subset_files)} files from {this_atlas_output_path}"
                )
                for file_path in existing_atlas_subset_files:
                    rel_path = file_path.relative_to(this_atlas_output_path)
                    archive_path = atlas_archive_dir / rel_path
                    archive_path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(file_path, archive_path)

        # Create and save atlas subset GIS outputs (atlas columns only)
        print("\n=== CREATING ATLAS SUBSET GIS OUTPUTS ===")

        combined_atlas_df = combined_df[get_atlas_columns()].copy()
        geo_atlas_df = create_geo_dataframe(combined_atlas_df, geometry_type="polygon")

        print(f"Processing atlas subset with {geo_atlas_df.shape[1]} columns...")

        save_geo_dataframe(
            geo_atlas_df,
            this_atlas_output_path,
            atlas_file_name,
            # formats=["geojson", "gpkg", "parquet"],
            # formats=["parquet"],
        )

        print("\n=== PROCESSING SUMMARY ===")
        print(
            f"✓ Complete dataset: {geo_combined_df.shape[0]} rows, {geo_combined_df.shape[1]} columns"
        )
        print(
            f"✓ Atlas subset: {geo_atlas_df.shape[0]} rows, {geo_atlas_df.shape[1]} columns"
        )
        print(f"✓ Number of locations processed: {num_locations}")
        print(f"✓ Files processed per location: {len(dfs)}")
        print(f"✓ Combined Output directory: {this_complete_output_path}")
        print(f"✓ Atlas Output directory: {this_atlas_output_path}")

    # return combined_df, combined_atlas_df
