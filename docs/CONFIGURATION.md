# Configuration and Customisation

All search criteria, filters, feature mappings, and scoring weights are data. The runtime never
calls an LLM and never guesses fields; if a value is not in the YAML or in the extracted source
document, it is not used.

This document is the reference for changing models, filters, features, weights, and output files.

---

## 1. File map

| File | Purpose |
|---|---|
| `config/search.yaml` | BMW endpoints, API auth/env name, BMW used-car API filters, output profiles, comparison file names |
| `config/scoring.yaml` | BMW preferred-colour scoring: post-filters, feature rules, weights |
| `config/scoring_all_colours.yaml` | Same as above, but BLACK/WHITE are not excluded |
| `config/autoscout24.yaml` | AutoScout24 URL, search parameters, local filters, feature labels |
| `config/scoring_autoscout24.yaml` | AutoScout24 post-filters, feature rules, weights |

The default run loads `search.yaml` and `scoring.yaml` during bootstrap. Each BMW output profile
then loads its own scoring file. AS24 commands load `search.yaml`, `scoring.yaml`,
`autoscout24.yaml`, and the two comparison scoring files named in `search.yaml`.

Which file affects which pipeline:

| Change | BMW-only `scrape` / `rescore` | AS24-only `scrape-as24` / `rescore-as24` | Combined CSV |
|---|---|---|---|
| `search.yaml` → `filters.*`, `api.*` | Yes (BMW request) | No | No (BMW snapshot already fetched) |
| `search.yaml` → `outputs[]` | Yes | No | No |
| `search.yaml` → `comparison.*` | No | Yes | Yes |
| `scoring.yaml` | Yes (`ranked.csv`) | No | No |
| `scoring_all_colours.yaml` | Yes (`ranked_all_colours.csv`) | No | Yes (BMW rows) |
| `autoscout24.yaml` | No | Yes (fetch + labels) | Indirectly |
| `scoring_autoscout24.yaml` | No | Yes (`ranked_autoscout24.csv`) | Yes (AS24 rows) |

Unknown YAML keys are **silently ignored** by the Pydantic models. A typo does not fail fast; it
just has no effect. Keep edits minimal and run the validation commands in §9.

---

## 2. `config/search.yaml`

### 2.1 Used keys

| Key | Current | Effect |
|---|---|---|
| `api.vehicle_selection_base_url` | BMW vehicle-selection host | Base URL for the real POST endpoint |
| `api.search_path` | `/vehiclesearch/search/de-de/gebrauchtwagen` | Appended for both search and detail POSTs |
| `api.detail_page_base_url` | `https://www.bmw.de/de-de/sl/gebrauchtwagen/details` | Builds the public `detail_url` in the CSV |
| `api.api_key_env` | `BMW_API_KEY` | Environment variable name read by `scrape` / `refresh` |
| `api.language` | `de_DE` | `language` query parameter |
| `api.country` | `DE` | `country` query parameter |
| `api.category` | `BM` | `category` query parameter |
| `api.client_id` | `66_STOCK_DLO` | `clientid` query parameter |
| `api.hash` | opaque token | `hash` query parameter; can expire independently of the key |
| `api.max_results` | `12` | Page size and pagination step; `0` is coerced to `1` |
| `api.request_timeout_seconds` | `30` | HTTP timeout |
| `api.throttle_seconds` | `0.5` | Sleep between successful detail fetches |
| `api.max_retries` | `3` | POST attempts, sleeping 1s then 2s |
| `filters.*` | see §2.3 | Search body |
| `comparison.*` | see §8 | AS24 and combined output wiring |
| `outputs[]` | see §8 | BMW CSV profiles |

### 2.2 Keys that exist but are not used

These are validated but do not affect requests or output:

- `source_url` — a human-readable copy of the BMW results URL. Editing it does **not** change the
  search. The API body is built from `filters`.
- `api.data_service_base_url`
- `api.detail_path_template`
- `api.locale`
- `api.instance_name`
- `api.consumer`
- `filters.is_installment`

Do not spend time tuning those. Use `filters` and the scoring files.

### 2.3 `filters` → API request body

| YAML key | JSON path in the request | Current |
|---|---|---|
| `marketing_model_range` | `searchContext[0].model.marketingModelRange.value` | `["3_G21"]` |
| `engine_type` | `searchContext[0].degreeOfElectrificationBasedFuelType.value` | `["PHEV"]` |
| `price_max_eur` | `searchContext[0].price[0].maxValue.amount` | `33000` |
| `transmission` | `searchContext[0].transmission.value` | `["AUTOMATIC"]` |
| `mileage_min_km` | `searchContext[0].usedCarData.mileageRanges[0].minValue` | `0` |
| `mileage_max_km` | `...mileageRanges[0].maxValue` | `100000` |
| `used_cars_program` | `...usedCarData.usedCarProgram.value` | `["BPS"]` |
| `usage_state_online` | `searchContext[0].usageStateOnline.value` | `["USED","DEALER_YOUNG_USED","DEMO"]` |

There is no minimum price field. The API pre-filter is intentionally broad; the scoring files do
the precise model and colour gating.

---

## 3. BMW scoring profile schema

All three scoring files share this schema.

### 3.1 `hard_filters`

| Key | Meaning |
|---|---|
| `exclude_exterior_color_clusters` | Exact uppercase colour match to reject, e.g. `["BLACK","WHITE"]`. Empty list disables the check. |
| `require_model_contains` | Every token must appear in `model` after casefolding. `[]` means no model requirement. |
| `exclude_model_contains` | Any token appearing in `model` rejects the row. Used to drop `XDRIVE`, `320E`, `320I`. |
| `require_features` | Feature names that must be truthy. Only four names are wired: `camera_360`, `wireless_carplay_androidauto`, `head_up_display`, `bmw_premium_selection`. Unknown names are silently ignored. |
| `max_price_eur` | Optional. Reject if `price_eur > value`; equality passes. Missing price becomes `0.0` and passes. |
| `require_seller_type` | Optional. Case-insensitive exact seller match. Empty seller fails. |

### 3.2 `deletion_codes` and `exclude_deleted_names`

- `deletion_codes`: equipment codes removed before feature matching and serialisation.
- `exclude_deleted_names`: when `true`, remove equipment whose display name contains `entfall`
  (case-insensitive). BMW profiles use `true`; AS24 uses `false`.

### 3.3 `feature_rules`

A rule is a named feature with an `any_of` list. Each matcher can use:

| Matcher key | Semantics |
|---|---|
| `codes` | All listed codes must be active |
| `name_contains` | Case-insensitive substring. If `codes` is also present, only those codes' names are searched; otherwise all active names are searched |
| `field.path` + `field.equals` | Exact dotted-path lookup in the source document must equal `equals` |

A matcher with no constraints never matches. Current BMW rules:

| Feature | Match |
|---|---|
| `camera_360` | `S05DN` |
| `rear_camera` | `S05DM` |
| `wireless_carplay_androidauto` | `S06NW` **or** `S06NS` |
| `head_up_display` | `S0610` |
| `bmw_premium_selection` | `S8995` **or** `vehicleLifeCycle.usedCarProgram == "BMW Premium Selection"` |
| `battery_warranty` | `SSON2` with a name containing `Hochvoltspeicher` |

Only the six features above flow into the CSV and the scoring result. Adding a seventh rule to
`feature_rules` does **not** create a new column or weight input without a code change in
`src/bmw_scout/features.py` and `src/bmw_scout/score.py`.

### 3.4 `derived_features`

Each derived feature is true when any alternative's columns are all truthy.

```yaml
derived_features:
  has_wireless_or_hud_camera_360:
    any_of:
      - columns: ["has_wireless_carplay_androidauto"]
      - columns: ["has_head_up_display", "has_camera_360"]
```

This means: wireless charging **or** (HUD **and** 360 camera). The derived value is used for
scoring but is not written as a CSV column.

### 3.5 `weights`

Each weight key must be a CSV column or a derived feature.

| Form | Formula / effect |
|---|---|
| `direction: lower` + `baseline` + `points_per` + `points` | `points * ((value - baseline) / points_per)` |
| `direction: higher` + `baseline` + `points_per` + `points` | Same formula; use a positive `points` to reward being above baseline |
| `present_points` / `absent_points` | Add the matching value based on truthiness |
| `true_points` / `false_points` | Same for booleans |

The `direction` key only selects the baseline formula; the sign of `points` decides whether being
above the baseline helps or hurts. The current `lower` weights use negative `points`.

Current weights (identical in all three profiles):

| Key | Effect |
|---|---|
| `mileage_km` | −1 per 1,000 km above 50,000 km; +1 per 1,000 km below |
| `registration_year` | +2 per year newer than 2022; −2 per year older |
| `price_eur` | −1 per €1,000 above €30,000; +1 per €1,000 below |
| `battery_warranty` | +10 when present |
| `has_camera_360` | +12 when present |
| `has_rear_camera` | +5 when present |
| `has_wireless_or_hud_camera_360` | +12 when the derived feature is true |
| `has_head_up_display` | +10 when present |
| `previous_owners` | −2 per extra owner above 1; +2 for zero owners |
| `has_damage` | −20 when damaged |

Components are rounded to 3 decimals, summed, and rounded to 3 decimals. Ties are broken by lowest
price, then lowest mileage, then `vss_id`.

---

## 4. `config/autoscout24.yaml`

| Key | Meaning |
|---|---|
| `source` | CSV `source` value |
| `search_url` | Search page; the model is encoded in the path (`/lst/bmw/3er/mt_330e`) |
| `search_params.*` | URL parameters: `price`, `atype`, `damaged_listing`, `sort`, `desc` |
| `max_price_eur` | Local pre-detail price cap |
| `required_seller_type` | Local pre-detail seller check |
| `page_param`, `first_page`, `max_pages` | Pagination |
| `detail_base_url` | Prefix for relative detail URLs |
| `request_timeout_seconds`, `throttle_seconds`, `max_retries` | HTTP behaviour |
| `user_agent`, `accept_language` | Request headers |
| `feature_labels.*` | Exact, case-sensitive equipment labels for each feature |

`base_url` exists but is unused; `search_url` is effective.

AS24 feature labels are exact membership checks, not substrings. If AutoScout24 changes a label
from `360° Kamera` to e.g. `360°-Kamera`, update the list or the flag silently becomes false.

---

## 5. Customisation recipes

### 5.1 Change the BMW model or engine

The API and the scoring files are two separate gates. For a different 3-series PHEV:

1. Keep `filters.marketing_model_range: ["3_G21"]` and `engine_type: ["PHEV"]`.
2. Change `hard_filters.require_model_contains` in **all** BMW scoring files.
3. Remove the old model from `exclude_model_contains`.
4. If you want several models, either set `require_model_contains: []` and rely on the API filter,
   or use a shared token that matches all of them.
5. Update `config/search.yaml` → `source_url` for human reference only.
6. Update the AutoScout24 side separately: `search_url` contains the model slug, and
   `scoring_autoscout24.yaml` has its own model gates.

Example: include 320e as well as 330e on BMW:

```yaml
# all BMW scoring files
hard_filters:
  require_model_contains: ["3"]
  exclude_model_contains: ["XDRIVE", "320I"]
```

`320E` must not remain in `exclude_model_contains`. Because `engine_type` is `PHEV`, a 320i should
already be excluded by the API, but keep the explicit `320I` exclusion as a safety net.

### 5.2 Change price limits

There are three different price knobs:

| Knob | File | Effect |
|---|---|---|
| `filters.price_max_eur` | `search.yaml` | BMW API pre-filter |
| `max_price_eur` | scoring files | Post-filter after extraction |
| `price_eur` weight | scoring files | Score relative to a baseline |

Changing only the API cap lets expensive cars through the request. The BMW scoring profiles do not
currently impose a hard price cap (they only penalise price above the baseline), while
`scoring_autoscout24.yaml` does set `max_price_eur: 33000`. Change both deliberate limits if you
want a hard stop. The score baseline is not a cap.

### 5.3 Change mileage limits

- API: `filters.mileage_min_km` / `mileage_max_km`.
- Score: `weights.mileage_km.baseline` and `points_per`.

There is no hard mileage cap in the scoring profiles unless you add `max_price_eur`-style logic;
currently only the API filters mileage.

### 5.4 Change colours

- BMW preferred profile: `scoring.yaml` → `exclude_exterior_color_clusters: ["BLACK","WHITE"]`.
- BMW all-colours profile: `scoring_all_colours.yaml` → `[]`.
- AS24: `scoring_autoscout24.yaml` → `exclude_exterior_color_clusters`.

Matching is exact after uppercasing. `MINERALWEISS` does not equal `WHITE`; inspect
`exterior_color` values in `out/ranked_all_colours.csv` before adding a cluster name. There is no
mapping from BMW marketing colour names to clusters in the code.

### 5.5 Add or change a BMW feature code

1. Add the rule under `feature_rules` in every BMW scoring file.
2. If the feature should be required, add its mapped name to `require_features` — but only the four
   names in §3.1 are supported. `battery_warranty` cannot currently be required.
3. If the feature should affect score, add a weight keyed by the CSV column name.
4. Re-run `rescore` and `pytest`.
5. If the feature needs a new CSV column, that is a code change, not a YAML change.

Example: treat `S05DN` as 360 camera (already the default):

```yaml
feature_rules:
  camera_360:
    any_of:
      - codes: ["S05DN"]
```

Example: match a code by name instead of code:

```yaml
feature_rules:
  head_up_display:
    any_of:
      - name_contains: "Head-Up Display"
```

### 5.6 Change a weight

Edit `weights` in **all** profiles that should stay comparable:

```yaml
weights:
  mileage_km: {direction: "lower", baseline: 40000, points_per: 1000, points: -1.0}
  price_eur: {direction: "lower", baseline: 28000, points_per: 1000, points: -1.0}
  has_camera_360: {present_points: 15, absent_points: 0}
```

If you change only `scoring.yaml`, `ranked.csv` and the BMW rows in `ranked_combined.csv` become
incomparable because the combined file uses `comparison.bmw_scoring_file` (default
`scoring_all_colours.yaml`).

### 5.7 Change AS24 model or filters

- Model: change the path in `search_url`, e.g. `/lst/bmw/3er/mt_320e`.
- Price: `search_params.price` and `max_price_eur` should agree.
- Dealer only: keep `atype=C` and `required_seller_type: "Dealer"`.
- Damage: keep `damaged_listing=exclude`; the local `has_damage` weight is a penalty, not a gate.
- Seller/price enforcement on later pages: AS24 does not reliably apply URL filters there, which is
  why `listing_is_eligible` rechecks them locally.
- Model gate: `scoring_autoscout24.yaml` → `require_model_contains` /
  `exclude_model_contains`.

### 5.8 Add another BMW output profile

Add an entry under `outputs` in `search.yaml`:

```yaml
outputs:
  - name: "preferred_colours"
    scoring_file: "scoring.yaml"
    csv_file: "ranked.csv"
  - name: "all_colours"
    scoring_file: "scoring_all_colours.yaml"
    csv_file: "ranked_all_colours.csv"
  - name: "cheap_only"
    scoring_file: "scoring_cheap.yaml"
    csv_file: "ranked_cheap.csv"
```

Each profile is flattened and scored independently. Price history is appended from the profile with
the most kept rows, not from every profile. Create `scoring_cheap.yaml` with the full schema.

### 5.9 Rename AS24 or combined outputs

Change `comparison.as24_csv_file` and `comparison.combined_csv_file` in `search.yaml`. Both files
are written by `scrape-as24` / `rescore-as24`.

Important: `refresh_as24_snapshot` currently hardcodes `autoscout24.yaml` and ignores
`comparison.as24_config_file`. If you rename the AS24 config, fetching and output generation can
read different files. Keep the filename `autoscout24.yaml` unless you also change the code.

---

## 6. What is not configurable

These are structural and require code changes:

- CSV column order and the set of columns.
- The six extracted feature names and their mapping into `FeatureResult`.
- The four features accepted by `require_features`.
- The BMW `source` string (`"bmw"`).
- Snapshot filename prefixes.
- The `__NEXT_DATA__` regex and AS24 page selectors.
- The choice to use a per-VIN search POST as the detail fetch.

---

## 7. Rebuild and re-run matrix

| Change | Command | Network? |
|---|---|---|
| Scoring weights, filters, colors, feature rules | `./scripts/bmw-scout rescore` | No |
| BMW API filters (`filters.*`), endpoints, key, hash | `./scripts/bmw-scout scrape` | Yes |
| AS24 `search_url` / `search_params` | `./scripts/bmw-scout scrape-as24` | Yes |
| AS24 scoring / feature labels | `./scripts/bmw-scout rescore-as24` | No |
| Python code under `src/` | Rebuild image, then run | Yes for scrape |
| Containerfile or dependencies | `podman build -t bmw-scout .` | Build |

Remember: `scrape-as24` and `rescore-as24` need an existing BMW `raw_snapshot_*.json` for the
combined CSV. `rescore` chooses the newest snapshot by **file mtime**, not by filename; copying or
touching snapshots changes the selection.

---

## 8. Output wiring

```yaml
comparison:
  as24_config_file: "autoscout24.yaml"
  as24_scoring_file: "scoring_autoscout24.yaml"
  bmw_scoring_file: "scoring_all_colours.yaml"
  as24_csv_file: "ranked_autoscout24.csv"
  combined_csv_file: "ranked_combined.csv"
```

- `ranked_autoscout24.csv`: AS24 rows scored with `scoring_autoscout24.yaml`.
- `ranked_combined.csv`: AS24 rows plus BMW rows, re-ranked together. BMW rows use
  `bmw_scoring_file`, AS24 rows use `as24_scoring_file`. A `source` column distinguishes them.
- `ranked.csv` and `ranked_all_colours.csv`: standalone BMW outputs from `outputs[]`.

See `docs/CSV_SCHEMA.md` for every column.

---

## 9. Validate a change

Fast checks on the host (the repository includes a `.venv`):

```sh
uv run --extra dev ruff check .
uv run --extra dev pytest
```

Inside Podman:

```sh
podman run --rm --entrypoint uv bmw-scout run ruff check .
podman run --rm --entrypoint uv bmw-scout run pytest
```

Configuration sanity checks:

```sh
# Show exactly which files will be read and parsed
uv run python - <<'PY'
from pathlib import Path
from bmw_scout.config import load_config, load_as24_config
cfg = load_config(Path('config/search.yaml'), Path('config/scoring.yaml'))
print(cfg.search.filters)
print(cfg.search.outputs)
print(load_as24_config(Path('config/autoscout24.yaml')).search_params)
PY
```

If tests assert old defaults, update those assertions only when the new default is intentional.
`tests/test_config.py` currently pins the 330e, BPS, price, and colour defaults.

---

## 10. Known gotchas

- **`source_url` is decorative.** Changing it does not change the BMW request.
- **Unknown YAML keys are ignored.** Typos fail silently.
- **Missing numeric values become `0`.** A missing price can pass a max-price filter; a missing
  mileage can look unusually good; a missing registration year scores badly.
- **`require_features` accepts only four names.** `battery_warranty` is extracted but cannot be
  required through YAML.
- **BMW feature rules beyond the six known names are discarded.** Add code for a new CSV column.
- **The three scoring files are duplicated.** Keep weights and feature rules in sync manually.
- **AS24 `numberOfResults` is site-wide.** The pagination stop condition rarely fires; `max_pages`
  is the real cap.
- **AS24 empty HTML is not an error.** A consent/challenge page yields a successful empty snapshot.
- **AS24 xDrive detection is title/subtitle/URL only.** Detail-only xDrive may slip through.
- **The wrapper requires a key for every command.** Use plain `podman` for AS24-only runs without a
  key.
