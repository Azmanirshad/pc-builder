# Build My PC

A web app that recommends a PC build: say what you need and what you can spend, and get parts that fit together.

**[Try it](https://azmanirshad.github.io/pc-builder/)**. It runs in your browser, so the first visit takes a little while to start.

- Start from a budget or a points level, for gaming, video editing, coding or content creation.
- Every part gets points from its specs. They are the same in every country; only the price changes.
- Checks that parts fit, including whether a motherboard supports a processor's generation.
- Works for the UK, US, India and Sri Lanka, with a price for the same PC in each.

This is a portfolio project, not a shop. US prices are real but saved on the date shown. UK, Indian and Sri Lankan
prices are estimates. Searching shops live is built but switched off. See [data/README.md](data/README.md) for sources.

## Run it on your computer

Here prices update by themselves once a day.

    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
    .venv/bin/python app.py              # then open http://127.0.0.1:5050
    .venv/bin/python -m unittest         # tests

- `pcbuilder/rules.py`: which parts fit together
- `pcbuilder/points.py`: points for each part and the whole PC, from specs only
- `pcbuilder/engine.py`: finds the best build and explains it
- `pcbuilder/live.py`: live price search for exact parts. Needs a key: copy `.env.example` to `.env`. Test it with `.venv/bin/python -m pcbuilder.live GB 16`
- `pcbuilder/prices.py`: collects prices. The app runs it at start and once a day; `python -m pcbuilder.prices` runs it by hand
- `pcbuilder/catalogue.py`: loads parts and prices for each country, and the shops to search
- `web/`: the website
- `web/motion.js`: the animated PC drawing, circuit background and "Pause motion" button. It follows the device's reduced motion setting
- `web/machine.html`: a 3D PC that comes apart and goes back together as you scroll. It loads three.js and Lenis from jsDelivr
- `web/fonts/`: Chakra Petch, under the SIL Open Font License (`OFL.txt`)
- `web/browser.js`, `web/worker.js`: run the same Python code in the browser for the online version, with [Pyodide](https://pyodide.org)
