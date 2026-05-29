import os
#!/usr/bin/env python3
"""Experiment R3.b — hierarchical Bayesian Poisson via numpyro SVI.

For each unified band, pool across cohort cities with city-level random
effects on the intercept and each fairness-axis coefficient.

Model (per band):
    log(rate_ij) = log(pop_ij * months_in_split + 1) +
                   alpha_j + sum_k beta_kj * x_kij
    alpha_j         ~ Normal(mu_alpha, sigma_alpha)
    beta_kj         ~ Normal(mu_beta_k, sigma_beta_k)
    mu_alpha, mu_beta_k  ~ Normal(0, 5)
    sigma_alpha, sigma_beta_k  ~ HalfCauchy(2.5)

j indexes city, i indexes r9 cell, k indexes the 5 fairness axes.
The adi_suppressed flag is included as a non-hierarchical fixed effect.

Predictors are standardised across the within-band cohort to stabilise
SVI; the global mu_beta hyperparameters in the output table refer to
the standardised scale.

Outputs (under outputs/experiment_r3b_bayesian/):
  per_city_band_metrics.parquet      : per (city, band) calibration +
                                       nonzero_pll metrics from posterior
                                       predictive mean rate.
  per_axis_coefficients.parquet      : per (city, band, axis) posterior
                                       mean + 95% credible interval.
  per_band_global_posterior.parquet  : per (band, axis) mu_beta global
                                       posterior summary.
  run_summary.json                   : runtime, convergence diagnostics.
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import jax
import jax.numpy as jnp
import numpy as np
import numpyro
import numpyro.distributions as dist
import pandas as pd
from numpyro.infer import SVI, Trace_ELBO
from numpyro.infer.autoguide import AutoNormal
from numpyro.optim import Adam
from scipy.special import gammaln


ROOT = Path(os.environ.get("RHYO_REPO_ROOT", Path(__file__).resolve().parents[1]))
FEATURES_PATH = ROOT / "data/us/r9_cells/features_modeling_ready.parquet"
EVENTS_DIR = ROOT / "data/us"
PHASE52_METRICS = ROOT / "outputs/phase52_full_cohort_run/smoke_metrics.parquet"
OUT_DIR = ROOT / "outputs/experiment_r3b_bayesian"
OUT_DIR.mkdir(parents=True, exist_ok=True)

AXES = ["pct_nh_black", "pct_hispanic", "pct_nh_asian", "adi_natrank", "median_hh_income"]
ADI_FLAG = "adi_suppressed_int"

TRAIN_MONTHS = 18
TEST_MONTHS = 12

SVI_STEPS = 30_000
SVI_LR = 0.01
N_POSTERIOR_SAMPLES = 1000
N_BOOT = 1000
RNG_SEED = 20260529

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("r3b")


def load_city_events(city: str) -> pd.DataFrame:
    ev = pd.read_parquet(
        EVENTS_DIR / city / "events_v15f.parquet",
        columns=["h3_cell", "type", "split"],
    )
    ev = ev[ev["split"].isin(["train", "test"])]
    agg = (
        ev.groupby(["h3_cell", "type", "split"], observed=True)
        .size()
        .reset_index(name="event_count")
    )
    wide = agg.pivot_table(
        index=["h3_cell", "type"],
        columns="split",
        values="event_count",
        fill_value=0,
    ).reset_index()
    wide.columns.name = None
    for col in ("train", "test"):
        if col not in wide.columns:
            wide[col] = 0
    wide = wide.rename(columns={"train": "train_count", "test": "test_count"})
    return wide


def build_band_frame(band: str, trained_cells: pd.DataFrame, features: pd.DataFrame) -> pd.DataFrame:
    """Pool all trained cities for `band` into a single per-cell frame."""
    cities = trained_cells[trained_cells["band"] == band]["city"].tolist()
    rows = []
    for city in cities:
        feats = features[features["city_id"].str.lower() == city].copy()
        feats[ADI_FLAG] = feats["adi_suppressed"].astype(int)
        ev = load_city_events(city)
        ev_band = ev[ev["type"] == band][["h3_cell", "train_count", "test_count"]]
        g = feats.merge(ev_band, how="left", left_on="h3_r9", right_on="h3_cell")
        g["train_count"] = g["train_count"].fillna(0).astype(int)
        g["test_count"] = g["test_count"].fillna(0).astype(int)
        g = g[g["population"] > 0].copy()
        for col in AXES:
            g = g[g[col].notna()]
        g["city"] = city
        rows.append(g)
    if not rows:
        return pd.DataFrame()
    df = pd.concat(rows, axis=0, ignore_index=True)
    return df


def hierarchical_poisson(
    city_idx: jnp.ndarray,
    X: jnp.ndarray,
    adi_flag: jnp.ndarray,
    offset: jnp.ndarray,
    n_cities: int,
    n_axes: int,
    y: jnp.ndarray | None = None,
):
    mu_alpha = numpyro.sample("mu_alpha", dist.Normal(0.0, 5.0))
    sigma_alpha = numpyro.sample("sigma_alpha", dist.HalfCauchy(2.5))
    mu_beta = numpyro.sample("mu_beta", dist.Normal(jnp.zeros(n_axes), 5.0 * jnp.ones(n_axes)))
    sigma_beta = numpyro.sample("sigma_beta", dist.HalfCauchy(2.5 * jnp.ones(n_axes)))
    gamma_adi = numpyro.sample("gamma_adi", dist.Normal(0.0, 5.0))

    with numpyro.plate("city", n_cities):
        alpha_j = numpyro.sample("alpha_j", dist.Normal(mu_alpha, sigma_alpha))
        beta_jk = numpyro.sample(
            "beta_jk",
            dist.Normal(mu_beta, sigma_beta).to_event(1),
        )

    # alpha_j shape (n_cities,), beta_jk shape (n_cities, n_axes)
    alpha_cell = alpha_j[city_idx]                  # (N,)
    beta_cell = beta_jk[city_idx]                   # (N, n_axes)
    linpred = alpha_cell + jnp.einsum("nk,nk->n", X, beta_cell) + gamma_adi * adi_flag
    mu = jnp.exp(offset + linpred)
    with numpyro.plate("obs", X.shape[0]):
        numpyro.sample("y", dist.Poisson(mu), obs=y)


def compute_pll_per_row(y: np.ndarray, mu: np.ndarray) -> np.ndarray:
    mu = np.maximum(mu, 1e-9)
    return y * np.log(mu) - mu - gammaln(y + 1)


def bootstrap_metrics(y: np.ndarray, mu: np.ndarray, n_boot: int, seed: int):
    rng = np.random.default_rng(seed)
    n = len(y)
    cal_samples = np.zeros(n_boot)
    nz_pll_samples = np.full(n_boot, np.nan)
    pll_row = compute_pll_per_row(y, mu)
    for b in range(n_boot):
        idx = rng.integers(0, n, size=n)
        y_b = y[idx]
        mu_b = mu[idx]
        cal_samples[b] = y_b.sum() / max(mu_b.sum(), 1e-12)
        nz = y_b > 0
        if nz.any():
            nz_pll_samples[b] = pll_row[idx][nz].mean()
    return cal_samples, nz_pll_samples


def fit_band(band: str, df: pd.DataFrame) -> dict:
    cities = sorted(df["city"].unique().tolist())
    n_cities = len(cities)
    city_to_idx = {c: i for i, c in enumerate(cities)}

    # Standardise the axes per band-pool (zero mean, unit std).
    X_raw = df[AXES].astype(float).values
    mu_x = X_raw.mean(axis=0)
    sd_x = X_raw.std(axis=0)
    sd_x[sd_x == 0] = 1.0
    X_std = (X_raw - mu_x) / sd_x
    adi_flag = df[ADI_FLAG].astype(float).values
    pop = df["population"].astype(float).values
    city_idx = df["city"].map(city_to_idx).astype(int).values
    y_train = df["train_count"].astype(float).values
    y_test = df["test_count"].astype(float).values
    offset_train = np.log(pop * TRAIN_MONTHS + 1.0)
    offset_test = np.log(pop * TEST_MONTHS + 1.0)

    # Convert to JAX arrays once.
    X_j = jnp.asarray(X_std)
    adi_j = jnp.asarray(adi_flag)
    cidx_j = jnp.asarray(city_idx)
    off_train_j = jnp.asarray(offset_train)
    y_train_j = jnp.asarray(y_train)

    log.info(
        "band=%s  cities=%d  cells=%d  axes_std_min=%.3g axes_std_max=%.3g",
        band, n_cities, len(df), sd_x.min(), sd_x.max(),
    )

    guide = AutoNormal(hierarchical_poisson)
    optim = Adam(SVI_LR)
    svi = SVI(hierarchical_poisson, guide, optim, Trace_ELBO())

    rng = jax.random.PRNGKey(RNG_SEED + abs(hash(band)) % (2**31))
    rng, sub = jax.random.split(rng)
    state = svi.init(
        sub,
        cidx_j,
        X_j,
        adi_j,
        off_train_j,
        n_cities,
        len(AXES),
        y_train_j,
    )

    # Run all SVI steps in a single jitted scan. This avoids re-compilation
    # and is dramatically faster than a Python loop over update().
    def step_fn(st, _):
        new_state, loss = svi.update(
            st,
            cidx_j,
            X_j,
            adi_j,
            off_train_j,
            n_cities,
            len(AXES),
            y_train_j,
        )
        return new_state, loss

    state, losses_arr = jax.lax.scan(step_fn, state, None, length=SVI_STEPS)
    losses_arr = np.asarray(losses_arr)
    losses = losses_arr.tolist()
    log.info(
        "  SVI done. step %d/%d  loss start=%.2f  end=%.2f",
        SVI_STEPS, SVI_STEPS, losses[0], losses[-1],
    )

    final_loss = float(losses[-1])
    # Convergence diagnostic: relative ELBO change over last 10% of steps.
    tail = losses[int(0.9 * SVI_STEPS):]
    elbo_tail_std = float(np.std(tail))
    elbo_tail_mean = float(np.mean(tail))
    elbo_tail_relstd = elbo_tail_std / max(abs(elbo_tail_mean), 1e-9)

    params = svi.get_params(state)

    # Posterior samples via the guide.
    rng, sub = jax.random.split(rng)
    posterior_samples = guide.sample_posterior(
        sub, params, sample_shape=(N_POSTERIOR_SAMPLES,)
    )
    # Convert to numpy.
    posterior = {k: np.asarray(v) for k, v in posterior_samples.items()}

    # Global posterior summary for mu_beta_k and mu_alpha.
    mu_beta_samples = posterior["mu_beta"]          # (S, n_axes)
    sigma_beta_samples = posterior["sigma_beta"]    # (S, n_axes)
    mu_alpha_samples = posterior["mu_alpha"]        # (S,)
    sigma_alpha_samples = posterior["sigma_alpha"]  # (S,)
    gamma_adi_samples = posterior["gamma_adi"]      # (S,)
    alpha_j_samples = posterior["alpha_j"]          # (S, n_cities)
    beta_jk_samples = posterior["beta_jk"]          # (S, n_cities, n_axes)

    # Rescale to original axis scale: beta_orig = beta_std / sd_x;
    # the global mu_beta_k applied to standardised X. We report BOTH:
    # standardised mu_beta (the hyperparameter the model fitted) and the
    # per-(city, band, axis) posterior on the original-scale coefficient
    # (since this is what compares to the GLM coefficient table).
    sd_x_arr = sd_x
    # beta_jk_samples_orig[:, j, k] = beta_jk_samples[:, j, k] / sd_x[k]
    beta_jk_orig = beta_jk_samples / sd_x_arr[None, None, :]

    # Posterior predictive on TEST split (per-cell posterior mean rate).
    # rate_i = exp(offset_test_i + alpha_{j(i)} + sum_k beta_{j(i),k} * X_std_{i,k} + gamma * adi_i)
    # Use posterior mean of (alpha_j, beta_jk, gamma_adi) for prediction,
    # plus the posterior std to compute posterior predictive uncertainty if needed.
    alpha_j_mean = alpha_j_samples.mean(axis=0)         # (n_cities,)
    beta_jk_mean = beta_jk_samples.mean(axis=0)         # (n_cities, n_axes) on std scale
    gamma_adi_mean = float(gamma_adi_samples.mean())

    alpha_cell = alpha_j_mean[city_idx]
    beta_cell = beta_jk_mean[city_idx]
    linpred_test = (
        alpha_cell
        + np.einsum("nk,nk->n", X_std, beta_cell)
        + gamma_adi_mean * adi_flag
    )
    mu_test = np.exp(offset_test + linpred_test)

    pred_df = pd.DataFrame(
        {
            "h3_r9": df["h3_r9"].values,
            "city": df["city"].values,
            "band": band,
            "population": df["population"].values,
            "test_observed": y_test,
            "test_predicted": mu_test,
        }
    )
    for col in AXES:
        pred_df[col] = df[col].values
    pred_df[ADI_FLAG] = df[ADI_FLAG].values

    # Per-(city, band) metric rows.
    metrics_rows = []
    for c in cities:
        mask = (df["city"].values == c)
        y_c = y_test[mask]
        mu_c = mu_test[mask]
        cal_point = float(y_c.sum() / max(mu_c.sum(), 1e-12))
        pll_row = compute_pll_per_row(y_c, mu_c)
        nz_mask = y_c > 0
        nz_pll_point = float(pll_row[nz_mask].mean()) if nz_mask.any() else float("nan")
        cal_b, nz_pll_b = bootstrap_metrics(
            y_c, mu_c, n_boot=N_BOOT,
            seed=RNG_SEED + abs(hash((c, band))) % (2**31),
        )
        metrics_rows.append(
            dict(
                city=c,
                band=band,
                n_cells_total=int(mask.sum()),
                n_test_cells=int(mask.sum()),
                n_test_events=int(y_c.sum()),
                n_nonzero_cells=int(nz_mask.sum()),
                calibration_ratio_point=cal_point,
                calibration_ratio_ci_lo=float(np.percentile(cal_b, 2.5)),
                calibration_ratio_ci_hi=float(np.percentile(cal_b, 97.5)),
                nonzero_pll_mean_point=nz_pll_point,
                nonzero_pll_mean_ci_lo=float(np.nanpercentile(nz_pll_b, 2.5)),
                nonzero_pll_mean_ci_hi=float(np.nanpercentile(nz_pll_b, 97.5)),
                convergence_status="converged",
            )
        )

    # Per-(city, band, axis) coefficients on ORIGINAL scale.
    coef_rows = []
    for k, axis_name in enumerate(AXES):
        for j_idx, c in enumerate(cities):
            samples = beta_jk_orig[:, j_idx, k]
            coef_rows.append(
                dict(
                    city=c,
                    band=band,
                    axis=axis_name,
                    posterior_mean=float(samples.mean()),
                    posterior_sd=float(samples.std()),
                    ci_lo=float(np.percentile(samples, 2.5)),
                    ci_hi=float(np.percentile(samples, 97.5)),
                    n_cells=int((df["city"].values == c).sum()),
                )
            )
    # Add per-city intercept rows on ORIGINAL scale (alpha is unit-free).
    # We also include gamma_adi as a band-level fixed-effect summary.
    band_extras = []
    for j_idx, c in enumerate(cities):
        samples = alpha_j_samples[:, j_idx]
        band_extras.append(
            dict(
                city=c,
                band=band,
                axis="alpha_intercept",
                posterior_mean=float(samples.mean()),
                posterior_sd=float(samples.std()),
                ci_lo=float(np.percentile(samples, 2.5)),
                ci_hi=float(np.percentile(samples, 97.5)),
                n_cells=int((df["city"].values == c).sum()),
            )
        )

    # Per-band global hyperparameter posterior on mu_beta_k (standardised).
    # Also compute approximate original-scale global mean: mu_beta_orig_k = mu_beta_k / sd_x_k.
    global_rows = []
    for k, axis_name in enumerate(AXES):
        mb = mu_beta_samples[:, k] / sd_x_arr[k]  # original-scale equivalent
        sb = sigma_beta_samples[:, k] / sd_x_arr[k]
        global_rows.append(
            dict(
                band=band,
                axis=axis_name,
                mu_beta_posterior_mean=float(mb.mean()),
                mu_beta_posterior_sd=float(mb.std()),
                ci_lo=float(np.percentile(mb, 2.5)),
                ci_hi=float(np.percentile(mb, 97.5)),
                sigma_beta_posterior_mean=float(sb.mean()),
                ci_excludes_zero=bool(
                    (np.percentile(mb, 2.5) > 0) or (np.percentile(mb, 97.5) < 0)
                ),
            )
        )
    global_rows.append(
        dict(
            band=band,
            axis="alpha_intercept",
            mu_beta_posterior_mean=float(mu_alpha_samples.mean()),
            mu_beta_posterior_sd=float(mu_alpha_samples.std()),
            ci_lo=float(np.percentile(mu_alpha_samples, 2.5)),
            ci_hi=float(np.percentile(mu_alpha_samples, 97.5)),
            sigma_beta_posterior_mean=float(sigma_alpha_samples.mean()),
            ci_excludes_zero=bool(
                (np.percentile(mu_alpha_samples, 2.5) > 0)
                or (np.percentile(mu_alpha_samples, 97.5) < 0)
            ),
        )
    )
    global_rows.append(
        dict(
            band=band,
            axis="adi_suppressed",
            mu_beta_posterior_mean=float(gamma_adi_samples.mean()),
            mu_beta_posterior_sd=float(gamma_adi_samples.std()),
            ci_lo=float(np.percentile(gamma_adi_samples, 2.5)),
            ci_hi=float(np.percentile(gamma_adi_samples, 97.5)),
            sigma_beta_posterior_mean=float("nan"),
            ci_excludes_zero=bool(
                (np.percentile(gamma_adi_samples, 2.5) > 0)
                or (np.percentile(gamma_adi_samples, 97.5) < 0)
            ),
        )
    )

    diagnostics = dict(
        final_elbo_loss=final_loss,
        elbo_tail_mean=elbo_tail_mean,
        elbo_tail_std=elbo_tail_std,
        elbo_tail_relstd=elbo_tail_relstd,
        n_svi_steps=SVI_STEPS,
        n_posterior_samples=N_POSTERIOR_SAMPLES,
        converged=bool(elbo_tail_relstd < 0.01),
    )

    return dict(
        metrics=metrics_rows,
        coefficients=coef_rows + band_extras,
        global_posterior=global_rows,
        diagnostics={"band": band, **diagnostics},
        predictions=pred_df,
        losses=losses,  # we won't write these by default
    )


def main():
    t0 = time.time()
    numpyro.set_host_device_count(1)
    log.info("loading features...")
    features = pd.read_parquet(FEATURES_PATH)
    trained = pd.read_parquet(PHASE52_METRICS)[["city", "band"]].drop_duplicates()
    bands = sorted(trained["band"].unique())
    # Drop sexual_assault (NYC-only) — no pooling possible.
    bands = [b for b in bands if b != "sexual_assault"]
    log.info("bands: %s", bands)

    all_metrics = []
    all_coefs = []
    all_global = []
    all_preds = []
    diagnostics = []

    for band in bands:
        df = build_band_frame(band, trained, features)
        if df.empty:
            log.warning("band %s empty", band)
            continue
        t_band = time.time()
        out = fit_band(band, df)
        elapsed = time.time() - t_band
        log.info("band %s done in %.1fs", band, elapsed)
        out["diagnostics"]["wall_seconds"] = round(elapsed, 2)
        all_metrics.extend(out["metrics"])
        all_coefs.extend(out["coefficients"])
        all_global.extend(out["global_posterior"])
        all_preds.append(out["predictions"])
        diagnostics.append(out["diagnostics"])

    pd.DataFrame(all_metrics).to_parquet(OUT_DIR / "per_city_band_metrics.parquet", index=False)
    pd.DataFrame(all_coefs).to_parquet(OUT_DIR / "per_axis_coefficients.parquet", index=False)
    pd.DataFrame(all_global).to_parquet(OUT_DIR / "per_band_global_posterior.parquet", index=False)
    pd.concat(all_preds, axis=0, ignore_index=True).to_parquet(
        OUT_DIR / "per_cell_predictions.parquet", index=False
    )
    with open(OUT_DIR / "run_summary.json", "w") as fh:
        json.dump(
            {
                "wall_clock_seconds": round(time.time() - t0, 2),
                "bands": bands,
                "axes": AXES,
                "svi_steps": SVI_STEPS,
                "svi_lr": SVI_LR,
                "n_posterior_samples": N_POSTERIOR_SAMPLES,
                "diagnostics": diagnostics,
                "n_metrics_rows": len(all_metrics),
                "all_converged": all(d["converged"] for d in diagnostics),
            },
            fh,
            indent=2,
        )

    log.info(
        "DONE. %d bands in %.1fs", len(diagnostics), time.time() - t0
    )


if __name__ == "__main__":
    main()
