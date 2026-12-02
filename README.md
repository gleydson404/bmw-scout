# bmw-scout

`bmw-scout` fetches BMW.de and AutoScout24 used-car listings, extracts structured fields with
deterministic Python, applies config-driven hard filters and weighted scoring, and writes ranked
CSVs with an append-only price history.

There is no LLM or AI parsing at runtime. Every field comes from an explicit source path, and every
rank comes from the weights in YAML.

## Documentation

| Document | Contents |
|---|---|
| [`docs/OPERATIONS.md`](docs/OPERATIONS.md) | Clean-machine setup, Keychain, Podman, command matrix, workflows, troubleshooting |
| [`docs/BMW_API.md`](docs/BMW_API.md) | BMW endpoint, auth headers, key recovery, `hash` token, Keychain storage |
| [`docs/AUTOSCOUT24.md`](docs/AUTOSCOUT24.md) | AutoScout24 URLs, `__NEXT_DATA__`, pagination, local filters, debugging |
| [`docs/CONFIGURATION.md`](docs/CONFIGURATION.md) | Every config key, feature codes, weights, and customisation recipes |
| [`docs/CSV_SCHEMA.md`](docs/CSV_SCHEMA.md) | 69-column output schema, history layout, price-history schema |
| [`docs/CODING_STANDARDS.md`](docs/CODING_STANDARDS.md) | Type hints, purity, I/O boundaries, tests |

## Requirements

- Podman (on macOS, start the machine first)
- A BMW API key for BMW commands, stored in the macOS Keychain item `bmw-scout` / `$USER`
  (or exported as `BMW_API_KEY`)
- No key is needed by AutoScout24 itself

The key is never stored in this repository. See [`docs/BMW_API.md`](docs/BMW_API.md).

## Quick start

```sh
podman machine init && podman machine start   # first time on macOS
podman build -t bmw-scout .

security add-generic-password -s bmw-scout -a "$USER" -w   # paste key when prompted

./scripts/bmw-scout scrape        # BMW: fetch, save, write CSVs
./scripts/bmw-scout scrape-as24   # AS24: fetch, write AS24 + combined CSVs
```

The wrapper reads the Keychain item and runs Podman with only the three host mounts:

```text
config/ -> /app/config (read-only)
data/   -> /app/data   (snapshots, logs)
out/    -> /app/out    (CSVs, history)
```

It always requires a key, even for cached and AS24-only commands. To run AS24 without a key, use
plain `podman` as shown in [`docs/OPERATIONS.md`](docs/OPERATIONS.md).

## Commands

| Command | Network | Writes |
|---|---|---|
| `scrape` | BMW | BMW snapshot + `ranked.csv`, `ranked_all_colours.csv` |
| `rescore` | none | BMW CSVs from the newest (or `--snapshot`) BMW snapshot |
| `refresh` | BMW | BMW snapshot only |
| `scrape-as24` | AutoScout24 | AS24 snapshot + `ranked_autoscout24.csv`, `ranked_combined.csv` |
| `rescore-as24` | none | AS24 + combined CSVs from the newest AS24 snapshot |

Options go **after** the command:

```sh
./scripts/bmw-scout rescore --snapshot data/raw_snapshot_2026-12-02T13-32-45Z.json
```

Exit codes: `0` success, `1` unhandled error, `2` missing key or snapshot.

## Outputs

| File | Contents |
|---|---|
| `out/ranked.csv` | BMW, preferred-colour profile (`config/scoring.yaml`) |
| `out/ranked_all_colours.csv` | BMW, including BLACK/WHITE (`config/scoring_all_colours.yaml`) |
| `out/ranked_autoscout24.csv` | AutoScout24 only (`config/scoring_autoscout24.yaml`) |
| `out/ranked_combined.csv` | Both sources, re-ranked together, with a `source` column |

CSVs are UTF-8 with BOM, use `\r\n`, are safe against spreadsheet formula injection, and have 69
fixed columns. See [`docs/CSV_SCHEMA.md`](docs/CSV_SCHEMA.md).

Every write is also archived under `out/history/YYYY-MM-DD/YYYY-MM-DDTHH-MM-SSZ/`. Fresh scrapes
append price observations to `out/history/price_history.csv`; rescores do not.

## Configuration

| File | Controls |
|---|---|
| `config/search.yaml` | BMW endpoints, API key env name, search filters, output profiles, comparison files |
| `config/scoring.yaml` | BMW preferred-colour post-filters, feature rules, weights |
| `config/scoring_all_colours.yaml` | Same, without the BLACK/WHITE exclusion |
| `config/autoscout24.yaml` | AS24 URL, URL filters, local seller/price checks, feature labels |
| `config/scoring_autoscout24.yaml` | AS24 post-filters, feature rules, weights |

Current defaults: BMW 3-series PHEV (`3_G21`), 330e only (no 320e/320i/xDrive), max €33,000,
max 100,000 km, BPS required, BLACK/WHITE excluded from the preferred profile, €30,000 price
baseline, and 2022 registration baseline. Camera, wireless/HUD, and battery warranty are scoring
bonuses, not hard requirements. Ties break on lowest price, then lowest mileage, then `vss_id`.

Important: `source_url` in `config/search.yaml` is a human-readable reference only. The request
body is built from `filters.*`. Changing `source_url` changes nothing. Several other YAML keys are
validated but unused; both lists are documented in
[`docs/CONFIGURATION.md`](docs/CONFIGURATION.md).

## AutoScout24 and mobile.de

AutoScout24 is read from public HTML using the embedded `__NEXT_DATA__` payload: dealer-only
(`atype=C`), 330e, max €33,000, damaged listings excluded. Because AS24 does not reliably apply URL
filters on later pages, seller type and price are rechecked locally before detail pages are
fetched, then again during scoring. See [`docs/AUTOSCOUT24.md`](docs/AUTOSCOUT24.md).

mobile.de is deliberately unsupported: it returns `HTTP 403` with an `x-ai-security-notice` header
stating that AI agents are not authorised on its production system.

## Development

```sh
uv sync --extra dev
uv run --extra dev ruff check .
uv run --extra dev pytest
```

Inside Podman:

```sh
podman run --rm --entrypoint uv bmw-scout run ruff check .
podman run --rm --entrypoint uv bmw-scout run pytest
```

Rebuild the image after changing `src/`, `Containerfile`, `pyproject.toml`, or `uv.lock`:

```sh
podman build -t bmw-scout .
```

See [`docs/CODING_STANDARDS.md`](docs/CODING_STANDARDS.md) for the coding rules.
