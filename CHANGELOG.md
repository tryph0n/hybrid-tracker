# Changelog

## [0.2.0] - 2026-12-10

### Changed

- **Breaking:** **[Data 2.0.0](https://github.com/tryph0n/hybrid-tracker/blob/main/cards/versions-open.md#200):** replace the columns of schema 1 with the 20 columns of schema 2 (domain, actors, attribution, countries and others); `actors`, `attribution` and `attributed_by` replace `russia_link` ([`460ad22`](https://github.com/tryph0n/hybrid-tracker/commit/460ad22e149fc7678339d7840b0a9c11f15a99c4))
- **[Data 2.6.0](https://github.com/tryph0n/hybrid-tracker/blob/main/cards/versions-nc.md#260):** add the column `drone_presence` and take `event_status` of the EODI rows from the field `estado`, so that an incident with a ruled-out drone is no longer `dismissed`; the app shows the drone presence in the Events table and on the map hover ([`9171093`](https://github.com/tryph0n/hybrid-tracker/commit/91710938aa3a491fd94db3ae706019bdf29694f5))
- Add a base class for each kind of source (`EventSource`, `ContextSource`) ([`12feba1`](https://github.com/tryph0n/hybrid-tracker/commit/12feba17a12f9b8c5ffb3299504746d7a4f3e3e9))
- Make each module import only the layers below it ([`f9a5de2`](https://github.com/tryph0n/hybrid-tracker/commit/f9a5de22d13e0f7440b000c82f94aa51410291b8))
- Share the download and date helpers of the sources, with one User-Agent text ([`e24b314`](https://github.com/tryph0n/hybrid-tracker/commit/e24b3146b046414ceff74467c6bcb0171d6666b1))
- Group the tracker modules into sub-packages ([`836a0cc`](https://github.com/tryph0n/hybrid-tracker/commit/836a0cc5c643833e253ad4e8387dfd026d6bbce2))
- Show every chart of the Map page one below the other, each with its note under it ([`a3142fd`](https://github.com/tryph0n/hybrid-tracker/commit/a3142fde53b027a58a11a8d877f6ff6e7eb7c085))
- Show the short name of a source before its full name in the Sources filter and the notes, and add a Short name column to the Sources table ([`b88b773`](https://github.com/tryph0n/hybrid-tracker/commit/b88b773731f32d9ac2b86c83f169a5ddabe40e7a))
- Move the page rules of the app into `tracker.views` ([`b793e08`](https://github.com/tryph0n/hybrid-tracker/commit/b793e0876e49049ae22c8a73778b52cb6a91bcdc))
- Require uv 0.13.7 or newer, take the uv of the image from a named stage, and check that the dataset ids and the Python version agree in every file ([`4ffb9d8`](https://github.com/tryph0n/hybrid-tracker/commit/4ffb9d8f0ecb3ef82f130f8b4d1c2da79e7a7d25))
- Check the Stanford server against the system roots only, with no stored copy of an intermediate certificate ([`6446996`](https://github.com/tryph0n/hybrid-tracker/commit/6446996fdee4e71baf2fe2c4faa599ff323f4765))
- Find the repository folders in one module, `tracker.paths` ([`48fe880`](https://github.com/tryph0n/hybrid-tracker/commit/48fe88042d4bfbf61ee21009fe53a834484a8a85))
- Show the chart warnings in full as body text, and move the chart details into blocks that open on a tap ([`1c68992`](https://github.com/tryph0n/hybrid-tracker/commit/1c68992a64610288d8df97ad3ccac3cf77ccfce5))
- Describe the project in the README for a first-time reviewer ([`728c644`](https://github.com/tryph0n/hybrid-tracker/commit/728c644e0c12aaefdeb700944f25120765b010f7))
- Make the dashboard charts readable on desktop and phone ([`ed1a931`](https://github.com/tryph0n/hybrid-tracker/commit/ed1a9318ee1f17dc4c9949b5c00585096e092741))
- Load the dashboard faster on the free host ([`67baf95`](https://github.com/tryph0n/hybrid-tracker/commit/67baf955f0c780d0e9f73a9155ebf5f48ade6157))
- Read and reduce each accepted Stanford month once, not twice, in the stop write of `tracker history` ([`ed158a8`](https://github.com/tryph0n/hybrid-tracker/commit/ed158a8cb0b5119e82d8f2dd65ad1035bd9efee3))
- Start the daily data run from an external scheduler, in place of the GitHub schedule ([`163e1cd`](https://github.com/tryph0n/hybrid-tracker/commit/163e1cdde5ca2bf0af585e29ac2ce8f778f772b0))
- Type the Hugging Face client so that mypy checks its calls ([`daef24c`](https://github.com/tryph0n/hybrid-tracker/commit/daef24c2bdd7d5d296e918bd4baa94f0e1ccff94))
- Move the docs and the Mermaid check to Mermaid 12.4.0, and guard the two pins ([`e95f9a4`](https://github.com/tryph0n/hybrid-tracker/commit/e95f9a4e74a53195da4e20f235f039e83c63db85))
- Draft the changelog with git-cliff in the Common Changelog form, and fail the pipeline when a data version has no entry or a `Data-Version` trailer is wrong ([`8e832fc`](https://github.com/tryph0n/hybrid-tracker/commit/8e832fc0e0dfbc2ca94cd149f5f10cebb403bad6))
- Update huggingface-hub to 2.5.0, plotly to 7.2.0 and rapidfuzz to 3.14.6 ([`f5111c9`](https://github.com/tryph0n/hybrid-tracker/commit/f5111c9416e2a8709664f561c1c203c69ad1e46c))
- Count only the 43 states of the European list of record 0002 in the KPI "Countries", the Countries view and "Most affected countries"; the help of the KPI names the other states ([`dce49de`](https://github.com/tryph0n/hybrid-tracker/commit/dce49de14fff9315e9a1119f6828c41a81366f86))
- Name only the sources that have rows in the published events, in the Sources filter, the Sources section, the credit lines and the link columns ([`ffcd024`](https://github.com/tryph0n/hybrid-tracker/commit/ffcd024b0befbb18c07b0d8416b96e536c1f79f9))
- Leave out of `tracker build` a source with no clean table, with a warning, so that one such source no longer stops the publish of the others ([`8b74043`](https://github.com/tryph0n/hybrid-tracker/commit/8b740430aa30428bdc074239a718f17ab40bbbdf))
- Go on with the other sources when one source fails in `tracker ingest`; the failed source keeps its last clean table ([`319f686`](https://github.com/tryph0n/hybrid-tracker/commit/319f686b9a77b2fb20afad2d9a0dc6587968b17a))
- Show one line per incident, with the value of each source when the sources disagree; the source filter sets the scope, and an incident counts in each domain that one of its sources gives it ([`6316736`](https://github.com/tryph0n/hybrid-tracker/commit/6316736a0b9e3c7865cb380e584f22d41fa09b23))
- Read the published events from the Hugging Face Hub, cached for one hour, at the revision set by `HYBRID_TRACKER_REVISION` (`main` by default), with a snapshot in the image as fallback, and show the dataset, the revision and its date in the footer ([`12518a5`](https://github.com/tryph0n/hybrid-tracker/commit/12518a57f948aec0771e5a063c55a660950b105e))
- Publish the built tables to the two public datasets with the new command `tracker publish`, in place of the mirror job ([`bb05968`](https://github.com/tryph0n/hybrid-tracker/commit/bb059680142345cca389362c97a41840445e17e2))
- Filter the dashboard by domain, category, actor and attribution, and colour each chart by domain, in place of the schema 1 fields ([`45ded3f`](https://github.com/tryph0n/hybrid-tracker/commit/45ded3f253c5a74730e3b60f227eca50faee2e53))
- Map the drone register (EODI) and the Leiden dataset to schema v2 ([`0400a61`](https://github.com/tryph0n/hybrid-tracker/commit/0400a61ee40ba7ffe5f5aba1d38cb458834b4c7b))
- Build an event id from the id that the source gives, or else from a hash of a natural key, so that the Leiden ids no longer move when a version adds or drops a row ([`ee7a30c`](https://github.com/tryph0n/hybrid-tracker/commit/ee7a30c18bbea37b0190dacc3ae9383f3e9ea382))

### Added

- **[Data 2.10.0](https://github.com/tryph0n/hybrid-tracker/blob/main/cards/versions-nc.md#2100):** add the context table `disinformation_cases` from EUvsDisinfo to both datasets (reuse authorised with acknowledgement of the source): one row per case of disinformation since 2022, and no event ([`2ff376f`](https://github.com/tryph0n/hybrid-tracker/commit/2ff376ffdf800044d4ab6328801670b625a29b92))
- **[Data 2.9.0](https://github.com/tryph0n/hybrid-tracker/blob/main/cards/versions-nc.md#290):** add the Cyber Events Database to the NonCommercial dataset: the European events since 2022 of this database of the University of Maryland, under a written permission for non-commercial use, refreshed each month ([`094f8d6`](https://github.com/tryph0n/hybrid-tracker/commit/094f8d60287e9c9276f73ef6a4b58f51aa8be9e6))
- **[Data 2.8.0](https://github.com/tryph0n/hybrid-tracker/blob/main/cards/versions-nc.md#280):** add the EuRepoC cyber incidents (CC BY-NC 4.0) to the NonCommercial dataset, with their attribution, and the value `region` of `geo_precision` for a row that names no country ([`d32a66c`](https://github.com/tryph0n/hybrid-tracker/commit/d32a66c52da0a2dacf426b4e1058686947882f03))
- **[Data 2.7.0](https://github.com/tryph0n/hybrid-tracker/blob/main/cards/versions-nc.md#270):** add the table `gnss_interference` (NonCommercial dataset only): the GNSS interference of Stanford GPS Lab (CC BY-NC 4.0) in month files, with no event ([`6b9fff8`](https://github.com/tryph0n/hybrid-tracker/commit/6b9fff8e4dba40da8e0e574c6019d421aa74ff8e))
- **[Data 2.5.0](https://github.com/tryph0n/hybrid-tracker/blob/main/cards/versions-nc.md#250):** add the column `cause` to the table `quality`: `tracker quality` reports the problems of each source without failing the run ([`0963df1`](https://github.com/tryph0n/hybrid-tracker/commit/0963df19b216615ac1418e01b64d10129374a5f1))
- **[Data 2.4.0](https://github.com/tryph0n/hybrid-tracker/blob/main/cards/versions-nc.md#240):** add the columns `downloaded_at` and `updated_by_source` to the table `quality`: the time of the newest accepted download and the date of the last change that the source gives ([`fe46a6a`](https://github.com/tryph0n/hybrid-tracker/commit/fe46a6a8dacdd1bc5e58df803b2aa1ad40e59294))
- **[Data 2.3.0](https://github.com/tryph0n/hybrid-tracker/blob/main/cards/versions-nc.md#230):** add the table `threat_actors` to the open dataset: the threat groups of the MISP galaxy at a pinned commit, with a country from `curation/actors.csv` for two groups ([`06f74fa`](https://github.com/tryph0n/hybrid-tracker/commit/06f74fa2a54d59a362e05db692b2238bff655ca7))
- **[Data 2.2.0](https://github.com/tryph0n/hybrid-tracker/blob/main/cards/versions-nc.md#220):** add the columns `cluster_id`, `n_sources` and `is_canonical`, which group the rows of one incident (record 0004), with the curation files `curation/merges.csv` and `curation/splits.csv` and RapidFuzz as a new dependency; the dashboard counts incidents, not rows ([`a50f7e5`](https://github.com/tryph0n/hybrid-tracker/commit/a50f7e5b91a64a27ceeb734d3c513f040d42e3be))
- **[Data 2.1.0](https://github.com/tryph0n/hybrid-tracker/blob/main/cards/versions-nc.md#210):** add the value `year` for `date_precision`, for the Leiden event with no month in the source ([`ad31eb3`](https://github.com/tryph0n/hybrid-tracker/commit/ad31eb303c029cc944769046738acc9dcb569150))
- Explain the summary tiles in a block that opens on a tap ([`c49d3e0`](https://github.com/tryph0n/hybrid-tracker/commit/c49d3e0557c5f256ef12dbcdd4150d55cd748314))
- Explain the source gaps that a reader can misread: the blank cells of a context source and the stop date of a frozen source on the timeline; the timeline now leaves out of its bars an incident dated to the year only, or to the month only with weekly bins, and counts it in the note ([`a7a8f21`](https://github.com/tryph0n/hybrid-tracker/commit/a7a8f214c54add8d6b5d4ac7e54d23266d5c5a68))
- Add the high-level design of the system, in English and French ([`94c91d7`](https://github.com/tryph0n/hybrid-tracker/commit/94c91d73c25c0f1b1648df1177b3a5a4a26a59b7))
- Add the Stanford history run, which fetches the days since 1 January 2022 that the raw store does not hold ([`697af3a`](https://github.com/tryph0n/hybrid-tracker/commit/697af3a1c9465f2dea9ab9f5c7fcb1d4b47a9dd9))
- Add the command `tracker alerts`, which keeps one open alert issue for each source with a cause ([`9a376db`](https://github.com/tryph0n/hybrid-tracker/commit/9a376dbe3b6f48d138c5e870af450c719f24b920))
- Show the incidents with a country and no point as bars under the map: one bar for each state of the European list, stacked by domain, with a grid of the counts under the bars ([`47019ad`](https://github.com/tryph0n/hybrid-tracker/commit/47019ada3c9ea3986ff3c1825e0ffaa49fb17093))
- Say first how many incidents are on the map and which are not, and list the incidents with no country and no point ([`9e893a8`](https://github.com/tryph0n/hybrid-tracker/commit/9e893a86b518a22dfa9c453ba1bb047c568b9fb8))
- Show the download time and the source date of each source in the Sources section ("Downloaded" and "Updated by source") ([`0aef3cc`](https://github.com/tryph0n/hybrid-tracker/commit/0aef3cce7d9c993bce5b1be2c76f2e2ed2ed4f36))
- Record for each clean table the payloads that made it, the row count, the code commit and the source date, and name the code commit and the workflow run in each publish commit ([`ae378fb`](https://github.com/tryph0n/hybrid-tracker/commit/ae378fba776bab6a84b6b4b37e52467884c30c34))
- Add the source register and the permissions page to the docs ([`b084675`](https://github.com/tryph0n/hybrid-tracker/commit/b0846759fb70d79ce0c640fcfbee1546b8bcbac1))
- Add approximate coordinates from GeoNames place names, with `geo_precision` `place` ([`8709374`](https://github.com/tryph0n/hybrid-tracker/commit/8709374a7ecdaab884773118cac5e126a7bedb94))
- Add `tracker quality` to write the quality table and the run summary ([`d20ee40`](https://github.com/tryph0n/hybrid-tracker/commit/d20ee404f804afbddbc4c18d7ca41c933962d044))
- Add `tracker build` to write the published tables of the open and NonCommercial families with DuckDB ([`9b7b5ca`](https://github.com/tryph0n/hybrid-tracker/commit/9b7b5caf4bea859042a7ecb71220ccbd82cd2af3))
- Add `tracker rebuild` to write the clean tables from the raw store with no new download ([`c9896b1`](https://github.com/tryph0n/hybrid-tracker/commit/c9896b174656f452278d5941f070d71b0b3d5654))
- Add the `tracker` command, and split each adapter into an extract step that downloads and a normalise step that uses no network ([`b2b79e4`](https://github.com/tryph0n/hybrid-tracker/commit/b2b79e419d71e612f25174548341a24ce0ce0553))
- Add the raw store, which keeps each source payload as fetched, in a local folder or a private Hugging Face dataset ([`e994c11`](https://github.com/tryph0n/hybrid-tracker/commit/e994c11c06530e35cfb8e82c13374dc53d3271ca))
- Note under the Period filter that month-precision dates can fall outside a period ([`bc535cf`](https://github.com/tryph0n/hybrid-tracker/commit/bc535cfb494bb3de86939fa4c60b64b12e275771))
- Tag each data version on the Hugging Face dataset as `v<version>`, and describe schema v2 in the dataset card, with the mapping from 1.0.0 and how to read the tag `v1.0.0` ([`8f15e2b`](https://github.com/tryph0n/hybrid-tracker/commit/8f15e2b13945ccb25a9562c63a3448f71fdee437))

### Removed

- Remove the data files from git (`data/events/`), make `tracker ingest` write only to the raw store, and remove the command `tracker ingest check`: the two public datasets hold the data, and the daily run no longer commits to `main` ([`0a21489`](https://github.com/tryph0n/hybrid-tracker/commit/0a21489b82dca4a80f105eddf17bd684d20dc3fc))

### Fixed

- Read a country label by its name only, not as a code, with a function that the sources share ([`3cd075f`](https://github.com/tryph0n/hybrid-tracker/commit/3cd075f8640a656b351e186265b37925570bb9cf))
- Name Kosovo "Kosovo", not "XK", in the bars, the Countries filter and the other labels ([`cb0fff1`](https://github.com/tryph0n/hybrid-tracker/commit/cb0fff15e2ef0e8ee0c5cb725d9257d5e21295d4))
- Show the error message of `gh` when a call of the alerts fails ([`c6463a2`](https://github.com/tryph0n/hybrid-tracker/commit/c6463a272f154edd5b1340195a7a30e9110a976d))
- Describe in the help of `tracker ingest` and `tracker quality` what the commands do ([`9c1e52f`](https://github.com/tryph0n/hybrid-tracker/commit/9c1e52fbd24ebaee33773211d7a78c3120d6cb5e))
- Correct the source alerts: a source error fails `tracker ingest` only when that source is named alone, a failed download of a live source alone opens no alert issue, and a source keeps only one open alert issue ([`efba282`](https://github.com/tryph0n/hybrid-tracker/commit/efba282e79a5ec80628e7b1343b0b7598b79d2f2))
- Finish the Stanford history run: leave out of `gnss_interference` the source rows with no aircraft, in place of a stop, and on a stop write the month files of the stored days and the run summary, so that a rerun goes on from the stored days ([`8a3e97a`](https://github.com/tryph0n/hybrid-tracker/commit/8a3e97a316a29d20ebfae4b544e2a1230426f851))
- Write the tables of a licence family that no built source feeds ([`12a8659`](https://github.com/tryph0n/hybrid-tracker/commit/12a86592bfdf5341ac2bfeeae8210b205cc9deb7))
- Print a known error of a `tracker` command as its message, with no traceback ([`3f17107`](https://github.com/tryph0n/hybrid-tracker/commit/3f171075c0b970a615ada24d2b766784c365d27a))
- Ingest the static sources that the raw store does not hold before the build, with the new option `--if-missing` ([`d73da27`](https://github.com/tryph0n/hybrid-tracker/commit/d73da27dc9d9da8dedcbe68375935a523f134843))
- Select the categories again when the domain selection changes, and say which sources give coordinates ([`947116e`](https://github.com/tryph0n/hybrid-tracker/commit/947116ee4eeeb5dd800273d135667acc043d7609))
- Show an empty attribution as empty on the map hover, not "None stated", and name the level none "No attribution in the source" ([`644f849`](https://github.com/tryph0n/hybrid-tracker/commit/644f849d7a5abca3476c763020822369dba898bb))
- Cut the period filter at the UTC day ([`fe7bd24`](https://github.com/tryph0n/hybrid-tracker/commit/fe7bd24ef56aae8caac9bac1ca8acfdacaa7a317))
- Read only the empty cells of the EODI CSV as missing, so that the country code "NA" (Namibia) keeps its country ([`77b0f5f`](https://github.com/tryph0n/hybrid-tracker/commit/77b0f5f4c147f11bf5274da88279e96916e276ab))

[0.2.0]: https://github.com/tryph0n/hybrid-tracker/releases/tag/v0.2.0

## [0.1.0] - 2026-11-25

First tagged version. It describes the state of the project at that date.

### Added

- Open data on events of the hybrid war against Europe since 2022, stored as
  one CSV file per source in `data/events/`, with a shared schema.
- Ingest of the live source EODI and of the static source Leiden, with
  validation and a guard against a large loss of events.
- A Streamlit dashboard over the stored data.
- A daily pipeline that refreshes the live sources, checks the data and the
  docs, and publishes a Docker image.
- Deploy to Render, with a check that the live app serves the new image, and a
  mirror of the data to a public Hugging Face dataset.
- Alerts: an issue on a failed run and a heartbeat ping on a successful run.
- Documentation on Read the Docs, with a maintainer guide.

[0.1.0]: https://github.com/tryph0n/hybrid-tracker/releases/tag/v0.1.0
