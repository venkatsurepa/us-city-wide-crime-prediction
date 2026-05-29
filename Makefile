# Makefile — Rhyo US 12-city spatial crime prediction fairness audit
# Reproducibility wrapper. One target per analytical sub-experiment.
#
# Usage:
#   make help                        # list targets
#   make setup                       # install Python deps
#   make fetch-data                  # download Zenodo bundle into data/ + outputs/
#   make reproduce-empirical-paper   # run all analytical sub-experiments
#   make verify                      # re-derive every paper claim against artifacts
#
# Most analytical targets are idempotent: re-running on the same input data and
# same Python environment produces bit-equivalent output parquets.

SHELL := /bin/bash
PYTHON := python3
RHYO_REPO_ROOT := $(shell pwd)
export RHYO_REPO_ROOT

ZENODO_DOI := PLACEHOLDER_DOI
ZENODO_BUNDLE := rhyo_us_paper_data_v1.0.tar.gz

.PHONY: help setup fetch-data verify clean \
        reproduce-phase31 reproduce-phase32 reproduce-phase33 reproduce-phase34 reproduce-phase35 \
        reproduce-phase41 reproduce-phase42 reproduce-phase52 reproduce-phase6 reproduce-phase7 \
        reproduce-e1 reproduce-e2 reproduce-r2 reproduce-r3 reproduce-r4 \
        reproduce-mc reproduce-sb reproduce-e3 reproduce-uk \
        reproduce-figures reproduce-appendices reproduce-empirical-paper

help:
	@echo "Rhyo US 12-city fairness audit — reproducibility wrapper"
	@echo ""
	@echo "Setup:"
	@echo "  make setup                   # pip install -r requirements.txt"
	@echo "  make fetch-data              # download Zenodo bundle"
	@echo ""
	@echo "Per-phase reproduce (Phase 3 = covariate stack assembly):"
	@echo "  make reproduce-phase31       # TIGER 2023 block groups"
	@echo "  make reproduce-phase32       # Kontur Population r8 → r9"
	@echo "  make reproduce-phase33       # ACS 5-yr 2019-2023 demographics"
	@echo "  make reproduce-phase34       # ADI v4.0.1"
	@echo "  make reproduce-phase35       # r9-cell integration"
	@echo "  make reproduce-phase41       # feature finalization + decisions"
	@echo "  make reproduce-phase42       # modeling-ready parquet build"
	@echo "  make reproduce-phase52       # v15f cohort training (5 seeds × 12 cities)"
	@echo "  make reproduce-phase6        # fairness audit"
	@echo "  make reproduce-phase7        # transfer evaluation"
	@echo ""
	@echo "Per-experiment reproduce (strengthening + auxiliary):"
	@echo "  make reproduce-e1            # per-band feature importance"
	@echo "  make reproduce-e2            # NULL-model comparison"
	@echo "  make reproduce-r2            # 10K/5K/2.5K threshold sensitivity"
	@echo "  make reproduce-r3            # architecture invariance (Poisson + Bayesian)"
	@echo "  make reproduce-r4            # LVMPD external validation"
	@echo "  make reproduce-mc            # BH-FDR multiple comparisons"
	@echo "  make reproduce-sb            # Moran's I + spatial block bootstrap"
	@echo "  make reproduce-e3            # BLS unemployment mechanism test"
	@echo "  make reproduce-uk            # UK 22-city cross-program comparison"
	@echo ""
	@echo "All-in-one:"
	@echo "  make reproduce-empirical-paper   # all of the above sequentially (~12-18 h)"
	@echo "  make reproduce-figures       # 8 publication figures (PNG + PDF)"
	@echo "  make reproduce-appendices    # 8 appendix markdown tables"
	@echo ""
	@echo "Verification:"
	@echo "  make verify                  # re-derive every paper claim from artifacts"

setup:
	$(PYTHON) -m pip install --user -r requirements.txt

fetch-data:
	@echo "Fetching Zenodo deposit DOI $(ZENODO_DOI)..."
	@if [ "$(ZENODO_DOI)" = "PLACEHOLDER_DOI" ]; then \
		echo "ERROR: ZENODO_DOI not yet set in Makefile. Edit Makefile or pass:"; \
		echo "       make fetch-data ZENODO_DOI=10.5281/zenodo.xxxxxxx"; \
		exit 1; \
	fi
	curl -L -o $(ZENODO_BUNDLE) "https://zenodo.org/records/$(ZENODO_DOI)/files/$(ZENODO_BUNDLE)?download=1"
	tar -xzf $(ZENODO_BUNDLE)

# ─── Phase 3 covariate stack ──────────────────────────────────────────
reproduce-phase31:
	$(PYTHON) scripts/download_phase31_tiger.py
	$(PYTHON) scripts/build_phase31_blockgroups.py

reproduce-phase32: reproduce-phase31
	$(PYTHON) scripts/build_phase32_kontur.py
	$(PYTHON) scripts/build_phase32_coverage.py

reproduce-phase33: reproduce-phase31
	@test -n "$$CENSUS_API_KEY" || { echo "ERROR: set CENSUS_API_KEY"; exit 1; }
	$(PYTHON) scripts/build_phase33_acs.py
	$(PYTHON) scripts/build_phase33_summary.py

reproduce-phase34: reproduce-phase31
	$(PYTHON) scripts/build_phase34_adi.py

reproduce-phase35: reproduce-phase31 reproduce-phase32 reproduce-phase33 reproduce-phase34
	$(PYTHON) scripts/build_phase35_r9_features.py
	$(PYTHON) scripts/build_phase35_r9_integration.py
	$(PYTHON) scripts/build_phase35_events_monthly.py
	$(PYTHON) scripts/build_phase35_validate.py

reproduce-phase41:
	$(PYTHON) scripts/phase41_inventory_and_collinearity.py
	$(PYTHON) scripts/phase41_split_preview.py

reproduce-phase42: reproduce-phase35 reproduce-phase41
	$(PYTHON) scripts/build_phase42_features.py
	$(PYTHON) scripts/build_phase42_events_v15f.py

# ─── Phase 5: v15f cohort training ────────────────────────────────────
reproduce-phase52: reproduce-phase42
	bash scripts/run_phase52_cohort.sh
	$(PYTHON) scripts/phase52_compute_cohort_metrics.py
	$(PYTHON) scripts/phase52_band_participation.py

# ─── Phase 6 + 7 fairness + transfer ──────────────────────────────────
reproduce-phase6: reproduce-phase52
	$(PYTHON) scripts/phase6_compute_residuals.py
	$(PYTHON) scripts/phase6_run_fairness_audit.py

reproduce-phase7: reproduce-phase52
	$(PYTHON) scripts/phase7_transfer_matrix.py
	$(PYTHON) scripts/phase7_difficulty_and_axes.py

# ─── Strengthening experiments ────────────────────────────────────────
reproduce-e1: reproduce-phase52
	$(PYTHON) scripts/experiment_e1.py

reproduce-e2: reproduce-phase52
	bash scripts/run_strengthening_training.sh
	$(PYTHON) scripts/exp_compute_metrics.py
	$(PYTHON) scripts/exp_compute_residuals.py
	$(PYTHON) scripts/exp_fairness_audit.py
	$(PYTHON) scripts/exp_e2_compare.py

reproduce-r2: reproduce-phase52
	# 5K + 2.5K thresholds — see run_strengthening_training.sh for params
	bash scripts/run_strengthening_training.sh
	$(PYTHON) scripts/exp_audit_clean_2_5k.py

reproduce-r3: reproduce-phase42
	$(PYTHON) scripts/experiment_r3a_poisson_glm.py
	$(PYTHON) scripts/experiment_r3b_bayesian_poisson.py
	$(PYTHON) scripts/experiment_r3_compare.py
	$(PYTHON) scripts/experiment_r3_report.py

reproduce-r4: reproduce-phase52
	$(PYTHON) scripts/experiment_r4_ingest_lvm.py
	$(PYTHON) scripts/experiment_r4_build_lvm_features.py
	$(PYTHON) scripts/experiment_r4_build_lvm_events_v15f.py
	$(PYTHON) scripts/experiment_r4a_train_lvm.py
	$(PYTHON) scripts/experiment_r4b_fairness_audit_lvm.py
	$(PYTHON) scripts/experiment_r4c_cross_cohort_transfer.py
	$(PYTHON) scripts/experiment_r4_report.py

reproduce-mc: reproduce-phase6
	$(PYTHON) scripts/experiment_mc_fdr.py

reproduce-sb: reproduce-phase6
	$(PYTHON) scripts/experiment_sb_spatial_bootstrap.py

reproduce-e3: reproduce-phase52
	$(PYTHON) scripts/experiment_e3_bls_mechanism.py

reproduce-uk:
	@test -n "$$RHYO_UK_AUDIT_DIR" || { echo "ERROR: set RHYO_UK_AUDIT_DIR"; exit 1; }
	@test -n "$$RHYO_UK_TRANSFER_DIR" || { echo "ERROR: set RHYO_UK_TRANSFER_DIR"; exit 1; }
	$(PYTHON) scripts/uk_us_cross_program_compare.py

# ─── Figures + appendices ─────────────────────────────────────────────
reproduce-figures: reproduce-phase52 reproduce-phase6 reproduce-phase7
	$(PYTHON) scripts/make_figures.py

reproduce-appendices: reproduce-phase52 reproduce-phase6 reproduce-phase7 reproduce-r3 reproduce-r4
	$(PYTHON) scripts/appendix_extract.py

# ─── All-in-one ───────────────────────────────────────────────────────
reproduce-empirical-paper: reproduce-phase52 reproduce-phase6 reproduce-phase7 \
                            reproduce-e1 reproduce-e2 reproduce-r2 reproduce-r3 reproduce-r4 \
                            reproduce-mc reproduce-sb reproduce-e3 reproduce-uk \
                            reproduce-figures reproduce-appendices
	@echo ""
	@echo "Empirical paper artifacts regenerated. Verify with: make verify"

# ─── Verification ─────────────────────────────────────────────────────
verify:
	$(PYTHON) scripts/verification_pass_v7.py

clean:
	@echo "WARNING: 'make clean' is disabled to prevent accidental loss of model-weight"
	@echo "         artifacts (phase52_full_cohort_run/v15f_runs/ takes ~28 min to regenerate)."
	@echo "         To explicitly remove regeneratable artifacts, run:"
	@echo "           rm -rf outputs/phase52_full_cohort_run outputs/experiment_e2_null"
	@echo "           rm -rf outputs/experiment_r2_5k outputs/experiment_r2_2_5k"
	@echo "           rm -rf outputs/experiment_r4/lvm_v15f_runs"
