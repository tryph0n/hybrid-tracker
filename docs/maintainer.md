# Maintainer guide

This page is for the person who runs the project. For the data and the
dashboard, see the [home page](index.md).

## Set up

Install [uv](https://docs.astral.sh/uv/). The project is a package
(`pyproject.toml`) with a
lockfile (`uv.lock`). One command installs the package, the runtime
dependencies and the `dev` and `pipeline` groups (the packages of the data
run), with the versions of the lockfile, in a virtual environment on Python
3.13:

```bash
uv sync --locked
```

The Docs job and Read the Docs also use the `docs` group. For the docs build,
run `uv sync --locked --group docs`. Run every command below with `uv run`
(for example `uv run pytest`). No environment variable is needed.

The Mermaid check of the docs (see "Run the checks") also needs Node.js
(version 22.13 or later) and npm.

One more command installs the Git hooks. They run Ruff (check with `--fix`,
then format) and file checks before each commit, with the same Ruff version as
the lockfile:

```bash
uv run pre-commit install
```

Run all hooks on every file with `uv run pre-commit run --all-files`. The Ruff
hooks run the Ruff of the project environment, so the Ruff version is only in
`uv.lock`. They need uv on the `PATH`.

## Layout

- `src/tracker/` is the package. It holds the sources, the schema and the
  ingest. It does not import Streamlit.
- `src/streamlit_app.py` is the entry point and the frame of every page. It is
  a script, not part of the package. On each rerun it loads the cached data,
  calls `st.navigation` with `position="top"`, draws the shared filters of the
  sidebar (disabled, with a caption, on the pages that `NO_FILTER_PAGES` in
  `navigation.py` lists: Data and method, Credits and About; the entry point
  gives `navigation.uses_filters(view.page)` to `sidebar.render`, which does
  not import `navigation`, because that module imports every page), writes
  them to the view state, runs the page that the visitor chose and then draws
  the common footer (`src/app/footer.py`). The language switch,
  the page and the footer draw inside one column, centred and at most 1440 px
  wide (`st.container(horizontal_alignment="center")` around
  `container(width=CONTENT_WIDTH, key="page")`, 1440 px, set in `src/tracker/display/design.py`),
  so that a wide screen does not stretch the content. The column is the one
  child of the main area, so a test reads the elements of a page from
  `page_column(at)` and not from `at.main.children`. The top menu and the
  sidebar are outside the column. A new page gets the column and the footer
  with no extra work, so no page draws its own. The footer starts with
  the one divider of the site, then a row of six links with their icons (Data
  and method, Credits, About, Report an error, Source code, Documentation) and
  the data line: the revision of the data and its date (or the notice of a
  failed read, as a paragraph), the refresh line, the version of the app and the
  licences. The links to pages carry no query parameter, so the filters of the
  session stay. The Overview leaves out the refresh line, because it shows it
  under its figures. The menu has six entries: Overview, Geography, Countries
  affected, Actors, Incidents and Data and method. Credits and About are pages with
  `visibility="hidden"`: they are not in the menu, the footer and the Data and
  method page link to them, and they open from their address. After
  `st.navigation` returns the page, the entry point calls `st.set_page_config` a
  second time with the document title (`navigation.document_title`): the page
  title, then " - " and the site name (`texts.SITE_NAME`), and the site name
  alone on the Overview, whose heading is the site name. The site name is a
  plain string, not a catalogue entry: it is a proper name and stays English on
  a French page. `[client] showErrorDetails = "type"` in `.streamlit/config.toml` makes a
  visitor see the type of an error of a page and not its message or its stack.
  The menu of pages is in the top header on a wide screen (checked at 1400 px),
  and the sidebar holds the filters only. On a narrow screen (checked at 390 px,
  Streamlit 1.68) Streamlit does not draw the menu in the header. The header
  shows only the button that opens the sidebar, and the menu of pages is at the
  top of the sidebar, which the button of the header opens. The app keeps this
  behaviour and draws no menu of its own. The entry point also draws the logo
  (`st.logo`, `src/static/logo.svg`: the name of the site on two lines, as
  letter paths of the font of the app in one colour, made by
  `scripts/make_logo.py`) and gives `st.set_page_config` the favicon
  `src/static/favicon.svg`. Streamlit shows the logo at the top of the sidebar
  and, with the sidebar closed, in the header. The header shows the favicon
  (`icon_image` of `st.logo`) and not the wordmark, because the wordmark folded
  one entry of the menu into a "more" item at 960 px. Both files are made for
  this project and have an entry in `src/static/NOTICE.txt`.
- `src/app/` holds the modules of the front end. The pages are listed in
  `navigation.py`, one `st.Page` each, and a page has one module
  `page_<name>.py` that only connects widgets to functions of the core. Today
  there are eight pages, six of them in the menu. Overview (`page_overview.py`)
  runs the section module `overview.py`. The Overview sums up the other pages
  and links to the Geography, Incidents, Countries affected and Actors pages:
  under the title and the intro come the four headline figures (one row of
  tiles, `blocks.tile_row`: a grid of at most four columns, none narrower than
  190 px, each tile a bordered cell that holds one container with no border,
  as high as the cell, that spreads its elements, so the tiles get one width and
  one height, the figure sits at the top and its link at the bottom, and the
  row wraps one column at a time on a narrow screen): Incidents (the
  total of the view, with a thousands separator), Last 30 days, Countries
  affected and Officially attributed. Each figure has one link, full width, at
  the bottom of its tile, in its frame: Incidents has "All incidents"
  and Countries affected "Rank countries", two `st.page_link` that carry the
  filters of the view (`blocks.list_all_link` with `where=all`, and
  `blocks.rank_countries_link`); Last 30 days has the page link "Last 30 days"
  and Officially attributed the page link "By an authority"
  (`overview.last_30_link` and `overview.official_link`, which call
  `blocks.filter_link`): a link that changes a filter carries a one-time
  token, so a plain click sets the filters (see "Every view has a shareable
  link"). The first sets the Period to the last
  30 days and the
  Sources to `Shown.no_delay_sources`, the selected sources that publish with
  no delay, which are the sources of the figure (the figure and its change are
  counted on the rows of these sources alone, each incident dated by its first
  row among them, as the Incidents page dates it with this Sources filter; the
  Countries affected page shares the count); the second sets the Attribution to
  `official` only. Each of these links opens as many incidents as its figure
  counts, so a figure of 0 has no link; the page links are always drawn. A link
  label names its list, and one list has one label on every page; the icon
  `:material/list:` marks a list of incidents and `:material/leaderboard:` the
  Countries affected page. Under them come the note on the last 30
  days when it shows and the refresh line. The help of a tile is only in its
  "?" (the `help` of `st.metric`): every tile of every row has one. The helps of
  the four figures come from `texts.tile_helps`, and the helps of the place
  tiles from `texts.place_help`, the same on the Overview and on Geography.
  The Overview has no link to the Data and method page: the page stays in the
  menu. Then come the block "Place given by the sources" (its heading, one tile
  for each part of the split that has incidents: at a place, in a country only,
  with no country, and no tile "All incidents", because the figure Incidents is
  the total; then the link "See them on the map (Geography)"), the table of the
  five latest incidents (Date, What, Country and Domain: What comes second so that
  the start of each title shows on a narrow screen) and the timeline. Under the
  table of the latest incidents the link "All incidents" opens the
  Incidents page with the filters of the view in its query, `where=all` and `lang`
  only when the address holds it (`blocks.view_params`), because the table is a
  preview and the Incidents page lists every incident. The Overview draws no map: a map stays only if it adds
  a synthesis. After the timeline come the card "Incidents per domain"
  (`blocks.domain_mix_card`, the card of the Countries affected page too),
  with a note after the chart on the Overview only (`texts.domain_note_text`):
  the sources of cyber, and the domains that only frozen snapshots record, with
  the end of their last source. The filters except the period decide what it
  names; all the published rows decide what a source records and where it ends
  (`views.domain_note`), and
  two blocks side by side, which stack on a narrow screen. "Countries affected"
  (left) lists the five first countries of the ranking of the Countries
  affected page (`countries.top_countries`, which calls `country_ranking`),
  with a bar for the incidents and the link "Rank countries".
  "States named by the sources" (right) lists the first five entries of the Actors
  page, with a bar for the incidents, and the link "See all states named". The
  states (`actors.top_states`, from `state_panels`) have the count
  of each level (Official, Assessed, Claimed) and the column "Origin of the group
  only" (`actors.origin_only_counts`: the incidents in which every row that names
  the state holds the words `ORIGIN_NOTE` in `attributed_by`). The row "No state
  named" (`actors.with_no_state_row`) is at the place of its expander on the
  Actors page (`actors.no_state_place`); its level cells and its origin cell are
  empty, not 0, because no state is named. It is not in the table when its place
  is after the fifth row, and with no state named it is the one row. The Actors
  page draws the same table with no limit under its own heading
  (`blocks.states_table`, called by both pages). The State column is pinned with a
  medium width. The bars run from 0 to the incidents of the selection, in the ink
  colour of the theme. The block of countries with no row draws its heading with
  no count, its reason (`texts.no_country_note`) and no table; the block of states
  always has a row.
  Countries affected (`page_countries.py`, address path `countries`) draws the
  ranking of the 43 states first, then the figures of one country (Incidents,
  Last 30 days, Officially attributed: one row of `blocks.tile_row`) under the
  heading "One country" (an h2, like "Ranking of the states"; the timeline,
  "Domains" and "Latest incidents" of the country are h3). A caption under the
  title says what a country on the page means: the country where a source
  places the incident, or the country of its target. The selector is the address
  parameter `country` (read once into the session, written back on each run; a country that the
  user picked or that the address named is kept under `country_chosen` and
  outlasts a visit to another page, the default is not kept; "Reset filters"
  deletes the choice);
  the panels use the shared filters with the Countries filter replaced by the
  chosen state, and the ranking (`tracker/display/countries.py`) uses them
  without it. The ranking is in the order of the count (most incidents first, then by
  name; states with the same count share a rank), with no sort control: a click
  on a header sorts the rows in the browser, and the rank stays that of the
  count. The column Main domain (`main_domains`) gives the domain with the most
  incidents of the state and its number; domains that share the highest number are all
  named, in the order of the legends. Its counts come from
  `count_by_country_domain`, kept in `Shown.by_country_domain` for each filter
  state; the chart "Incidents per country affected" of the Actors page reads the
  same function. The selector keeps the order of the count.
  The columns Rank and Country are pinned, with no width: Streamlit drops the
  pins when they take more than 60 % of the width of the table. The column
  Incidents is a progress column in the text colour of the theme (`Theme.ink`),
  from 0 to the largest count (1 when no state has a count above 0, because an
  end equal to the start gives an error cell in each row); its format is `%,d`
  (the count sentences of the site write a number with a comma, and `localized`
  follows the language of the browser). The
  table keeps its default height and its own scroll. Under "Latest incidents" the
  page link "All incidents" (`page_countries.incidents_link`, which calls
  `blocks.filter_link`) sets the Countries filter to that country alone and
  opens the Incidents page with the filters of the view and `where=all`; a country
  with no incident has no link. It is the link of the tile Incidents, which
  opens the same list. The tiles Last 30 days ("Last 30 days") and Officially
  attributed ("By an authority") have the links of the Overview figures
  (`overview.last_30_link`, `overview.official_link`) with the Countries filter
  on the country, and a tile of 0 has no link. The change of the figure Last 30
  days has the caption "vs. prior 30 days" under it on both pages. The Actors
  links to the incidents with no attribution and to the incidents of each state
  also use `blocks.filter_link`.
  Under the title of the Overview, Geography, Countries affected, Actors and
  Incidents (`blocks.page_lines`) a caption says "No filter: all incidents" when no
  filter is on, else "Filters on: N of M incidents" (N: the incidents that the
  page counts with the filters of the sidebar and, on Incidents, its search and
  place; the country menu of Countries affected does not change it. M: the
  same count with no filter). "No filter" is the state of the button "Reset
  filters" when it is disabled (`sidebar.is_unfiltered`, kept in
  `ViewState.unfiltered`), so the line and the button agree. When a filter is on
  (the same state, so also when only a control of Incidents or Countries affected is
  on), a tertiary button "Reset filters" sits next to the line in one horizontal
  container (`blocks.show_reset_button`, key `line_reset_filters`): it runs the
  callback of the sidebar button (`page_controls.reset_filters`), so the two cannot
  differ, and it is the only reset control when the sidebar is closed on a phone.
  It is drawn once in each run, outside the slot that Incidents redraws. A second caption
  "Data of YYYY-MM-DD" (UTC date of the revision) follows on every page but
  the Overview, whose footer gives it as `YYYY-MM-DD` in its data line; it is left
  out when the revision has no date.
  Data and method
  (`page_data.py`, address path `data`) draws the Sources section: the table of
  the sources, the notes on the context sources and the link to Credits, and
  under "Published datasets" the two datasets, each with its link to the Hub
  (`datasets.dataset_link`, from `DATASETS` and `dataset_url`) and its licence
  (CC BY 4.0 for the open dataset, CC BY-NC 4.0 for the NonCommercial one). Under
  the caption, a list of links opens each section: the table `SECTIONS` holds the
  fixed anchor of each (the slug of the English heading, which the French page
  keeps), and `blocks.chart_card` takes an optional `anchor` for the section that
  is a card. The section "What each source records" (`source_records.py`, after
  "Period covered by each source") is a table with one row for each event source of
  the Sources table, in its order, with its From and To texts and one column for
  each domain of `DOMAINS`. A cell counts the published rows of the source in the
  domain (`views.source_domain_counts`), and a cell with no row is blank. A context
  source has no row. Each number column of the page has the format of
  `formats.count_format()`, which follows the language of the page (the code gives
  another format in French). The freshness section ends with the link "Open source
  alerts" (`st.link_button`, drawn by `alerts_link`, also when the quality table
  is missing) to the open issues with the label `source-alert`, whose address
  and label are `SOURCE_ALERTS_URL` and `SOURCE_ALERT_LABEL` in
  `tracker/sources/__init__.py`, which the alert job reads too; the "Short name"
  column of the Sources table and of the freshness table is pinned (`pinned=True`,
  with no width: Streamlit drops the pins when they take more than 60 % of the
  width of the table), so the short name stays in view when a table scrolls
  sideways; the Sources table shows the texts of `span_texts` under the names From
  and To (the table has the columns `From text` and `To text`; `sources_section` drops the
  dates `From` and `To` and renames them), and the coverage chart reads the dates `From` and `To`; every
  figure of the page is about the whole published data and ignores the filters.
  Geography (`page_map.py`, address path `map`) draws the sections of
  `where.py` (the Where section and the countries section); under its split
  line, `blocks.count_tiles` draws one tile of the tile row for each part of
  the split, in the order of the split line and of the filter by place: all, at
  a place, in a country only, with no country (labelled "at sea only" when
  every incident with no country is at sea). A tile shows the count, the label
  and one link that has the label of its tile ("All incidents", "At a place",
  "In a country only", "With no country" or "At sea only";
  `blocks.where_parts`, which also gives the help of the tile, from
  `texts.place_help`) and opens the Incidents page with the
  filters of the view, `lang` when the address holds it, and `where` set to
  `all`, `located`, `country` or `none`. A part with no incident has no tile, and the Overview
  draws the same tiles without the tile "All incidents" (its figure Incidents is
  the total), under the heading "Place given by the sources". The tiles set no
  colour and no CSS, and wrap onto more rows on a narrow screen. Incidents
  (`page_incidents.py`) draws the search box, the filter by
  place, the table of incidents (one line chosen shows the panel
  `incident_panel` gives: the rows of its cluster, with the words of the table
  for the coded fields, the countries and the actors, and the short name of the
  source; the expander "All fields" holds the stored values of the 24 published
  columns, one column for each source) and the two CSV downloads;
  an information box with the hint to choose a line stands right above the
  table and stays when a line is chosen, and is not drawn when no line matches.
  A new choice (a first line, or another line) moves the page so that the heading
  "Detail of the incident" is in view under the top bar of Streamlit:
  `page_incidents.scroll_html` builds a script that the page sends in an `st.iframe`
  only on the run of that choice. A later run with the same line, and a cleared
  choice, leave the page where it is. The detail stays under the table, in a keyed
  container (`incidents_detail`), and no popup opens.
  The two download buttons (CC BY first) stand in one horizontal container, and
  the credits of each file follow under the row, "Credits of the CC BY file:"
  then "Credits of the CC BY-NC file:"; the search text is in the
  address as `search`, and the match is `search_incidents` in
  `tracker/display/views.py`. The filter by place (`st.segmented_control`, four
  choices: all, at a place, in a country only, with no country, which reads
  "at sea only" when every incident with no country is at sea, as the tiles say
  it: `texts.where_label`) is in the
  address as `where`, with the codes `all`, `located`, `country` and `none`,
  which are the same in every language; the page writes it on each run, "all"
  included, and an unknown value opens "all". The code of each line is
  `where_part` in `tracker/display/views.py`, which `where_split` counts, so
  that the filter and the split line cannot differ. The Incidents table shows
  six columns in this order: Date, Country, What, Status, Attribution and
  Attributed by. Date is pinned. Date and End date are texts at the precision
  of the row (`date_text` in `tracker/display/views.py`: `YYYY-MM-DD`, `YYYY-MM`,
  `YYYY`, or the day followed by `~` for `approximate`), so a click on the header
  sorts them by their text, which keeps the date order; the lines keep the dates
  for the order, the filters and the counts. Each date column has the same
  `help`, which says what the mark means (`approximate_help`). Place shows after
  Country when the place choice
  is not "All". The other columns (End date, Domain, Category, Drone presence,
  Actors and the links) are hidden with `column_order`: the data of the table
  keeps them and its column menu lists them. The search and the place stay after a
  switch to another page and back: Streamlit deletes the value of a widget that
  a run does not draw, so the page keeps both under keys of the session that no
  widget owns. A box and a filter with no value take the address when it holds
  `where` or `search`, else the values of the last visit. "Reset filters" sets
  the search and the place back to an empty search and "all". A link from another
  page to the Incidents page carries `where`, so that it opens the list that its
  tile counts.
  Overview, Geography, Actors and Incidents draw one message when the filters leave
  no incident (`blocks.shown_or_message`) and then return.
  No page ends the run (no `st.stop`): the entry
  point draws the footer after `page.run()`, and a page that ends the run
  would leave the footer out. A page that has nothing more to draw returns.
  Credits (`page_credits.py`) draws one entry for each
  listed source and each reference dataset, from the plain function `credits_of`
  in `tracker/display/credits.py`. About (`page_about.py`) names the maintainer,
  the licences and how to contribute. These three text pages (with
  `data_limits.py`, which Data and method draws) pass `width=TEXT_WIDTH`
  (680 px, from `app/blocks.py`) on each `st.markdown` and `st.caption` call,
  as an argument and not by a swap of `st.markdown` for a whole page, because
  the `st` module is shared by every session. Reason: a line of 680 px comes
  closer to the 80 characters of WCAG 2.2 1.4.8 than the 940 px of the
  default. Tables, the coverage chart, expanders and links keep the full
  width; `test_each_text_call_of_the_three_text_pages_has_the_one_text_width`
  fails for a call with no width. A new page adds its module and one
  `st.Page` in `navigation.py`, and is added to `NO_FILTER_PAGES` there when it
  uses none of the filters; its `url_path` is unique, has no `/` and is the
  same in every language. Known limit: the addresses `map`, `countries` and
  `data` do not follow the menu labels (Geography, Countries affected, Data and
  method), and `/overview` finds no page, because the Overview is the default
  page and Streamlit serves it at the root whatever its `url_path`. They stay:
  a changed address breaks the links that readers saved or shared (W3C, "Cool
  URIs don't change", https://www.w3.org/Provider/Style/URI). To link to a page, take its `Page` with
  `navigation.page_of(loaded, url_path)` and give it to `st.page_link` or
  `st.switch_page`: Streamlit accepts only a `Page` for a page built from a
  function. `navigation.pages` passes `partial(page_of, loaded)` to a page that
  links to another one (see `page_map.render`). To test a page, open it
  with `open_page(at, url_path)` in `tests/test_app.py`: `AppTest.switch_page`
  takes only a page file, so the helper sets the private `_page_hash` and clears
  the query parameters first, as a browser does.
- `src/app/state.py` holds the view state, one `ViewState` object in the
  session: the page, the filters, the countries and the language. The entry
  point and the pages read and write it. The widgets keep their own values under
  their `key`, as Streamlit needs. A keyed widget whose text can change in a
  session goes through `src/app/option_labels.py`: `option_labels.selectbox`
  and `option_labels.multiselect` take the arguments of the Streamlit widget.
  The text of a value changes with the language (a switch, or a change of
  `lang` in the address with browser back) and with a count in the text, as in
  the selector of the Countries affected page. Reason: Streamlit 1.68.0 carries
  the value of `st.selectbox`, `st.multiselect`, `st.radio` and
  `st.select_slider` as its text, and sends it again only on a reset or a write
  of the session state. After a change of the text, the browser goes on to send
  the old text, and the next run drops the value (Streamlit issue 17175, draft
  fix 17232, in no release). The module writes the value of the session again
  when only its text changed, so that Streamlit sends the new text. It has
  functions for the first two widgets, the only ones that the app uses: a later
  `st.radio` or `st.select_slider` needs the same step. A widget with `index=`
  or `default=` that goes through the module makes Streamlit 1.68.0 log once
  for each process that the widget was "created with a default value but also
  had its value set via the Session State API": a log line only. Remove the
  module when a Streamlit release fixes the issue. `cache.py` holds every
  cached function, so that each page reads the same cached data, tables and
  figures. `sidebar.py` draws the filters and `blocks.py` holds the note and
  detail blocks that the chart sections share.
- Every view has a shareable link. The sidebar filters start from the address
  and write back to it (`start_from_link` and `show_in_address` in
  `sidebar.py`): a filter at its default has no parameter, a list that the
  visitor emptied gives an empty parameter (`?sources=`), a value that is not an
  option is dropped, a list with no valid value keeps its default, and a
  repeated value counts once. Only the keys of the filters are set or deleted, so
  other parameters stay in the address. The button "Reset filters" (under the
  header "Filters") sets the eight filters back to `filter_query.filter_defaults`,
  and the controls of two pages with them: the search and the place of the
  Incidents page, and the chosen country of the Countries affected page
  (`page_controls.py`). Its callback writes the defaults into the session and
  deletes the parameters `search`, `where` and `country`; each page then
  starts as on a first visit, and
  writes `where` or `country` again. The filter parameters leave the address, and `lang` and any other parameter stay. The
  button is disabled when the filters and these three controls are at their
  defaults. A switch to another page clears the
  parameters, so `language.keep_in_address` writes `lang` back when the address
  held it before (an address with no `lang` gets none). The address carries codes (`period=90d`,
  `countries=BE`), not shown names, so a link means the same in any language. We
  do not use `bind="query-params"` for this: it writes the shown name of an
  option (the `format_func` text), which changes with the language. The address of
  the browser is the shareable link: the page shows no other copy of it. A new
  filter adds its entry to the `values` of `sidebar.render`, to
  `filter_query.filter_defaults` (the one place of the defaults: the start values,
  the address and the reset read it) and one `start_from_link` call.
  A link that changes a filter is a page link (`blocks.filter_link`), so a
  middle click opens it in a new tab. Its address holds the filters of the view
  with the changes in the form of `filter_query.share_query`, `where=all` and a
  one-time token, the parameter `go`. `sidebar.render` reads the token once
  (`state.use_link_token`): a token that is a number above the highest one the
  session has used is new. On a new token the eight `start_from_link` calls set
  their filters from the address also when the session has them, in the fixed
  order of the calls (the options and the default of Categories depend on
  Domains), and a filter that the address does not name takes its default. With
  no token (a click on the menu), a used one (back and forward) or a value that
  is not a number above the counter, the filters of the session stay. Each run
  that draws a filter link gives it `state.next_link_token`. The token stays in
  the address, which equals the query string of the link, so the page does not
  write the address on its first run.
- Only `src/streamlit_app.py`, `src/start.py` (the entry of the image) and
  `src/app/` import Streamlit. Keep it so: the front end must stay easy to replace
  later. `tests/test_layers.py` fails for any other file of `src/`.
- Each link and button of the app has a Material icon (`icon=":material/<name>:"`):
  the calls of `st.page_link`, `st.button`, `st.download_button`,
  `st.link_button` and `st.form_submit_button`, on `st` or on a container. The
  icons make the links and buttons look alike and stand apart from the text
  around them. They are Material icons because Streamlit serves the Material
  Symbols font from the app itself, and the visual identity rule is that fonts
  come from files served by the app, not from a font service. The entries of the
  top menu (`st.Page`) and the links inside a text or a table are out of the rule.
  `test_each_link_and_button_of_the_app_has_a_known_material_icon` in
  `tests/test_layers.py` fails for a call with no `icon` (or `icon=None`) and for
  a literal icon name that Streamlit does not know. A link to a page takes its
  icon from the constant of that page in `app/blocks.py` (`LIST_ICON`,
  `RANK_ICON`, `MAP_ICON`, `ACTORS_ICON`, `DATA_ICON`, `CREDITS_ICON`,
  `ABOUT_ICON`), so the name is written once. The check of the calls does not
  see a name that a constant holds, so
  `test_each_icon_constant_of_the_app_is_a_known_material_icon` validates each
  module constant of `blocks.py` whose name ends in `_ICON`.
- Each chart has an accessible name, and a table or a link. `tests/test_accessible_names.py`
  fails when a chart or table call has no `alt`, and names its file and line; it also
  fails when two charts or tables of Overview, Countries affected or Actors have the
  same name, with their tables open; `tests/test_app_chart_tables.py` checks that a
  closed expander or an off switch draws no table, and the link "At a place" of the points map;
  `tests/test_chart_tables.py` checks that each table has the counts of its chart.
- The CSS of the app follows record 0005, "Custom CSS". `tests/test_css.py`
  checks it: `test_each_css_function_of_the_app_is_on_the_list` scans `src/` for each
  function that holds a `<style` literal;
  `test_no_file_of_the_app_can_send_css_outside_a_checked_function` fails for
  `unsafe_allow_html` in a file under `src/`, for a `.css` file under `src/` or
  `.streamlit/`, and for a file there other than a `.py` file that holds `<style`.
  A new CSS function gets a test that runs `css_problems` on its output, and
  goes into `CSS_FUNCTIONS` in that file.
  `test_each_html_or_iframe_use_of_the_app_is_on_the_list` and
  `test_each_html_or_iframe_use_on_the_list_is_still_in_the_app` hold the list of
  the uses of `st.html` and `st.iframe` (also under another name, or only read):
  a new use goes into `MARKUP_USES` only after a review of its markup against the six points, with
  no `style` attribute. The tests do not read the markup, which is built at run
  time, so a `style` attribute added later inside a listed use is found only by
  review. The scans find the usual forms of a mistake, not a call hidden on
  purpose: the code of the app has only trusted authors, and a static scan cannot
  find each form of a call.
  `test_no_file_of_the_app_uses_a_custom_component_of_streamlit` fails for a
  file under `src/` that uses `streamlit.components`: a custom component takes
  raw CSS, so a first one must change point 2 of the record before it ships.
  It also fails for any other attribute named `components` (for example pandas
  `Series.dt.components`), so that an alias of `streamlit` cannot escape.
- The image copies `src/`.
- The image starts `src/start.py`. Its `st.App` runs `src/streamlit_app.py`, and
  a lifespan hook starts a warm-up thread that imports the dashboard modules,
  then `app.warmup` fills, in each offered language, the caches that the first
  visit of the Overview reads with the default filters: the read of the Hub
  (one for all the languages, which also fills the Hub disk cache), the prepared
  events, the tables, the split of the count tiles, the counts of the states and
  the timeline and the domain chart in the light and the dark theme. It calls the functions that the page calls, so a change
  to the arguments of the page changes the warm-up with it. The server answers
  at once while it runs. After a new commit of the data or after midnight UTC
  the first session still builds what the keys with the commit and the day
  hold. A warm-up that fails logs a warning and stops nothing. The log can
  show lines `Thread 'warm-up': missing ScriptRunContext!` before the end of
  the warm-up: Streamlit writes them because the thread has no session, and
  they are harmless.
  When the warm-up ends, it runs one full garbage collection and then
  `gc.freeze()`, so the collection that Streamlit runs after each script run
  (`runner.postScriptGC`, left on) no longer walks the imported modules and the
  filled caches. Only the warm-up thread freezes, once, at its end. A frozen
  object that is in a reference cycle (a Plotly figure) stays in memory when a
  cache drops it, until the process ends.
  `streamlit run src/streamlit_app.py` still runs the dashboard alone.

## Sources and ingest

A source is live or static (`Source.kind` in `src/tracker/sources/__init__.py`).

- A live source is fetched in full at each run and replaces the stored file.
  The data run (`data.yml`) refreshes it each day.
- A static source is a frozen historical snapshot, pinned to one upstream file
  version. You re-ingest it by hand. The data run runs
  `tracker ingest static --if-missing` before the build: it downloads only a
  static source that has no clean table or no lineage record in the raw store,
  so a new, reset or older store gets them with no manual step.

Each source that is an `EventSource` goes through two steps. `extract()`
downloads the files and saves them, as served, in the raw store with a manifest
line each. `normalize()` maps the stored payloads to the unified schema and
uses no network, so a mapping fix can be replayed on the stored payloads. The clean table is written to the raw
store as `clean/<name>.parquet` (private; for EuRepoC and CEDB its `actor_name` holds the raw
initiator or actor names, which `tracker build` replaces with the names of the
`threat_actors` table), with a record `clean/<name>.json` in
the same commit: the path and SHA-256 of each payload that made the table, the
row count, the code commit (from `GITHUB_SHA`, empty outside a workflow run) and
`updated_by_source`, the date of the last change that the source gives (EODI:
newest `ultima_actualizacion` of its rows; Leiden: `releaseTime` of the stored
`version.json`; none when the source gives none). A store filled before the
record existed has a clean table and no record: the next `--if-missing` run
downloads that source again and stores `version.json` and the record. Each dataset commit of a publish names the code commit and the workflow
run in its message. No data file is committed to the
repository: the raw store and the two public datasets hold the data.

A context source (a `ContextSource`: Stanford or EUvsDisinfo) is not an `EventSource`. It has
no `extract()` or `normalize()` and no clean table `clean/<name>.parquet`. `tracker ingest stanford`
fetches the days that the store lacks and the last 7 stored days again, saves
them (brotli, as served), and writes one month file per calendar month,
`clean/stanford/<YYYY>-<MM>.parquet`, with the record `clean/stanford.json`.
`tracker rebuild stanford` writes the month files again from the stored days,
and gives no event row. A rebuild of more month files than one commit holds makes
several commits. If it stops between two, run it again: the daily ingest writes
only the months of the days that it fetched. `--if-missing` finds the source by its month files. A
fetch error (HTTP 500, a timeout, a TLS error) fails this source only, and the
month files keep their last data. The fetch trusts the system roots. On 2026-12-07
the server sent its full chain, and its certificate is valid to 16 June 2027.
A TLS error can mean that the server no longer sends the intermediate
certificate; `openssl s_client -connect waas-nas.stanford.edu:443 -servername
waas-nas.stanford.edu -showcerts` shows the chain.

`tracker ingest euvsdisinfo` reads the cases of EUvsDisinfo, in pages of 100
cases, newest first. It does a full read when the raw store holds no complete
full read, or when the newest complete full read started 7 days ago or more.
Else it does a head read. The head read starts at offset 0 and goes on until a
page holds a case dated before the cut-off, or a page is empty, at most 30
pages. The cut-off is the newest stored day minus 30 days, or 1 January 2022
when no case is stored. The full read goes on until a page ends before 1
January 2022 or holds fewer than 100 cases, at most 100 pages. It starts no
call after 8 minutes from the start of the read, and it saves its pages by 50.
Both reads save the pages as served. Then the ingest writes one month
file for each calendar month, `clean/euvsdisinfo/<YYYY>-<MM>.parquet`, and the
record `clean/euvsdisinfo.json`. `tracker rebuild euvsdisinfo` writes them
again from the stored pages, with no request, and gives no event row.
`--if-missing` finds the source by its month files. A case that EUvsDisinfo
removes leaves the table at the next complete full read: the head read drops
no stored case. An edited case changes in the table at the next read that
stores a new version of its page, which is the head read for a recent case.

A local run needs the two variables `EUVSDISINFO_API_URL` and
`EUVSDISINFO_API_KEY` (see step 6 of [Add a source](#add-a-source)). The
[Settings](#settings) table lists them. Never write the value of one of them,
or a host, in the repository, a log or an issue. Each failure has an effect and
an action:

- A variable is not set, is empty, or is malformed (a character that is not
  printable ASCII; an address that does not start with `https://`, has no host
  or cannot be parsed). The source fails before any request. The error names
  the variable, never its value. The check runs inside the call, so the error
  has the download mark, and the alert counts it only after three days, as a
  failed download (row "Data, a source alert"). Action: set the variable or the
  secret.
- A call fails in the head read (at any page), or at the first page of a full
  read. Nothing is saved. It is a failed download, so the alert counts it only
  after three days. Action: read the error text of the call in the run summary.
  It names the step of the call (`connect`, `request` or `read`) and the cause:
  a failed step (the type of the error), an HTTP status with the error of the
  server when it gives one, an answer with HTTP 200 that holds an error or no
  response to the request, no answer within 20 seconds, or an answer that has
  not the recorded form.
- The head read reaches its 30 pages before the cut-off. This can happen only
  when cases were stored before the run. Its pages are saved, the source
  fails, and cases can be missing until the next complete full read. The error
  has no download mark, so the alert lists it at once. Action: none, unless
  the next full read is also incomplete, because a complete full read reads
  every page down to 1 January 2022.
- A full read is incomplete: it reaches its page cap or its time budget, or a
  call fails after the first page. Its pages are saved and no case leaves the
  table. The source fails with a text that names the cause, and the next run
  tries a full read again. The error has no download mark, so the alert lists
  it at once. When the page cap or the time budget repeats, the list has more
  than 100 pages from 1 January 2022, or the pages take more than about 4.8
  seconds on average (8 minutes for 100 pages). Action: change the cap
  or the budget in the code, and keep the data job under its 30-minute limit
  ([data.yml L62](https://github.com/tryph0n/hybrid-tracker/blob/main/.github/workflows/data.yml#L62)),
  because the other sources run in the same job.
- The mapping refuses a case (for example a case with no id, date or url, an
  unknown country, a date that is not an integer number of Unix seconds or is
  outside 1 January 2000 to the day of the run, or an address that is not
  `https` on the host of the cases), or a stored page has not the form of the
  recorded answer. When the write of the month files refuses a case or a page,
  the pages of the run stay saved. A date that a read refuses stops the read
  before the save of its page: the head read then saves nothing, and the full
  read keeps only its earlier saves of 50 pages. The error has no download
  mark, so the alert lists it at once, as a refresh that failed after a
  download. Action: as in the row "Data, refresh" of the runbook.

Each complete full read stores almost every page again, because a new case
moves each later case one place. The raw store only grows, and
[record 0003](decisions/0003-storage.md) says when to review it (see its
consequences).

The commands need a raw store. Set `TRACKER_STORE=local` and
`TRACKER_STORE_DIR=<folder>` to work on a local folder, or `TRACKER_STORE=hf`
for the private dataset (see `src/tracker/store.py`). From the repository
root:

```bash
export TRACKER_STORE=local TRACKER_STORE_DIR=/tmp/raw-store
uv run tracker ingest live      # every live source
uv run tracker ingest static    # every static source
uv run tracker ingest static --if-missing # only the ones with no clean table
uv run tracker ingest <name>    # one source, for example eodi
uv run tracker ingest geonames  # the GeoNames file (reference data), by hand
uv run tracker rebuild [<name>] # clean tables again from the stored payloads, no download
uv run tracker history          # Stanford days before the first stored day, back to 2022-01-01
uv run tracker build [--out build] # published tables of each licence family
uv run tracker quality [--out build] # quality table and run summary
```

`history` is a one-off run, started by hand with the `history` input of the
`data.yml` workflow on `main`. It runs after the Data job, and no job needs
it, except `report-failure`, which reports a failed run or a history run stopped at
its 60-minute limit. The next build adds the history to the published files. It fetches the Stanford days newest first, at
most 90 per commit and 25 commits that add payloads per run, and lists the days
that return 404. The month files of the months that a chunk closes go in the
commit of the next chunk, and the last months in one last commit, so a run
makes at most 26 commits (about 21 for the whole history), plus one commit of at
most 6 month files for each 6 months that an earlier run left with no month
file. When a run stops, it writes the month files of its stored days that the
reduction accepts and its run summary (with the error), then fails. After a
stop, run it again: it asks only for the days before the first stored day, and
it writes first the month files that a stopped or killed run left out. A day newer than all stored
days is the only one that ends the stale cause of the source.

`ingest` saves the payloads first, so a payload that fails to map stays in the
raw store. It validates the events before it writes the clean table. It rejects a refresh that loses more than 5% of the stored events
(`MAX_SHRINK` in `src/tracker/pipeline/ingest.py`): an upstream outage is more likely
than a real correction. The guard compares with the clean table of the raw
store. An unknown
upstream label also stops the ingest, in the adapter or in `validate`.
If the drop is a real correction, delete `clean/<name>.parquet` in the raw
store, then run `uv run tracker ingest <name>`.

`ingest live` and `ingest static` do not stop at the first source that fails,
whatever the error: the source keeps its last clean table, the others are
refreshed, and the command exits with code 0. The run summary names each failed
source with its error, and the raw store keeps the error in
`failures/<name>.json`. The next successful
refresh of the source clears this record, also when you name the source alone. A source that you name alone, and an
error of the raw store, still fail the command. A failed source also opens or
comments an alert issue as the "Alerts" section says: a refresh that failed
after a successful download (any failed refresh for a static source) is a
cause, and a failed download of a live source of less than three days is no cause: the
issue lists it apart under the heading `Failed download (not a cause by itself,
it keeps no issue open):`, and this failure alone neither opens nor keeps the
issue open.

An error of a reference dataset is the exception: it stops `ingest static` at
once. The reference datasets after it do not run, the error goes neither to
`failures/<name>.json` nor to the run summary, the run summary does not list the
sources that failed before it, and the command fails. The scheduled run uses
`ingest static --if-missing`, which skips a reference dataset that has a payload
in the store, and `tracker build` stops anyway when a reference dataset has no
stored file.

To apply a mapping fix, use `uv run tracker rebuild` (every source) or
`uv run tracker rebuild <name>`. It reads the latest stored payload of each
file, runs `normalize()`, validates, and writes the clean table. It downloads
nothing, so the new table shows the fix and no upstream change.
With the local store it makes no network call; with the Hugging Face store
each read is a network call to the dataset. It applies the same checks as
`ingest`: nothing is written for a source that fails `validate` or loses more
than 5% of its stored events. If a fix drops rows on purpose, add
`--allow-shrink`; the log then holds a warning that the guard was skipped. A
source with no stored payload (today `leiden`, which is ingested by hand) is
skipped with a warning when you rebuild every source, and is an error when you
name it. A rebuild from an older payload is not available.

`uv run tracker build` reads the clean tables of the raw store, runs the files
of `sql/` in name order with DuckDB (in memory), and writes `events.parquet`,
`events.csv` and `sources.parquet` to `build/open/` and `build/nc/`. The
`open` family holds the rows of `open` sources. The `nc` family holds the rows
of both families, because a NonCommercial source cannot be merged into a CC BY
table. The SQL files must create `events_<family>` and `sources_<family>`.
A source with no clean table in the raw store is left out: the build logs it,
the tables and the clusters use the other sources only, and the run summary
names it with the command to run. A family that no built source feeds is
written with no row and the schema types, and the run summary names it. The
build fails with "No source has a clean table" when no source has one.
Before it writes anything, the command fails if a published table has another
row count for a source than its clean table (the message names the source),
or if an output breaks the schema (column types, then `validate`). The output
is sorted by `source, event_id`, so the same input gives the same bytes. A
Parquet file holds the DuckDB version: after an upgrade, compare contents, not
hashes. The data job runs the command after the refresh, on the daily or a
manual run.

The build also gives approximate coordinates (`sql/02_geocode.sql`). An event
whose place reads "Name, Country", with a single country but no coordinates, and
whose `geo_precision` is `place`, gets the coordinates of the GeoNames town of
that name in that country. The end of the place after the last comma is dropped,
and names are compared in lower case and without diacritics. A country, a sea, a
coast or a region is not in the file, so it stays empty. Coordinates that a
source gives are never changed: the build fails if one changes, or if a row
gains coordinates with another precision than `place`. When several towns share
a name in a country, the first of this order is taken: a match on the name
before one on an alternate name, the larger population, the feature code
(`PPLC`, `PPLA`, `PPLA2` to `PPLA5`, then `PPL`), the smaller GeoNames id.
Sections of a town, abandoned, historical and destroyed places are left out
(`tracker.reference.geonames`). GeoNames regenerates the file every day and
keeps no version, so `tracker ingest geonames` keeps each download in the raw
store with its SHA-256 and its date (in the manifest), and the build reads the
latest one and logs its digest and date. The data job downloads the file when
the store has none (`ingest static --if-missing`); to refresh it, run `uv run
tracker ingest geonames` by hand. GeoNames is in `REFERENCES` of
`src/tracker/sources/__init__.py`, not in `SOURCES`: it has no events, no clean
table and no row in the Sources table.

Each dataset also gets `threat_actors.parquet` (the NonCommercial one from 2.11.0), the same table in both: one row per threat group,
with the columns `actor`, `uuid`, `aliases`, `country`, `state_sponsor`,
`country_source`, `country_url`, `country_publisher`, `country_quote`,
`stance_url`, `stance_publisher` and `stance_quote`. `tracker.reference.actors` reduces the MISP galaxy
threat-actor cluster at the pinned commit `COMMIT` (the file is kept in the raw
store by `uv run tracker ingest misp_galaxy`, and a download with another
SHA-256 than `SHA256` is rejected) and `curation/actors.csv` (columns `actor`,
`country`, then the six source columns: a country for a group that the cluster
gives none. `country_url` is a public page whose text says that the group is
based in, or operates from, the country, and `country_quote` is the exact
words of that page (the reserve); `stance_url` and `stance_quote` are the page
and the words that call the group pro-Russian; `*_publisher` is the name of the
publisher, used as the text of the link in the card. The six columns are all
filled for a country and all empty for a group with no country; the reduction
stops otherwise. A country without a page that states the origin stays empty). The build fails without the stored
file. To move to a newer commit, change `COMMIT` and `SHA256`, then ingest and
build again. `Lookup` maps a name to one group without case: a name that two
groups carry resolves to nothing. The country is the origin of the group: the
lookup proposes a state and never sets `attribution`.

`uv run tracker quality` runs after the build. It adds one row per source to
the quality table: rows, rows added and removed since the previous run (by
`event_id`), the share of empty values in the key columns (the required columns,
`lat`, `lon`, and `actors` on the rows whose attribution is not `none`), the
latest event date and three dates. `last_fetch_at` is the time of the last
successful fetch from the manifest, also when the file then failed the mapping,
the validation or the shrink guard. `downloaded_at` is the time of the newest
download that the clean table holds, from the lineage record of the clean
table: a rejected download does not move it, an accepted download with the same
file does, and `tracker rebuild` gives the same value. `updated_by_source` is
the date of the last change that the source gives, from the same record, blank
when the source gives none. A source or a run with no lineage record has both
blank, as have the rows of the runs before these columns.
The master copy is `quality/quality.parquet` in the raw store, with the event
ids of the last run in `quality/event_ids.parquet`. Each run appends its rows.
The command also writes `quality.parquet` to `build/open/` and `build/nc/` (the
rows of the sources of that family), and appends the rows of the run to the
run summary on GitHub, with the number of events with attribution `none` and
how many are new. It writes `alerts.json` to the build folder too, and lists the
sources with a cause in the run summary.

A problem of one source does not fail the command. Each source has a list of
causes, in the `cause` column of its row (joined with `; `):
`no clean table` (the source has a row of zeros), `refresh failed: <error>` (from
the record of `tracker ingest`; for a live source, the last refresh that failed
after a successful download, and for a static source, any failed refresh; it
ends on the first run after a refresh that succeeds, and a failed download of a
live source does not end it), `no row in the clean table`, and, for a live
source, `no successful fetch` or no successful fetch for more than three days.
A failed download of a live source is no cause by itself: the three-day rule
covers it. The three-day rule uses `last_fetch_at`, not `downloaded_at`, and a
static source skips it. `alerts.json` is an object from the source name to
`{"causes": [...], "download_error": ...}`, for each source with a cause or with
a failed download of a live source (`{}` when there is none): `download_error`
holds the error of that failed download apart from the causes, and a cause of
`refresh failed` that a later failed download left in place has the time of the
run where it failed in its `at` field. The `cause` column and the run summary
list the causes only. A context source (Stanford and EUvsDisinfo) also has
the cause `no new day stored since <time> (more than N days)`: N is 7 for
Stanford and 14 for EUvsDisinfo, which publishes once a week. It opens when no
run has stored a day for the first time for more than N days,
and ends on the first run that stores one. A successful fetch of the days again
does not end it. The command fails, and writes
nothing, only when no source has a clean table.

When a new version of a static source is published, follow the docstring of
its module (`src/tracker/sources/leiden.py`). For the Leiden dataset:

1. Run `uv run tracker ingest leiden`. It reads the latest version
   from Harvard Dataverse and stops, with a message, when the licence is not
   "CC BY 4.0" or when the version is not `PINNED_VERSION`. Do not go on if
   the licence changed: the stored data is published under CC BY 4.0.
2. Read the new version and its sheet for new labels. An unknown label or an
   unknown "IncidentDateEnd" text also stops the run: add it to the adapter on
   purpose.
3. Set `PINNED_VERSION` in `src/tracker/sources/leiden.py` and run the ingest again.
4. Compare the new clean table with the old one, then update the version in the `citation` of
   `src/tracker/sources/__init__.py` and in the README credits. The dataset cards take
   the citation from the registry. If the years change, also update the `title`
   and the README source table, and the version in the docstring of the module.

## Add a source

1. Check the licence. It must allow redistribution under CC BY 4.0 (family
   `open`) or CC BY-NC 4.0 (family `nc`), because
   the published data of each family carries its licence. Write down the
   citation, the licence and the page that states it.
   Then record the source in the section "In the data" of `docs/sources.md`.
   Write no adapter for a source that is not there: no source is collected
   without a recorded licence or permission.
2. Write `src/tracker/sources/<name>.py`. It holds a subclass of `EventSource`
   (`src/tracker/sources/base.py`) and one instance of it, `ADAPTER`. The
   subclass gives `key` and these methods:
   - `extract()` only downloads and returns a list of `tracker.store.Payload`
     (file name, bytes as served, URL, HTTP status). Download each file with
     `self.download(name, url)`.
   - `normalize(files)` takes a mapping of file name to bytes and returns a
     DataFrame in the columns of `tracker.schema.COLUMNS`. It must not use the
     network: a test runs it on recorded files with sockets disabled.
   - `updated_by_source(files)` returns the date of the last change that the
     source gives, or `None` when the source gives none. Give the date through
     `tracker.clock.utc_text`. It reads a time with no zone in the zone of the
     machine.

   A subclass with a missing method fails at import. Keep the mapping rules as
   plain functions of the module. An unknown
   upstream label must stop the ingest: raise, or leave the cell empty so that
   `validate` rejects it. Start the module docstring with `<Title> - <kind>
   source.`: the page of the module in the API reference shows that line. Use the
   existing adapters as examples.
3. Import the module in `src/tracker/sources/__init__.py` and add a `Source` entry:
   title, `short_name`, `kind`, homepage, licence, `licence_page`, `family`
   (`open` or `nc`), citation, `adapter` (the `ADAPTER` of the module). Put the
   entry at its place in the order of `SOURCES`: this order is the dedup order
   (the first source is the canonical one). The key is lowercase.
   It is the clean table name, the `source` value, the prefix of `event_id`
   (`<name>:<id>`) and the ingest target. Do not use `live` or `static`.
4. Add any new package with `uv add <package>`, then pin it as `name==version` in
   `pyproject.toml` and run `uv lock`. Commit `pyproject.toml` and `uv.lock`.
5. For a new domain, category, status or attribution value: add it to
   `src/tracker/schema.py` and to the labels of
   `src/tracker/display/labels.py` (for a domain, also a colour in each of the
   two palettes, which are keyed by domain, and run the colour-blind check
   again). For a status or attribution value, also update
   the list in the section
   [Reading the data](data-dictionary.md#reading-the-data) of the data
   dictionary.
6. If the source needs a secret, export it locally first. Run
   `uv run tracker ingest <name>`, then `uv run tracker build` to validate
   the published tables. Commit no data file.
7. Add `tests/fixtures/events/<name>.csv`: a few rows in the stored format. Add
   the recorded upstream files of the source to `recorded_payloads()` in
   `tests/conftest.py` (samples in `tests/fixtures/<name>_<file>`), and the
   answers that its `extract()` asks for, by URL, to `recorded_answers()` in
   the same file. The contract test `tests/test_source_contract.py` then
   checks the key, the payloads that `extract()` returns, the schema, the
   prefix of the ids, `normalize()` offline and the form of the date. Add
   `tests/test_<name>.py` for the mapping rules and the stop on an unknown
   label only.
   A context source is a subclass of `ContextSource` instead. It gives `key`,
   `table`, `columns`, `holds` (the text of the note under the Sources table of
   the app) and the methods of the base class.
8. Credit the source in `README.md`: a row in the source table, with the
   homepage, and a line in "Licence and credits", with the citation and the
   licence. The dataset cards are generated from the registry
   (`src/tracker/pipeline/card.py`): an `open` source is credited in both cards, an
   `nc` source in the `nc` card only. If the scope grows, update the card
   intros in `src/tracker/pipeline/card.py`. If the project changes the data of the
   source beyond the event mapping, add its line to `modified_lines` in the same
   file. If its events start before 2022, also update "since
   2022" in the README description, `pyproject.toml`, the card intros and the
   app caption (`src/streamlit_app.py`). `tests/test_attribution.py` checks the
   credits.
9. A live source that needs a secret: add `env:` to the "Refresh live
   sources" step and set the secret in the repository.
10. Raise `SCHEMA_VERSION`: a new source is a minor version, with the trailer
    `Data-Version` in the squash commit message. See
    [Change the schema](#change-the-schema).
11. Run the checks below. After the merge of a live source, run the data run
    by hand (see "Run the data run by hand"): a pull request does not run the
    refresh.

## Change the schema

A new or renamed column changes every stored file. Update every adapter, run
`uv run tracker rebuild` (a raw store needed, no download: it replays the
stored payloads, so the diff shows only the schema change; add `--allow-shrink`
if the change drops rows on purpose), and update `tests/fixtures/events/` and the `HEADER` in
`tests/test_ingest.py`. `docs/conf.py` reads
`schema.py` without importing it: keep `COLUMNS`, `CLUSTER_COLUMNS`, `REQUIRED`
and the lists of `ALLOWED_VALUES` as literal lists, and one comment on each
column line. It reads in the same way `SOURCE_COLUMNS` of `schema.py` and
`COLUMNS` of `pipeline/quality.py`, with the comment on the line of each name, and
`EUROPEAN_STATES` of `schema.py`, a `frozenset` of literals. It also reads
`SCOPE_START` of `schema.py`, `LAT_RANGE`, `LON_RANGE` and `RECHECK_DAYS` of
`sources/stanford.py` and `HEAD_DAYS` and `FULL_INTERVAL` of
`sources/euvsdisinfo.py` for the data dictionary: keep them as a literal, a tuple
of literals, `timedelta(days=N)` and `date(Y, M, D)`.
`CLUSTER_COLUMNS` are for the published tables only: the build adds
them (`tracker.pipeline.dedup`), and `validate` on a clean table does not ask for them.

The curation files `curation/merges.csv` and `curation/splits.csv` join or
separate rows that the match rule of record 0004 gets wrong. Each line has two
event ids and a reason. The build fails when a line names an event id that the
data no longer has: fix or remove that line.
A renamed column also changes `src/streamlit_app.py` and
`src/tracker/display/labels.py`, and for `event_status`
or `attribution`, the section
[Reading the data](data-dictionary.md#reading-the-data) of the data dictionary.

Raise `SCHEMA_VERSION` in `src/tracker/schema.py`. The data version changes
by this rule (record 0007):

- Major: a column, table, file or value is removed or renamed.
- Minor: any other change of form, a new source included.
- Patch: a fix of values that the processing of the project produced wrongly,
  with the same columns, tables, types and allowed values.
- A daily refresh changes no version.

Write the trailer `Data-Version: <version> <change>` in the squash commit
message (see [Contribution rules](#contribution-rules)). Add an entry with the mapping from the old version to the
`Versions` section of `cards/versions-open.md`, and of `cards/versions-nc.md`
for the new dataset. The publish job tags each dataset `v<SCHEMA_VERSION>` on
the last commit of the first publish with that version that finishes. Check the tags after the
first run on `main`. The run token may not be allowed to create a tag. Then the
job warns and goes on, and the run summary gives the tag and the commit. Create
the tag by hand with your own login (the tag is never moved or recreated):

```bash
hf repos tag create sam-bot/europe-hybrid-incidents v<SCHEMA_VERSION> --repo-type dataset --revision <last commit of the publish>
hf repos tag create sam-bot/europe-hybrid-incidents-nc v<SCHEMA_VERSION> --repo-type dataset --revision <last commit of the publish>
```

## Record a decision

A pull request needs a decision record in `docs/decisions/` when it adds:

- a new service,
- a new storage layer,
- a major version of the schema, or
- a new framework.

Copy `docs/decisions/template.md`, fill in the four parts (context, decision,
alternatives rejected, consequences) and add the file to the `toctree` of
`docs/decisions/index.md`. A decision that changes later gets a new record,
and the old record gets the status `Superseded by NNNN`.

## Contribution rules

These rules are for the maintainer's own pull requests, one per issue. Outside
pull requests are not accepted. The pull request template in `.github/`
reminds you of the checks.

- Write code, commits, issues and docs in English. The only French text is the
  French app catalogue, because the dashboard and the front page show their
  text in English and in French: see
  [Update the app catalogue](#update-the-app-catalogue).
- Write each pull request title, and so each squash commit, as a
  [Conventional Commit](https://www.conventionalcommits.org/en/v1.0.0/):
  `type(scope): description`.
- A pull request that changes `SCHEMA_VERSION` needs the trailer
  `Data-Version: <version> <change in the imperative mood>` in the last
  paragraph of its squash commit message, with the other footers (`Closes #n`),
  for example `Data-Version: 2.7.0 add the table gnss_interference
  (NonCommercial dataset only)`. It gives the data entry of the changelog and
  replaces the usual entry of that commit. With two or more commits, the
  default squash message lists the commits: move the trailer to the last
  paragraph before the merge. The Changelog job of `ci.yml` reports a
  missing one.
- A commit that users see but whose type is hidden in the changelog (`docs`,
  `ci`, `test`, `style`, `chore`) is marked breaking (`!`) when it breaks a
  reader. Else add its entry by hand in the release pull request.
- Choose the simplest solution that works, one that a junior developer can
  read.
- Add no new dependency without a reason in the pull request.
- Use no emojis.

## Update the app catalogue

The text of the dashboard is English in the code, wrapped by `gettext`,
`ngettext` or `lazy_gettext` from `tracker.display.i18n`. A text of the source
registry (`gap_reason`, `refresh`, and a licence written as a sentence) is marked
with `translatable` from `tracker.sources.base`, because the registry may not import
`tracker.display`; the page translates it where it shows it. The translations are
in `src/tracker/locales/<lang>/LC_MESSAGES/messages.po`; the template
`src/tracker/locales/messages.pot` is committed, and the compiled `messages.mo`
files are not (the image, CI and the Pages job build them). The catalogue has one domain,
`messages`, and `babel.cfg` makes the extract read the Python files.

1. Extract the template (the `-k` option adds the lazy form to the keywords):
   `uv run pybabel extract -F babel.cfg -k lazy_gettext -k translatable --project=hybrid-tracker -o src/tracker/locales/messages.pot src`
2. Create a catalogue for a new language:
   `uv run pybabel init -i src/tracker/locales/messages.pot -d src/tracker/locales -l fr`
3. Update the catalogues of the existing languages after a new extract:
   `uv run pybabel update --ignore-obsolete -i src/tracker/locales/messages.pot -d src/tracker/locales`
   A new entry has an empty `msgstr`; a changed one has the flag `#, fuzzy`,
   which the compiler skips. Write the French text with the glossary and the
   typography below, and delete the flag.
4. Compile the `.mo` files: `uv run pybabel compile -d src/tracker/locales`.

Steps 3 and 4 exit 1 with "no message catalogs found" while the folder holds no
`.po` file, so run step 2 first (a test catalogue is enough). A language with no
compiled catalogue shows the English text, and the language switch of the page
offers a language only when its compiled catalogue exists. The compile does not
fail on a missing or a fuzzy entry: it leaves them out.

CI runs `uv run python scripts/check_translations.py app` before the tests. It
fails when the template differs from a new extract (the header, the locations
and the order are left out), and when a catalogue has a missing or a fuzzy entry,
an entry that the template no longer has, or a plural entry with an empty form.
It also checks each French text, because `pybabel compile` lets these through:
the placeholder names of each plural form are those of the English entry (the
first French form follows the English singular, the others the English plural);
the brace marks (`{name}`, filled by `str.format`) of each form are those of the
English entry, in any order, and its braces pair (`{{` and `}}` are literal
braces, not marks; an English text that does not parse has no mark);
a `%` of a plural entry, or of an entry with a placeholder, is written `%%`
(a lone `%` compiles, then raises `ValueError` when the page shows the text);
and no plain space comes before `:` `;` `!` `?`, after `«` or before `»` (write
a no-break space U+00A0, so that the mark does not wrap to the next line);
and no straight apostrophe U+0027 is in a French text outside a code span (see
"French typography"). The same check reads the French column of the glossary
below. Run it after step 1, and after step 3 for each language. CI then compiles the catalogues, and skips the
step while the folder holds no `.po` file.

To check only that the template follows the code, run
`uv run python scripts/check_translations.py app --english-only`. It skips the
checks of each catalogue (missing, fuzzy and obsolete entries, placeholders,
brace marks, `%`, spaces before punctuation and straight apostrophes) and of the
glossary, and exits 1 on a template problem, else 0. Use it
while the French entries of a change are not written yet.

Each test that uses the fixture `real_french_catalogue` carries the marker
`real_french`, added by `tests/conftest.py`. Run
`uv run pytest -m "not real_french"` to leave these tests out. A plain
`uv run pytest` still runs them, and so does CI.

### French glossary

One French name for each term of the app, in every entry. The check tests only
the apostrophe of the French column: the review of the French text tests the
names.

| English | French |
|---|---|
| incident | incident |
| event | événement |
| source | source |
| domain | domaine (Air: Aérien) |
| category | catégorie |
| attribution | attribution |
| Officially attributed (figure) | Attribution officielle |
| attribution levels | Attribuée par une autorité, Évaluée par les analystes de la source, Revendiquée par un groupe, Aucune attribution dans la source |
| event status | statut de l’événement |
| state (a political entity) | État |
| country | pays |
| actor | acteur |
| place | lieu |
| In a country only (place) | Pays seulement (in a sentence: avec le pays seulement) |
| point (on the map) | point |
| coordinates | coordonnées |
| period, filter, legend | période, filtre, légende |
| hatched | hachuré |
| refresh | actualisation |
| snapshot | instantané |
| revision | révision |
| Overview | Vue d’ensemble |
| Geography | Géographie |
| Countries affected | Pays touchés |
| Incidents | Incidents |
| Actors | Acteurs |
| Data and method | Données et méthode |
| About | À propos |
| Credits | Crédits |
| Data and privacy | Données et confidentialité |
| cluster (records of one incident) | regroupement |
| count (noun) | décompte |
| group (threat group) | groupe |
| group (map: close points of one colour) | groupe |
| alias | alias |
| table (data table: quality table, published tables) | table (table de qualité, tables publiées) |
| table drawn on a page (Sources table) | tableau (tableau Sources) |
| chart, bar chart | graphique, diagramme à barres |
| map (a chart) | carte |
| field (of a record) | champ |
| GNSS interference | interférences GNSS |
| layer (on the map), cell (H3), outline | couche, cellule, contour |
| aircraft, aircraft-hour | aéronef, heure-aéronef (plural heures-aéronef) |
| low navigation quality | faible qualité de navigation |
| levels of the GNSS layer: Low, Medium, High | Faible, Moyen, Élevé (au niveau élevé) |
| frozen snapshot | instantané figé |
| decision record | fiche de décision |
| app | application |
| hover (noun) | survol |
| town centre (GeoNames) | centre de la localité |
| place below the country | lieu plus précis que le pays |
| serve (rows, a file, a page, map tiles) | fournir |
| fetch | récupération |
| download | téléchargement |
| de-duplication | déduplication |
| maintainer | mainteneur |
| register (of sources) | registre |
| inclusion rule | règle d’inclusion |
| dataset | jeu de données |
| open dataset, NonCommercial dataset | jeu de données ouvert, jeu de données non commercial |
| Short name (column) | Nom court |
| Dismissed by the source | Rejeté par la source |
| Ruled out | Écarté |
| top N | top N |
| tracker (the processing of the project) | tracker |
| dashboard | tableau de bord |
| front page (the site on GitHub Pages) | page d’accueil |
| map tiles | tuiles de carte |
| log (of a host) | journal |
| controller (GDPR) | responsable du traitement |
| processor (GDPR) | sous-traitant |
| recipients (GDPR) | destinataires |
| purpose (GDPR) | finalité (for ... purposes: à des fins de, aux fins de) |
| basis (GDPR) | base juridique |
| legitimate interest | intérêt légitime |
| storage time | durée de conservation |
| personal data | données à caractère personnel |
| standard contractual clauses | clauses contractuelles types |
| EU-U.S. Data Privacy Framework | cadre de protection des données UE-États-Unis |
| supervisory authority | autorité de contrôle |

A proper name stays as it is: the site name, the names of the sources, GeoNames,
Hugging Face and the Hub. A new term goes in this table in the commit that uses it.

### French typography

- A no-break space U+00A0 comes before `:` `;` `!` `?`, after `«` and before `»`,
  so that the mark does not wrap to the next line. The app check
  (`scripts/check_translations.py app`) fails on a plain space there.
  The check sees only the texts of the catalogue. A label that the code joins to
  a value (a hover line, a count of a year, a line of the Credits page) takes its
  join from `tracker.display.formats.join`, which writes the colon of the page
  language, so a later line does not miss the mark.
- The apostrophe is U+2019 `’`, not the straight `'` of the keyboard: "When text
  is set, U+2019 ’ RIGHT SINGLE QUOTATION MARK is preferred as apostrophe, but
  only U+0027 is present on most keyboards" ([Unicode 18.0, section
  6.2.7](https://www.unicode.org/versions/Unicode18.0.0/core-spec/chapter-6/#G12411)).
  English texts (the `msgid`), code, identifiers, SQL literals, regular
  expressions and code spans keep `'`.
- No narrow no-break space U+202F in the catalogue: the numbers and the dates
  come from the format module of the app (`tracker.display.formats`).
- A French plural entry has three forms: the first covers 0 and 1 and follows
  the English singular, the second is for exact millions (`%(number)s d’incidents`),
  the third is the plural.

## Run the checks

In the order of the pipeline:

```bash
uv sync --locked --group docs
uv run ruff check . && uv run ruff format --check .
uv run --locked mypy
uv run pytest
uv run sphinx-build -W --keep-going -b html docs docs/_build/html
npm ci --prefix scripts/mermaid && uv run python scripts/check_mermaid.py
```

`uv run --locked mypy` checks `src/tracker` in strict mode and the app in
standard mode; an ignore needs its error code and a reason on the same line.
`uv run pytest` includes the dashboard, run headless on samples.
The Mermaid check runs after the docs build: it parses each diagram of the built pages with the Mermaid version of `mermaid_version` in `docs/conf.py`.

A new Mermaid major comes in by hand: Dependabot opens no update for a major of `@mermaid-js/mermaid-cli`. Move `mermaid_version` in `docs/conf.py`, `overrides.mermaid` in `scripts/mermaid/package.json` and `@mermaid-js/mermaid-cli` together, to a mermaid-cli whose `mermaid` range includes the pinned version (`npm view @mermaid-js/mermaid-cli@<version> dependencies.mermaid`). Then run `npm install --package-lock-only --ignore-scripts --prefix scripts/mermaid` and commit the lockfile with the three versions. Check that the diagrams keep their layout and look (`mermaid_init_config` in `docs/conf.py`).

A Streamlit upgrade needs a read before the merge. When a pull request changes the version of `streamlit` in `uv.lock` (Dependabot sends the minor and patch versions in the weekly grouped pull request), read the [release notes](https://docs.streamlit.io/develop/quick-reference/release-notes) of each version after the old one, up to the new one. Look for changes to `st.html`, to the `st-key-<key>` class, or to the elements that the CSS of the app styles (record 0005, "Custom CSS"). CI checks the text of the CSS, not its effect, so this read is the check of the effect.

To print the branch coverage of `src/tracker` and `src/app` with the missing
lines (the page script `src/streamlit_app.py` is not counted), run
`uv run pytest --cov`. The run fails when the total is under `fail_under` in
`pyproject.toml` (90). The CI run writes the per-file table in its job summary.
`src/streamlit_app.py` is not counted: the app test runs it as a script, so it
is not an imported module.
The `docs/` build runs with `-W`: a warning fails it.

A pull request runs the same checks (`ci.yml`), and the Docker build check builds the image
and starts it. It does not refresh the data or deploy: a broken adapter fails
on the next daily or manual run.

### Run the browser tests

The browser tests in `browser_tests/` open each page of the app in Chromium, in
both languages, both themes and both widths, and need a running app. Against
a local container of the image:

```bash
docker build -t hybrid-tracker:local .
docker run -d --name tracker-local -p 8501:8501 hybrid-tracker:local
curl -s -o /dev/null --retry 30 --retry-all-errors --retry-delay 2 http://127.0.0.1:8501/_stcore/health
uv sync --locked --group browser
uv run --group browser playwright install --only-shell chromium
uv run --group browser pytest browser_tests --base-url http://127.0.0.1:8501 --check-timeout 20 -n 2 --dist loadgroup
docker rm -f tracker-local
```

Against an app started from the checkout, not a container, compile the French
catalogue first, because the `.mo` files are not committed:
`uv run pybabel compile -d src/tracker/locales`. `--base-url` takes another address,
for example another port. The screenshots go to `browser-screenshots/` (`--screenshots-dir` changes it). Do not start or
stop another container while the tests run: a Docker network change drops the
requests of the browser. `uv run pytest` with no path runs no browser test.

Each page load of the app in these tests goes through `check_page`, which also scans
the page with axe (`axe-playwright-python`, in the `browser` group). A violation fails the
test, and the first line of the message names the page, the rule and the element. The
scan leaves out two kinds of `color-contrast` nodes and nothing else (an axe context
that excludes an element would hide every rule on it):

- the text of a disabled widget, read in the page as an element container
  (`data-testid="stElementContainer"`) that holds a disabled `input`: WCAG 2.2,
  1.4.3 sets no contrast for an inactive component. On the pages with no filter the
  sidebar draws its filters disabled;
- in the dark theme, the label of the selected segment of `st.segmented_control` with
  the key `language` or `where`, while its contrast is 3.5:1 or more (the limit of the
  dark palette, #592). A lower value is a new fault and fails.

Another low-contrast text is a fault to fix, not a case to add to this list. A test
of a page that does not use `check_page` calls `axe_faults(page, theme)`, so the scan
has one definition.

The scan reads the whole page: it grows the viewport to the height of the content
first, because Streamlit scrolls inside a clipped container, and axe leaves out of
`color-contrast` each text outside the visible part of such a container. A text below
the first screen would otherwise pass with any contrast.

The scan does not judge the contrast of these texts, so check them in another way:

- the text of a chart (axe cannot decide, and the scan reports only violations);
- the cells of a table and the labels of the map (drawn in a canvas);
- the content of an iframe;
- what a click opens, except the detail of an incident with "All fields" open
  (`browser_tests/test_incidents_detail.py`);
- the options that scroll inside a filter;
- the closed sidebar at phone width;
- the end of the sidebar when it is longer than the page (About).

`check_page` also fails when a tile or a page link cuts its text
(`cut_text_faults`), because Streamlit hides what does not fit in one line. The
message names the page and quotes each text. The check compares the width of the
text with the width of its box for every tile and page link on the page, so a new
one needs no change in the test. It reads the page as it opens:
`browser_tests/test_actors.py` opens the expander of each state on a phone and
calls the same function for their links. To fix such a fault, use a shorter text
with the same meaning in both languages, or a caption, which wraps; the room of a
tile is in the text under `blocks.TILE_MIN_WIDTH`.

`check_page` also reads the button bar of each chart and of each table
(`button_bar_faults`). plotly.js and Streamlit draw it over the page, and a touch
screen always shows the bar of a chart. The check fails in two cases, and its message
names the page:

- A bar covers a text, for example an entry of a legend or the line above a table. The
  message quotes the text. To fix it, call `charts.set_layout`, which keeps a strip of
  `BUTTON_BAR_PX` at the top of a figure for the bar and puts the legend under it.
- An icon of a chart button is under 3:1 on the colour of the page (WCAG 2.2, 1.4.11),
  for which axe has no rule. `charts.BUTTON_COLOR` holds the colour and its reason.

It reads the page as it opens, and not what a canvas draws: the cells of a table and
the labels of a map. `browser_tests/test_front_page.py` calls the same function for the
front page on a phone.

CI runs the browser tests on 2 workers (`-n 2 --dist loadgroup`), which cut the
step from a median of 207 s to 116 s in the trial of #799 (3 workers gave the
same median, 4 were slower). Without `-n` the tests run one after the other, as
before. All tests of `browser_tests/test_checks.py` carry the mark
`xdist_group("checks")`, so `loadgroup` runs them in one worker: `free_port()`
binds a port, closes it, and only then starts the server, and a second worker
could take the same port in that window. A new browser test file that binds a
port the same way needs the same mark.

`browser_tests/test_front_page.py` needs no running app: it builds the static
site from the sample events and serves it from a local port of the test
process. It checks that the page and the charts take the theme that the visitor
chose (System, Light or Dark, kept in the local storage of the browser) or else
the colour scheme of the browser, that the control of the theme in the band
works with the keyboard and keeps its choice from page to page, and that the
band fits a phone screen. It also scans the front page and the privacy page, in
both languages and both themes, with `axe_faults` of `browser_tests/checks.py`,
the function that `check_page` calls, so there is one scan and no copy. The
front page is scanned with each `details` element open (the table and the help
blocks), because axe leaves out the content of a closed one. A last test opens
the table of the timeline on a phone and checks that the table scrolls sideways
in its own block with its first column in view, that the sentence on the scroll
shows there and not at 1280 px, and that the page does not scroll sideways.

## Pipeline

Four workflows in `.github/workflows/` run the system. The section
[Runs](high-level-design.md#runs) of the high-level design lists the jobs, how
they connect and when each one runs.

| File | Runs on | Does |
|---|---|---|
| `ci.yml` | each pull request, each push to `main`, and a call from `deploy.yml` | The checks. It needs no secret. |
| `data.yml` | a dispatch call of the external scheduler each day at 04:17 UTC (input `scheduled` true), and by hand | Refresh, build, publish, quality, the static front page (a call of `pages.yml` after the publish), alerts and heartbeat. One run at a time (concurrency group `data`). |
| `deploy.yml` | a push to `main` that changes a file of the image | Checks, then image, deploy and a health check, and the static front page (a call of `pages.yml` after the checks, next to the image). |
| `pages.yml` | a call from `deploy.yml` or `data.yml`, and by hand | The static front page on GitHub Pages. One deploy at a time (concurrency group `pages`, queued, never cancelled). |

The jobs of `ci.yml` have fixed names, and a branch rule can require them by
name: `Lint`, `Tests`, `Docs`, `Changelog` and `Docker build check`. Do not add
a `paths` filter or a matrix to them: a required check that never reports
blocks the pull request. A job that an `if:` skips counts as passing, but
keep `if:` out of these jobs, so a required check always runs.

- On the daily or a manual run, Data refreshes the live sources and builds the
  published tables. The bot writes nothing to `main`: the data goes to the raw
  store and, with the publish job, to the two datasets. The tests do not run
  there: Tests runs in `ci.yml`.
- The Pages job is in `pages.yml`. `deploy.yml` calls it after the checks of each merge that changes an
  image file, `data.yml` calls it after Publish (and only when Publish succeeded), and it can run by hand.
  It runs on `main` only and checks out the head of `main`. It reads no artifact: `tracker site` reads the
  published dataset on the Hub at the revision of the dashboard (`HYBRID_TRACKER_REVISION` is set on Render only, so the page
  reads `main`). The job installs without Streamlit, compiles the catalogues (`pybabel compile`), builds the site with
  `tracker site`, which fails when a language has no compiled catalogue, deploys it through the
  `github-pages` environment (branch policy `main`), then requests `/en/` and `/fr/` and fails
  unless both answer 200. The site is at https://tryph0n.github.io/hybrid-tracker/. A change to
  `pages.yml` alone goes live at the next run that calls it or a manual run, because it is not a file of the image.
- A data run changes no file of the repository, so it starts no `deploy.yml` run. A new
  snapshot of the published events reaches the image with the next change of an
  image file. This is acceptable, because the app reads the Hub first.
- `deploy.yml` starts on a push to `main` that changes `Dockerfile`,
  `.dockerignore`, `README.md`, `pyproject.toml`, `uv.lock`, `.streamlit`,
  `src` or the file itself. Its first job, Checks, calls `ci.yml`, and the image job needs it: a
  commit whose checks fail is never published. These checks also run in the
  push run of `ci.yml`, so a push that changes an image file runs them twice.
- The image tag is a hash of the `Dockerfile` and of every file the build
  reads: `.dockerignore`, `README.md`, `pyproject.toml`, `uv.lock`,
  `.streamlit` and `src`.
  The packages come from `uv.lock`, so a lockfile change gives a new
  tag. A change to any of them gives a new tag.
  The tag also hashes the revision of the snapshot of the published events (see
  "Dashboard data" below), so a new publish gives a new tag.
  `.dockerignore` is one of them, because it decides which files a `COPY`
  line puts in the image. A new `COPY` line or a new bind mount in the
  `Dockerfile` must also go in the `git ls-tree` line of the Docker image
  job and in the `paths` of `deploy.yml` (`tests/test_image.py` checks both). The same inputs give
  the same tag, and nothing is pushed to Docker Hub. `latest` moves only when a
  new tag is built. After a revert to an earlier tag, `latest` stays on the
  newer image.
- The publish job takes the published tables of the Data job (`tracker build`
  and `tracker quality`) and runs
  `tracker publish` once per dataset: `open` to `sam-bot/europe-hybrid-incidents`
  and `nc` to `sam-bot/europe-hybrid-incidents-nc`. It runs on `main` only. A publish makes one
  commit per dataset when it has at most 99 operations (files added and files
  deleted), which a daily run does. A larger publish, for example a rewrite of
  every month file of a table, makes several commits: the month files fill
  the first commits, and the last commit holds the month files that are left,
  the tables, a card generated from the source registry and from
  `cards/versions-<family>.md`, and (for `open`) the deletion of `eodi.csv` and
  `leiden.csv`. The job downloads each commit after it
  is made and compares each file it sent byte for byte. A missing or different
  file, or a failed commit, stops the job: no later commit and no tag. If a
  commit before the last one stops the job, `main` holds new month files next to
  the tables and the card of the previous publish until the next run, which
  sends the month files that still differ. If the read-back of the last commit
  fails, `main` holds that commit with no tag. A push to `main`
  does not publish: the next daily or manual run does. The job creates the
  tag `v<SCHEMA_VERSION>` on the last commit of the publish when it does not exist, and never moves or deletes a
  tag. If the Hub refuses the tag, the job warns, goes on, and the run summary
  gives the tag and the commit: see [Change the schema](#change-the-schema).
- Render redeploys the tag of the run on every `deploy.yml` run, also when the
  tag did not change. The job then polls
  `/app/static/version.txt` on the public address for 10 minutes at most, until
  it shows that tag, and a last step checks that `/_stcore/health` answers 200.
  The image writes the file from the build argument
  `IMAGE_TAG`. The poll also wakes a sleeping free service, and the job is
  skipped with the deploy when the secret is not set.
- The Docker build check builds the image
  without pushing it, and checks the user and the health check of the image. It
  then starts two containers at once: the first, and a second with no network.
  It installs Chromium while they warm up, then runs the waits. Each wait counts
  its limit from the start of its own container, not from the start of its poll:
  60 s for `/_stcore/health` to answer 200, 120 s for the Docker health status
  `healthy`, 60 s for the first warm-up line, and 90 s for the line
  `start: Warm-up done` of the second container (it reads the snapshot of the
  image, so a failed warm-up fails the check). A wait that times out prints the
  log of its container and fails. The browser tests start only after every one
  of these checks, and no step starts or stops a container after that. The first container
  must also log the line `start: Arrow memory pool: system`. The check then runs `browser_tests` against the first container on 2 workers (`-n 2 --dist loadgroup`; the page
  list, in both languages, both themes and both widths, plus the address bar,
  the language switch and the swipe over the charts; each page load also runs an axe
  scan (`axe_faults` in `browser_tests/checks.py`, called by `check_page`) that fails on
  any violation except two kinds of `color-contrast` nodes: the text of a disabled
  widget (WCAG 2.2, 1.4.3 gives it no contrast requirement), and, in the dark theme, the
  label of the selected segment of the language switch and of the "Place" choice while
  it measures 3.5:1 or more (the limit of #592), a check that no tile or page
  link cuts its text (`cut_text_faults`), and a check that no button bar of a chart or
  a table covers a text and that the icons of the chart buttons reach 3:1
  (`button_bar_faults`); the check of the checks,
  `test_checks.py`, serves its small apps from the checkout on the runner), and uploads the
  screenshots as the artifact `browser-screenshots`, also when a test fails.
  The browser step times out at 12 minutes and the job at 20, so a slow run still uploads the screenshots. It needs no secret, and it is a required check (see "Protect main").
- On a new tag, the Docker image job builds the image, scans it with Trivy and
  writes the full report in the job summary. A critical finding that has a fix
  fails the job before the push. An unfixed finding does not. The job then
  starts the scanned image with no network and waits for the line
  `start: Warm-up done` (90 s) and the Docker health status `healthy` (120 s),
  each counted from the start of the container, as the Docker build check does.
  A failed start check prints the container log and stops the job before the
  push. The job logs in to Docker Hub only after the scan and the start check,
  so the token is not on the runner while they run. It then pushes the tag,
  compares the layer list of the pushed image with the one of the scanned image
  after the push and before the attestation, attests the build provenance, and
  moves `latest` to the tag. A failed comparison (a different list, an empty
  list or a failed read) leaves the tag on Docker Hub with no attestation and
  `latest` unmoved, so the Deploy job does not run and a rerun builds the tag
  again. To check the attestation of a tag, run
  `gh attestation verify oci://index.docker.io/<DOCKER_IMAGE>:<tag> --repo tryph0n/hybrid-tracker`.
  A tag that is already published and attested is not built again. A
  published tag without a valid attestation, such as a tag from before the
  attestation existed or after a failed attestation step, is built, scanned,
  pushed and attested again from the new run. After a failed attestation step,
  re-run the failed `deploy.yml` run in Actions (`deploy.yml` has no
  `workflow_dispatch`): `latest` has not moved.
- The jobs of `deploy.yml` run on a push to `main` only. The image and Deploy
  jobs do nothing until their variable or secret is set. A failed `deploy.yml`
  run opens no issue: read it in Actions.

### Run the data run by hand

Run `gh workflow run data.yml`, or use Actions, data, Run workflow. A run
with no input never runs Close failure issue or Heartbeat. To start a missed
daily run, run `gh workflow run data.yml -f scheduled=true`: it runs both jobs,
like the daily run. On a branch other than `main`, run `gh workflow run data.yml --ref <branch>`.
Such a run writes nothing to the raw store and publishes nothing: the store
accepts only a run of `data.yml` on `main`
([record 0003](decisions/0003-storage.md)), and the publish job runs only on
`main`. The section [Runs](high-level-design.md#runs) of the high-level design
gives the jobs that run on a branch.

## Dashboard data

The dashboard reads `events.parquet` of `sam-bot/europe-hybrid-incidents-nc`
(`tracker.display.hub`), which holds the rows of both licence families. It
resolves the revision to a commit, downloads the file at that commit (Hugging
Face disk cache). At the same commit it also reads `quality.parquet`,
`threat_actors.parquet` (the aliases and the countries of the groups) and
`gnss_layer.parquet` (the GNSS interference layer); a file that cannot be read
is logged as a warning and gives no table, and the events still load. The app
keeps the result for one hour, once for all the languages (`read_hub`,
`st.cache_resource(ttl="1h", refresh_mode="background")` in
`src/app/cache.py`). After the hour, the app shows the data that it has while it
reads the Hub again in a background thread. A read that fails does not raise,
because Streamlit would drop the old data at twice the ttl: see the next list.
The raw events of that read are shared and never changed. Each language
then prepares its own label columns once for each commit (`prepared_events`),
from a copy of the raw events. The footer of every page gives the revision and
the date of that commit.

- `HYBRID_TRACKER_REVISION` sets the revision: a branch, a tag or a commit. The
  default is `main`. Set it as an environment variable of the Render service.
  The open dataset has no Parquet at its tags `v1.0.0` to `v2.1.0`, so use the
  NonCommercial dataset tags (for example `v2.1.0`).
- When the Hub cannot be read (no answer, an unknown revision or an unreadable
  file) and the process holds a good read of the configured revision, the app
  keeps the data of that read (events, commit, date, quality table, table of
  the threat groups, GNSS interference layer and days of the context sources,
  with no copy of the events). The footer of every page gives the cause, says
  that the page shows the data of the last successful read and gives its
  revision and date. A failed read never replaces the last good read, and the next good read
  replaces it and removes the notice. The process holds this read in
  `last_good_read` (`src/app/cache.py`), with no age limit.
- When the process has no good read of the configured revision (for example it
  starts with no Hub), the app reads the snapshot that the image build bundles
  in `data/snapshot/` (`events.parquet` and `snapshot.json`) and says so in the
  footer. `HYBRID_TRACKER_SNAPSHOT_DIR` changes the folder. The snapshot has
  no `threat_actors.parquet`, so on the snapshot, and at a revision before the
  table existed, the app has no table of the groups: the block "Groups named by
  the sources" of the Actors page shows the groups without aliases and
  countries, says so, and searches the group names only.
- The Docker image job pins the head of `main` of the dataset, passes it to the
  build (`SNAPSHOT_REVISION`, `SNAPSHOT_DATE`) and hashes it in the image tag.
  A local `docker build` with no argument bundles the head of `main`, and the
  footer then names the revision `main`.
  A data run does not start the image job, so the snapshot can be several
  publishes behind: the app still reads the Hub at run time.

## Countries map file

The countries map draws the 43 states of the European list from the Natural
Earth admin-0 countries file (1:50m, version 5.1.2, public domain), which the
browser fetches from `/app/static/`. `src/static/NOTICE.txt` gives the source
URL, the version and the licence. The repository holds a cut of the file, not
the file, and the cut keeps only the 43 states (`EUROPEAN_STATES`): the data
covers only them, so a neighbour shape would carry no data and shows as an empty
area:

- `src/static/countries-<hash>.geojson`, where `<hash>` is the first 12 hex
  digits of the SHA-256 of its content, so a new cut has a new URL and no browser
  uses an old copy;
- `src/tracker/reference/country_map.json`, with the name of that file, the
  lon/lat ranges of the map and the box of each code, which the view of the map
  reads.

To make the cut again, for example for a new Natural Earth version (change
`VERSION` in `scripts/cut_country_map.py` first), run
`uv run python scripts/cut_country_map.py`. The script downloads the file, cuts
it, removes the old cut file and writes the notice and the table. Commit the new
file, the notice and the table together, and run `uv run pytest`: the tests check
that the cut holds one shape for each state of the European list and no other, that the name matches the
content, and that the table matches the file. A new version can change shapes or
fields, so also look at the map in both themes. If the file is missing or not
served, the map area stays empty and only the browser console gives the error;
the Docker build check of CI fetches the file from the started image.

The map has a trace with a `locationmode`, so plotly.js also fetches an outline
file (`europe_110m.json`) of the scope of its `geo` subplot, from `cdn.plot.ly`
unless the config of the chart gives another address. The map reads no shape
from it, so the repository holds an empty topology, made by
`uv run python scripts/make_country_outline.py`, in
`src/static/topojson-<hash>/europe_110m.json`. plotly.js fixes the file name, so
the hash is in the folder name. `charts.countries_map_config` gives the folder to
plotly.js as `topojsonURL`, with the base path of the server. If a new Streamlit
or plotly.js reads an object of the outline, the map stays empty and the browser
console gives the error: look at the map in both themes after such an update.

## Basemap style files

The points map draws vector tiles of OpenFreeMap. A style says which layers to
draw and how, and the stock styles write each place name in two scripts (for
example "Bulgaria България"). The app therefore serves its own copy of the
`bright` style (light theme) and of the `dark` style (dark theme) from
`/app/static/`, one file for each theme and each language of the page
(`LANGUAGES` in `src/app/language.py`). In each file, every name label reads the
name in the language of the file, then the Latin name, then the local name; the
labels of the road numbers still read `ref`. The script also removes the icon
`circle-11` (the icon file holds `circle_11`, so the browser asked a CDN for it
and got a 404) and the source `ne2_shaded`, which no layer uses. What the repository
holds:

- `src/static/basemap-<theme>-<language>-<hash>.json`, where `<hash>` is the first
  12 hex digits of the SHA-256 of the content, so a new style has a new URL and no
  browser uses an old copy;
- `src/tracker/reference/basemap.json`, with the name of each file for each theme
  and language;
- `src/static/licences/`, the licence copies of the two styles and of the changes
  of OpenFreeMap to them, and `src/static/NOTICE.txt`, which gives the source, the
  date of the copy, the change and the licences. The hooks of pre-commit skip the
  licence copies (they have spaces at the end of lines).

To make the files again, run `uv run python scripts/make_basemap_styles.py`. The
files do not follow OpenFreeMap by themselves: a style that changes with no review
could break the contrast of the group numbers, and the addresses of the fonts and
icons in a style can change. The script needs network access to
`tiles.openfreemap.org` and `raw.githubusercontent.com`. It stops with an error and
changes no file when a download fails, when a style has no name label, when a text
field reads neither a name nor `ref`, or when a layer reads `ne2_shaded`. Commit
the files, the table and the notice together, and run `uv run pytest`: the tests
check that each theme and language has a file, that the name matches the content,
that the folder holds no file that the table does not name, and that no layer asks
for `circle-11`. The Docker job of CI fetches each file from the started image: a
missing or not served file shows no point on the map, because plotly.js adds the
points only after the style has loaded, and only the browser console gives the
error.

When OpenFreeMap refuses or fails to answer, the map shows the points, the group
numbers and the legend on a plain colour, with no land, border or name (trial run
of 2026-12-21, tile server blocked in the browser). The credit under the map is a
text of the app, so it stays. When OpenFreeMap is slow, the points wait for the end
of its request.

To use another provider, change `STYLE_URL`, `STYLE_OF_THEME` and the licence
addresses in `scripts/make_basemap_styles.py`, the notice text of the script,
and `name_expression` and `label_kind` when the tiles of the new provider do not
follow the OpenMapTiles schema (`name:<language>`, `name:latin`), and
`src/tracker/display/basemap.py`, the module of the app that names the provider
(credit links and font of the numbers), then run the script and commit what it
writes.

## Settings

In the GitHub repository settings, Secrets and variables, Actions:

| Name | Kind | Value |
|---|---|---|
| `DOCKER_IMAGE` | variable | Public Docker Hub repository, `<user>/<repository>`. The namespace must be the Docker Hub login: the job logs in with it. |
| `DOCKERHUB_TOKEN` | secret | Docker Hub access token with Repo Read & Write scope |
| `RENDER_DEPLOY_HOOK_URL` | secret | Deploy hook of the Render service (Settings, Deploy Hook). The service image must be the repository in `DOCKER_IMAGE`: Render rejects an image from another repository. |
| `EUVSDISINFO_API_URL` | secret | Address of the EUvsDisinfo server, from the provider. It starts with `https://`. Only the step "Refresh live sources" of `data.yml` reads it. Never write the value in the repository, a log or an issue. |
| `EUVSDISINFO_API_KEY` | secret | Access key of the EUvsDisinfo server, from the provider. It goes in a request header. Only the step "Refresh live sources" of `data.yml` reads it. Never write the value in the repository, a log or an issue. |
| `HEARTBEAT_URL` | secret | Ping address of the heartbeat monitor (see "Alerts"). Until it is set, the Heartbeat job is green and sends nothing. |

The Render service is a web service created from the image
`docker.io/<user>/<repository>:latest`. It runs on the free plan, with
`PORT=8501` and the health check path `/_stcore/health`. It sleeps after 15
minutes without visits. Set `DOCKER_IMAGE` and `DOCKERHUB_TOKEN`, and let one
`deploy.yml` run push the image, before you create the service. Then set
`RENDER_DEPLOY_HOOK_URL`.

The free plan has 0.1 CPU and 512 MB. Most of the memory above the data is memory
that the allocators keep after the app frees it, so the runtime stage of the
`Dockerfile` sets two environment variables (not the settings of the Render
service, so that the container of CI and a local measure run with the same
settings):

- `ARROW_DEFAULT_MEMORY_POOL=system`: Arrow takes its memory from the malloc of
  the C library, not from its own pool (mimalloc).
- `MALLOC_ARENA_MAX=2`: glibc makes at most 2 arenas, not a number that follows
  the visible CPUs. The glibc arenas then do not depend on the CPUs of the host.

At start, the app logs `start: Arrow memory pool: system`. For a value that it
does not support, Arrow logs a warning and keeps its default pool, so the image
would lose the saving with no failure. The step "Check that the container logs
the Arrow memory pool as system" of the Docker build check fails when the line
is missing or names another backend. No check reads the arena cap of glibc: it
logs no line.

The publish job needs no secret. Create the two public datasets on Hugging Face
first. In the settings of each one, add a Trusted Publisher with repository `tryph0n/hybrid-tracker`,
branch `main` and workflow `data.yml`. Renaming the repository, the branch
or the workflow file breaks the trust: delete the Trusted Publisher and add it
again with the new values. A Trusted Publisher token writes to one dataset only,
so the job has one step per dataset, each with its own `HF_OIDC_RESOURCE`.

The docs are built on Read the Docs (project `hybrid-tracker`) from the `docs/`
folder, with `.readthedocs.yaml`. It sets `fail_on_warning`, so a warning fails
that build too. The project has pull request previews on.

## Protect main

The repository ruleset "Protect main" guards the default branch. It refuses a
direct push, a force-push and the deletion of `main`. A change reaches `main`
only through a pull request, merged by squash, with the required checks green.
It asks for no approval, because a person cannot approve their own pull
request. It has no bypass actor.

Required checks, the jobs of `ci.yml`, by name:

| Check | What it proves |
|---|---|
| `Lint` | Ruff and the type check. |
| `Tests` | The test suite. |
| `Docs` | The docs build and the Mermaid diagrams. |
| `Changelog` | The data entries and the commit links. |
| `Docker build check` | The image builds, answers its health check, does a good warm-up from its snapshot with no network, and every page of the started container loads in a real browser with no fault and no axe violation (languages, themes and widths; two kinds of `color-contrast` nodes are left out, see "Run the browser tests"). |

Not required, on purpose:

- `Analyze (python)`, `Analyze (actions)` and `CodeQL` come from code scanning.
  A dynamic CodeQL run cannot be re-run, so a failed run could not be cleared.
- `docs/readthedocs.org:hybrid-tracker` is a commit status of an outside
  service. An outage there would block every merge. The `Docs` job builds the
  same pages with `-W`.
- The jobs of `data.yml` and `deploy.yml` do not run on a pull request, so they
  would wait for ever.

The strict policy is off: a pull request need not be up to date with `main`,
so Dependabot does not rebase its pull requests before each merge.

A pull request that a workflow opens with `GITHUB_TOKEN` starts its runs in an
approval-required state: a person with write access must approve them before
the required checks report.

### Merge a fix when a required check is broken

With no bypass actor, a broken required check also blocks the pull request that
fixes it. Only a repository admin can lift the block, by turning the ruleset
off for the time of the fix:

1. Find the id: `gh api repos/tryph0n/hybrid-tracker/rulesets --jq '.[] | {id, name, enforcement}'`.
2. Disable it: `gh api -X PUT repos/tryph0n/hybrid-tracker/rulesets/<id> -f enforcement=disabled`.
   The method is `PUT`, not `PATCH`.
3. Merge the fix pull request by squash.
4. Enable it again at once: the same command with `-f enforcement=active`.
   Check the state: `gh api repos/tryph0n/hybrid-tracker/rulesets/<id> --jq '.enforcement, (.rules | map(.type))'`.
   The rules must still be `deletion`, `non_fast_forward`, `pull_request` and
   `required_status_checks`.
   If a rule is missing, apply the full ruleset body again (comment on
   [#47](https://github.com/tryph0n/hybrid-tracker/issues/47)).

While the ruleset is disabled, `main` accepts a direct push, a force-push and
a deletion: keep this time short.

## Runbook

A failed run shows a red job in Actions. Read the log of that job first. The jobs of a pull request come from `ci.yml`, the jobs of the daily run from `data.yml`, the image and Deploy jobs from `deploy.yml`, and the GitHub Pages job from `pages.yml` (it shows in the run that called it).

| Failed job | Likely cause | Action |
|---|---|---|
| Lint | Style error | Run `uv run ruff check --fix . && uv run ruff format .` and commit. |
| Data, refresh | The upstream format changed, an unknown label, the shrink guard, an outage | The source keeps its last clean table and the other sources go on: the run stays green and the run summary names the source with its error. Run `uv run tracker ingest <name>` locally and read the error. Fix the adapter, or wait for the upstream, then run the data run by hand. For a real correction, see [Sources and ingest](#sources-and-ingest). |
| Data, a source alert | A cause of one source in the quality check: a refresh that failed after a successful download (for a static source, any failed refresh), no clean table, no row, no successful fetch for more than three days, or, for a context source, no new day stored for more than 7 days (Stanford) or 14 days (EUvsDisinfo). The run stays green. | Open the issue `Source alert: <source>` (label `source-alert`): it lists the causes of the last run. Fix each cause as in the row "Data, refresh". A failed download of a live source of less than three days is no cause: the issue lists it apart, under the heading `Failed download (not a cause by itself, it keeps no issue open):`, and this failure alone neither opens nor keeps the issue open. A cause that comes from an earlier run, when a later download failed, has the time of that run. The issue closes by itself on the first run where the source has no cause. |
| Data, build | An adapter bug, or a published table that breaks the schema. The error usually names the column. | Find the cause, fix it, push. |
| Tests | A failing test, or a coverage under the threshold. The job runs `uv run pytest`. | Run `uv run pytest` locally, find the cause, fix it, push. A failed Tests job in the Checks job of `deploy.yml` stops the deploy. A failed push run of `ci.yml` alone does not stop it. |
| Docs, build | A docstring or Markdown error, or a changed `schema.py` | Run the `uv run sphinx-build` command above and read the warning. |
| Docs, Mermaid diagrams | A diagram has a syntax error: the build does not parse diagrams, this check does | Run the two commands of the check above (after the docs build). The log names the page and the diagram number in that page, with the parser error. Fix the diagram text. If the log says `mermaid-cli failed`, the cause is not the diagram text: read the error under it (for example, a missing Chromium: run `npm ci --prefix scripts/mermaid` again). |
| Docs, Mermaid diagrams, version | The log says `Mermaid X is installed, docs/conf.py pins Y`: `mermaid_version` in `docs/conf.py` changed, or the `overrides` of the check did not | Make `overrides.mermaid` in `scripts/mermaid/package.json` equal `mermaid_version`, run `npm install --package-lock-only --ignore-scripts --prefix scripts/mermaid`, and commit the lockfile. |
| Docs, Mermaid diagrams, pins | The log says `overrides.mermaid in scripts/mermaid/package.json is X, mermaid_version in docs/conf.py is Y`: the override is missing or differs from the pin | Set `overrides.mermaid` in `scripts/mermaid/package.json` to `mermaid_version`, run `npm install --package-lock-only --ignore-scripts --prefix scripts/mermaid`, and commit the lockfile. |
| Docs, Mermaid diagrams, range | The log says `mermaid-cli X needs mermaid R, docs/conf.py pins Y`: the pin is outside the range of the installed mermaid-cli | Move `@mermaid-js/mermaid-cli` to a version whose range includes the pin (`npm view @mermaid-js/mermaid-cli@<version> dependencies.mermaid`), or move the pin in `docs/conf.py` and the override together. Then run `npm install --package-lock-only --ignore-scripts --prefix scripts/mermaid` and commit the lockfile. |
| Docs, Mermaid diagrams, range unreadable | The log says `Cannot read the mermaid range of mermaid-cli X (R)`: mermaid-cli declares a range that is not a caret range of a version from 1.0.0. Or it says `Cannot read the pinned Mermaid version V: expected X.Y.Z`: `mermaid_version` in `docs/conf.py` is a pre-release or another form | Read the range (`npm view @mermaid-js/mermaid-cli@X dependencies.mermaid`). Pick a mermaid-cli version with a caret range, or extend `pin_problem` in `scripts/check_mermaid.py` to the new form. For the pin, set `mermaid_version` and `overrides.mermaid` to a release `X.Y.Z`. |
| Docker build check | A broken `Dockerfile`, a missing file in a `COPY`, an app that does not start, does not answer on `/_stcore/health`, or logs `start: Warm-up failed` with no network (an import error, a wrong snapshot folder or no snapshot), or a browser test fails (a page raises an exception, stops before its key elements, draws an empty chart, shows an axe violation, or a swipe moves a chart) | Read the log: it shows the build error, the container log or the test that failed, with the page and the fault (an axe fault names the rule and the element). Download the artifact `browser-screenshots` of the run to see the pages. Run `docker build .` locally and fix it, or run the browser tests (see "Run the browser tests"). |
| Docker image | A broken `Dockerfile` that the check missed, an expired token, a wrong namespace, a Docker Hub outage, an image that does not start with no network, a pushed image whose layers differ from the scanned image | For a build error, run `docker build .` locally and fix it. Else check `DOCKERHUB_TOKEN` and `DOCKER_IMAGE`, then re-run the failed `deploy.yml` run. For a failed start check, read the container log in the step. For a failed layer comparison, re-run the failed `deploy.yml` run: it builds, scans and pushes the tag again. |
| Deploy to Render | Render rejected the hook call: 404, the hook URL is old or wrong; 400, the image is not in the repository of the Render service; 409, the service is suspended or the workspace cannot deploy. Or the step "Wait for the new image to answer" failed: the app did not serve the tag of the run at `/app/static/version.txt` within 10 minutes, because the new image does not start or Render keeps the old one | 404: copy the hook from Render (Settings, Deploy Hook) and set the secret again. 400: make `DOCKER_IMAGE` the repository of the Render service. 409: resume the service. Wait failure: read the deploy logs in Render, check `PORT` and the health check path, and open the app address to see which tag it serves. Then re-run the failed `deploy.yml` run. |
| Hugging Face publish | `invalid_grant`: the Trusted Publisher claims do not match, or one of the two datasets has no Trusted Publisher; or a Hugging Face outage | Check the Trusted Publisher settings, then run the job again. The upload is idempotent. |
| Hugging Face publish | "Read-back failed": the downloaded dataset commit does not hold the same bytes as the build folder, or still holds a deleted file: a file that the upload skipped, or that differs on the Hub | Run the job again, then compare the files on the Hub. |
| Hugging Face publish | A warning "Could not create the tag": the run token cannot create tags | Create the tag by hand, see [Change the schema](#change-the-schema). |
| GitHub Pages, build (`pages.yml`) | The step "Build the site" is red, for example a `UserError` when the Hub cannot be read or no event passes the default filters | The cause is in the log of the step. Run `uv run tracker site` to see it: it reads the dataset on the Hub. |
| GitHub Pages, deploy (`pages.yml`) | The step "Deploy to GitHub Pages" is red: Pages is not set to the source GitHub Actions, or the `github-pages` environment refuses the branch | Check Settings, Pages (source GitHub Actions) and Settings, Environments, `github-pages` (branch `main`), then run the job again. |
| GitHub Pages, check (`pages.yml`) | The step "Check that both pages answer" shows a code other than 200 for `/en/` or `/fr/` after five tries: the site has no such folder, or Pages serves it late | Read the log of the step and open the page, then run the job again. The step requests only the two pages with `curl`, so it wakes nothing. |
| Read the Docs | A warning or error in the docs build on Read the Docs. On a pull request it shows as a failed check; for `latest`, see Builds in the Read the Docs project. | `latest` stays on the previous version. Fix the docs and push. |
| Changelog | A data version has no data entry, or an entry of a release section has no commit link at its end. In the draft, the squash commit that changed `SCHEMA_VERSION` has no `Data-Version` trailer, or a trailer is wrong: more than one in a message, not in the last paragraph, not of the form `Data-Version: X.Y.Z <change>`, or on a commit that does not set `SCHEMA_VERSION` to its version (on a pull request, no commit of the branch sets it). In `CHANGELOG.md`, the release pull request lacks the entry. The job reads the full history. | Add or fix the trailer in the commit message of the pull request, or, for a commit already on `main`, add a `commit_preprocessors` line for that commit in `cliff.toml` (see [Release](#release)); or add the entry or the link to `CHANGELOG.md`, then push. On a pull request or on the push run of `ci.yml` for a squash message already on `main`, the message `Cannot find the base of the pull request: <revision>; fetch it or pass a revision.` means the base is not in the clone: fetch the base branch or pass an existing revision. A failure does not stop the data refresh. |

A green Deploy job means that Render accepted the deploy and that the app
serves the tag of the run. When the secret is not set, the job is green and
checks nothing.

## Alerts

Three signals tell the owner that the data does not refresh.

- A failed daily or manual run opens one issue with the label
  `pipeline-failure` and the link of the run. While that issue is open, each
  new failure adds a comment to it. The next successful daily run closes
  it. A green manual run without the input `scheduled` does not. A pull request or a push never opens or
  closes it.
- A job that GitHub stops at its time limit counts as a failure for this issue:
  it opens the issue or adds a comment, and that run does not close the issue
  or ping the heartbeat monitor. A cancel by hand in a run with no failed job
  opens no issue, closes none and sends no ping.
- The heartbeat waits for Data, Hugging Face publish and Source alerts only: a failed GitHub Pages job
  (a call of `pages.yml`) opens the failure issue and does not stop the ping.
- A successful daily run pings a heartbeat monitor (an OpenStatus heartbeat
  with a period of 1 day and a grace of 1 day), with the address in
  `HEARTBEAT_URL`. A manual run without the input `scheduled` does not ping. The monitor alerts the owner
  when no ping arrives for 48 hours. A daily run that the external scheduler does not start fails
  nothing and opens no issue: only this alert shows it.
- A source with a cause in the quality check has its own issue, titled `Source alert: <source>`, with the label `source-alert`. The Source alerts job of a daily or manual run opens it, or comments on it when it is already open, with the causes of that run. The comment lists the causes first, each one keeps the issue open. When a live source has a failed download in the run, a second part follows with the heading `Failed download (not a cause by itself, it keeps no issue open):` and the error: a failed download of less than three days opens no issue and keeps none open, and after more than three days it is also the cause "no successful fetch ... (more than 3 days)". A cause that a later failed download left in place (a refresh that failed after a download) names the run where it failed. The closing comment `No cause remains for this source in the run <url>.` carries the second part too when the download still fails. The job closes the issue only on the first run where the source has no cause: a source with two causes stays open until both end. When a source has two or more open alert issues (for example one opened by hand with the same title and label), the job keeps the one with the lowest number, because it holds the history. In the same run it closes each other one with a comment that names the kept issue (`#<number>`) and says that the alert goes on there, with or without a cause. A successful fetch ends only the cause "no successful fetch for more than three days", not "no new day stored" of a context source (7 days for Stanford, 14 days for EUvsDisinfo), which ends when a run stores a new day. The job needs the Data job to succeed, and the Close failure job does not touch this label. The heartbeat pings after a run with no failed Data, Hugging Face publish or Source alerts job, even when a source has a cause: it shows that a run succeeded, not that each source is fresh.

On a failure issue, open the linked run and follow the table above. On a
heartbeat alert, check the run list of `data.yml` in Actions, the invocation log
of the external scheduler and the expiry of its token. If the last daily run is
green, check that `HEARTBEAT_URL` is the address of the monitor. A manual run
with `scheduled` true (`gh workflow run data.yml -f scheduled=true`) starts a
missed daily run.

The external scheduler lives outside this repository. It sends the dispatch
call of `data.yml` with `scheduled` true at 04:17 UTC. Its GitHub token has the
repository permission "Actions: write" on this repository only. Create a new
token before the old one expires, and put it in the scheduler, not in the
repository settings.

## Rotate a credential

- Docker Hub token: create a new token with Repo Read & Write scope, run
  `gh secret set DOCKERHUB_TOKEN` (it prompts for the value), then delete the
  old token.
- Heartbeat address: in the monitor, create a new heartbeat or rotate its
  address, then run `gh secret set HEARTBEAT_URL`.
- Render hook: in Render, Settings, Deploy Hook, click Regenerate Hook. The old
  URL stops working at once. Copy the new URL and run
  `gh secret set RENDER_DEPLOY_HOOK_URL`.
- EUvsDisinfo address: ask EUvsDisinfo for the new address, then run
  `gh secret set EUVSDISINFO_API_URL` (it prompts for the value).
- EUvsDisinfo key: ask EUvsDisinfo for a new key, then run
  `gh secret set EUVSDISINFO_API_KEY` (it prompts for the value).

## Roll back

- App: deploy an earlier image. Copy the hook URL from Render (Settings,
  Deploy Hook), take an earlier tag from Docker Hub, and run:
  `curl -fsS --get --data-urlencode "imgURL=docker.io/<user>/<repository>:<tag>" "<deploy hook URL>"`.
  Take the tag from Docker Hub: it also depends on the snapshot revision, which
  the git history does not hold. The "Name the image" step of the Docker image
  job prints it ("snapshot revision ...").
  This lasts until the next push to `main` that changes an image file and reaches the Deploy job. To keep the earlier version, `git revert` the bad change on `main` in a pull request.
- Data: set `HYBRID_TRACKER_REVISION` on the Render service to an earlier
  dataset revision (see [Dashboard data](#dashboard-data)). The app then
  reads that revision. For a live source, the next publish moves `main` of the
  dataset again, so unset the variable to follow `main`.

## Release

The version is written by hand in `pyproject.toml` only. The package reads it
from its metadata (`tracker.__version__`).

A release comes at the end of each milestone, when its last issue closes. It
covers each change merged since the last release, from any milestone. Until
1.0.0, each release raises the minor version (0.2.0, 0.3.0). The code version
and the data version are two separate lines: a data version does not set the
code version (records 0003 and 0007).

`CHANGELOG.md` follows [Common Changelog](https://common-changelog.org/). The
file changes only in a release pull request.

- The file has the heading `# Changelog` and then only releases, newest first.
  It has no `[Unreleased]` section. A release heading is `## [X.Y.Z] - YYYY-MM-DD`,
  and the version links to its GitHub release.
- The categories come in this order: Changed, Added, Removed, Fixed. In a
  category, the breaking changes come first, then the data entries, then the
  other changes, newest first. A breaking change has the prefix `**Breaking:** `.
- An entry is the description of the commit in the imperative mood, and ends
  with one link to its commit. It has no type, scope, pull request number or
  author name.
- A data entry has the prefix `**[Data X.Y.Z](<card section>):**`, from the
  trailer `Data-Version` of the commit. A major data version also has the
  prefix `**Breaking:** `.
- The sections of the file are the notes of the GitHub release. They hold only
  a notice and change groups. Facts that are not changes go after the section,
  in the notes of the release only.

Steps:

1. In one pull request, set `version` in `pyproject.toml` and run `uv lock`.
2. Write the draft of the new release and add it at the top of `CHANGELOG.md`:
   `uv run git-cliff --unreleased --tag vX.Y.Z --prepend CHANGELOG.md`. The
   draft reads the merged commits, and needs the full history and the tags.
   For the first release under these rules only: also remove the `[Unreleased]`
   section, its link line at the end of the file, and the four lines of text
   between the `# Changelog` heading and the first section. Take from the
   `[Unreleased]` text the facts that a commit title lacks.
3. Edit the draft by hand: remove noise (a `build` commit that changes only
   development dependencies), rephrase an unclear entry, merge related changes,
   skip changes that cancel each other, move an entry whose category is wrong
   (a `feat` that changes an existing behaviour), and add the entries of the
   changes with a hidden type that users see (a `docs` commit for a new
   documentation). Keep one commit link at the end of each entry.
4. Commit the change of `version`, `uv.lock` and `CHANGELOG.md`, with the commit
   that sets the new version as the last commit. Then run
   `uv run python scripts/check_changelog.py`. The check reads the committed
   history, so it sees the new version only after this commit. In this pull
   request it fails until each data version up to this commit has its data
   entry in the file.
5. Squash-merge it with a Conventional Commits title, then pull `main`.
6. Tag the squash commit: `git tag -a vX.Y.Z -m "vX.Y.Z" && git push origin vX.Y.Z`.
7. Publish the release with the section as its notes: copy the section of
   `CHANGELOG.md` to a file, then run `gh release create vX.Y.Z --verify-tag --notes-file <file>`.
8. Check that the release page shows the notes.

To see the changes not yet released, run `uv run git-cliff --unreleased`.

A trailer forgotten on `main` is fixed by a pull request that adds a
`commit_preprocessors` line for that commit in `cliff.toml`, because the
history of `main` is never rewritten.

## Security

Every action in `.github/workflows` is pinned to a full commit SHA, with the
full version in a comment on the same line, for example
`actions/checkout@<sha> # v7.0.1`. A tag can be moved to other code, a SHA
cannot. Dependabot updates both the SHA and the comment. To add an action, take
the commit SHA of the tag (for an annotated tag, the commit it points to) and
write the version as `# vX.Y.Z`.

The build backend is pinned too. `[tool.uv] build-constraint-dependencies` in
`pyproject.toml` fixes `uv_build` to one exact version with the `sha256` of
each wheel of that release (no hash of the sdist, which builds with an unpinned
`maturin`), and `uv.lock` records them. A uv whose own backend is not that
version downloads the pinned wheel and stops on a hash mismatch. The pin is the
version of the uv stage of the `Dockerfile`, so the image build keeps the
bundled backend and downloads nothing. To move the pin, for example after a
Dependabot pull request on that uv stage:

1. Set the new version in `build-constraint-dependencies`, with the `sha256` of
   each wheel from `https://pypi.org/pypi/uv-build/<version>/json`.
2. Keep the version inside the range of `[build-system] requires`. Move the
   range first when it does not hold the new version, or every build stops.
3. Run `uv lock`, and commit `pyproject.toml` and `uv.lock` with the
   `Dockerfile`.

Two rules keep the job token away from third-party code:

- Each `actions/checkout` step sets `persist-credentials: false`, so the token
  is not left on the runner for the later steps (npm install scripts, Python
  packages, actions). A checkout that keeps the token says in a comment which
  later step of its job needs it, for example a `git push`.
- A job gives `GH_TOKEN` only to the steps that run `gh`. An `env` at job level
  is allowed only when the job has one step.

These repository settings are on: code scanning default setup (languages
`python` and `actions`), secret scanning with push protection, and private
vulnerability reporting, the dependency graph, Dependabot alerts, Dependabot
security updates and grouped security updates. Grouped security updates put the
security updates of each ecosystem, across directories, in one pull request, so
one CI run replaces several. They need the dependency graph, Dependabot alerts
and Dependabot security updates to be on first. Code scanning uses the default setup, so do not add a
CodeQL workflow: the two are mutually exclusive. The policy is in
[`SECURITY.md`](https://github.com/tryph0n/hybrid-tracker/blob/main/SECURITY.md)
at the repository root. Keep it outside `docs/`, because Sphinx warns about a
document that is in no `toctree`, and the docs build fails on a warning.
