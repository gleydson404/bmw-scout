# AutoScout24 Access

`bmw-scout` reads AutoScout24's public search and detail pages. There is **no API key**, no login,
no cookie, and no account. The site is parsed from the Next.js payload embedded in each HTML page.

This document describes how access works, which filters are server-side and which are local, and
how to debug an empty or incomplete result set.

---

## 1. Request shape

Search page:

```text
GET https://www.autoscout24.de/lst/bmw/3er/mt_330e
    ?price=:33000
    &atype=C
    &damaged_listing=exclude
    &sort=standard
    &desc=0
    &page=1
```

The client uses `httpx` with:

```http
User-Agent: Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) ... Chrome/131.0.0.0 Safari/537.36
Accept-Language: de-DE,de;q=0.9
```

Redirects are followed. There are no custom auth headers.

Everything above is configurable in `config/autoscout24.yaml`:

| Key | Current value | Meaning |
|---|---|---|
| `source` | `autoscout24` | Value written to the CSV `source` column |
| `search_url` | `https://www.autoscout24.de/lst/bmw/3er/mt_330e` | Search results URL |
| `search_params.price` | `":33000"` | AS24 maximum-price filter |
| `search_params.atype` | `"C"` | Dealer-only listings |
| `search_params.damaged_listing` | `"exclude"` | Ask AS24 to omit damaged listings |
| `search_params.sort` / `desc` | `"standard"` / `"0"` | Sort mode |
| `max_price_eur` | `33000` | Local pre-detail price check |
| `required_seller_type` | `"Dealer"` | Local pre-detail seller check |
| `page_param` / `first_page` / `max_pages` | `page` / `1` / `30` | Pagination |
| `detail_base_url` | `https://www.autoscout24.de` | Prefix for relative detail links |
| `request_timeout_seconds` | `30` | HTTP timeout |
| `throttle_seconds` | `0.5` | Sleep after each page and detail |
| `max_retries` | `3` | GET attempts, sleeping 1s then 2s |

`base_url` exists in the YAML model but is not used; `search_url` is the effective base.

---

## 2. How pages are parsed

AutoScout24 ships a Next.js `__NEXT_DATA__` script tag. The client uses this exact regex:

```python
r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>'
```

with `re.DOTALL`.

Search page:

- `props.pageProps.listings` — list of listing cards
- `props.pageProps.numberOfResults` — site-wide result count

Detail page:

- `props.pageProps.listingDetails` — full vehicle document

If the script tag is missing or the JSON is invalid, the parser returns `{}`. That produces an
empty snapshot rather than an exception, which is important when debugging (see §6).

A page structure change, a consent wall, or an anti-bot challenge page therefore looks like "zero
listings" and exits successfully. Always check the snapshot count and the raw HTML when that
happens.

---

## 3. Pagination

For each page `1..max_pages`:

1. Fetch `search_url` with `search_params` plus `page=N`.
2. Parse `listings`.
3. Keep only listings that pass the local checks in §4.
4. Stop if the page returned no listings.
5. Stop if `len(kept_listings) >= numberOfResults`.
6. Otherwise request the next page.

Two important consequences:

- `numberOfResults` is the **site-wide** count, while the accumulated list contains only locally
  eligible listings. The count comparison therefore rarely fires, so the loop normally ends at an
  empty page or at `max_pages` (30). Raise `max_pages` if you expect more results.
- Results are deduplicated by `listing.id`, or by `listing.url` when `id` is missing, preserving
  first-seen order.

---

## 4. Server-side vs local filters

Server-side (URL parameters, applied by AutoScout24):

- `price=:33000`
- `atype=C` (dealer)
- `damaged_listing=exclude`
- sort order

Local, before any detail page is fetched (`listing_is_eligible`):

- `listing.seller.type` must equal `required_seller_type` case-insensitively (`Dealer`).
- `listing.price.priceRaw`, when present, must be `<= max_price_eur`.

Local, during scoring:

- `scoring_autoscout24.yaml` `max_price_eur`, `require_seller_type`, `require_model_contains`,
  `exclude_model_contains`, and all weights.

`damaged_listing=exclude` is trusted; damage is not rechecked before the detail fetch. A damaged
listing that AS24 still returns gets a `-20` score penalty via `has_damage`, not a hard exclusion.

Missing price is allowed through the local pre-filter. Missing numeric fields later become `0`, so
treat a `0` price or `0` mileage as suspect rather than as a bargain.

---

## 5. Detail pages and feature extraction

For every deduplicated listing the client fetches the detail page and reads
`props.pageProps.listingDetails`. Statuses:

| `detail_status` | Meaning |
|---|---|
| `ok` | Detail page parsed |
| `detail_failed:empty_response` | No `listingDetails` payload |
| `detail_failed:no_url` | Listing had no URL |
| `detail_failed:<Exception>` | Network/HTTP failure |

Feature flags come from exact equipment-label membership. Labels are case-sensitive and must match
exactly:

| Flag | Matching labels |
|---|---|
| `has_camera_360` | `360° Kamera` |
| `has_rear_camera` | `Einparkhilfe Rückfahrkamera` |
| `has_wireless_carplay_androidauto` | `Induktionsladen für Smartphones` |
| `has_head_up_display` | `Head-up display` |
| `battery_warranty` | `Garantie Hochvoltspeicher`, `Batteriegarantie`, `Hochvoltspeicher` |

Plain `Apple CarPlay` or `Android Auto` labels are **not** treated as wireless charging. The
scoring profiles award the wireless bonus through `has_wireless_or_hud_camera_360`, which is true if
wireless charging is present **or** both HUD and 360 camera are present.

`model` is built from `make`, `model`, `motorTypeName`, and `variant`. The extractor appends
`" XDRIVE"` only when `xdrive` appears in `listing.title`, `listing.vehicle.subtitle`, or
`listing.url`. If xDrive appears only inside the detail document, the string may not contain
`XDRIVE`; check the raw snapshot before trusting an exclusion.

`equipment_codes` and `equipment_names` for AS24 are the sorted equipment labels, not BMW option
codes. `is_bps` is always `False`.

---

## 6. Debugging an empty or incomplete snapshot

### Check access manually

```sh
curl -sSL -A 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36' \
  'https://www.autoscout24.de/lst/bmw/3er/mt_330e?price=%3A33000&atype=C&damaged_listing=exclude&sort=standard&desc=0&page=1' \
  -o /tmp/as24.html

python3 - <<'PY'
import json, re
html = open('/tmp/as24.html', encoding='utf-8').read()
match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.S)
print('next_data_found=', bool(match))
if match:
    props = json.loads(match.group(1))['props']['pageProps']
    print('listings=', len(props.get('listings', [])))
    print('numberOfResults=', props.get('numberOfResults'))
PY
```

If `next_data_found=False`:

- the site returned a consent/challenge page,
- the script attribute order changed,
- or the markup changed.

If listings are present but the project snapshot is empty, inspect the local eligibility rules and
the `numberOfResults`/`max_pages` interaction.

### Check the saved snapshot

```sh
python3 - <<'PY'
import glob, json
path = sorted(glob.glob('data/as24_snapshot_*.json'))[-1]
data = json.load(open(path, encoding='utf-8'))
print(path, data['fetched_at'], data['total_count'])
for vehicle in data['vehicles'][:10]:
    print(vehicle['detail_status'], vehicle['vss_id'])
PY
```

### Common causes

| Symptom | Cause | Fix |
|---|---|---|
| Zero listings, HTTP 200 | Consent/challenge page or changed `__NEXT_DATA__` markup | Inspect `/tmp/as24.html`; update parser if markup changed |
| Fewer results than the website | `max_pages` cap or local `Dealer`/price filters | Raise `max_pages`; verify `atype=C` and seller type |
| Listings exist but no CSV rows | Scoring model gate or price/seller filter | Check `scoring_autoscout24.yaml` and the `model` value |
| `detail_failed:empty_response` on many rows | Detail markup changed or throttling | Reduce request rate; inspect one detail page manually |
| xDrive cars in AS24 output | xDrive string only in detail data or model gate removed | Inspect raw `listing`/`detail`; tighten `exclude_model_contains` or extraction |

---

## 7. Why mobile.de is not supported

mobile.de is deliberately not implemented. It blocks this environment with `HTTP 403` and an
explicit `x-ai-security-notice` response header stating that AI agents are not authorised on its
production system. Do not add a scraper for it to this project.

AutoScout24 is the only additional marketplace. It serves the listings as public HTML and does not
send an equivalent prohibition header.

---

## 8. Etiquette and limits

- Keep `throttle_seconds >= 0.5`.
- Do not raise `max_pages` aggressively; each page plus each detail page is a separate request.
- Prefer `rescore-as24` when only scoring changed; it uses the cached snapshot and makes no
  requests.
- `scrape-as24` also needs a BMW `raw_snapshot_*.json` to build the combined CSV. Run a BMW
  `refresh`/`scrape` first if the combined file is required.
