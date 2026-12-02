# CSV Schema

## Output files

| File | Written by | Rows |
|---|---|---|
| `out/ranked.csv` | `scrape`, `rescore` | BMW, preferred-colour profile (`config/scoring.yaml`) |
| `out/ranked_all_colours.csv` | `scrape`, `rescore` | BMW, all-colours profile (`config/scoring_all_colours.yaml`) |
| `out/ranked_autoscout24.csv` | `scrape-as24`, `rescore-as24` | AutoScout24 only |
| `out/ranked_combined.csv` | `scrape-as24`, `rescore-as24` | AutoScout24 + BMW, re-ranked together |

All four use the same 69-column schema. The combined file is the only one that normally contains
both `source = "bmw"` and `source = "autoscout24"` rows.

Common properties:

- Encoding: UTF-8 with BOM (`utf-8-sig`)
- Line endings: `\r\n`
- Quoting: `QUOTE_MINIMAL`
- Column order below is fixed
- `rank` is 1-based after sorting by `score` descending, then `price_eur` ascending, then
  `mileage_km` ascending, then `vss_id` ascending
- Values whose first non-space character is `=`, `+`, `-`, `@`, tab, or carriage return are prefixed
  with `'` to prevent spreadsheet formula injection
- Missing values are written as empty cells, except numeric fields that the extractor defaults to
  `0`

AutoScout24 rows leave BMW-only fields empty and always set `is_bps` to `False`. AS24
`equipment_codes` / `equipment_names` contain equipment labels, not BMW option codes.

## Columns (69, in order)

| # | Column | Meaning |
|---|--------|---------|
| 1 | `rank` | 1-based position after sorting by score and tie-breakers |
| 2 | `score` | Total weighted score, rounded to 3 decimals |
| 3 | `score_breakdown` | Sorted JSON object of the points contributed by each weight |
| 4 | `price_eur` | Asking price in EUR used for scoring |
| 5 | `list_price_eur` | Original/list price in EUR, when available |
| 6 | `vss_id` | BMW vehicle-selection ID, or AS24 listing ID |
| 7 | `detail_url` | Public detail-page URL |
| 8 | `model` | Marketing model name; AS24 appends `XDRIVE` when detected |
| 9 | `model_code` | Internal model code (BMW) |
| 10 | `model_range` | Marketing model range (BMW) |
| 11 | `body_type` | Body style, e.g. Touring or Limousine |
| 12 | `mileage_km` | Mileage in kilometres |
| 13 | `first_registration` | First registration date |
| 14 | `registration_year` | Year of first registration |
| 15 | `production_date` | Production date (BMW) |
| 16 | `previous_owners` | Number of previous owners |
| 17 | `dealer_zip` | Dealer postal code |
| 18 | `dealer_town` | Dealer town/city |
| 19 | `dealer_name` | Dealer name |
| 20 | `dealer_street` | Dealer street address |
| 21 | `dealer_state` | Dealer state/region |
| 22 | `exterior_color` | Exterior colour name, uppercased for AS24 |
| 23 | `exterior_color_hex` | Exterior colour hex value |
| 24 | `paint_type` | Paint type, e.g. metallic |
| 25 | `upholstery` | Interior upholstery |
| 26 | `transmission` | Transmission type |
| 27 | `drive_type` | Drive type, e.g. xDrive |
| 28 | `fuel_type` | Fuel type |
| 29 | `power_kw` | Engine power in kW |
| 30 | `power_ps` | Engine power in PS |
| 31 | `combined_power_kw` | Combined system power in kW (hybrid) |
| 32 | `combined_power_ps` | Combined system power in PS (hybrid) |
| 33 | `battery_capacity_ah` | High-voltage battery capacity in Ah |
| 34 | `battery_warranty` | Whether a high-voltage battery warranty applies |
| 35 | `electric_range_wltp_km` | Electric range, WLTP, km |
| 36 | `electric_range_nedc_km` | Electric range, NEDC, km |
| 37 | `electric_consumption_kwh_100km` | Electric consumption, kWh/100 km |
| 38 | `wltp_co2_g_km` | WLTP CO2 emissions, g/km |
| 39 | `co2_class` | CO2 class |
| 40 | `efficiency_class` | Efficiency class |
| 41 | `vin17` | 17-character VIN (BMW only) |
| 42 | `stock_number` | Dealer stock number (BMW) |
| 43 | `usage_state` | Usage state, e.g. USED, DEMO |
| 44 | `sales_process` | Sales process indicator |
| 45 | `warranty_duration_months` | Warranty duration in months |
| 46 | `warranty_type` | Warranty type |
| 47 | `involved_in_accident` | Raw accident indicator from the source |
| 48 | `has_damage` | Whether damage is recorded |
| 49 | `damage_description` | Free-text damage description |
| 50 | `damage_costs_eur` | Recorded damage costs in EUR |
| 51 | `has_camera_360` | Whether a 360° camera is present |
| 52 | `has_rear_camera` | Whether a rear/reversing camera is present |
| 53 | `has_wireless_carplay_androidauto` | Whether wireless charging/CarPlay is present |
| 54 | `has_head_up_display` | Whether a head-up display is present |
| 55 | `is_bps` | Whether the car is BMW Premium Selection |
| 56 | `used_car_program` | Used-car programme label |
| 57 | `equipment_codes` | Equipment codes (BMW) or labels (AS24), comma-joined and sorted |
| 58 | `equipment_names` | Equipment names (BMW) or labels (AS24), `|`-joined and sorted |
| 59 | `equipment_json` | Full equipment as a JSON list |
| 60 | `image_url` | Primary image URL |
| 61 | `first_tire_size` | Front tyre size |
| 62 | `rear_tire_size` | Rear tyre size |
| 63 | `entry_channel` | Entry channel identifier |
| 64 | `vehicle_status` | Vehicle status from the source |
| 65 | `source` | `bmw` or `autoscout24` |
| 66 | `seller_type` | `Dealer`, `PrivateSeller`, etc. |
| 67 | `detail_status` | Detail fetch outcome: `ok`, `no_vin`, `detail_failed:...` |
| 68 | `raw_snapshot_ref` | Snapshot filename the row was built from |
| 69 | `scraped_at` | Snapshot timestamp, e.g. `2026-12-02T13:32:45Z` |

## Feature semantics

- `has_camera_360` is true only for a real 360° camera:
  - BMW: `S05DN`
  - AS24: `360° Kamera`
- `has_rear_camera` is a separate, smaller bonus:
  - BMW: `S05DM`
  - AS24: `Einparkhilfe Rückfahrkamera`
- A rear camera never substitutes for a 360° camera.
- `has_wireless_carplay_androidauto`:
  - BMW: `S06NW` or `S06NS`
  - AS24: `Induktionsladen für Smartphones`
  - Plain `Apple CarPlay` / `Android Auto` labels do not count
- The wireless **bonus** is scored through the derived feature
  `has_wireless_or_hud_camera_360`, which is not a CSV column. It is true when wireless is present
  **or** both HUD and 360 camera are present.

## Run history

Every write also archives the file under:

```text
out/history/YYYY-MM-DD/YYYY-MM-DDTHH-MM-SSZ/
```

The timestamp is the snapshot's `fetched_at`. Re-running `rescore` on the same snapshot overwrites
that run's archived files.

## Price history

`out/history/price_history.csv` is append-only. It has 22 columns:

| # | Column |
|---|--------|
| 1 | `observed_date` |
| 2 | `observed_at` |
| 3 | `source` |
| 4 | `vss_id` |
| 5 | `detail_url` |
| 6 | `model` |
| 7 | `body_type` |
| 8 | `price_eur` |
| 9 | `mileage_km` |
| 10 | `registration_year` |
| 11 | `exterior_color` |
| 12 | `seller_type` |
| 13 | `dealer_town` |
| 14 | `dealer_zip` |
| 15 | `has_camera_360` |
| 16 | `has_wireless_carplay_androidauto` |
| 17 | `has_head_up_display` |
| 18 | `battery_warranty` |
| 19 | `has_damage` |
| 20 | `score` |
| 21 | `rank` |
| 22 | `score_breakdown` |

Only fresh scrapes append rows. `scrape` appends from the BMW profile with the most kept rows
(currently `ranked_all_colours.csv`); `scrape-as24` appends AS24 rows only. `rescore`,
`rescore-as24`, and the combined CSV never append. The header is written once, with BOM, when the
file is first created.
