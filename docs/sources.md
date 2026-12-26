# Sources

This page records each source that the project considered, with its verdict,
its licence, the page that states the licence and the date of the check. No
source enters the data without a licence recorded here.

The groups are the verdicts:

- Use now: the licence allows redistribution under CC BY 4.0 or CC BY-NC 4.0, or a
  written permission, recorded in [permissions](permissions.md), allows the
  NonCommercial dataset.
- Official feed: checked and not used. Governments publish attributions as
  press releases, not as incident tables, so each item needs a review by a
  person before it is published, and [record 0008](decisions/0008-no-news-pipeline.md)
  drops that review. The table keeps the licence and the date of each check, so
  nobody checks these feeds again.
- Ask first: no licence, or no bulk republication. The source waits for a
  written permission that allows redistribution under CC BY or CC BY-NC. A yes
  moves its row to "Use now", a no to "Link only".
  Answers are in [permissions](permissions.md).
- Link only: the source is linked and never copied, and the row of each source
  gives the reason: the terms, the scope, no data file, ShareAlike terms or a
  refused permission.
- Set aside: checked and not used, with the reason.

Usable means "Use now". A yes in [permissions](permissions.md) moves the row of a
source from "Ask first" to "Use now".

## Use now

| Source | Licence | Licence page | Checked |
| --- | --- | --- | --- |
| European Observatory of Drone Incidents | CC BY 4.0 | https://droneobservatory.eu/en | 24 November 2026 |
| Leiden, Russian Operations Against Europe | CC BY 4.0 | https://doi.org/10.7910/DVN/TQ0FMQ | 24 November 2026 |
| EuRepoC, Global Dataset of Cyber Incidents 1.3.2 | CC BY-NC 4.0 | https://zenodo.org/records/14965395 | 24 November 2026 |
| University of Maryland, Cyber Events Database (live; the source states no licence; the written permission allows non-commercial use only, so the NonCommercial dataset only; the collection method changed in January 2025, and a GDELT network outage in June 2025 left an estimated 40-60 fewer June records than expected; the match rule does not join a row to a EuRepoC row of one incident, and a EuRepoC incident can match several rows of this source, so a curation merge cannot join them all: [record 0004](decisions/0004-deduplication.md)) | Non-commercial use, by written permission of 2 December 2026 | https://github.com/tryph0n/hybrid-tracker/blob/main/docs/permissions.md | 2 December 2026 |
| MISP galaxy, threat-actor cluster (lookup; used under CC0 1.0) | CC0 1.0 or BSD 2-clause | https://github.com/MISP/misp-galaxy/blob/main/LICENSE.md | 24 November 2026 |
| OpenSanctions (context) | CC BY-NC 4.0 | https://www.opensanctions.org/docs/commercial/exemption/ | 24 November 2026 |
| Stanford RFI, GNSS interference (context; daily JSON files at waas-nas.stanford.edu; the GitHub gist only points to a Python package) | CC BY-NC 4.0 | https://rfi.stanford.edu/resources | 24 November 2026 |
| EUvsDisinfo (context; the cases come through the provider's API, with a key given on request; the EEAS notice does not name euvsdisinfo.eu) | Reuse with acknowledgement of the source, under the EEAS legal notice, which follows the EU legal notice (CC BY 4.0, https://european-union.europa.eu/legal-notice_en) | https://www.eeas.europa.eu/eeas/legal-notice_en#1229 | 9 December 2026 |
| GeoNames, populated places `cities500` (reference data for the approximate coordinates) | CC BY 4.0 | https://download.geonames.org/export/dump/readme.txt | 25 November 2026 |

## Official feed

| Source | Licence | Licence page | Checked |
| --- | --- | --- | --- |
| Council of the EU, press releases | Reuse with credit | https://www.consilium.europa.eu/en/about-site/copyright/ | 24 November 2026 |
| US Department of Justice, press releases | Public domain | https://www.justice.gov/legalpolicies | 24 November 2026 |
| NCSC UK, news and threat reports | OGL v3.0 | https://www.ncsc.gov.uk/section/about-this-website/terms-and-conditions | 24 November 2026 |
| CERT-FR, threat and incident reports | Licence Ouverte 2.0 | https://cert.cyber.gouv.fr/mentions-legales | 24 November 2026 |
| NCSC-NL, news | CC0 | https://www.ncsc.nl/copyright | 24 November 2026 |
| CERT-EU, threat intelligence | CC BY 4.0 | https://cert.europa.eu/legal-notice | 24 November 2026 |
| EU Financial Sanctions Files (a lead only: rows name people) | Commission reuse notice | https://data.europa.eu/data/datasets/consolidated-list-of-persons-groups-and-entities-subject-to-eu-financial-sanctions | 24 November 2026 |

Official feeds that are not usable:

- The German federal prosecutor: no feed.
- CISA and OFAC: they blocked the automated checks.
- The Nordic, Baltic, Polish and Czech services: sites not read.

## Ask first

| Source | Licence | Licence page | Checked |
| --- | --- | --- | --- |
| ISD, Authoritarian Interference Tracker | Terms: no bulk republication without written permission | https://interference.isdglobal.org/terms | 24 November 2026 |
| Washington Institute, Iranian External Operations | All rights reserved | https://www.washingtoninstitute.org/about/rights-permissions | 24 November 2026 |
| Freedom House, transnational repression (no data file; database on request) | Non-commercial use with acknowledgement; no redistribution without written permission | https://freedomhouse.org/about-us/content-permissions | 24 November 2026 |
| GPSJam | None stated | https://gpsjam.org/about | 24 November 2026 |
| EBU Eurovision News Spotlight, map of hybrid-war incidents in Europe (no request sent) | No download. The page reserves republication for EBU members; others must contact Spotlight. | https://spotlight.ebu.ch/p/russia-hybrid-war-europe-incidents-map | 27 November 2026 |

## Link only

| Source | Licence | Licence page | Checked |
| --- | --- | --- | --- |
| CFR Cyber Operations Tracker | CC BY-NC-ND 4.0 (no derivatives) | https://www.cfr.org/cyber-operations | 24 November 2026 |
| ACLED, "suspected Russian activity" tag | Institutional account; terms restrict redistribution | page to record | 24 November 2026 |
| UCDP | CC BY 4.0, but armed-conflict deaths are out of scope | https://ucdp.uu.se/downloads/ | 24 November 2026 |
| IISS, CSIS, GLOBSEC, PISM, AP and Guardian maps | Reports and graphics without a data file | page to record | 24 November 2026 |
| Wikipedia: [sabotage operations](https://en.wikipedia.org/wiki/Russian_sabotage_operations_in_Europe), [airspace violations](https://en.wikipedia.org/wiki/Violations_of_non-combatant_airspace_during_the_Russo-Ukrainian_war_(2022%E2%80%93present)), [assassination attempts](https://en.wikipedia.org/wiki/List_of_Russian_assassination_attempts_since_2022) | ShareAlike: never copied | the pages | 24 November 2026 |
| Safeguard Defenders, Chinese overseas police stations | PDF under NonCommercial-ShareAlike | page to record | 24 November 2026 |
| Sahaidachnyi Security Center, Everywhere War tracker (written permission refused on 8 December 2026: [permissions](permissions.md)) | None; prior written permission for any reuse | https://sahasec.org/privacy-policy/ | 24 November 2026 |

## Set aside

- GDELT: free reuse with citation (https://www.gdeltproject.org/about.html#termsofuse,
  checked 24 November 2026), but it finds news, and the project collects no
  news ([record 0008](decisions/0008-no-news-pipeline.md)).
- Hackmageddon and the CyberPeace Institute conflict tracker: no open licence,
  no download.
- The Dyadic Cyber Incident Dataset: ends in 2020, no licence.
- ransomware.live: criminal groups, non-commercial terms.
- The ETDA and Malpedia actor lists: NonCommercial-ShareAlike.
- MITRE ATT&CK groups: fallback for the MISP lookup.
- World Bank, World Development Indicators, Population, total (`SP.POP.TOTL`):
  CC BY 4.0 (https://datacatalog.worldbank.org/search/dataset/0037712/World-Development-Indicators,
  checked 11 December 2026). No longer used since issue #752: the rate per
  million is removed.

## To check

Leads that nobody checked yet:

- Kaggle.
- MERICS, CEIAS, Sinopsis.
- Border-guard statistics on the Belarus border.
- Studies of espionage cases in Europe.
- Any structured list of undersea cable incidents.

```{toctree}
:hidden:

permissions
```
