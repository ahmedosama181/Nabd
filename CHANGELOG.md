# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [1.2.0] - 2026-12-27

### Added
- Open Nabd on your phone: the Phone button shows a code to scan. It is off until you ask for it, works only on the same Wi-Fi and only with that code.
- "What if?" can include a bank certificate: type its yearly rate to compare it with gold, silver and currencies.
- The version is shown at the bottom of the page, and Nabd tells you when a newer one is available (one question to GitHub a day; `--no-update-check` turns it off).
- On a Mac, the starter gives itself the Nabd icon the first time it runs.

### Changed
- "How much is it worth?" shows what a gold shop would pay today first, and your budget buys gold at the shops' selling price.
- "What if?" takes the gap between the shops' selling and buying prices off gold.
- Daily swing now shows a typical (median) day, so a few wild days no longer make every day look wild.
- At the weekend, prices are marked "markets closed" and "last price" instead of "live", and the weekend no longer counts in "days in a row".
- Chart colours are easier to see in the light theme and to tell apart for colour-blind readers (the euro is now violet). The information buttons are easier to tap.

### Fixed
- Windows: on a new PC Nabd could say there was no connection, because Windows had not yet installed a certificate that a price source needs. Nabd now lets Windows fetch it and tries again.
- Arabic: the message about a missing price is in Arabic.
- The live strip no longer leaves one price alone on its own row.
- Windows: starting `Start-Windows.bat` from inside the ZIP explains that the folder must be unzipped first, instead of blaming the internet connection.

## [1.1.0] - 2026-12-26

### Added
- New icon: a gold coin with a heartbeat cut through it. `Nabd.exe` starts Nabd on Windows with that icon.
- The finished year is kept on 1 January and can be opened from a year menu; without a connection on New Year's Day it is shown until prices can be downloaded.

### Fixed
- The live strip, cards and charts are updated together every minute, so they always show the same price.
- A shop price that was probably misread no longer appears in the live strip or the calculator.
- Implausible live gold and silver prices are ignored, and a metal that stops answering is no longer shown as live.
- Days missing from the history are asked for again on later days.
- Starting Nabd twice opens the copy that is running (on Windows, two copies could share one port).
- A damaged `data/store.json` is set aside and downloaded again instead of blocking Nabd.
- Arabic: numbers come before their unit, and "3 أيام متتالية" uses the right plural.
- Typing in the calculator is no longer interrupted when prices or settings change.

## [1.0.0] - 2026-10-01

First public release.

### Added
- Year-to-date prices in Egyptian pounds for gold (24k / 21k / 18k), silver, US dollar, euro and pound sterling, from the 31 December price to today.
- Live prices: the cards and the last point of every chart show the live price, with "Today" measured from the latest daily price. Live strip with real-time gold and silver, gold per gram in EGP, the dollar, euro and pound in EGP (Coinbase, with Wise as a backup), and Egyptian gold shop sell/buy prices.
- Live prices are fetched at start, on Refresh and once a minute only while the page is in use; they pause on another tab, when the page is left idle and while the computer sleeps.
- Polite access to every live source: at most one request in flight, a minimum interval per source, Refresh honoured at most every 30 seconds, and growing back-off (1 to 30 minutes) after failures or HTTP 429.
- Plain-language summary and automatic insights.
- Price cards with trend lines; one chart with Price / Compare all / Month by month views, % change in every tooltip, highest/lowest markers, save as PNG.
- "How much is it worth?" calculator (grams, gold pounds, silver, foreign cash, budget mode) and "What if?" comparison.
- Detailed KPIs with explanations, what moved each price, daily table, CSV export (English or Arabic headers).
- English and Arabic with full right-to-left layout; light, dark and automatic themes; responsive layout without horizontal scrolling.
- Local yearly store with incremental updates; automatic refresh; offline mode with saved prices.
- One-double-click launchers for macOS and Windows that set up a private portable Python when none is installed.
- Small download for users (`Nabd.zip`, about 130 KB): only the files needed to run, built and attached to each release automatically.
