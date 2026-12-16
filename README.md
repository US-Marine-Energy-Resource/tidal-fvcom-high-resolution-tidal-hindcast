# U.S. DOE H2O High Resolution Tidal Hindcast


- [Overview](#overview)
  - [Applications](#applications)
  - [Repository Structure](#repository-structure)
  - [Processing Workflow Overview](#processing-workflow-overview)
- [Versions](#versions)
- [Tidal Data Overview](#tidal-data-overview)
  - [Model Configuration](#model-configuration)
  - [IEC Standards Compliance](#iec-standards-compliance)
  - [Available Data Variables](#available-data-variables)
  - [Data Output Plan](#data-output-plan)
- [Location Details](#location-details)
  - [Time Specification](#time-specification)
  - [Data Format](#data-format)
  - [Original Data Volume Format](#original-data-volume-format)
  - [Temporal Details](#temporal-details)
  - [Spatial Details](#spatial-details)
  - [Dimension Details](#dimension-details)
- [HPC Data Locations](#hpc-data-locations)
- [Model Data Specification](#model-data-specification)
  - [Model Version Numbers](#model-version-numbers)
  - [Required Original Variables](#required-original-variables)
- [Data Quality Assurance and Quality
  Control](#data-quality-assurance-and-quality-control)
  - [QA/QC Overview](#qaqc-overview)
  - [Automated Verification System](#automated-verification-system)
  - [Coordinate Systems by Location](#coordinate-systems-by-location)
  - [Transformation Process](#transformation-process)
  - [Projection String Limitations](#projection-string-limitations)
  - [Coordinate Components](#coordinate-components)
  - [Original Data Quality Report](#original-data-quality-report)
  - [Quality Control Actions](#quality-control-actions)
- [Derived Variables, Value Added Products
  (VAP)](#derived-variables-value-added-products-vap)
  - [Partition Specifications](#partition-specifications)
- [Data Levels and Processing
  Pipeline](#data-levels-and-processing-pipeline)
  - [Data Level Definitions](#data-level-definitions)
  - [Detailed Data Level
    Specifications](#detailed-data-level-specifications)
  - [Processing Workflow](#processing-workflow)
  - [Directory Structure](#directory-structure)
  - [Data Levels](#data-levels)
  - [File Naming Convention](#file-naming-convention)
- [Running the Processing Workflow](#running-the-processing-workflow)
  - [Environment Setup (`pixi`)](#environment-setup-pixi)
  - [Usage](#usage)
  - [Maintenance & Verification
    Scripts](#maintenance--verification-scripts)
- [Included Metadata](#included-metadata)
- [Visualization Specification](#visualization-specification)
  - [Locations](#locations)
- [Marine Energy Atlas Visualization
  Specification](#marine-energy-atlas-visualization-specification)
- [Acknowledgement](#acknowledgement)
- [Citation](#citation)
- [License](#license)
- [Contact](#contact)
  - [Disclaimer and Attribution](#disclaimer-and-attribution)

# Overview

This repository contains the open-source Python software and HPC
workflows for standardizing, summarizing, and publishing the U.S.
Department of Energy (DOE) Hydropower and Hydrokinetic Office (H2O) High
Resolution Tidal Hindcast dataset generated with the Finite Volume
Community Ocean Model ([FVCOM](http://fvcom.smast.umassd.edu/fvcom))
across six strategically selected U.S. coastal locations.

Developed collaboratively by the [Pacific Northwest National
Laboratory](https://www.pnnl.gov/marine-energy-resource-characterization)
(PNNL; hydrodynamic model generation), the [National Laboratory of the
Rockies](https://www.nlr.gov/water/resource-characterization) (NLR; data
standardization, summarization, publication, and visualization), and
[Sandia National Laboratories](https://www.sandia.gov) (SNL), this
repository converts raw FVCOM model outputs into standardized datasets
following [IEC TS
62600-201](https://www.iec.ch/dyn/www/f?p=103:7:::::FSP_ORG_ID:1316) and
[CF Conventions](https://cfconventions.org) where practical for marine
energy users.

Public standardized datasets are accessible through the [AWS S3 Open
Energy Data Initiative Marine Energy Data
Lake](https://data.openei.org/s3_viewer?bucket=marine-energy-data),
dataset documentation lives at
[us-marine-energy-resource.github.io](https://us-marine-energy-resource.github.io/tidal/high_resolution_hindcast/),
and summary layers are visualized on the [NLR Marine Energy
Atlas](https://maps.nlr.gov/marine-energy-atlas).

## Applications

The standardized tidal datasets support:

- Analysis of operational and extreme tidal current conditions at
  potential deployment sites
- Integration of site-specific hydrodynamic velocities and power
  densities into device design
- Public access to marine energy resource data through
  [OpenEI](https://openei.org/wiki/Marine_and_Hydrokinetic_Technology_Database)
  and AWS S3
- Interactive visualization of summarized resource layers on the [Marine
  Energy Atlas](https://maps.nlr.gov/marine-energy-atlas)

## Repository Structure

This repository is dedicated to the **High Resolution Tidal Hindcast
(FVCOM)** workflow running on the [NLR Kestrel
HPC](https://www.nlr.gov/hpc/kestrel-computing-system.html):

``` text
run.py                 # Unified SLURM workflow orchestrator (raw -> b5 / zarr / upload)
tidal_fvcom/           # Core standardization, VAP derivation, Zarr, parquet, query, and viz modules
hpc/                   # SLURM sbatch wrappers and shared pixi environment setup
atlas/                 # Marine Energy Atlas visualization specification and preview tools
scripts/               # Maintenance scripts (metadata compliance checker, Zarr store checker, S3 tools)
tests/                 # Pytest suite for core modules, Zarr builder, manifest, and metadata
docs/                  # Figures and supplementary documentation
pyproject.toml         # Package metadata and locked pixi workspace configuration
```

## Processing Workflow Overview

``` mermaid
flowchart LR
    Raw[00_raw FVCOM NetCDF] --> Verify[Verify]
    Verify --> Std[a1_std Standardized NetCDF]
    Std --> Part[a2_std_partition Time Chunks]
    Part --> VAP[b1_vap Derived VAP NetCDF]
    VAP --> Zarr[b1_vap_zarr Zarr v3 Store]
    VAP --> Summary[b2-b5 Summary & Atlas GIS]
    Zarr --> Public[AWS S3 Open Energy Data Lake]
    Summary --> Atlas[NLR Marine Energy Atlas]
```

# Versions

| Asset                             | Status      | Version |
|-----------------------------------|-------------|---------|
| Processing Code (This Repository) | Development | 2.0.0   |
| Public Dataset                    | Development | 2.0.0   |

# Tidal Data Overview

<div id="tbl-hrth-overview">

| Label | Specification |
|----|----|
| Project Title | High Resolution Tidal Hindcast |
| Project ID | `doe_h2o_high_res_tidal` |
| Data Generation | Pacific Northwest National Laboratory (PNNL) |
| Data Processing and Visualization | National Laboratory of the Rockies (NLR) |

Table 1: High Resolution Tidal Hindcast Overview

</div>

<div id="tbl-loc-overview">

<div class="cell-output cell-output-display cell-output-markdown">

| Location Name | Start Time \[UTC\] | End Time \[UTC\] | Sampling Frequency | Faces |
|:---|:---|:---|:---|---:|
| Aleutian Islands, Alaska | 2010-06-03 00:00:00 | 2011-06-02 23:00:00 | Hourly | 797978 |
| Cook Inlet, Alaska | 2005-01-01 00:00:00 | 2005-12-31 23:00:00 | Hourly | 392002 |
| Piscataqua River, New Hampshire | 2007-01-01 00:00:00 | 2007-12-31 23:30:00 | Half-Hourly | 292927 |
| Puget Sound, Washington | 2015-01-01 00:00:00 | 2015-12-30 23:30:00 | Half-Hourly | 1734765 |
| Southeast, Alaska | 2008-01-01 00:00:00 | 2008-12-30 23:30:00 | Half-Hourly | 1133134 |
| Western Passage, Maine | 2017-01-01 00:00:00 | 2017-12-31 23:30:00 | Half-Hourly | 231208 |

</div>

Table 2: Location Overview

</div>

## Model Configuration

<div id="tbl-model-config">

| Model Configuration | Specification |
|----|----|
| Model | [Finite Volume Community Ocean Model (FVCOM) 4.3.1](http://fvcom.smast.umassd.edu/fvcom) |
| Documentation | [Publicly Available Manual](https://etchellsfleet27.com/wp-content/uploads/2020/06/FVCOM_User_Manual_v3.1.6.pdf) |
| Dimensions | time, face (element), sigma_layer (depth) |
| Horizontal Resolution | Unstructured grid of triangles designed to fit complex shorelines. Majority of resolution within 50 to 500m for IEC 62600-201 Stage 1 Compliance |
| Vertical Resolution | 10 uniform sigma layers (9 in Southeast Alaska) from water surface to seafloor, adjusting dynamically with surface elevation |
| Horizontal Coordinates | Latitude, Longitude (WGS84 / EPSG:4326) |
| Vertical Datum | Mean sea level (MSL), NAVD88 |
| Temporal Resolution | 1 year at half-hourly or hourly (Cook Inlet, Aleutian Islands) intervals |
| Model Wetting & Drying Feature | Activated |
| Model Boundary Forcing | 12 tidal constituents from OSU TPXO Tide Models |
| Model Wind | ERA5 or CFSv2 (where included; see per-location attributes) |

Table 3: High Resolution Tidal Hindcast FVCOM Specification and
Configuration

</div>

## IEC Standards Compliance

<div id="tbl-iec-compliance">

| IEC Standards (IEC TS 62600-201, 2015) | Compliance Status |
|----|----|
| Stage 1 (feasibility) tidal resource assessment requirements | Meet all requirements except those listed below |
| Wave-current interaction | Not considered because wave is small in the study domain |
| Atmospheric forcing (Wind and pressure) | Not considered because effects of wind and atmospheric pressure on tidal currents in the domain is negligible |
| Seawater density, salinity and temperature | Not considered because density-induced estuarine flow is small in the domain |

Table 4: High Resolution Tidal Hindcast IEC Standards Compliance

</div>

## Available Data Variables

<div id="tbl-variables">

| Long Name | Units | Dimensions | Description |
|----|----|----|----|
| Eastward Sea Water Velocity | m/s | face, sigma_layer, time | Eastward component of sea water velocity |
| North Sea Water Velocity | m/s | face, sigma_layer, time | Northward component of sea water velocity |
| Sea Water Speed | m/s | face, sigma_layer, time | Speed calculated from u and v vectors |
| Depth Averaged Sea Water Speed | m/s | face, time | Mean of `vap_sea_water_speed` |
| Sea Water To Direction | Degrees CW from True North | face, sigma_layer, time | To Direction calculated from u and v vectors |
| Depth Averaged Sea Water To Direction | Degrees CW from True North | face, sigma_layer, time | Mean of `vap_sea_water_to_direction` |
| Surface Elevation | m \[from [NAVD88](https://en.wikipedia.org/wiki/North_American_Vertical_Datum_of_1988)\] | face, time | Water surface elevation relative to NAVD88 |
| Layer Depth | m (From Surface Elevation) | face, sigma_layer, time | Depth of each sigma layer below the sea surface |
| Sea Floor Depth | m (From Surface Elevation) | face, time | Total water column depth from sea surface to seafloor |

Table 5: High Resolution Tidal Hindcast Variables

</div>

<div id="tbl-variable-names">

| Long Name | Variable Name |
|----|----|
| Eastward Sea Water Velocity | `u` |
| Northward Sea Water Velocity | `v` |
| Sea Water Speed | `vap_sea_water_speed` |
| Depth Averaged Sea Water Speed | `vap_water_column_sea_water_speed` |
| Sea Water To Direction | `vap_sea_water_to_direction` |
| Depth Averaged Sea Water To Direction | `vap_water_column_sea_water_to_direction` |
| Surface Elevation | `vap_zeta_center` |
| Layer Depth | `vap_sigma_layer_depth` |
| Sea Floor Depth | `vap_depth` |

Table 6: High Resolution Tidal Hindcast Variable Names

</div>

Six U.S. locations of high-resolution 3D tidal data, generated using
FVCOM version 4.3.1, with `u` and `v` vectors and derived
`sea_water_speed`, `sea_water_to_direction`, and
`sea_water_power_density` across 10 sigma layers (9 in Southeast
Alaska):

<div id="fig-ak-cook-speed">

![](./docs/img/AK_cook_inlet_mean_sea_water_speed.png)

Figure 1: Cook Inlet, Alaska - Sea Water Speed, Yearly Average, Depth
Average

</div>

<div id="fig-ak-aleutian-speed">

![](./docs/img/AK_aleutian_islands_mean_sea_water_speed.png)

Figure 2: Aleutian Islands - Sea Water Speed, Yearly Average, Depth
Average

</div>

<div id="fig-ak-southeast-speed">

![](./docs/img/AK_southeast_vap_water_column_mean_sea_water_speed.png)

Figure 3: Southeast, Alaska - Sea Water Speed, Yearly Average, Depth
Average

</div>

<div id="fig-me-west-speed-speed">

![](./docs/img/ME_western_passage_mean_sea_water_speed.png)

Figure 4: Western Passage, Maine - Sea Water Speed, Yearly Average,
Depth Average

</div>

<div id="fig-nh-piscataqua-speed">

![](./docs/img/NH_piscataqua_river_mean_sea_water_speed.png)

Figure 5: Piscataqua River New Hampshire - Sea Water Speed, Yearly
Average, Depth Average

</div>

<div id="fig-wa-puget-speed">

![](./docs/img/WA_puget_sound_mean_sea_water_speed.png)

Figure 6: Puget Sound, Washington - Sea Water Speed, Yearly Average,
Depth Average

</div>

## Data Output Plan

| Data Level | Description | Format | Storage Location | Public Access |
|----|----|----|----|----|
| `00_raw` | Original NetCDF files from FVCOM model | NetCDF (nc) | HPC Kestrel, OpenEI AWS, NLR Stratus AWS | Yes |
| `a1_std` | Standardized data with consistent naming and attributes | NetCDF (nc) | HPC Kestrel | No |
| `a2_std_partition` | Standardized data partitioned by time chunks for processing | NetCDF (nc) | HPC Kestrel | No |
| `b1_vap` | Value-added products with derived variables, full temporal resolution | NetCDF (nc) | HPC Kestrel / OpenEI AWS | Yes |
| `b1_vap_zarr` | Cloud-optimized Zarr v3 store of full-resolution `b1_vap` data | Zarr v3 | HPC Kestrel / OpenEI AWS | Yes |
| `b2_monthly_mean_vap` | Monthly summary statistics of value-added products | NetCDF (nc) | HPC Kestrel | No |
| `b3_yearly_mean_vap` | Yearly summary statistics of value-added products | NetCDF (nc) | HPC Kestrel | No |
| `b4_vap_summary_parquet` | Summary data in Parquet format for analytics | Parquet | HPC Kestrel / OpenEI AWS | Yes |
| `b5_vap_atlas_summary_parquet` | Subset of summary data for Marine Energy Atlas | Parquet | HPC Kestrel | No |

# Location Details

<div id="tbl-loc-spec">

<div class="cell-output cell-output-display cell-output-markdown">

| Location Name | Output Name | Input Directory |
|:---|:---|:---|
| Aleutian Islands, Alaska | AK_aleutian_islands | Aleutian_Islands_year |
| Cook Inlet, Alaska | AK_cook_inlet | Cook_Inlet_PNNL |
| Piscataqua River, New Hampshire | NH_piscataqua_river | PIR_full_year |
| Puget Sound, Washington | WA_puget_sound | Puget_Sound_corrected |
| Southeast, Alaska | AK_southeast | AK_southeast |
| Western Passage, Maine | ME_western_passage | Western_Passage_corrected |

</div>

Table 7: High Resolution Tidal Hindcast Available Locations

</div>

## Time Specification

<div id="tbl-loc-spec-time">

<div class="cell-output cell-output-display cell-output-markdown">

| Location Name | Data Start Time \[UTC\] | Data End Time \[UTC\] | Sampling Frequency | Time Count |
|:---|:---|:---|:---|---:|
| Aleutian Islands, Alaska | 2010-06-03 00:00:00 | 2011-06-02 23:00:00 | Hourly | 8760 |
| Cook Inlet, Alaska | 2005-01-01 00:00:00 | 2005-12-31 23:00:00 | Hourly | 8760 |
| Piscataqua River, New Hampshire | 2007-01-01 00:00:00 | 2007-12-31 23:30:00 | Half-Hourly | 17520 |
| Puget Sound, Washington | 2015-01-01 00:00:00 | 2015-12-30 23:30:00 | Half-Hourly | 17472 |
| Southeast, Alaska | 2008-01-01 00:00:00 | 2008-12-30 23:30:00 | Half-Hourly | 17520 |
| Western Passage, Maine | 2017-01-01 00:00:00 | 2017-12-31 23:30:00 | Half-Hourly | 17520 |

</div>

Table 8: High Resolution Tidal Hindcast Time Specification

</div>

## Data Format

| Label                       | Specification   |
|-----------------------------|-----------------|
| File Format(s)              | NetCDF4, `*.nc` |
| Total Combined Dataset Size | ~10TB           |

## Original Data Volume Format

| Location | File Count | Directory Count | Total Data Volume | Average File Size | Duration Per File |
|----|----|----|----|----|----|
| AK, Aleutian Islands | 370 | 1 | 2.72 TB | 6.9 GB | 1 Day |
| AK, Cook Inlet | 366 | 1 | 1.31 TB | 3.4 GB | 1 Day |
| ME, Western Passage | 406 | 6 | 2.53 TB | 33 GB | 5 Days |
| NH, Piscataqua River | 370 | 1 | 1.60 TB | 4.1 GB | 1 Day |
| WA, Puget Sound | 83 | 13 | 3.33 TB | 45 GB | 5 Days |

## Temporal Details

| Label | Specification |
|----|----|
| Date/Time Format | modified julian day (MJD), `time`, UTC String, `Times` |
| Timezone | UTC |
| Expected Start Date | Varies by location (see below) |
| Expected End Date | Varies by location (see below) |
| Sampling Frequency, $\Delta t$ \[s\] | 1800s (30min) or 3600s (60min) by location |

### Location-Specific Temporal Details

| Location | Start Date | End Date | Temporal Resolution | $\Delta t$ \[s\] |
|----|----|----|----|----|
| Aleutian Islands | 2010-06-03 00:00:00 | 2011-06-02 23:00:00 | hourly | 3600 |
| Cook Inlet | 2005-01-01 00:00:00 | 2005-12-31 23:00:00 | hourly | 3600 |
| Southeast Alaska | 2008-01-01 00:00:00 | 2008-12-30 23:30:00 | half-hourly | 1800 |
| Western Passage | 2017-01-01 00:00:00 | 2017-12-31 23:30:00 | half-hourly | 1800 |
| Piscataqua River | 2007-01-01 00:00:00 | 2007-12-31 23:30:00 | half-hourly | 1800 |
| Puget Sound | 2015-01-01 00:00:00 | 2015-12-30 23:30:00 | half-hourly | 1800 |

## Spatial Details

| Label | Specification |
|----|----|
| Location Names | AK Aleutian Islands, AK Cook Inlet, AK Southeast, ME Western Passage, NH Piscataqua River, WA Puget Sound |
| Coordinate Format | latitude/longitude, UTM, or state-plane Cartesian (see below) |
| Grid Type | Unstructured triangular grid (FVCOM) |
| Grid Dimensions | Varies by location (nodes, elements/faces) |
| Grid Dimension Details | Nodes at vertices, elements/faces at centers |
| Spatial Uncertainty | Not Defined |

### Location-Specific Spatial Details

| Location | Coordinate System | Notes |
|----|----|----|
| Aleutian Islands | latitude/longitude | Global coordinate system |
| Cook Inlet | latitude/longitude | Global coordinate system |
| Southeast Alaska | NAD83(NSRS2007) / Alaska zone 1 | Cartesian reprojected via EPSG:3468 |
| Western Passage | UTM zone 19 | Local projection |
| Piscataqua River | UTM zone 19 | Local projection |
| Puget Sound | UTM zone 10 | Local projection |

## Dimension Details

| Label | Specification |
|----|----|
| Required Dimensions | time, node, nele/face, siglay/sigma_layer |
| Required Dimension Data Types | time: float32/datetime64, node: int64, nele/face: int64, siglay: float32 |
| Required Dimension Descriptions | time: temporal dimension, node: mesh vertices, nele/face: mesh elements, siglay: vertical sigma layers |
| Optional Dimensions | siglev, three, face_node_index |
| Optional Dimension Data Types | siglev: float32, three: int64, face_node_index: int64 |
| Optional Dimension Descriptions | siglev: sigma level interfaces, three: triangle connectivity, face_node_index: mapping between faces and nodes |

# HPC Data Locations

<div id="tbl-test">

<div class="cell-output cell-output-display cell-output-markdown">

| Type | Data Level | Name | Kestrel Path |
|:---|:---|:---|:---|
| Input | 00 | Original | `<location>/<version>/00_raw` |
| Output | A1 | Standardized | `<location>/<version>/a1_std` |
| Output | A2 | Standardized Partition | `<location>/<version>/a2_std_partition` |
| Output | B1 | Vap | `<location>/<version>/b1_vap` |
| Output | B1 | Vap Daily Compressed | `<location>/<version>/b1_vap_daily_compressed` |
| Output | B1 | Vap Partition | `<location>/<version>/b1_vap_by_point_partition` |
| Output | B2 | Monthly Summary Vap | `<location>/<version>/b2_monthly_mean_vap` |
| Output | B3 | Yearly Summary Vap | `<location>/<version>/b3_yearly_mean_vap` |
| Output | By | Yearly Summary Vap By Face | `<location>/<version>/b3_yearly_mean_vap/by_face` |
| Output | B4 | Vap Summary Parquet | `<location>/<version>/b4_vap_summary_parquet` |
| Output | B5 | Vap Atlas Summary Parquet | `<location>/<version>/b5_vap_atlas_summary_parquet` |
| Output | <Version> | Combined Vap Atlas | `all_locations_combined_gis/<version>` |
| Output | B1 | Zarr | `<location>/<version>/b1_vap_zarr` |
| Output | Zarr | Zarr Build | `<location>/<version>/metadata/zarr_build` |
| Output | Hsds | Hsds | `<location>/<version>/hsds` |
| Output | Individual | Hsds Temp | `<location>/<version>/hsds/individual_temp_files` |
| Output | Shared | Tracking | `<location>/<version>/metadata/shared` |
| Output | Dataset | Attributes | `<location>/<version>/metadata/dataset_attributes` |
| Output | Sha | Sha 256 | `<location>/<version>/metadata/sha_256` |
| Output | V\<Manifest | Manifest | `manifest/v<manifest_version>` |

</div>

Table 9: Available Data on Kestrel

</div>

# Model Data Specification

## Model Version Numbers

| Name          | Specification |
|---------------|---------------|
| Model Version | FVCOM_4.3.1   |
| Conventions   | CF-1.0        |

## Required Original Variables

These variables with the specified types must exist in the input
original datasets

<div id="tbl-req-orig-vrs">

<div class="cell-output cell-output-display cell-output-markdown">

| Variable | Data Type | Coordinates | Dimensions |
|:---|:---|:---|:---|
| time | float32 | \[‘time’\] | \[‘time’\] |
| Times | \|S26 | \[‘time’\] | \[‘time’\] |
| lat | float32 | \[‘lon’, ‘lat’\] | \[‘node’\] |
| lon | float32 | \[‘lon’, ‘lat’\] | \[‘node’\] |
| latc | float32 | \[‘lonc’, ‘latc’\] | \[‘nele’\] |
| lonc | float32 | \[‘lonc’, ‘latc’\] | \[‘nele’\] |
| x | float32 | \[‘lon’, ‘lat’\] | \[‘node’\] |
| y | float32 | \[‘lon’, ‘lat’\] | \[‘node’\] |
| xc | float32 | \[‘lonc’, ‘latc’\] | \[‘nele’\] |
| yc | float32 | \[‘lonc’, ‘latc’\] | \[‘nele’\] |
| nele | int64 | \[‘lonc’, ‘latc’\] | \[‘nele’\] |
| node | int64 | \[‘lon’, ‘lat’\] | \[‘node’\] |
| nv | int32 | \[‘lonc’, ‘latc’\] | \[‘three’, ‘nele’\] |
| three | int64 | \[\] | \[‘three’\] |
| zeta | float32 | \[‘lon’, ‘lat’, ‘time’\] | \[‘time’, ‘node’\] |
| h_center | float32 | \[‘lonc’, ‘latc’\] | \[‘nele’\] |
| siglev_center | float32 | \[‘lonc’, ‘latc’\] | \[‘siglev’, ‘nele’\] |
| u | float32 | \[‘lonc’, ‘latc’, ‘time’\] | \[‘time’, ‘siglay’, ‘nele’\] |
| v | float32 | \[‘lonc’, ‘latc’, ‘time’\] | \[‘time’, ‘siglay’, ‘nele’\] |

</div>

Table 10: Required Original Variables

</div>

<div id="tbl-req-orig-vrs-2">

<div class="cell-output cell-output-display cell-output-markdown">

| Variable | Long Name | Standard Name | Units | Format | Time Zone |
|:---|:---|:---|:---|:---|:---|
| time | time | Not Found | days since 1858-11-17 00:00:00 | modified julian day (MJD) | UTC |
| Times | Not Found | Not Found |  | N/A | UTC |
| lat | nodal latitude | latitude | degrees_north | N/A | N/A |
| lon | nodal longitude | longitude | degrees_east | N/A | N/A |
| latc | zonal latitude | latitude | degrees_north | N/A | N/A |
| lonc | zonal longitude | longitude | degrees_east | N/A | N/A |
| x | nodal x-coordinate | Not Found | meters | N/A | N/A |
| y | nodal y-coordinate | Not Found | meters | N/A | N/A |
| xc | zonal x-coordinate | Not Found | meters | N/A | N/A |
| yc | zonal y-coordinate | Not Found | meters | N/A | N/A |
| nele | Not Found | Not Found |  | N/A | N/A |
| node | Not Found | Not Found |  | N/A | N/A |
| nv | nodes surrounding element | Not Found |  | N/A | N/A |
| three | Not Found | Not Found |  | N/A | N/A |
| zeta | Water Surface Elevation | sea_surface_height_above_geoid | meters | N/A | N/A |
| h_center | Bathymetry | sea_floor_depth_below_geoid | m | N/A | N/A |
| siglev_center | Sigma Levels | ocean_sigma/general_coordinate |  | N/A | N/A |
| u | Eastward Water Velocity | eastward_sea_water_velocity | meters s-1 | N/A | N/A |
| v | Northward Water Velocity | Northward_sea_water_velocity | meters s-1 | N/A | N/A |

</div>

Table 11: Required Original Variables, Continued

</div>

# Data Quality Assurance and Quality Control

Data quality assurance and quality control (QA/QC) procedures are
critical to ensure the integrity, accuracy, and reliability of the tidal
hindcast datasets. The project implements a comprehensive set of
verification processes to verify both individual files and the complete
dataset for each location.

## QA/QC Overview

| Category | Verification Process | Checked By | Is Compliant |
|----|----|----|----|
| Model Specification | Verification of model version, conventions, and required variables | NLR | Yes |
| Temporal Integrity | Validation of time steps, chronological ordering, and expected frequency | NLR | Yes |
| Spatial Consistency | Verification of coordinate systems and spatial grid consistency | NLR | Yes |
| Metadata Consistency | Validation of global attributes across files | NLR | Yes |
| Dataset Structure | Verification of dimension, variable, and coordinate consistency | NLR | Yes |
| Physical Validity | Range checks for physically meaningful values | PNNL |  |
| Completeness | Verification of temporal coverage and required variables | NLR | Yes |

## Automated Verification System

As the first step of data processing `tidal_fvcom/verify.py` computes
the following checks for each location individually:

### 1. Model Specification Verification

- **Purpose**: Ensure files conform to expected FVCOM model
  specifications
- **Checks Performed**:
  - Validate model version matches expected value (FVCOM 4.3.1)
  - Verify conventions attribute (CF-1.0)
  - Confirm presence of all required variables
  - Validate variable data types and precision
  - Verify expected dimensions for each variable
  - Confirm required coordinates are present
  - Validate required variable attributes

### 2. Temporal Integrity Verification

- **Purpose**: Ensure consistent and complete time series data
- **Checks Performed**:
  - Verify time values always increase (monotonicity)
  - Validate time step frequency matches expected delta_t for location
  - Ensure no duplicate timestamps (with configurable handling strategy)
  - Check dataset spans expected temporal range from start_date_utc to
    end_date_utc
  - Verify consistent time steps throughout the dataset

### 3. Coordinate System Verification

- **Purpose**: Ensure consistent spatial representation
- **Checks Performed**:
  - Standardize coordinates according to location specifications
    (lat/lon or UTM)
  - Verify coordinate arrays match across all files for a location
  - Validate spatial coordinate integrity and consistency

#### Coordinate Transformation Specifications

#### Overview

The tidal hindcast dataset includes locations that use different
coordinate systems. A standardized transformation process ensures all
data is consistently represented in geographic coordinates
(latitude/longitude) for analysis and visualization.

## Coordinate Systems by Location

| Location | Original Coordinate System | Transformation Required |
|----|----|----|
| Aleutian Islands | Geographic (lat/lon) | No |
| Cook Inlet | Geographic (lat/lon) | No |
| Southeast Alaska | NAD83(NSRS2007) / Alaska zone 1 (3468) | Yes |
| Western Passage | UTM Zone 19 (NAD83) | Yes |
| Piscataqua River | UTM Zone 19 (NAD83) | Yes |
| Puget Sound | UTM Zone 10 (NAD83) | Yes |

## Transformation Process

### Input Coordinate Reference Systems

- **Geographic Coordinates**: WGS84 datum (World Geodetic System 1984)
- **UTM Coordinates**: NAD83 datum (North American Datum 1983) with
  zone-specific projections
  - Western Passage: UTM Zone 19N
  - Piscataqua River: UTM Zone 19N
  - Puget Sound: UTM Zone 10N

### Output Coordinate Reference System

All data is transformed to a standardized geographic coordinate
system: - **Projection**: Latitude/Longitude - **Datum**: WGS84 -
**Ellipsoid**: WGS84 - **Angular Units**: Decimal degrees

### Transformation Implementation

The coordinate transformation process includes the following steps:

1.  **System Detection**:
    - Identify coordinate system from dataset attributes
      (`CoordinateSystem`)
    - Detect if transformation is required based on location
      configuration
2.  **Transformer Creation**:
    - For geographic coordinates (Aleutian Islands, Cook Inlet): No
      transformation required
    - For UTM coordinates (Western Passage, Piscataqua River, Puget
      Sound):
      - Create transformer from source UTM projection to WGS84
      - Source CRS defined by EPSG code based on UTM zone
3.  **Coordinate Processing**:
    - Transform node coordinates (original grid vertices)
    - Transform cell center coordinates (centroids of triangular
      elements)
    - Normalize longitudes to range \[-180, 180\] to handle date line
      crossing
4.  **Validation Procedures**:
    - Verify latitude values are within valid range \[-90, 90\]
    - Verify longitude values are within valid range \[-180, 180\]
    - Verify that cell centers lie within their triangular faces
    - Handle special cases for triangles crossing the international date
      line

## Projection String Limitations

While the original data files contain projection string information for
some locations, these strings could not be used directly due to several
issues:

1.  **Inconsistent Format**: The projection strings in the data files
    use non-standard formats and degree-minute notations (e.g., `-70d10`
    instead of decimal degrees `-70.16667`).

2.  **Incomplete Parameters**: Some projection strings lack important
    parameters required for accurate transformation.

3.  **UTM Zone Information**: For locations like Puget Sound, the
    projection string is listed as “none” despite using a UTM coordinate
    system.

4.  **Verification Challenges**: The original projection strings
    produced inconsistent results when plotted on maps.

Due to these limitations, the transformation process relies on
explicitly defined UTM zone parameters for each location rather than
parsing the projection strings from the data files. This approach
ensures consistent and accurate coordinate transformations across all
datasets.

## Coordinate Components

The standardized coordinate information includes:

| Component      | Description                                            |
|----------------|--------------------------------------------------------|
| lat_centers    | Latitude values at cell/element centers                |
| lon_centers    | Longitude values at cell/element centers               |
| lat_nodes      | Latitude values at mesh nodes/vertices                 |
| lon_nodes      | Longitude values at mesh nodes/vertices                |
| lat_face_nodes | Latitude values of nodes forming each triangular face  |
| lon_face_nodes | Longitude values of nodes forming each triangular face |

## Original Data Quality Report

| Label | Specification |
|----|----|
| Completeness | Full spatial and temporal coverage with few exceptions |
|  | Piscataqua River Missing Sigma Layer |
| Known Data Gaps | Puget Sound missing one day (2015-12-31) |
| Files with Issues | AK Aleutian Islands: MD_AIS_west_hrBathy_0370.nc (excluded) |
|  | AK Cook Inlet: cki_0366.nc (excluded) |
|  | NH Piscataqua River: PIR_0368.nc (excluded) |
| Quality Assessment Methods | FVCOM model validation against observational data |
| Flagging System | No flags in original data |

### 4. Global Attribute Equality Verification

- **Purpose**: Ensure consistent metadata across files
- **Checks Performed**:
  - Compare global attributes across files for consistency
  - Identify and report attribute mismatches
  - Allow configured exclusions for attributes that may vary (e.g.,
    history)

### 5. Dataset Structure Equality Verification

- **Purpose**: Ensure consistent structure across dataset files
- **Checks Performed**:
  - Verify consistent variable names across files
  - Validate dimension definitions match
  - Confirm coordinate definitions are consistent
  - Check attribute consistency for all components

## Quality Control Actions

The verification system implements several actions upon finding quality
issues:

| Action | Implementation | Details |
|----|----|----|
| Data Filtering | Exclusion of problematic files listed in configuration | Skip files manually specified in `config.py` |
| Verification Tracking | Generation of timestamped tracking files for each verification stage | Track timestamps for integrity and downstream processing |
| Temporal Coverage Validation | Verification of complete temporal coverage from start to end date |  |
| Time Series Repair | Identification of missing or duplicated timestamps | Use `"time_specification": "drop_duplicate_timestamps_keep_strategy": "first"` to handle duplicate timestamps |
| Spatial Integrity Validation | Confirmation of correct coordinate system implementation | Verify that face center points are within node coordinates. |

# Derived Variables, Value Added Products (VAP)

| Variable Name | Description | Formula | Units |
|----|----|----|----|
| vap_sea_water_speed | Sea Water Speed | $\sqrt{u^2 + v^2}$ | m s-1 |
| vap_sea_water_to_direction | Sea Water Velocity To Direction | $\text{mod}(90 - \text{atan2}(v, u) \cdot \frac{180}{\pi}, 360)$ | degree |
| vap_sea_water_power_density | Sea Water Power Density | $\frac{1}{2} \rho \cdot \text{speed}^3$ where $\rho = 1025$ kg/m³ | W m-2 |
| vap_zeta_center | Sea Surface Height at Cell Centers | Average of zeta values from three nodes of each face | m |
| vap_depth | Sigma Layer Depth Below Sea Surface | $-(h + \zeta) \times \sigma$ | m |
| vap_sea_floor_depth | Sea Floor Depth Below Sea Surface | $h + \zeta$ | m |
| vap_water_column_mean | Water Column Mean of a Variable | Mean across sigma layers | variable |
| vap_water_column_max | Water Column Maximum of a Variable | Maximum value across sigma layers | variable |
| vap_water_column_p95 | Water Column 95th Percentile of a Variable | Percentile value across sigma layers | variable |

## Partition Specifications

| Location         | Partition Frequency | Approximate Size per Partition |
|------------------|---------------------|--------------------------------|
| Aleutian Islands | 5D (5 days)         | 30 GB per partition            |
| Cook Inlet       | 1M (Monthly)        | ~35GB per partition            |
| Southeast Alaska | 5D (5 days)         | ~30GB per partition            |
| Western Passage  | 1M (Monthly)        | ~50GB per partition            |
| Piscataqua River | 1M (Monthly)        | ~67GB per partition            |
| Puget Sound      | 5D (5 days)         | 30 GB per partition            |

# Data Levels and Processing Pipeline

The processing pipeline for the tidal hindcast data follows a structured
approach with clearly defined data levels. Each level represents a
specific stage of processing, with increasing value added as data
progresses through the pipeline.

## Data Level Definitions

| Data Level | Code | Description |
|----|----|----|
| Raw | `00_raw` | Original FVCOM model outputs with no modifications |
| Level a1 | `a1_std` | Standardized data with consistent variable naming, attributes, and quality control |
| Level a2 | `a2_std_partition` | Standardized data partitioned by time intervals for efficient processing |
| Level b1 | `b1_vap` | Value-added products including derived variables (velocity, power density, etc.) |
| Level b2 | `b2_summary_vap` | Statistical summaries across the vertical water column |
| Level b3 | `b3_vap_partition` | Partitioned VAP data for further processing |
| Level b5 | `b5_vap_summary_parquet` | Summary statistics in Parquet format optimized for data analytics |
| Level b6 | `b6_vap_atlas_summary_parquet` | NLR Marine Energy Atlas-ready summary data in Parquet format for visualization |

## Detailed Data Level Specifications

### Original/Raw Data (`00_raw`)

- **Description**: Original model output files from FVCOM in NetCDF
  format
- **Processing**: None, direct outputs from FVCOM model version 4.3.1
- **Variables**: Original variable names and attributes from FVCOM
  (time, lat, lon, u, v, zeta, etc.)
- **Dimensions**: Original mesh dimensions (node, nele, siglev, siglay)
- **File Format**: NetCDF4
- **Temporal Coverage**: Full modeled time period, varies by location (1
  year)
- **File Naming**: Original FVCOM model output naming
- **Storage**: Original data archived on AWS
- **Access**: Project use only, not public

### Level a1: Standardized Data (`a1_std`)

- **Description**: Standardized data with consistent variable naming and
  quality control
- **Processing**:
  - Standardized variable names and attributes according to CF
    conventions
  - Coordinate transformations (if applicable, e.g., UTM to lat/lon)
  - Time coordinate conversion to standard datetime format
  - Basic quality control (range checking, duplicate removal)
  - Variable metadata standardization
- **Variables**: Same as raw data but with standardized names and
  attributes
- **File Format**: NetCDF4, `*.nc`
- **Temporal Coverage**: Full modeled time period, varies by location (1
  year)
- **File Naming**: Following Marine Energy Data Pipeline convention
- **Storage**: HPC project storage
- **Access**: Project use only, not public

### Level a2: Standardized Partitioned Data (a2_std_partition)

- **Description**: Standardized data partitioned into specified time
  chunks for efficient processing
- **Processing**:
  - Time-based partitioning of a1 data into manageable chunks
  - Frequency varies by location (7D, 5D, or monthly)
- **Variables**: Same as a1 level
- **File Format**: NetCDF4, `*.nc`
- **Temporal Coverage**: Location-specific partitions of full time
  period
- **File Naming**: Marine Energy Data Pipeline convention with partition
  identifiers
- **Storage**: HPC project storage, Archived to AWS Long Term Storage
- **Access**: Project use only, not public

### Level b1: Value-Added Products (b1_vap)

- **Description**: Engineering focused dataset with derived variables
  for tidal energy assessment
- **Processing**:
  - Calculation of sea water speed (vector magnitude from u, v)
  - Calculation of flow direction (to/from directions)
  - Calculation of power density (½ρv³)
  - Calculation of depth at sigma levels
  - Interpolation of surface elevation to element centers
- **New Variables**:
  - `vap_sea_water_speed`
  - `vap_sea_water_to_direction`
  - `vap_sea_water_power_density`
  - `vap_element_volume`
  - `vap_zeta_center`
  - `vap_sigma_depth`
  - `vap_sea_floor_depth`
  - `vap_water_column_mean_u`
  - `vap_water_column_mean_v`
  - `vap_water_column_mean_to_direction`
  - `vap_water_column_mean_sea_water_speed`
  - `vap_water_column_max_sea_water_speed`
  - `vap_water_column_mean_sea_water_power_density`
  - `vap_water_column_max_sea_water_power_density`
- **File Format**: NetCDF4
- **Temporal Coverage**: Same as a2 partitions
- **File Naming**: Marine Energy Data Pipeline convention
- **Storage**: HPC project storage and OpenEI AWS
- **Access**: Public access on OpenEI AWS

### Level b2: Summary Statistics (`b2_summary_vap`)

- **Description**: Statistical summaries of the VAP data across the
  water column
- **Processing**:
  - Calculation of water column statistics for key variables:
    - Mean (average across all sigma layers)
    - Median
    - Maximum values
    - 95th percentile values
- **New Variables**:
  - water_column_mean_sea_water_speed
  - water_column_median_sea_water_speed
  - water_column_max_sea_water_speed
  - water_column_95th_percentile_sea_water_speed
  - water_column_mean_sea_water_power_density
  - water_column_median_sea_water_power_density
  - water_column_max_sea_water_power_density
  - water_column_95th_percentile_sea_water_power_density
  - water_column_mean_eastward_velocity
  - water_column_mean_northward_velocity
  - water_column_mean_to_direction
  - water_column_mean_from_direction
- **File Format**: NetCDF4
- **Temporal Coverage**: Full modeled time period, varies by location (1
  year)
- **File Naming**: Marine Energy Data Pipeline convention
- **Storage**: HPC project storage and OpenEI AWS
- **Access**: Public access on OpenEI AWS

### Level b3: VAP Partitioned Data (`b3_vap_partition`)

- **Description**: Partitioned value-added products in individual files
  by location
- **Processing**: Time-based partitioning of b1 data
- **Variables**: Same as b1 level
- **File Format**: NetCDF4
- **Temporal Coverage**: Location-specific partitions of full time
  period
- **File Naming**: Marine Energy Data Pipeline convention with partition
  identifiers
- **Storage**: HPC project storage
- **Access**: Project use only, not public

### Level b4: Summary Parquet Files (b4_vap_summary_parquet)

- **Description**: Summary statistics in Parquet format with depth
  output as columnar data `<u_sigma_layer_n>`, etc
- **Processing**:
  - Conversion of b2 summary data to Parquet format
  - Optimization of table schema for analytics queries
- **Variables**: Same as b2 level but in tabular format
- **File Format**: Apache Parquet
- **Temporal Coverage**: Full modeled time period, varies by location (1
  year)
- **File Naming**: Marine Energy Data Pipeline convention with parquet
  extension
- **Storage**: HPC project storage and OpenEI AWS
- **Access**: Public access on OpenEI AWS

### Level b5: Atlas Summary Parquet Files (b5_vap_atlas_summary_parquet)

- **Description**: Specially formatted summary data for the Marine
  Energy Atlas visualization platform
- **Processing**:
  - Processing of summary statistics for Atlas-specific requirements
  - Optimization for web-based visualization
  - Aggregation of key metrics for interactive maps and charts
- **Variables**: Selected summary variables optimized for Atlas
  visualization
- **File Format**: Apache Parquet
- **Temporal Coverage**: Full modeled time period, varies by location (1
  year)
- **File Naming**: Marine Energy Data Pipeline convention with atlas
  identifier
- **Storage**: HPC project storage and OpenEI AWS
- **Access**: Public access on OpenEI AWS

## Processing Workflow

The data processing follows a sequential workflow:

1.  **Raw Data**: Original FVCOM model outputs
2.  **Standardization**: Conversion to a1_std with consistent naming and
    attributes
3.  **Partitioning**: Division into manageable time chunks
    (a2_std_partition)
4.  **Derivation**: Calculation of value-added variables (b1_vap)
5.  **Statistical Analysis**: Computation of summary statistics
    (b2_summary_vap)
6.  **Format Conversion**: Conversion to Parquet for analytics (b5) and
    Atlas visualization (b6)

Each step in the workflow adds value to the dataset, either through
standardization, derivation of new variables, statistical analysis, or
optimization for specific use cases.

## Directory Structure

The project follows a structured directory organization with clearly
defined paths for each data processing level. All outputs are organized
by location.

| Label | Path | Description |
|----|----|----|
| Standardized (a1) | `/projects/hindcastra/Tidal/datasets/<location>/a1_std` | Standardized data with quality control |
| Standardized Partition (a2) | `/projects/hindcastra/Tidal/datasets/<location>/a2_std_partition` | Standardized data partitioned into monthly data |
| VAP (b1) | `/projects/hindcastra/Tidal/datasets/<location>/b1_vap` | Value-added products including derived variables |
| Summary VAP (b2) | `/projects/hindcastra/Tidal/datasets/<location>/b2_summary_vap` | Summary statistics of value-added products |
| VAP Partition (b3) | `/projects/hindcastra/Tidal/datasets/<location>/b3_vap_partition` | Value-added products partitioned by location |
| VAP Summary Parquet (b5) | `/projects/hindcastra/Tidal/datasets/<location>/b5_vap_summary_parquet` | Summary data in Parquet format for analytics |
| VAP Atlas Summary (b6) | `/projects/hindcastra/Tidal/datasets/<location>/b6_vap_atlas_summary_parquet` | Atlas-ready summary data in Parquet format |
| Tracking | `/projects/hindcastra/Tidal/datasets/<location>/z99_tracking` | Logs and processing metadata |

## Data Levels

| Data Level | Description | Format |
|----|----|----|
| `00_raw` | Original NetCDF files from FVCOM model | NetCDF (nc) |
| `a1_std` | Standardized data with consistent naming and attributes | NetCDF (nc) |
| `a2_std_partition` | Standardized data partitioned by time chunks for processing | NetCDF (nc) |
| `b1_vap` | Value-added products with derived variables, full temporal resolution | NetCDF (nc) |
| `b2_summary_vap` | Summary statistics of value-added products | NetCDF (nc) |
| `b3_vap_partition` | Partitioned VAP data for efficient processing | NetCDF (nc) |
| `b4_vap_summary_parquet` | Summary data in Parquet format for analytics | Parquet |
| `b5_vap_atlas_summary_parquet` | Atlas-ready summary data for visualization | Parquet |

## File Naming Convention

All output files follow the Marine Energy Data Pipeline naming
convention, which ensures consistency and traceability across all data
products.

### Data Level File Format

    location_id.dataset_name[-qualifier][-temporal].data_level.date.time.ext

Where: - `location_id`: Identifier for the location (e.g.,
AK_aleutian_islands) - `dataset_name`: Type of data (e.g.,
tidal_hindcast_fvcom) - `qualifier`: Optional string to distinguish
datasets from the same instrument - `temporal`: Temporal resolution
(e.g., 1h, 30m) - `data_level`: Two-character descriptor indicating
processing level (a1, b1, etc.) - `date`: Date in YYYYMMDD format -
`time`: Time in HHMMSS format - `ext`: File extension (nc for NetCDF,
parquet for Parquet files)

# Running the Processing Workflow

## Environment Setup (`pixi`)

This repository uses [pixi](https://pixi.sh) with locked dependencies
(`pyproject.toml` and `pixi.lock`). On Kestrel, install the locked
environment once from a login node before submitting SLURM jobs:

``` bash
pixi install --locked
```

For local development and testing:

``` bash
pixi run -e dev test
pixi run -e dev render-readme
```

## Usage

The unified orchestrator dispatches the workflow (`verify` -\>
`standardize` -\> `partition` -\> `vap` -\> `zarr` / `summary` /
`upload`) for a location as a chain of SLURM jobs wired with
`--dependency=afterok`.

``` bash
pixi run python run.py --list-steps                 # list steps and sub-products
pixi run python run.py cook_inlet                   # full run
pixi run python run.py cook_inlet --from vap        # resume from a step
pixi run python run.py cook_inlet --only zarr       # build the b1_vap Zarr v3 store
pixi run python run.py cook_inlet --status          # per-level status, no submission
pixi run python run.py cook_inlet --dry-run         # print the SLURM plan, submit nothing
```

## Maintenance & Verification Scripts

``` bash
# Check Zarr v3 store structure and chunk counts (safe on login node)
pixi run python scripts/maintenance/check_zarr_store.py southeast_alaska

# Run IOOS CF/ACDD compliance-checker on a NetCDF file or Zarr v3 store
uv run scripts/maintenance/check_metadata_compliance.py <path-to-nc-or-zarr>
```

# Included Metadata

<div id="tbl-included-metadata">

<div class="cell-output cell-output-display cell-output-markdown">

| Label | Key | Value |
|:---|:---|:---|
| Conventions | Conventions | CF-1.10, ACDD-1.3, ME Data Pipeline-1.0 |
| Acknowledgement | acknowledgement | This work was funded by the U.S. Department of Energy’s Hydropower and Hydrokinetic Office (H2O). The authors gratefully acknowledge project support from Heather Spence and Jim McNally (U.S. Department of Energy Hydropower and Hydrokinetic Office) and Mary Serafin (National Laboratory of the Rockies). Technical guidance was provided by Levi Kilcher, Caroline Draxl, and Katie Peterson (National Laboratory of the Rockies). |
| Citation | citation | Yang, Zhaoqing, Taiping Wang, Mithun Deb, Preston Spicer, Matthew Willi Brand, Yicheng Huang, Andrew Simms, Ethan Young, Guilherme Castelao, and Mike Lawson. 2025. ‘High Resolution Tidal Hindcast’. |
| Creator Country | creator_country | USA |
| Creator Email | creator_email | zhaoqing.yang@pnnl.gov |
| Creator Institution | creator_institution | Pacific Northwest National Laboratory (PNNL) |
| Creator Institution Url | creator_institution_url | https://www.pnnl.gov/ |
| Creator Name | creator_name | Zhaoqing Yang |
| Creator Sector | creator_sector | gov_federal |
| Creator State | creator_state | Washington |
| Creator Type | creator_type | institution |
| Creator Url | creator_url | https://www.pnnl.gov/projects/ocean-dynamics-modeling/tidal-energy |
| Contributor Name | contributor_name | Taiping Wang, Mithun Deb, Preston Spicer, Matthew Willi Brand, Yicheng Huang, Levi Kilcher, Kevin Haas, Andrew Simms, Ethan Young, Guilherme Castelao, Michael Lawson |
| Contributor Role | contributor_role | author, author, author, author, author, author, author, processor, processor, principalInvestigator, contributor |
| Contributor Role Vocabulary | contributor_role_vocabulary | https://vocab.nerc.ac.uk/collection/G04/current/ |
| Contributor Url | contributor_url | https://www.pnnl.gov, https://www.nlr.gov |
| Featuretype | featureType | timeSeriesProfile |
| Infourl | infoURL | https://us-marine-energy-resource.github.io/tidal/high_resolution_hindcast/ |
| Institution | institution | Pacific Northwest National Laboratory (PNNL) |
| Keywords | keywords | OCEAN TIDES, TIDAL ENERGY, VELOCITY, SPEED, DIRECTION, POWER DENSITY |
| License | license | Freely Distributed |
| Naming Authority | naming_authority | gov.nlr.water_power |
| Metadata Link | metadata_link | https://mhkdr.openei.org/submissions/632 |
| Program | program | U.S. Department of Energy (DOE) Hydropower and Hydrokinetic Office (H2O) Marine Energy Resource Assessment and Characterization |
| Project | project | High Resolution Tidal Hindcast |
| Publisher Country | publisher_country | USA |
| Publisher Email | publisher_email | gpimenta@nlr.gov |
| Publisher Institution | publisher_institution | National Laboratory of the Rockies (NLR) |
| Publisher Name | publisher_name | Guilherme Castelao |
| Publisher State | publisher_state | Colorado |
| Publisher Type | publisher_type | institution |
| Publisher Url | publisher_url | https://www.nlr.gov |

</div>

Table 12: Included Metadata

</div>

# Visualization Specification

## Locations

Base Path: `/projects/hindcastra/Tidal/datasets/<location>/`

| Name | File Location | Format | Type |
|----|----|----|----|
| Aleutian Islands, Alaska | `/b5_vap_atlas_summary_parquet/AK_aleutian_islands.tidal_hindcast_fvcom-year_average.b5.20100603.000000.parquet` | Parquet | Yearly Average Depth Average |
| Cook Inlet, Alaska | `/b5_vap_atlas_summary_parquet/AK_cook_inlet.tidal_hindcast_fvcom-year_average.b5.20050101.000000.parquet` | Parquet | Yearly Average Depth Average |
| Western Passage, Maine | `/b5_vap_atlas_summary_parquet/ME_western_passage.tidal_hindcast_fvcom-year_average.b5.20170101.000000.parquet` | Parquet | Yearly Average Depth Average |
| Piscataqua River, New Hampshire | `/b5_vap_atlas_summary_parquet/NH_piscataqua_river.tidal_hindcast_fvcom-year_average.b5.20070101.000000.parquet` | Parquet | Yearly Average Depth Average |

# Marine Energy Atlas Visualization Specification

See the [Marine Energy Atlas Visualization
Specification](./atlas/me_atlas_high_resolution_tidal_data_qoi_visualization_specification.md)
for full details on Atlas QOI layers, color scales, and formulas.

# Acknowledgement

This work was funded by the U.S. Department of Energy’s Hydropower and
Hydrokinetic Office (H2O). The authors gratefully acknowledge project
support from Heather Spence and Jim McNally (U.S. Department of Energy
Hydropower and Hydrokinetic Office) and Mary Serafin (National
Laboratory of the Rockies). Technical guidance was provided by Levi
Kilcher, Caroline Draxl, and Katie Peterson (National Laboratory of the
Rockies).

# Citation

Yang, Zhaoqing, Taiping Wang, Mithun Deb, Preston Spicer, Matthew Willi
Brand, Yicheng Huang, Andrew Simms, Ethan Young, Guilherme Castelao, and
Mike Lawson. 2025. ‘High Resolution Tidal Hindcast’.

# License

This software is licensed under the BSD 3-Clause License.

Copyright 2025 Alliance for Energy Innovation, LLC

NOTICE: This software was developed at least in part by Alliance for
Energy Innovation, LLC (“Alliance”) under Contract No. DE-AC36-08GO28308
with the U.S. Department of Energy and the U.S. Government retains for
itself and others acting on its behalf a nonexclusive, paid-up,
irrevocable worldwide license in the software to reproduce, prepare
derivative works, distribute copies to the public, perform publicly and
display publicly, and to permit others to do so.

# Contact

Please use GitHub issues for bug reports and feature requests. For other
inquiries, contact the [NLR Marine Energy Resource Characterization
Team](mailto:marineresource@nlr.gov).

## Disclaimer and Attribution

The National Laboratory of the Rockies (“NLR”) is operated for the U.S.
Department of Energy (“DOE”) by the Alliance for Energy Innovation, LLC
(“Alliance”). Pacific Northwest National Laboratory (PNNL) is managed
and operated by Battelle Memorial Institute (“Battelle”) for DOE. As
such the following rules apply:

This data arose from worked performed under funding provided by the
United States Government. Access to or use of this data (“Data”) denotes
consent with the fact that this data is provided “AS IS,” “WHEREIS” AND
SPECIFICALLY FREE FROM ANY EXPRESS OR IMPLIED WARRANTY OF ANY KIND,
INCLUDING BUT NOT LIMITED TO ANY IMPLIED WARRANTIES SUCH AS
MERCHANTABILITY AND/OR FITNESS FOR ANY PARTICULAR PURPOSE. Furthermore,
NEITHER THE UNITED STATES GOVERNMENT NOR ANY OF ITS ASSOCITED ENTITES OR
CONTRACTORS INCLUDING BUT NOT LIMITED TO THE
DOE/PNNL/NLR/BATTELLE/ALLIANCE ASSUME ANY LEGAL LIABILITY OR
RESPONSIBILITY FOR THE ACCURACY, COMPLETENESS, OR USEFULNESS OF THE
DATA, OR REPRESENT THAT ITS USE WOULD NOT INFRINGE PRIVATELY OWNED
RIGHTS. NO ENDORSEMENT OF THE DATA OR ANY REPRESENTATIONS MADE IN
CONNECTION WITH THE DATA IS PROVIDED. IN NO EVENT SHALL ANY PARTY BE
LIABLE FOR ANY DAMAGES, INCLUDING BUT NOT LIMITED TO SPECIAL, INDIRECT
OR CONSEQUENTIAL DAMAGES ARISING FROM THE PROVISION OF THIS DATA; TO THE
EXTENT PERMITTED BY LAW USER AGREES TO INDEMNIFY
DOE/PNNL/NLR/BATTELLE/ALLIANCE AND ITS SUBSIDIARIES, AFFILIATES,
OFFICERS, AGENTS, AND EMPLOYEES AGAINST ANY CLAIM OR DEMAND RELATED TO
USER’S USE OF THE DATA, INCLUDING ANY REASONABLE ATTORNEYS FEES
INCURRED.

The user is granted the right, without any fee or cost, to use or copy
the Data, provided that this entire notice appears in all copies of the
Data. In the event that user engages in any scientific or technical
publication utilizing this data user agrees to credit
DOE/PNNL/NLR/BATTELLE/ALLIANCE in any such publication consistent with
respective professional practice.
