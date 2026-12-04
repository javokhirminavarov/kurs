# Official bank logos

Reviewed 2026-12-04 against all 29 stable IDs in `kurs/bank_catalog.json`. Logos identify banks only; source approval, quote eligibility and branding colors are unchanged.

28 official assets; Kapitalbank uses **KB** because its official site and documented mobile-symbol asset returned HTTP 403. Unknown IDs and failed image loads use the same neutral initials treatment. No third-party substitutes or hotlinks.

Official favicon/mobile artwork is preferred. ICO frames are decoded to optimized RGBA PNG; larger rasters are proportionally reduced to at most 120 px without cropping or recoloring. Original backgrounds are retained. SVG geometry, viewBox and colors are preserved; static CSS is expanded to attributes, redundant same-color dark-mode CSS and metadata removed, and elements/attributes are allowlisted. Source and bundled SHA-256 hashes are in `src/data/bankLogos.json`.

| Bank / stable ID | Official page | Official asset | Bundled file |
| --- | --- | --- | --- |
| Anorbank / `cbu-87` | [Official site](https://www.anorbank.uz/about/exchange-rates/) | [Asset](https://www.anorbank.uz/images/favicon.ico) | `cbu-87.png` |
| O‘zbekiston Milliy banki / `cbu-22` | [Official site](https://nbu.uz/jismoniy-shaxslar-valyutalar-kursi) | [Asset](https://nbu.uz/img/containers/assets/theme/nbu-logo_favicon.png/c35f4b851337ec833463ff7942f1eb8a/nbu-logo_favicon.png) | `cbu-22.png` |
| Asakabank / `cbu-53` | [Official site](https://www.asakabank.uz) | [Asset](https://www.asakabank.uz/favicon.ico) | `cbu-53.png` |
| Infinbank / `cbu-75` | [Official site](https://www.infinbank.com/uz/private/exchange-rates/) | [Asset](https://www.infinbank.com/local/templates/infinbank/favicon/apple-touch-icon.png) | `cbu-75.png` |
| BRB / `cbu-77` | [Official site](https://brb.uz/valyutalar-kursi) | [Asset](https://brb.uz/assets/logo/korotkii-logotip-brb.svg) | `cbu-77.svg` |
| Hayot Bank / `cbu-91` | [Official site](https://hayotbank.uz/main/exchange-rate/individual) | [Asset](https://hayotbank.uz/favicon-192.png) | `cbu-91.png` |
| Universal bank / `cbu-68` | [Official site](https://universalbank.uz/currency) | [Asset](https://universalbank.uz/apple-touch-icon.png) | `cbu-68.png` |
| Trastbank / `cbu-44` | [Official site](https://trustbank.uz/uz/services/exchange-rates/) | [Asset](https://trustbank.uz/favicon.ico?v1) | `cbu-44.png` |
| Asia Alliance Bank / `cbu-79` | [Official site](https://www.aab.uz/uz/private/currency-operations/) | [Asset](https://www.aab.uz/favicon.ico?v1) | `cbu-79.png` |
| Openbank / `cbu-89` | [Official site](https://www.openbank.uz) | [Asset](https://openbank.uz/assets/favicons/apple-touch-icon.png) | `cbu-89.png` |
| Agrobank / `cbu-78` | [Official site](https://agrobank.uz/en) | [Asset](https://agrobank.uz/f/dist/favicons/apple-touch-icon.png) | `cbu-78.png` |
| Ipak Yuli Bank / `cbu-10` | [Official site](https://ipakyulibank.uz/physical/valyuta-ayirboshlash) | [Asset](https://ipakyulibank.uz/favicon_v2.ico) | `cbu-10.png` |
| Orient Finans Bank / `cbu-81` | [Official site](https://ofb.uz/kursy-valyut) | [Asset](https://ofb.uz/img/containers/assets/settings/favicon-32x32.webp/41ce0618770d58b999e2669d7a195842/favicon-32x32.webp) | `cbu-81.png` |
| Tenge Bank / `cbu-85` | [Official site](https://www.tengebank.uz/exchange-rates) | [Asset](https://www.tengebank.uz/themes/halyk/assets/favicon/apple-touch-icon.png) | `cbu-85.png` |
| MKBank / `cbu-37` | [Official site](https://mkbank.uz/uz/services/exchange-rates/) | [Asset](https://mkbank.uz/favicon.ico) | `cbu-37.png` |
| Garant bank / `cbu-42` | [Official site](https://garantbank.uz/uz/exchange-rates) | [Asset](https://garantbank.uz/favicon.ico) | `cbu-42.png` |
| Octobank / `cbu-70` | [Official site](https://octobank.uz/jismoniy-shaxslarga/kurs-v-otdelenii) | [Asset](https://octobank.uz/assets/octobankicon.png) | `cbu-70.png` |
| Aloqabank / `cbu-48` | [Official site](https://aloqabank.uz/uz/services/exchange-rates/) | [Asset](https://aloqabank.uz/favicon.ico) | `cbu-48.png` |
| Kapitalbank / `cbu-69` | [Official site](https://kapitalbank.uz/personal/exchange-rate) | [Asset](https://kapitalbank.uz/favicon.ico) | **KB fallback (403)** |
| Xalq Banki / `cbu-25` | [Official site](https://www.xb.uz/page/valyuta-ayirboshlash) | [Asset](https://www.xb.uz/favicon.ico) | `cbu-25.png` |
| Ipoteka bank / `cbu-74` | [Official site](https://www.ipotekabank.uz/services/currency/) | [Asset](https://www.ipotekabank.uz/local/templates/ipotekatmpl/favicon.ico?v=3) | `cbu-74.png` |
| Ziraat Bank / `cbu-1` | [Official site](https://ziraatbank.uz/ru/exchange-rates) | [Asset](https://ziraatbank.uz/favicon.ico) | `cbu-1.png` |
| Poytaxt bank / `cbu-84` | [Official site](https://poytaxtbank.uz/uz/services/exchange-rates/) | [Asset](https://poytaxtbank.uz/favicons/favicon-120x120.svg) | `cbu-84.svg` |
| APEXBANK / `cbu-90` | [Official site](https://www.apexbank.uz/about/exchange-rates/) | [Asset](https://www.apexbank.uz/local/templates/main/assets/images/favicon/favicon-128x128.svg) | `cbu-90.svg` |
| O‘zsanoatqurilishbank / `cbu-17` | [Official site](https://www.sqb.uz/uz/individuals/exchange-money/) | [Asset](https://www.sqb.uz/favicon-v2.ico) | `cbu-17.png` |
| Turon bank / `cbu-8` | [Official site](https://turonbank.uz/uz/services/exchange-rates/) | [Asset](https://turonbank.uz/favicon.ico) | `cbu-8.png` |
| KDB Bank Uzbekiston / `cbu-5` | [Official site](https://www.kdb.uz/uz/interactive-services/exchange-rates) | [Asset](https://www.kdb.uz/img/logo.png) | `cbu-5.png` |
| Hamkorbank / `cbu-64` | [Official site](https://hamkorbank.uz/exchange-rate/) | [Asset](https://hamkorbank.uz/favicon.ico) | `cbu-64.png` |
| Davr bank / `cbu-71` | [Official site](https://www.abbdavr-bank.uz/uz/exchange-rate) | [Asset](https://www.abbdavr-bank.uz/icon.svg) | `cbu-71.svg` |

## Verification and screenshots

Application revision `64ba1e65899f0124d01fb12b578d037f7e23979f` passed
[isolated CI run 47267335267](https://github.com/javokhirminavarov/kurs/actions/runs/47267335267):
398 backend tests on PostgreSQL 17 and 18; 42 frontend tests; type checking;
prototype and connected builds; both Docker/PostgreSQL smoke checks; 14 browser
checks (four duplicate desktop-project executions intentionally skipped because
320, 360, 390 and 1440 px are explicitly covered once).

Browser checks include every inventory logo, temporarily unavailable rates, tied
winners, long names, full amounts, branch list/sheets, native selects, selected
notification rules and failed-image fallback. Existing map and preference tests
also pass. The screenshots below use isolated CI responses, **not production
rates, branches or accounts**. No production fixtures, test messages, broadcasts,
local application servers, databases or workers were used. The desktop browser
connector could not attach, so no live Telegram/WebView screenshot is claimed.

- [Rates, desktop](review/logos/rates-1440.png) and [mobile summary](review/logos/rates-390.png)
- [Bank sheet](review/logos/bank-sheet-390.png)
- [Branch list](review/logos/branches-390.png) and [branch sheet](review/logos/branch-sheet-390.png)
- [Selected-bank rule preview](review/logos/rule-preview-390.png)
- [Failed-asset initials fallback](review/logos/failed-asset-fallback.png)

Calculations, eligibility, sorting, filtering, navigation handlers, stored
preferences, Telegram message formatting/buttons, delivery flags, source approvals
and collection schedules were not changed. No dependencies or migrations added.
