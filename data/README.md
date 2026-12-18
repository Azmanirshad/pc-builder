# Data

| File | What it is |
|---|---|
| `parts/*.csv` | About 19,300 parts and specs, one file per category |
| `chipset_support.csv` | Which CPU generations each motherboard chipset takes, and which need a BIOS update |
| `offers.csv` | Prices by part, country and shop, with source and date. Updated automatically |
| `exchange.json` | Dollar exchange rates. Updated automatically |
| `manual_prices.csv` | Rough price guesses for CPU coolers: no price source covers them yet |
| `launch_prices.csv` | Intel's own recommended prices for 30 CPUs, read from intel.com. Used only when no shop price is known |
| `cpu_scores_older.csv`, `gpu_scores_older.csv` | Estimated speed of older chips, so they can show points. Never recommended. Made by `tools/build_scores.py` |
| `cpu_scores.csv`, `gpu_scores.csv` | Our own rough speed estimates. Only CPUs and GPUs listed here are recommended |

**Parts** come from [BuildCores OpenDB](https://github.com/buildcores/buildcores-open-db),
commit `2ec94628fa91bcd175742da900b89d56ddcb810d` (4 September 2026), under
[ODC-By 1.0](LICENSE-ODC-By-1.0.txt), filtered and reshaped. Credit must stay on the website.
Do not update from a later version without permission: OpenDB became non-commercial in October 2026.
To rebuild: `python3 tools/build_parts.py OPENDB_DIR`.

**US prices** come from [Pricify (pricify.ai)](https://pricify.ai), under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), matched to our parts by part number or barcode.
Credit must stay on the website. New prices come out weekly.

**Other countries' prices are estimates**: US price x exchange rate x an "uplift" in `pcbuilder/catalogue.py`.
The UK uplift is 20% VAT. India and Sri Lanka use the typical gap seen between US prices and about 15 parts each
at Vedant Computers and Nanotek on 18 December 2026. Single parts were up to about 40% off, so recheck now and then.
Exchange rates: [currency-api](https://github.com/fawazahmed0/exchange-api), public domain (CC0).

**Real UK prices:** they replace the estimates once `AWIN_FEED_URLS` holds an Awin feed link. That link contains a private key: never commit it.
The Awin reader has only been tested on a made-up file.

**Older chips' scores** use [BottleneckPC](https://bottleneckpc.com/data) game scores (July 2026, CC BY 4.0), moved onto our scale.
Credit must stay on the website. Our own scores rank chips almost the same way as theirs (rank agreement 0.98).
Its prices are not launch prices, so we do not use them.

**Checked against makers on 18 December 2026:** 30 Intel CPUs (cores, threads, power, socket) and the NVIDIA RTX 40 and 50 cards
(memory, power) match the official pages. AMD's site did not load for us, so AMD specs are unchecked.
