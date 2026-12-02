# BMW API Access and Key Recovery

This document explains exactly how `bmw-scout` talks to BMW, how the API key is obtained and
stored, and how to recover access when the key or the URL token changes.

The key is **never** stored in this repository. It is read from `BMW_API_KEY` or from the macOS
Keychain item `bmw-scout` / `$USER`.

---

## 1. What the key is

BMW's used-car search frontend calls a public vehicle-selection service:

```text
POST https://vehicle-selection.prod.stolo.eu-central-1.aws.bmw.cloud/vehiclesearch/search/de-de/gebrauchtwagen
```

The frontend authenticates with a static request header:

```http
X-Api-Key: <BMW frontend key>
Content-Type: application/json
Accept: application/json
```

This is a shared key embedded in BMW's own web client, not a personal account credential. Treat it
as a secret anyway: do not commit it, paste it into issues, put it in YAML, or leave it in shell
history.

The same request also needs an opaque `hash` query parameter and a `clientid`. Those can expire or
change independently of the key. Both are visible in the same browser request.

---

## 2. Where the code reads the key

| Layer | Behaviour |
|---|---|
| `config/search.yaml` → `api.api_key_env` | Name of the environment variable. Default: `BMW_API_KEY`. The value itself is never in YAML. |
| `src/bmw_scout/cli.py` → `cmd_scrape`, `cmd_refresh` | Reads `os.environ[api.api_key_env]`. Missing key exits with code `2`. |
| `src/bmw_scout/bmw_client.py` → `BmwClient._headers` | Sends the value as `X-Api-Key`. |
| `scripts/bmw-scout` | Reads the Keychain item `bmw-scout` / `$USER`, falls back to `BMW_API_KEY`, then runs Podman with `-e BMW_API_KEY=...`. |
| `rescore`, `rescore-as24`, `scrape-as24` | Do not read the key at runtime. The wrapper still requires one, however; see §6. |

There is no login, cookie, bearer token, or per-user session. The key plus the URL token is the
whole authentication story.

---

## 3. Recovering the key from BMW's frontend

Use a desktop browser. The goal is to capture one real search request, or to find the same string
in the frontend JavaScript bundle.

### Method A — live browser request (preferred)

1. Open the BMW used-car search:
   `https://www.bmw.de/de-de/sl/gebrauchtwagen/results`
2. Open DevTools → **Network**.
3. Filter for `vehiclesearch`, `stolo`, or `vehicle-selection`.
4. Trigger a search, change a filter, or move to page 2. The page must make a new request.
5. Select the `POST` request to
   `vehicle-selection.prod.stolo.eu-central-1.aws.bmw.cloud/vehiclesearch/search/de-de/gebrauchtwagen`.
6. In **Headers → Request Headers**, copy:
   - `x-api-key` (the key)
   - the full request URL (contains `hash=...` and `clientid=...`)
7. Do not paste the key into a file. Put it straight into the Keychain (§5).

If the request is not visible because the page was server-rendered, use Method B.

### Method B — frontend bundle

The same values are embedded in BMW's client-side JavaScript.

1. Fetch the results page:

   ```sh
   mkdir -p /tmp/bmw-frontend
   cd /tmp/bmw-frontend
   curl -sSL 'https://www.bmw.de/de-de/sl/gebrauchtwagen/results' -o results.html
   ```

2. Extract the script URLs referenced by the page:

   ```sh
   grep -oE '(src|href)="[^"]+\.js[^"]*"' results.html \
     | sed -E 's/^(src|href)="//; s/"$//' > bundle-paths.txt
   ```

3. Download each bundle, resolving relative URLs, then search for the API host or header name:

   ```sh
   while IFS= read -r path; do
     case "$path" in
       http*) url="$path" ;;
       //*)   url="https:$path" ;;
       /*)    url="https://www.bmw.de$path" ;;
       *)     url="https://www.bmw.de/de-de/sl/gebrauchtwagen/$path" ;;
     esac
     curl -sSL "$url" -o "bundle-$(printf '%s' "$url" | shasum | cut -c1-8).js"
   done < bundle-paths.txt

   grep -RInE 'X-Api-Key|x-api-key|vehicle-selection|clientid|66_STOCK_DLO' . --include='*.js'
   ```

   Depending on the build the key may be a plain string, a minified constant, or part of a JSON
   config object. Search for the host first, then read the surrounding assignment. If a bundle is
   behind a CDN with a different base path, copy the full URL from DevTools → Sources instead.

4. Alternatively inspect an archived copy of the frontend when the live site has changed:

   ```text
   https://web.archive.org/web/2024/https://www.bmw.de/de-de/sl/gebrauchtwagen/results
   ```

   Use the same grep approach on the archived scripts.

### Method C — an existing working installation

If the project already runs on this Mac, the key is in the Keychain. Confirm it is present without
printing it:

```sh
security find-generic-password -s bmw-scout -a "$USER" >/dev/null && echo "key present"
```

To read it into a shell variable without echoing it to the terminal or history:

```sh
read -r -s BMW_API_KEY
export BMW_API_KEY
```

Never run `security find-generic-password ... -w` in a shared terminal if someone can see the
screen or scrollback.

---

## 4. Verify the key before storing it

Set the key in the current shell without writing it to disk:

```sh
read -r -s BMW_API_KEY
export BMW_API_KEY
```

Then send a search request that mirrors the project body. Replace `<hash>` with the value copied
from the browser URL.

```sh
curl -sS -o /tmp/bmw-check.json -w '%{http_code}\n' \
  -X POST \
  'https://vehicle-selection.prod.stolo.eu-central-1.aws.bmw.cloud/vehiclesearch/search/de-de/gebrauchtwagen?country=DE&category=BM&clientid=66_STOCK_DLO&language=de_DE&hash=<hash>&maxResults=1&startIndex=0' \
  -H "X-Api-Key: $BMW_API_KEY" \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json' \
  --data '{"searchContext":[{"model":{"marketingModelRange":{"value":["3_G21"]}},"degreeOfElectrificationBasedFuelType":{"value":["PHEV"]},"price":[{"maxValue":{"amount":33000,"currency":"EUR"}}],"transmission":{"value":["AUTOMATIC"]},"usedCarData":{"mileageRanges":[{"minValue":0,"maxValue":100000}],"usedCarProgram":{"value":["BPS"]}},"usageStateOnline":{"value":["USED","DEALER_YOUNG_USED","DEMO"]}}]}'
```

Expected result:

- `200` and a JSON body with `hits` and `metadata.totalCount` → key and URL token are valid.
- `401` or `403` → key is wrong, expired, or no longer accepted.
- `400` → key may be fine but the request body or `hash` is stale.

The full project request body is built in `src/bmw_scout/bmw_client.py` → `build_search_body`; it
adds price, mileage, transmission, PHEV, BPS, and usage-state filters.

### If the key is valid but requests still fail

The `hash` query parameter is a separate opaque token. Recover it from the same browser request
URL and update `config/search.yaml` → `api.hash`. If BMW changes `clientid` or the search path,
update `api.client_id` / `api.search_path` too. The `source_url` key is only a human-readable
reference and is **not** used to build requests; changing it changes nothing.

---

## 5. Store the key in the macOS Keychain

The wrapper expects service `bmw-scout` and account `$USER`.

Create the item (you will be prompted, so the key is not in shell history):

```sh
security add-generic-password -s bmw-scout -a "$USER" -w
```

Update an existing item:

```sh
security add-generic-password -U -s bmw-scout -a "$USER" -w
```

Verify without revealing the value:

```sh
security find-generic-password -s bmw-scout -a "$USER" >/dev/null && echo "key present"
```

Delete it if it is compromised:

```sh
security delete-generic-password -s bmw-scout -a "$USER"
```

The wrapper then runs:

```sh
exec podman run --rm \
  -e BMW_API_KEY="$bmw_api_key" \
  -v "$PWD/config:/app/config:ro" \
  -v "$PWD/data:/app/data" \
  -v "$PWD/out:/app/out" \
  bmw-scout "$@"
```

The key exists only in the Keychain and in the container process environment.

---

## 6. The wrapper and its key requirement

`scripts/bmw-scout` always resolves a key before it calls Podman. That means it also refuses to run
commands that do not need a key (`rescore`, `rescore-as24`, `scrape-as24`).

If you have no BMW key but want to run AutoScout24 only, bypass the wrapper:

```sh
podman run --rm \
  -v "$PWD/config:/app/config:ro" \
  -v "$PWD/data:/app/data" \
  -v "$PWD/out:/app/out" \
  bmw-scout scrape-as24
```

Do not "fix" this by putting a dummy key in the Keychain. A dummy key is harmless for AS24 commands
but will make BMW commands fail with a confusing `401`/`403`.

---

## 7. Security rules

- Never commit the key, the `hash`, or a captured request into the repository.
- Do not put the key in `config/*.yaml`, `.env`, README, docs, tickets, or screenshots.
- Prefer `read -r -s` over typing a key after `export`.
- Rotate the Keychain item if the key is exposed.
- The API key is shared frontend credentials. Heavy or abusive request rates can get the key or
  your IP blocked; keep the configured `throttle_seconds` and retry limits reasonable.

---

## 8. Symptoms and fixes

| Symptom | Likely cause | Fix |
|---|---|---|
| `Missing API key in environment variable BMW_API_KEY` | Wrapper found no Keychain item and `BMW_API_KEY` is unset | Create the Keychain item (§5) or export the variable |
| `401` / `403` on every BMW request | Key expired, rotated, or revoked | Recover the key (§3) and update the Keychain item |
| `400` with a valid key | Stale `hash`, wrong `clientid`, or changed request schema | Refresh `api.hash` / `api.client_id` from a live request |
| Search returns fewer cars than the website | `maxResults` / `totalCount` pagination stopped early | Increase `api.max_results`, check `metadata.totalCount` |
| Search returns zero cars | Filters too narrow, `usageStateOnline` wrong, or API schema changed | Simplify `filters` temporarily and compare with the website |
| Detail rows show `detail_failed:...` | Per-VIN request failed or response shape changed | Inspect `data/raw_snapshot_*.json` and `data/logs/bmw-scout.log` |

---

## 9. What the client actually calls

Search and detail use the **same** endpoint. There is no separate exact-vehicle API call in the
current code, even though `api.data_service_base_url` and `api.detail_path_template` exist in YAML.

Search page request:

```text
POST {api.vehicle_selection_base_url}{api.search_path}
  ?country=DE
  &category=BM
  &clientid=66_STOCK_DLO
  &language=de_DE
  &hash=<token>
  &maxResults=12
  &startIndex=0
```

Detail request: the same POST with `vin17s` added inside the existing `searchContext[0]`:

```json
{"searchContext": [{"vin17s": {"value": ["WBA..."]}}]}
```

Because the detail body still carries the current filters, a car whose price or mileage changed
outside the filter can return an empty detail even though it appeared in the search page. The
client picks the vehicle document from `vehicle`, `data`, `hits[0].vehicle`, or the whole payload if
it contains `vssId`. Successful details are throttled by `api.throttle_seconds`.

Pagination stops when a page is shorter than `maxResults` or when the accumulated listing count
reaches `metadata.totalCount`. If `totalCount` is missing or zero, the client stops after the first
full page; that is a known limitation, not a key problem.
