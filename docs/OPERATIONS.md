# Operations Runbook

This is the end-to-end procedure for running `bmw-scout` on a clean machine, for day-to-day
refreshes, and for recovering from common failures.

Related documents:

- `docs/BMW_API.md` — BMW endpoint, key recovery, Keychain, `hash` token
- `docs/AUTOSCOUT24.md` — AutoScout24 access and parsing
- `docs/CONFIGURATION.md` — every config key and customisation recipe
- `docs/CSV_SCHEMA.md` — output columns and history files

---

## 1. Prerequisites

| Requirement | Notes |
|---|---|
| macOS or Linux | The wrapper targets macOS Keychain; Linux users can export `BMW_API_KEY` |
| Podman | Preferred runtime; `bmw-scout` image must exist |
| BMW API key | Only for BMW commands; not needed by the AS24 command itself |
| Network access | BMW and AutoScout24 hosts |

Python is not required on the host when using Podman. A local `.venv` exists for development and
tests.

### First-time Podman setup on macOS

```sh
podman machine init
podman machine start
```

### Build the image

From the project root:

```sh
podman build -t bmw-scout .
```

The image is based on `python:3.13-slim`, installs `uv`, copies the project, and runs
`uv sync --extra dev`. The entrypoint is `uv run python -m bmw_scout`, so commands are passed
straight through.

Rebuild after changing `src/`, `Containerfile`, `pyproject.toml`, or `uv.lock`. Config and data are
bind-mounted, so YAML and snapshots do not need a rebuild.

---

## 2. Store the BMW key once

```sh
security add-generic-password -s bmw-scout -a "$USER" -w
```

You will be prompted for the key. To update it later:

```sh
security add-generic-password -U -s bmw-scout -a "$USER" -w
```

Verify without revealing the value:

```sh
security find-generic-password -s bmw-scout -a "$USER" >/dev/null && echo "key present"
```

Full recovery instructions, including how to obtain the key and refresh the `hash` token, are in
`docs/BMW_API.md`.

---

## 3. The wrapper

`scripts/bmw-scout` resolves the key and runs Podman with the three mounts:

```sh
./scripts/bmw-scout <command> [options]
```

Equivalent expansion:

```sh
podman run --rm \
  -e BMW_API_KEY="$BMW_API_KEY" \
  -v "$PWD/config:/app/config:ro" \
  -v "$PWD/data:/app/data" \
  -v "$PWD/out:/app/out" \
  bmw-scout <command> [options]
```

Notes:

- `config` is mounted **read-only**. Edit it on the host, then re-run.
- `data` receives snapshots and logs.
- `out` receives ranked CSVs and history.
- The wrapper always demands a key, even for `rescore`, `rescore-as24`, and `scrape-as24`.
- Options are subcommand options. Put them **after** the command:
  `./scripts/bmw-scout rescore --snapshot data/raw_snapshot_....json`.

For automation or an agent session, pass the key through the process environment instead of the
interactive Keychain prompt:

```sh
export BMW_API_KEY   # value supplied by the operator; never write it to a file
./scripts/bmw-scout refresh
```

The wrapper falls back to `BMW_API_KEY` when no Keychain item exists. If you call `podman` directly,
add `-e BMW_API_KEY` yourself. Never print the variable, commit it, or place it in command output.

---

## 4. Command matrix

| Command | Network | Snapshot | CSV output | Price history |
|---|---|---|---|---|
| `scrape` | BMW | `data/raw_snapshot_*.json` | `ranked.csv`, `ranked_all_colours.csv` | Yes, from the broadest BMW profile |
| `rescore` | None | Reads newest or `--snapshot` | Same BMW files | No |
| `refresh` | BMW | `data/raw_snapshot_*.json` | None | No |
| `scrape-as24` | AutoScout24 | `data/as24_snapshot_*.json` | `ranked_autoscout24.csv`, `ranked_combined.csv` | Yes, AS24 rows only |
| `rescore-as24` | None | Reads newest AS24 snapshot | Same AS24/combined files | No |

### BMW only

```sh
./scripts/bmw-scout scrape
./scripts/bmw-scout rescore
./scripts/bmw-scout refresh
```

- `scrape` = fetch + save + write CSVs.
- `refresh` = fetch + save only (useful before an AS24 run or to inspect raw data).
- `rescore` = no network, reuses a snapshot. Use this after changing weights, filters, colours, or
  feature rules.

Explicit snapshot:

```sh
./scripts/bmw-scout rescore --snapshot data/raw_snapshot_2026-12-02T13-32-45Z.json
```

### AutoScout24 only

```sh
./scripts/bmw-scout scrape-as24
./scripts/bmw-scout rescore-as24
```

If you have no BMW key, bypass the wrapper:

```sh
podman run --rm \
  -v "$PWD/config:/app/config:ro" \
  -v "$PWD/data:/app/data" \
  -v "$PWD/out:/app/out" \
  bmw-scout scrape-as24
```

`scrape-as24` and `rescore-as24` also build a combined CSV, which needs an existing BMW
`raw_snapshot_*.json`. Run a BMW `refresh` or `scrape` first if there is none.

### Combined comparison

The combined file is a side effect of the AS24 commands:

```sh
./scripts/bmw-scout refresh      # BMW snapshot
./scripts/bmw-scout scrape-as24  # AS24 snapshot + AS24 CSV + combined CSV
```

The combined file mixes the newest BMW snapshot (by mtime) with the new AS24 snapshot. If the BMW
CSV is older than the BMW snapshot, the combined file can include BMW data that was never rendered
into `ranked.csv`. Re-run `rescore` first if you need them consistent.

---

## 5. Typical workflows

### Daily market refresh

```sh
./scripts/bmw-scout scrape
./scripts/bmw-scout scrape-as24
```

This appends new observations to `out/history/price_history.csv` and archives each run.

### Tune scoring without new network data

```sh
$EDITOR config/scoring_all_colours.yaml
./scripts/bmw-scout rescore
./scripts/bmw-scout rescore-as24
```

No new price observations are appended, so the price history stays clean.

### Change the BMW search filters

```sh
$EDITOR config/search.yaml
./scripts/bmw-scout scrape
```

Only `filters.*`, `api.*`, and `outputs` changes need a real scrape. Scoring changes only need a
rescore.

### Change AS24 search filters

```sh
$EDITOR config/autoscout24.yaml
./scripts/bmw-scout scrape-as24
```

### Rebuild after a code change

```sh
podman build -t bmw-scout .
./scripts/bmw-scout rescore
```

---

## 6. Outputs

Latest files, written to `out/`:

| File | Producer |
|---|---|
| `ranked.csv` | BMW preferred-colour profile |
| `ranked_all_colours.csv` | BMW all-colours profile (includes BLACK/WHITE) |
| `ranked_autoscout24.csv` | AS24 rows |
| `ranked_combined.csv` | AS24 + BMW re-ranked, with `source` column |

All are UTF-8 with BOM, `\r\n` line endings, safely quoted, and protected against spreadsheet
formula injection.

Run archive:

```text
out/history/YYYY-MM-DD/YYYY-MM-DDTHH-MM-SSZ/
```

The timestamp comes from the snapshot's `fetched_at`, not from wall-clock write time. Re-running
`rescore` on the same snapshot overwrites that run's archive directory.

Price history:

```text
out/history/price_history.csv
```

Append-only, one row per kept car per fresh scrape. Keyed for comparison by `source` + `vss_id`
(or `detail_url`). Rescores do not append. Combined-CSV BMW rows are not appended either; only the
broadest BMW profile and AS24 rows are.

Snapshots:

```text
data/raw_snapshot_YYYY-MM-DDTHH-MM-SSZ.json
data/as24_snapshot_YYYY-MM-DDTHH-MM-SSZ.json
```

Snapshots are large (tens of MB each) and are never pruned automatically.

Logs:

```text
data/logs/bmw-scout.log
```

---

## 7. Exit codes

| Code | Meaning |
|---|---|
| `0` | Success |
| `1` | Unhandled exception; traceback in the log |
| `2` | Missing API key, missing snapshot, or wrapper could not find a key |

The CLI catches exceptions in `main()`, logs them under the `bmw_scout` logger, and returns `1`.

---

## 8. Troubleshooting

| Symptom | Check | Fix |
|---|---|---|
| `error: no BMW API key found...` | Keychain item exists? | `docs/BMW_API.md` §5 |
| `Missing API key in environment variable BMW_API_KEY` | Running plain Podman without `-e`? | Add `-e BMW_API_KEY=...` or use the wrapper |
| BMW `401`/`403` | Key valid? | Recover and update the key |
| BMW `400` | `hash` or `client_id` stale? | Refresh from a live browser request |
| Zero BMW listings | Filters too narrow, key rejected, endpoint changed | Simplify `filters`, inspect log |
| Zero AS24 listings | Consent/challenge page or changed `__NEXT_DATA__` | `docs/AUTOSCOUT24.md` §6 |
| AS24 snapshot has fewer cars than the site | `max_pages` cap or local Dealer/price filter | Raise `max_pages`, verify `atype=C` |
| Combined CSV missing | No BMW snapshot | Run `./scripts/bmw-scout refresh` first |
| `rescore` picked the wrong snapshot | Newest by mtime | Pass `--snapshot` explicitly |
| CSV changes not visible | Wrote to a different `--out-dir` | Check the mount and option order |
| Config edit has no effect | Unknown key or unused key | See `docs/CONFIGURATION.md` §2.2 and §10 |

Useful checks:

```sh
ls -lt data/*.json | head
ls -lt out/history/*/*/ | head
tail -n 50 data/logs/bmw-scout.log
podman images | grep bmw-scout
```

---

## 9. Safety and hygiene

- Do not commit snapshots, CSVs, logs, or keys. `.gitignore` already excludes `data/*_snapshot_*.json`,
  `out/*.csv`, logs, and `/out/`.
- Do not lower `throttle_seconds` to zero; respect both sites.
- Do not add mobile.de: it returns `HTTP 403` with `x-ai-security-notice`.
- Keep the BMW key in the Keychain or an environment variable only.
- Treat `0` values in the CSV as possibly missing data, not as real zeros.

---

## 10. Known operational limitations

- The wrapper requires a key for every command.
- `rescore` / `rescore-as24` choose snapshots by file mtime.
- `scrape-as24` hardcodes `autoscout24.yaml` for fetching, while output generation uses
  `comparison.as24_config_file`.
- The Containerfile has no `.dockerignore`; `COPY . /app` includes `.git/`, `.venv/`, `data/`, and
  `out/`, so build context and image can be large.
- The image includes dev dependencies (`pytest`, `ruff`).
- Snapshots are never pruned.
