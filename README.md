# Steam Style Finder

**English** · [Русский](README.ru.md)

Finds Steam Community Market listings that the market itself makes hard to spot:

- **Dota 2**: items whose styles are already unlocked;
- **CS2**: skins with the pattern numbers and wear (float) you want.

![Searching for rare wear values on the AK-47 Case Hardened](docs/cs2.jpg)

It runs on your computer and opens in the browser. It only reads public market data: it never asks you to sign in to Steam and never buys anything. The interface is in English and Russian.

## Getting started

### Windows, no Python needed

1. Download `SteamStyleFinder.exe` from [Releases](../../releases).
2. Open it. Your browser will show http://127.0.0.1:8570.
3. Keep the black window open while you search. Close it to quit.

Windows may warn about an unknown publisher because the file has no paid digital signature. GitHub builds it from this code ([see how](.github/workflows/build.yml)), and each release lists its SHA-256 checksum. If you would rather not run an exe, use the source code instead.

### From source

You need [Python](https://www.python.org/downloads/) 3.9 or newer and no extra libraries. On Windows, tick **Add python.exe to PATH** during setup.

1. Click **Code → Download ZIP** and unpack it.
2. On Windows, double-click `start.bat`. On other systems, run `python3 app.py`.

Opening `index.html` directly will not work: it needs the program running.

## Searching

**Dota 2.** Find an item, choose **All styles unlocked** or pick the styles you want, and press **Start**.

**CS2.** Find a skin and fill in either field or both:

| Field | Examples |
|---|---|
| Pattern | `661`, `661, 670`, `100-120` |
| Wear (float) | `0.777` (starts with), `0-0.001` (range), `0.369601011` (full number) |

Item names work in English, Russian and Ukrainian.

**Stop after** ends the search once it has that many finds. Clear it to search to the end.

## How it works

- Steam marks locked Dota 2 styles with `(Locked)` in the listing description.
- **Fast search** compares how many listings there are up to a price with how many of them are locked. The difference shows where the unlocked ones are, so those pages are checked first. If it finds fewer than expected, it checks the remaining pages too.
- For CS2, Steam filters listings by pattern and wear itself.
- Steam limits how often it can be asked. When it keeps refusing, the program pauses for a few minutes and then resumes by itself.

## Good to know

- Prices are in US dollars. Listings change constantly, so check the price and the item on Steam before buying.
- The preset pattern numbers come from csgoskins.gg and hotspawn.com. Rankings differ between sites, and a rare number does not guarantee a buyer.
- The program uses the same requests as the market website, not an official API, so it may stop working if Steam changes the site. Check the Steam Subscriber Agreement and use it at your own risk.

This project is not affiliated with Valve. Licensed under [MIT](LICENSE).
