# Uzbekistan Currency Exchange Platform — Project Handover

**Date:** 1 December 2026  
**Status:** Product discovery and feasibility validation; implementation has not started.  
**Working name:** Undecided.  
**Primary market:** Uzbekistan.  
**Primary product:** Telegram Mini App.

## 1. Context and objective

We explored QulayKurs (https://qulaykurs.uz/) as a potential competitor and commissioned an interactive desktop/mobile web audit. We want to build an independently designed, more reliable and convenient currency exchange information service, primarily inside Telegram. This is an informational product, not a service that executes currency exchanges or holds customer funds.

The core user question is: **Which bank offers the best exchange rate for my amount, and where can I find its branch?** A second reason to use the product is to receive relevant exchange-rate updates without checking rates manually.

The latest user decisions below override any conflicting recommendations in the original competitor audit or earlier discussion.

## 2. Confirmed product decisions

| Area | Decision |
|---|---|
| Primary interface | Telegram Mini App |
| Telegram bot | Support Mini App entry and opt-in notifications |
| Bank exchange rates | Keep |
| Currency calculator and best-bank comparison | Keep |
| Bank branch map | Keep |
| Transportation cost or net proceeds after travel | Exclude; actual transport costs are not known reliably |
| Cash/mobile/card rate comparison | Exclude; no separate channel comparison |
| Daily rate updates | Optional, user-controlled |
| Conditional exchange-rate alerts | Optional, user-defined |
| Native mobile applications (Android/iOS) | Exclude |
| Personal financial portfolio / Hamyon | Exclude |
| Deposits / Omonatlar | Exclude |

A standalone public website for SEO and discovery was discussed earlier, but its scope and launch timing are not yet confirmed. Do not treat it as the primary product or a mandatory MVP deliverable. A minimal web host for the Mini App is naturally necessary.

Do not silently reintroduce excluded features as premium features or later roadmap commitments. International transfers, business FX tools, public API licensing and other financial products are also not part of the agreed MVP; revisit only if explicitly requested.

## 3. Competitor audit — relevant evidence

Source: `QulayKurs_competitor_audit_2026-12-01.md`, interactive public review conducted on 1 December 2026. The audit is a point-in-time observation, not independent verification of bank quotes or branch information.

- QulayKurs displayed 29 banks for USD, 74 CBU reference currencies and some commercial bank coverage for eight currencies. Coverage varies by currency and buy/sell direction.
- Its amount-aware buy/sell comparison, bank search, sorting, cross-currency calculator, branch map, weekend bank information, gold prices and long historical CBU series are useful existing features.
- Its currency history reached 2009 and gold history 2020 in the public UI. Commercial-bank-specific historical series were not observed.
- The clearest reliability weakness was inconsistent data freshness: the live page showed Tenge Bank buying USD at 12,025 UZS at 14:01, while a public amount conversion page and bank profile still showed an older 02:01 snapshot naming Asia Alliance Bank as best at 12,005 UZS. These were displayed quotes, not verified executable rates.
- Rapid amount edits temporarily showed totals associated with earlier input; settled calculations matched displayed rates.
- The map displayed branch addresses, phones, hours, directions, rate labels and weekend filters. Some hours were unknown. Location-based ranking was not verified because location permission was not granted.
- Android alerts and Telegram bot functionality were advertised but not interactively tested. No publicly visible Telegram Mini App link was found. Do not claim that the competitor definitely has no Mini App or alerts.
- Public indicators at observation: Google Play 5+ downloads and Telegram channel 8 subscribers. These do not establish total users, website traffic, revenue or market demand.
- The original audit proposed transport economics, channel comparisons, deposits and portfolio tracking. These are now explicitly excluded by the user.

## 4. Recommended Mini App scope

The following is a proposed baseline for continued product planning, not a final approved specification. Keep the interface compact and optimized for Telegram on small screens.

### 4.1 Rates / Kurslar

- Compare commercial-bank buying and selling rates, initially prioritizing USD, EUR and RUB; expand to additional currencies only when reliable sources are available.
- Select currency, transaction direction and amount; provide convenient amount presets and a custom amount input.
- Use unambiguous language: `Sotaman` means the user sells foreign currency to the bank; `Sotib olaman` means the user buys foreign currency from the bank.
- Rank banks by highest bank buying rate when the user sells and lowest bank selling rate when the user buys.
- Display total UZS received or payable, exchange rate, difference from the best eligible quote, source and last update time.
- Allow bank search, sorting and geographic filtering where supported by reliable branch data.
- Separate official Central Bank of Uzbekistan (CBU) reference rates from commercial-bank quotes. Never imply that the reference rate is an available bank offer.
- No separate cash/mobile/card tabs. Normalize rates to a consistent comparable product, preferably standard published bank exchange-office rates if verified. Do not mix materially different rate definitions in one ranking or label a rate as cash without source evidence.
- Proposed additional calculator: cross-currency conversion through UZS, including same-bank and two-bank alternatives where supported. Clearly label estimates and any known limitations. Priority to be confirmed.

### 4.2 Map / Xarita

- Display bank branches on a map with a synchronized branch list.
- Allow manual city/region selection without requiring location permission; optional location access for nearby branches and distance where available.
- Display bank name, address, published bank rate, working hours, phone and directions where available.
- Proposed filters: bank, currency, buy/sell direction, city and open-now/weekend availability when supported by reliable schedule data.
- Clearly distinguish bank-level quotes from verified branch-specific quotes. Do not imply that a branch has the required currency in stock or guarantees the displayed rate unless confirmed.
- Do not calculate taxi fares, travel expenses, net profit after transport or recommend a trip based on guessed transport costs.
- Unknown opening hours, location coordinates or service availability must be marked unknown rather than guessed.
- Map provider and branch-data sources remain to be selected.

### 4.3 History / Tarix or Tahlil (proposed)

- Official CBU exchange-rate charts with selectable periods and summary statistics.
- Collect commercial-bank rate history from the first day of data ingestion, even if the historical UI is released later.
- Potential differentiators: individual bank rate trends, spreads, best-rate frequency and intraday changes. Historical bank rankings must account for coverage and missing observations.
- Do not fabricate historical commercial-bank observations before collection began. Backfill only from verified historical sources.
- Gold prices and gold historical charts were discussed and are available in QulayKurs. The user has not explicitly removed them; retain them as an open scope decision, not a mandatory MVP feature. No gold portfolio tracking.

### 4.4 Alerts / Bildirishnomalar

This is a confirmed core differentiator. Users must be able to control whether they receive routine daily exchange-rate news or only notifications matching conditions they configure.

Proposed independent settings:

| Daily updates | Conditional alerts | Result |
|---|---|---|
| Off | Off | No routine or conditional rate messages |
| On | Off | Daily rate summary only |
| Off | On | Only matching user-defined conditions |
| On | On | Both daily summary and matching conditions |

Default recommendation: no unsolicited rate notifications; obtain explicit opt-in. Exact defaults and UI copy are subject to approval.

**Daily rate news:** a concise automated exchange-rate digest delivered by the Telegram bot. Proposed content: selected currencies, current best bank buy/sell offers, CBU reference and change since a clearly labeled comparison period. Let users choose currencies and delivery time, using Asia/Tashkent by default. Exact digest contents, scheduling and whether to include a separate Telegram channel are open decisions. Do not add general financial news crawling unless approved.

**Conditional alerts:** suggested user-configurable fields:

- Currency (USD/EUR/RUB and supported additions).
- Direction: user sells or buys foreign currency.
- Scope: any eligible bank (best rate) or a selected bank, if approved.
- Condition: rate reaches or exceeds a target, reaches or falls below a target, or changes by a specified absolute/percentage amount relative to a defined baseline (change-based triggers are proposed; threshold conditions are the initial baseline).
- Target value, active/paused status, and optionally one-time or recurring behavior.

Example: `Notify me when any eligible bank buys USD at 12,100 UZS or higher.` Another: `Notify me when the best available USD selling rate falls to 12,000 UZS or lower.` In these examples, bank buying means the user sells USD; bank selling means the user buys USD. Values are illustrative, not live rates.

Proposed rule semantics and safeguards:

- Evaluate only fresh, validated quotes; ignore missing or expired quotes and avoid interpreting missing data as a price drop.
- Trigger on entering the matching condition, not on every polling cycle while it remains true. Re-arm recurring rules after the condition becomes false; one-time rules stop after a successful trigger. Decide separately how to handle rules that are already true when created.
- Persist rule state and notification delivery records; prevent duplicate sends when ingestion jobs or delivery retries repeat. Apply reasonable rate limits and cooldowns.
- Include currency, direction, matched bank, observed quote, quote timestamp and a button opening the relevant Mini App view.
- Users can create, edit, pause, delete rules and independently disable daily digests or conditional alerts. Disabling conditional alerts should prevent delivery without necessarily deleting saved rules.
- Handle blocked bots, failed deliveries, opt-out, time zones and stale-data scenarios. Telegram bot messaging requires appropriate user authorization/interaction; validate the actual onboarding mechanism before implementation.
- Never represent alerts as guaranteed executable offers or investment advice.

## 5. Data infrastructure — first feasibility milestone

The quality of bank data is more important than interface design. Do not begin full application implementation until data-source feasibility is understood.

Create an inventory of currently licensed Uzbek commercial banks using an authoritative list. For each bank record:

- Official name, identifier, official website and official exchange-rate source URL.
- Availability of documented API, public JSON or HTML table; access conditions, terms and permitted reuse.
- Supported currencies, buy/sell fields, rate definition, quote unit/nominal and update timestamps.
- Whether rates are bank-wide or branch-specific, observed update frequency, availability and collection reliability.
- Branch directory source, coordinates, phones, opening hours, weekend/holiday information and service availability where published.
- Proposed collector method, validation tests, rate limits and maintenance risks.

The CBU official JSON endpoint discussed previously is `https://cbu.uz/uz/arkhiv-kursov-valyut/json/`. Verify availability, documentation and terms during source research. Use official bank sources or authorized data feeds rather than depending on QulayKurs for production data. Respect source access restrictions and licensing; do not bypass authentication or anti-bot controls.

### Proposed architecture

```text
Official CBU and bank sources
            |
   Scheduled source adapters
            |
   Normalize / validate / monitor
            |
 PostgreSQL: observations + latest valid quotes
            |
      Shared backend API
       /       |        \
 Mini App   Map/history  Alert evaluator
                             |
                      Telegram bot delivery
```

- Preserve original source timestamp (when provided), retrieval time, last successful check, quote unit, currency, direction and source provenance. Distinguish source time from collection time.
- Normalize rates to UZS per one currency unit using exact decimal arithmetic; preserve original nominal values. Validate positive prices, plausible values and expected bid/ask relationships, with quarantine/review rather than silently correcting suspicious data.
- Use a versioned quote snapshot or consistent read model for all comparisons and notifications. If a public website is later added, it must use the same data, freshness policies and rankings.
- Define source-specific refresh and expiry policies based on observed behavior; stale or missing rates must not win the best-rate ranking. Show a clear last-updated indication and coverage limitations.
- Store historical observations with retention/deduplication policy, monitor adapter failures and anomalous changes, and provide an internal data-quality dashboard or operational alerts.
- Start with a limited set of verified banks rather than claiming comprehensive national coverage immediately. Expand based on evidence.

## 6. Technology and design direction (not yet locked)

The creator already has experience operating a Telegram Mini App (Odat), including Telegram authentication, bot notifications, PostgreSQL, automated deployment and DigitalOcean infrastructure. Reuse proven patterns where sensible, but keep this product independent of Odat and avoid shared customer data or unnecessary production coupling.

Candidate stack: React/TypeScript Mini App, Python/FastAPI backend and ingestion workers, PostgreSQL, Telegram Bot API, MapLibre with a suitable licensed tile/geocoding provider, and automated deployments. Select the stack and hosting after feasibility assessment. No infrastructure, repository, database or bot has been created for this project in this discussion.

Suggested navigation for discussion: `Kurslar`, `Xarita`, `Tarix`, `Bildirishnomalar`; settings accessible from the header or alerts screen. Exact tabs and placement remain unapproved. Uzbek Latin as a proposed default, with Russian and English localization; Uzbek Cyrillic support and full language scope to be decided.

Design principles: fast loading, compact bank comparisons, clear buy/sell direction, readable timestamps, transparent data gaps, Telegram-friendly navigation, responsive layout, accessibility and independently developed brand identity. Avoid copying competitor branding or proprietary assets.

Security baseline: server-side validation of Telegram Mini App init data, protected bot credentials, minimal personal data, per-user authorization for alert rules, secure webhook handling where applicable, durable delivery state and explicit location consent.

## 7. Proposed development sequence

1. **Source research and feasibility:** bank inventory, source URLs, terms, sample normalized data, reliability testing across multiple collection cycles, branch data availability. Establish which banks and currencies can actually be supported.
2. **Core data service:** collectors, validation, latest-quote snapshots, historical storage, freshness and failure monitoring, comparison API and calculator tests.
3. **Mini App:** currency comparison, CBU reference, amount calculator, search, localization and basic map/branch experience. No native mobile app.
4. **Telegram notifications:** onboarding, independent daily/conditional preferences, rule evaluator, deduplication, bot delivery and settings UI. This is a core launch workstream, not an optional premium add-on.
5. **Analytics and polish:** CBU history and commercial-bank history UI as data permits, map accuracy, reliability and user testing. Decide whether cross-currency and gold features fit launch scope.
6. **Pilot and launch:** validate against bank primary sources, test mobile Telegram flows, monitor data quality, gather feedback and expand bank coverage. Consider a public SEO site later only after product scope is agreed.

No schedule, budget, monetization model or launch date is confirmed. Earlier estimates assumed broader scope and must be revised after source validation.

## 8. Acceptance criteria for the core product

- Buy/sell ranking and personalized amounts are correct across supported currencies, fractional amounts and currency nominals; changing input cannot temporarily display an inconsistent result as current.
- CBU reference rates are never ranked as commercial-bank offers.
- All surfaces show consistent quotes for the same filters and snapshot; stale/missing quotes are clearly labeled and excluded from best-rate recommendations.
- Map supports manual city selection, valid branch locations and directions where available, with clear unknown states and no transportation cost feature.
- Daily digest and conditional notifications can be toggled independently; all four preference combinations work.
- Alert threshold direction, boundary equality, recurring/one-time behavior, missing quotes, duplicate jobs, retries, opt-outs and blocked-bot cases are tested.
- Users can manage their own alert rules only; no unwanted daily messages are sent to users who select conditional-only mode.
- Mini App works on common Telegram mobile viewport sizes and handles loading, empty, offline/error and stale-data states.
- Excluded features are absent from navigation, scope and implementation backlog.

## 9. Open decisions for the new conversation

- Brand name, domain and Telegram bot username.
- Final launch currency/bank coverage based on verified data sources.
- Exact data polling cadence and freshness thresholds per source.
- Branch data source, map provider, supported cities and weekend data reliability.
- Whether cross-currency conversion and gold prices/history are included at launch.
- Exact history chart functionality and localization scope.
- Alert types, limits, repeat policies, digest content/time and onboarding defaults.
- Public website/SEO strategy and whether a separate public Telegram channel is useful.
- Hosting, operating budget, business model and development timeline.

## 10. Instructions for the next ChatGPT conversation

Use this document as the current project baseline. Explicit user decisions in Section 2 are authoritative. Do not revert to the broader financial ecosystem proposal from earlier discussions. Clearly separate approved requirements, proposals, verified evidence and unknowns. Do not create a clone of QulayKurs; build an original product that competes on trustworthy data, convenience and personalized Telegram notifications.

Recommended first task: research the feasibility of obtaining official commercial bank exchange rates and branch information across Uzbekistan, produce a source inventory with evidence and identify a practical pilot bank set. Verify current information using primary sources. Do not fabricate APIs, coverage, refresh schedules or access permissions. Then refine the product requirements before writing production code.

### Suggested opening message

> Read the attached project handover MD file and use it as the source of truth for our new currency exchange Telegram Mini App project. Continue from the agreed scope, respecting all exclusions. First, investigate official Uzbek commercial bank exchange-rate and branch data sources, assess automated collection feasibility, and recommend a reliable initial bank coverage plan. Separate confirmed findings from assumptions. Do not implement the application yet.
