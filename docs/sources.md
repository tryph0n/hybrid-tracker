# Sources and licences

A source enters the data only when its licence, or a written permission, lets the
project publish it again. This page gives the licence of each source in the data,
then the sources that wait for a permission and those that the project does not use.
"Checked" is the day on which the project read the licence or looked for the data.

## In the data

The key names a source in the [published tables](data-dictionary.md#tables).
GeoNames gives the coordinates of towns and MISP galaxy gives the table
`threat_actors`, so their keys are in no `source` column.

| Source | Key | Dataset | Licence | Checked |
| --- | --- | --- | --- | --- |
| European Observatory of Drone Incidents (EODI) | `eodi` | both | [CC BY 4.0](https://droneobservatory.eu/en) | 24 November 2026 |
| Leiden, Russian Operations Against Europe | `leiden` | both | [CC BY 4.0](https://doi.org/10.7910/DVN/TQ0FMQ) | 24 November 2026 |
| EuRepoC, Global Dataset of Cyber Incidents 1.3.2 | `eurepoc` | NonCommercial | [CC BY-NC 4.0](https://zenodo.org/records/14965395) | 24 November 2026 |
| University of Maryland, Cyber Events Database | `cedb` | NonCommercial | [Non-commercial use, by written permission](permissions.md) | 2 December 2026 |
| Stanford GPS Lab, GNSS interference | `stanford` | NonCommercial | [CC BY-NC 4.0](https://rfi.stanford.edu/resources) | 24 November 2026 |
| EUvsDisinfo, disinformation cases | `euvsdisinfo` | both | [Reuse with credit to the source](https://www.eeas.europa.eu/eeas/legal-notice_en#1229) | 9 December 2026 |
| GeoNames, coordinates of towns | `geonames` | both | [CC BY 4.0](https://download.geonames.org/export/dump/readme.txt) | 25 November 2026 |
| MISP galaxy, names of threat groups | `misp_galaxy` | both | [CC0 1.0](https://github.com/MISP/misp-galaxy/blob/main/LICENSE.md) | 24 November 2026 |

EUvsDisinfo is a project of the European External Action Service (EEAS), so its cases
are used under the legal notice of the EEAS. That notice does not name the site of
EUvsDisinfo. It follows the
[legal notice of the EU](https://european-union.europa.eu/legal-notice_en) (CC BY 4.0).

## Waiting for permission

The project asked these sources for a permission and has no answer yet. It collects
nothing from them. [Permission requests](permissions.md) gives the date of each
request.

| Source | Terms today | Checked |
| --- | --- | --- |
| ISD, Authoritarian Interference Tracker | [No bulk republication without written permission](https://interference.isdglobal.org/terms) | 24 November 2026 |
| Washington Institute, Iranian External Operations | [All rights reserved](https://www.washingtoninstitute.org/about/rights-permissions) | 24 November 2026 |
| Freedom House, transnational repression (no data file; database on request) | [No redistribution without written permission](https://freedomhouse.org/about-us/content-permissions) | 24 November 2026 |
| GPSJam | [None stated](https://gpsjam.org/about) | 24 November 2026 |

A yes moves a source to "In the data", and a no moves it to "Not used".

## Not used

The project takes no data from these sources. An official feed publishes press releases
and reports, not a table of incidents, so a person would have to review each item.
[Decision record 0008](decisions/0008-no-news-pipeline.md) says why the project does no
such review.

| Source | Reason | Licence | Checked |
| --- | --- | --- | --- |
| Council of the EU, press releases | Official feed | [Reuse with credit](https://www.consilium.europa.eu/en/about-site/copyright/) | 24 November 2026 |
| US Department of Justice, press releases | Official feed | [Public domain](https://www.justice.gov/legalpolicies) | 24 November 2026 |
| NCSC UK, news and threat reports | Official feed | [OGL v3.0](https://www.ncsc.gov.uk/section/about-this-website/terms-and-conditions) | 24 November 2026 |
| CERT-FR, threat and incident reports | Official feed | [Licence Ouverte 2.0](https://cert.cyber.gouv.fr/mentions-legales) | 24 November 2026 |
| NCSC-NL, news | Official feed | [CC0](https://www.ncsc.nl/copyright) | 24 November 2026 |
| CERT-EU, threat intelligence | Official feed | [CC BY 4.0](https://cert.europa.eu/legal-notice) | 24 November 2026 |
| EU Financial Sanctions Files | Its rows name people, not incidents | [Commission reuse notice](https://data.europa.eu/data/datasets/consolidated-list-of-persons-groups-and-entities-subject-to-eu-financial-sanctions) | 24 November 2026 |
| German federal prosecutor | Official site with no feed | none recorded | 24 November 2026 |
| CISA and OFAC (United States) | Official sites; they blocked the automated check | none recorded | 24 November 2026 |
| Nordic, Baltic, Polish and Czech services | Official sites, not read | none recorded | not checked |
| Sahaidachnyi Security Center, Everywhere War tracker | Permission refused on 8 December 2026 | [Written permission needed for any reuse](https://sahasec.org/privacy-policy/) | 24 November 2026 |
| EBU Eurovision News Spotlight, map of hybrid-war incidents | No download; no request sent | [Republication for EBU members only](https://spotlight.ebu.ch/p/russia-hybrid-war-europe-incidents-map) | 27 November 2026 |
| CFR Cyber Operations Tracker | The licence allows no changed version | [CC BY-NC-ND 4.0](https://www.cfr.org/cyber-operations) | 24 November 2026 |
| ACLED, events tagged "suspected Russian activity" | Needs the account of an institution | Redistribution restricted | 24 November 2026 |
| UCDP | Counts deaths in armed conflicts, which are out of scope | [CC BY 4.0](https://ucdp.uu.se/downloads/) | 24 November 2026 |
| Maps of IISS, CSIS, GLOBSEC, PISM, AP and the Guardian | Reports and graphics with no data file | none recorded | 24 November 2026 |
| Wikipedia lists: [sabotage operations](https://en.wikipedia.org/wiki/Russian_sabotage_operations_in_Europe), [airspace violations](https://en.wikipedia.org/wiki/Violations_of_non-combatant_airspace_during_the_Russo-Ukrainian_war_(2022%E2%80%93present)), [assassination attempts](https://en.wikipedia.org/wiki/List_of_Russian_assassination_attempts_since_2022) | ShareAlike terms do not fit the licences of the datasets | ShareAlike | 24 November 2026 |
| Safeguard Defenders, Chinese overseas police stations | PDF only, with ShareAlike terms | NonCommercial-ShareAlike | 24 November 2026 |
| Hackmageddon, and the conflict tracker of the CyberPeace Institute | No download | No open licence | 24 November 2026 |
| Dyadic Cyber Incident Dataset | Ends in 2020 | none stated | 24 November 2026 |
| ransomware.live | Criminal groups only | Non-commercial terms | 24 November 2026 |
| GDELT | Finds news, and the project collects no news | [Free reuse with citation](https://www.gdeltproject.org/about.html#termsofuse) | 24 November 2026 |
| OpenSanctions | Nothing in the project uses it | [CC BY-NC 4.0](https://www.opensanctions.org/docs/commercial/exemption/) | 24 November 2026 |
| Actor lists of ETDA and Malpedia | ShareAlike terms do not fit the licences of the datasets | NonCommercial-ShareAlike | 24 November 2026 |
| MITRE ATT&CK groups | MISP galaxy already gives the threat groups | none recorded | 24 November 2026 |
| World Bank, population | The app shows no rate per million people | [CC BY 4.0](https://datacatalog.worldbank.org/search/dataset/0037712/World-Development-Indicators) | 11 December 2026 |
| Kaggle, datasets of incidents | A site that hosts the datasets of others; only the one of DroneLedger fits | Set by each dataset | 28 December 2026 |
| [DroneLedger](https://droneincidents.com/), drone incidents | Not added yet; most of its incidents in Europe are also in EODI | [CC BY 4.0](https://doi.org/10.5281/zenodo.23345422) | 28 December 2026 |
| MERICS, reports and trackers on China | Reports with no table of incidents | [All rights reserved](https://merics.org/en/legal-notice) | 28 December 2026 |
| CEIAS, trackers on China and Taiwan | They record relations and opinions, not incidents | [All rights reserved](https://ceias.eu/trackers/) | 28 December 2026 |
| Sinopsis, articles on China | Articles with no data file | [none stated](https://sinopsis.cz/en/) | 28 December 2026 |
| Border guard of Poland, statistics | Counts people, not incidents | [CC0 1.0](https://dane.gov.pl/pl/dataset/673) | 28 December 2026 |
| Border guard of Lithuania, crossings from Belarus | Counts people, not incidents, with no download | [none stated](https://vsat.lrv.lt/lt/naujienos/neileistu-neteisetu-migrantu-statistika/) | 28 December 2026 |
| Border guard of Latvia, statistics | Only links to yearly totals of Eurostat | [All rights reserved](https://www.rs.gov.lv/lv/statistika) | 28 December 2026 |
| Frontex, detections of illegal border crossings | Monthly counts for each route, not incidents | [Permission needed for any use that is not private](https://www.frontex.europa.eu/legal-disclaimer/) | 28 December 2026 |
| FOI, study of people convicted of espionage in Europe | PDF with totals and no list of cases | [Written permission needed beyond citation](https://www.foi.se/rest-api/report/FOI-R--5866--SE) | 28 December 2026 |
| Leiden, Russia's Low-Level Agents in Europe | Its rows are people, not incidents | [CC BY 4.0](https://doi.org/10.7910/DVN/1X4DHN) | 28 December 2026 |
| RU-Europe Espionage, online spreadsheet | Ends in 2022 and names no author | [none stated](https://docs.google.com/spreadsheets/d/1N9V-bbOO40l2eNbIuhPH18SFfmTAcrouNCNhDO6Cg1Q/edit) | 28 December 2026 |
| Northwestern University, submarine cable incidents: [Sentinel](https://aqualab.cs.northwestern.edu/sentinel-events), [CableIncidentsDB](https://github.com/ashkaranha/SubmarineCablesNU) | No licence; no request sent | none stated | 28 December 2026 |
| SubCableTrack, submarine cable incidents | Two incidents in Europe since 2022, both already in the data | [CC BY 4.0](https://github.com/akramsakib/subcablestrack/blob/main/LICENSE) | 28 December 2026 |
| SubcableIncidents, submarine cable incidents | Three incidents in Europe since 2022, and no licence | [none stated](https://github.com/technoid99/SubcableIncidents) | 28 December 2026 |

```{toctree}
:hidden:

permissions
```
