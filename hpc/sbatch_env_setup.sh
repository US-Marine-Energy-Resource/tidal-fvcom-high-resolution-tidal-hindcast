#!/bin/bash
# Shared environment setup sourced by every hpc/*.sbatch job.
#
# Jobs must be submitted from the repository root (run.py does this), so
# SLURM_SUBMIT_DIR is the repo root and `python -m tidal_fvcom...` resolves.
#
# Kestrel pixi notes:
#   - Run `pixi install --locked` once on a login node before submitting jobs so
#     parallel SLURM array tasks do not concurrently modify .pixi/.
#   - --locked --no-install activates the pre-installed environment read-only.

TIDAL_FVCOM_PIXI_ENV="${TIDAL_FVCOM_PIXI_ENV:-default}"
TIDAL_FVCOM_PIXI_BIN="${TIDAL_FVCOM_PIXI_BIN:-${HOME}/.pixi/bin}"

echo "Initializing tidal hindcast sbatch environment on $(hostname)..."

# Run from the repository root
cd "${SLURM_SUBMIT_DIR}"

if [ -d "${TIDAL_FVCOM_PIXI_BIN}" ]; then
    export PATH="${TIDAL_FVCOM_PIXI_BIN}:${PATH}"
fi

if ! command -v pixi >/dev/null 2>&1; then
    echo "ERROR: pixi not found on PATH (checked ${TIDAL_FVCOM_PIXI_BIN})." >&2
    exit 1
fi

eval "$(pixi shell-hook -s bash -m "${SLURM_SUBMIT_DIR}/pyproject.toml" -e "${TIDAL_FVCOM_PIXI_ENV}" --locked --no-install)"

# Make the tidal_fvcom package importable from scripts outside it (e.g. atlas/)
export PYTHONPATH="${SLURM_SUBMIT_DIR}${PYTHONPATH:+:${PYTHONPATH}}"

# Force Python to flush print statements immediately
export PYTHONUNBUFFERED=1

echo "Python: $(which python)"
echo "Environment setup complete."
