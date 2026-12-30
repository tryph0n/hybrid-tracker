# 0005. Front end, pages and design rules

Status: Accepted.
Date: 2026-11-26.

## In short

We keep Streamlit as the front end. Only `src/app/` and the two entry points,
`src/streamlit_app.py` and `src/start.py`, import it. The data, the filters, the
charts and the translations are in `src/tracker/` and run without it, so another
front end can replace the app.

- A static front page covers two limits. It opens at once while the free Render
  service takes about one minute to restart, and it carries the link preview,
  which Streamlit cannot set.
- English is the default language, and gettext gives the French.
- Each page answers one question. Only the Overview sums up the other pages, and
  it links to them.
- Each domain has one fixed colour in each theme. The title of a chart says what
  the chart counts, not a conclusion, and the page gives the limits of the counts.
- The interface never says that a state did something. It says who attributed it.

The page [Change the app](../app.md) gives the files and the rules of the app as
they are now.

## Context

The dashboard grows from one page to seven pages in two languages, with a
static front page. One written record fixes the rules first. Then each page
follows the same design, and the front end can be replaced later.

> Seven is the number of pages at the date of this record. The app has more pages
> now: [`navigation.py`](https://github.com/tryph0n/hybrid-tracker/blob/main/src/app/navigation.py)
> lists them.

Facts that the decision depends on:

- A free Render service stops after 15 minutes without traffic and needs about
  one minute to restart ([Render docs](https://render.com/docs/free)).
- Streamlit serves one fixed HTML shell, titled "Streamlit" in its
  [`index.html`](https://github.com/streamlit/streamlit/blob/1.69.0/frontend/app/index.html)
  (tag 1.69.0, the version in `uv.lock`). `st.set_page_config` cannot set a
  description or Open Graph tags. The requests are open
  ([#16634](https://github.com/streamlit/streamlit/issues/16634),
  [#6567](https://github.com/streamlit/streamlit/issues/6567)).

## Decision

We keep Streamlit as the front end, with the code arrangement, the languages,
the pages, the design rules and the wording rules below.

### Front end

Streamlit stays. Its ready-made filters, tables and controls are what data
exploration needs, and coding them by hand would rebuild what exists.

### Its two limits

| Limit | Fact | Cover |
| --- | --- | --- |
| A server that sleeps on free hosting | A free Render service stops after 15 minutes without traffic and needs about one minute to restart. | The static front page, built by the data run (#73), opens at once and shows the main figures while the service sleeps. The wake request (#77) starts the dashboard while the visitor reads, which shortens the wait. |
| No link previews | Streamlit serves one fixed HTML shell. `st.set_page_config` cannot set a description or Open Graph tags. | The static front page (#73) carries the link preview. |

The static front page covers both limits: it is instant and it carries the
preview. The wake request does not remove the wait: the first dashboard visit
can still wait while the service starts.

### Code arrangement

- Only `src/app/` and the entry points `src/streamlit_app.py` and `src/start.py`
  import Streamlit, so that replacing it later stays simple.
  `tests/test_layers.py` checks it.
- Data loading, filters, calculations, chart functions and translations live
  in `src/tracker/` and run without Streamlit.
- The state of a view (page, filters, language) is one small object that can
  be read from a URL.
- Fallback if Streamlit must go: a new front end on the same core. The static
  front page already proves that at each build.

### No layer over widgets

Pages are thin, not generic. A widget layer would rebuild a framework for a
need that may never come.

### Languages

English is the default. French comes through gettext catalogues, because
gettext is plain Python and works inside Streamlit.

### Pages

Each paragraph gives the question of the page, its charts and its filters, as
its ticket states them.

- Overview ([#65](https://github.com/tryph0n/hybrid-tracker/issues/65)): a
  visitor must understand the state of the data in ten seconds. Four headline
  figures (Incidents, Last 30 days, Countries affected, Officially attributed),
  the block "Place given by the sources" with the count tiles of the split, the
  five latest incidents and a timeline by domain (since #580, also the incidents per
  domain, the countries affected and the states named). The
  ticket states no filter of its own: filter values come from the shared view
  state, and the 30-day figure ignores the period filter.
- Geography ([#66](https://github.com/tryph0n/hybrid-tracker/issues/66), named
  Map until #566): where did the incidents happen, at each level of place
  precision: at a point, in a country, or with no country. Every chart one below the other, each with its detail
  blocks or its note under it: the points map, the bars of the incidents in a
  country only (horizontal stacked bars, one for each country, the largest total
  at the top and its total at the end of the bar; the 15 countries with the most
  incidents, or all of them with a toggle; a table of the same countries under
  the card), the countries map, with a
  link under its note to the ranking of the Countries affected page; under the split
  line, count tiles that open the Incidents page on all the incidents, on the
  incidents at a place, in a country only and with no country, each only when
  it has incidents. Both maps take the filters of the
  entry point.
- Actors ([#101](https://github.com/tryph0n/hybrid-tracker/issues/101)): what
  is linked to each state, and who made the link. One panel per state, each
  with a timeline, the domain mix and the countries affected, split by
  attribution level, and one panel for the incidents with no state named. The
  panels are ranked by incidents, "No state named" among them, and the first
  one is open. A table of every state, with the count of each level, and of "No
  state named" stands at the top, in the order of the panels, and each open
  panel of a state ends with a link to the incidents of that state on the Incidents
  page. The panels follow the filters of the entry point. The page ends with
  the block "Groups named by the sources": the threat groups that the passing
  rows name, each with its incidents, its sources, its aliases and its country
  of origin as a publisher gives it, and a search on the names and aliases.
- Countries affected ([#67](https://github.com/tryph0n/hybrid-tracker/issues/67), named
  Countries until issue #577): how
  does one country compare with the others. A country counts the incidents that
  a source gives it, where the source places the incident or as its target. The
  page opens on a ranking table that shows the raw count (and, until issue
  #752, the incidents per million inhabitants beside it), with bars, and the main
  domain of each state. Under
  the heading "One country": figures, timeline, domain mix and latest incidents of
  the chosen country, with a link to its incidents on the Incidents page. The
  filter is a country selector, driven by the URL.
- Incidents ([#68](https://github.com/tryph0n/hybrid-tracker/issues/68)): how to
  reach the incidents behind a figure, check the source and take the selection
  away. The ticket states no chart: a sortable table, a detail panel and a CSV
  download. Filters: a search box over title and place, a filter by place (all,
  at a place, in a country only, with no country), and all the filters of the
  entry point. The search and the place stay after a switch of page.
- Data and method, and About
  ([#102](https://github.com/tryph0n/hybrid-tracker/issues/102)): where the
  data comes from, how fresh it is, and what is counted and what is not. A
  sources table and a chart of the period that each source covers. The ticket
  states no filter. The About page states the maintainer, the licences and how
  to contribute, with no chart and no filter.

### Design rules

- One fixed colour per domain, in light and dark. The colours are checked for
  colour-blind separation (the check of #36).
- At most eight series per chart.
- Every chart has a title that says what the chart counts, for example
  "Incidents per month", not a conclusion such as "Drone incidents
  are rising". Reason: the interface shows what the data records, not an
  interpretation.
- Every chart has a caption that states its limit. A count follows source
  coverage, and a reader must not take a chart for more than it shows.
- Every chart sits in a card: one bordered block that holds its heading, its
  toggle and its key (when it has them, between the heading and the chart),
  its chart, its credit, its note, its captions, its link and its help blocks,
  in this order.
  Reason: a frame says "this is one unit", so the reader sees what belongs to
  the chart. The note in a card is body text with no frame, because a frame in
  a frame draws two borders. A note with no chart keeps its own bordered
  block. A section with several charts keeps its heading, its split line and
  its count tiles outside the cards, because they count all the charts of the
  section. A chart in an expander has no card, because the expander is already
  its frame.
- The heading levels follow the structure of the page: one h1, the title of the
  page; each section is h2 (`st.header`); each sub-section of a section is h3
  (`st.subheader`). No heading is more than one level below the one before it,
  and no text in markdown starts with `#`, so that each level comes from one
  Streamlit call. A heading with an anchor keeps the same anchor when its level
  changes. A block that two pages share takes the level of its heading from
  its caller. Reason: a reader who moves by headings, with a screen reader for
  example, finds the structure of the page from the levels, and a skipped level
  hides it (WCAG 2.2, 1.3.1 and 2.4.6). The heading "Filters" of the sidebar
  stays h2, because a level that goes down skips no level.
- Every row of figures or count tiles is drawn by one function,
  `blocks.tile_row`: a grid (`st.grid`) of at most four columns, none narrower
  than 190 px, with a border on each cell that holds one container with no
  border, as high as the cell, that spreads the figure at the top and its link
  at the bottom (note of 2026-12-22, Part 1). A page gives it the data of its
  tiles, not widgets. Reasons: a tile then has one width and one height on every
  page, and a row of three keeps the column width of a row of four; the border
  is the border of the cell, so a link sits in the frame of its figure and a
  tile looks the same with or without a link, and the figure has no border of
  its own, because a frame in a cell draws two borders; the cells of a row have
  the height of the tallest one; at 190 px no label, value or link of a tile is
  cut, in English and in French (measured in a browser at 390, 430, 768, 1100
  and 1280 px on 2026-12-26), and a window of 1280 px still has four columns,
  where the default width of about 200 px keeps three. At 1100 px with the
  sidebar open, and at 768 px, a row of four wraps 3 + 1, because the grid drops
  one column at a time. A new label must fit in about 136 px and a new link in
  about 118 px, in both languages. The function takes the fields that the tiles
  of the site use and no widget options. It draws every change in grey, whatever
  its sign, because a colour would judge a change that the page only states, and
  it shows the base period of the change in a caption under its number when the
  tile gives one.
- A table is never in a card. Reason: a table draws its own frame, and a card
  around it draws two frames. A selector and its table sit under the card of
  their chart.
- The help blocks of a chart are compact expanders, closed when
  the page loads. Reason: a compact expander has no frame, so it does not draw
  a frame in the card. An expander that holds a table keeps the default type.
- The content of every page sits in the one column that the entry point draws,
  centred and at most 1440 px wide (`width=CONTENT_WIDTH`, 1440 px,
  `src/streamlit_app.py`). A page does not set its own page width. Reason: on a wide screen a table or a
  chart then ends at the edge of the column on every page, and a new page
  follows with no extra work.
- A text page (About, Credits, Data and method) passes `width=TEXT_WIDTH`
  (680 px) on each `st.markdown` and `st.caption` call, as an argument and
  never by a replacement of `st.markdown`, which every session shares. Reason:
  a line of prose should stay near 80 characters (WCAG 2.2 1.4.8); tables,
  charts and links are data, not prose, and keep the full width.
- No page draws a divider between its sections. Reason: the cards and the
  headings mark the sections, and each divider adds about 110 px of empty space
  at 1400 px. Only a line that marks the end of every page, such as the top
  line of a common footer, may be a divider.

### Custom CSS

This rule covers the CSS that the app sends to the page. It does not cover a
script that `st.html` runs and that sets no style (today only the script that
sets the language of the page, in `src/app/language.py`, the script that keeps the
page on the section of its address, in `src/app/section_links.py`, the script that
makes the charts print whole, in `src/app/print_charts.py`, and the script
that moves the Incidents page to the detail of a chosen incident, in
`src/app/page_incidents.py`, sent in an `st.iframe`). It does not cover the
markup inside a chart figure either: Plotly draws it inside the chart, with the
colours that the chart functions take for the current theme.

The facts below were checked on Streamlit 1.69.0, the version in `uv.lock`.
Point 6 checks them again at each upgrade.

1. Use CSS only when no theme option in `.streamlit/config.toml` and no
   parameter of a Streamlit command does the job. Reason: theming follows the
   light and the dark theme and survives upgrades. The Streamlit docs say:
   "Theming applies consistently to every element, while CSS selectors depend
   on Streamlit's internal HTML structure, which can change between versions."
   ([Best practices, "Style your app with theming"](https://docs.streamlit.io/develop/concepts/design/best-practices#style-your-app-with-theming)).
2. Send CSS only with `st.html`, with a body made only of `<style>` blocks,
   never with `st.markdown(unsafe_allow_html=True)` or a `<link>`. Reason: the
   `st.markdown` docstring says "If you need HTML or CSS without Markdown, use
   `st.html`."
   ([`markdown.py` L208-L212](https://github.com/streamlit/streamlit/blob/1.69.0/lib/streamlit/elements/markdown.py#L208-L212)).
   For a body of style tags only, "Streamlit will send the content to the event
   container instead of the main container to avoid taking up space in the
   app." ([`html.py` L94-L97](https://github.com/streamlit/streamlit/blob/1.69.0/lib/streamlit/elements/html.py#L94-L97)).
   And `st.html` cleans its body with the HTML profile of DOMPurify
   ([`dompurifyHooks.ts` L69-L74](https://github.com/streamlit/streamlit/blob/1.69.0/frontend/lib/src/components/elements/Html/dompurifyHooks.ts#L69-L74)),
   whose list of HTML tags has `style` and no `link`
   ([`tags.ts` L3-L123 at DOMPurify 3.5.1](https://github.com/cure53/DOMPurify/blob/3.5.1/src/tags.ts#L3-L123)),
   so a `<link>` is removed.
   The app also uses no custom component of Streamlit (`streamlit.components`):
   a component takes raw CSS and can mount it in the page, and
   `test_no_file_of_the_app_uses_a_custom_component_of_streamlit` fails for a
   file that uses one, so a first one must change this rule before it ships.
   The test does not find a name built at run time (`getattr`, `importlib`).
3. Each selector is one bare `.st-key-<key>` class, for a key that the code
   sets, with no descendant, child, tag, attribute, `data-testid`, `.st<Name>`
   or `st-emotion-cache-*` part. An element with no `key` parameter goes in
   `st.container(key=...)`. Reason: the key class is the only hook that the
   Streamlit docs name, and they add: "This is more robust, but the exact HTML
   structure still isn't guaranteed to stay the same between versions."
   ([Best practices, "Style your app with theming"](https://docs.streamlit.io/develop/concepts/design/best-practices#style-your-app-with-theming)).
   The class has already sat on another node than the element
   ([streamlit#10674](https://github.com/streamlit/streamlit/issues/10674),
   fixed in 2025).
4. Set only layout properties: width, height, their minimum and maximum,
   overflow, margin, padding, gap and alignment. Set no colour, font, border or
   shadow, and use no `var()`, `prefers-color-scheme` or `light-dark()`. Reason:
   the page has no theme variable, because "Streamlit automatically injects CSS
   Custom Properties into a wrapper element around your component instance."
   ([Components v2 theming, "Accessing theme values"](https://docs.streamlit.io/develop/concepts/custom-components/components-v2/theming#accessing-theme-values)),
   and only there
   ([`ThemeCssProvider.tsx` L24-L28](https://github.com/streamlit/streamlit/blob/1.69.0/frontend/lib/src/components/widgets/BidiComponent/ThemeCssProvider.tsx#L24-L28)).
   The text of the CSS stays the same when the reader switches the theme, so a
   colour fits one theme only. `prefers-color-scheme` and `light-dark()` follow
   the operating system, not the theme menu of the app
   ([streamlit#6456](https://github.com/streamlit/streamlit/issues/6456), open).
5. CSS for every page goes in the entry point `src/streamlit_app.py`, before
   `page.run()`, the call that runs the chosen page. CSS for one page goes in
   that page, sent on every run that draws the element it styles. Reason: at
   the end of each run, the frontend removes the elements that the run did not
   send again
   ([`AppRoot.ts` L349-L377, `clearStaleNodes`](https://github.com/streamlit/streamlit/blob/1.69.0/frontend/lib/src/render-tree/AppRoot.ts#L349-L377)),
   and a switch of page keeps only the elements of the entry point
   ([L319-L342, `filterMainScriptElements`](https://github.com/streamlit/streamlit/blob/1.69.0/frontend/lib/src/render-tree/AppRoot.ts#L319-L342)).
6. Functions build every CSS string, a plain test checks each one against
   points 2 to 4, and the
   [release notes of Streamlit](https://docs.streamlit.io/develop/quick-reference/release-notes)
   are read for CSS changes at each Streamlit upgrade. Reason: CI has no
   browser, so it checks the text of the CSS, not its effect. The checks are in
   `tests/test_css.py`, and the page "Run the checks" gives the
   [upgrade step](../checks.md#upgrade-mermaid-or-streamlit).

Tests also hold the list of the uses of `st.html` and `st.iframe` in the app
(`st.iframe` can run a script with access to the page, so it can send markup
and scripts like `st.html`), also under another name or only read, with one
entry for each use. A new use goes on the list only after a review of its
markup against the six points, with no `style` attribute. The tests do not read
the markup, which is built at run time, so a `style` attribute added later
inside a listed use is found only by review. The scans find the usual forms of a
mistake, not a call hidden on purpose: the code of the app has only trusted
authors, and a static scan cannot find each form of a call.

#### Accepted exception: the points map

The points map is the one accepted exception to the rule on custom components in
point 2. Its module is `src/app/points_map.py`, and `tests/test_css.py` accepts no
other file.

Reason: when a filter changes, Streamlit builds the chart again and the reader
loses the zoom and the place of the map
([streamlit#8882](https://github.com/streamlit/streamlit/issues/8882)). No
parameter of `st.plotly_chart` prevents this; a component does.

The view stays for each change, except a change of the "Countries" filter: the map
then goes to the picked countries, or to the start view when none is picked. A link
that holds countries opens the map on them.

Point 2 forbids components because they take raw CSS. This one gets no CSS and no
HTML from Python, and its script sets styles only on its own elements.

Point 2 also says that a first component must change the rule. This exception takes
the place of that change, so point 2 stays as it is for every other file. When
Streamlit keeps the zoom and the place by itself, and the map still goes to the picked
countries with `st.plotly_chart`, the component, this exception and the one in the test
are removed, and the page uses `st.plotly_chart` again.

### Wording rules for attribution

The interface never states that a state did something. It states who
attributed it. A wrong attribution harms people and the credibility of the
project.

## Alternatives rejected

- A static site generated in Python (Jinja2, Plotly). It is instant and free,
  but the filters, tables and controls would be coded by hand.
- Streamlit in the browser ([stlite](https://github.com/whitphx/stlite)). Each
  visitor's browser must download and start a Python runtime, which is heavy
  for phones.
- Quarto dashboards. They have no translation catalogues.
- Observable Framework and Evidence. They add a JavaScript or SQL codebase to
  maintain.

## Consequences

- Each page ticket follows the pages, the design rules and the wording rules
  of this record. The core modules without Streamlit (#76) follow the code
  arrangement.
- The first visit after a sleep takes about one minute. The static front page
  opens at once, and the wake request shortens that wait.
- The dashboard itself has no link preview. The static front page covers it.
- Review the decision if Streamlit must go: the fallback above applies.
- CI checks the text of the CSS, not its effect. Only a look in a browser
  shows that a box scrolls, that a style of Streamlit does not override a
  property, or that the key class still sits on the node it styles after an
  upgrade.
- With no colour in CSS, a tinted card, a coloured border on one element or a
  colour per table cell drawn by CSS cannot be built. Use theme options,
  `pandas.Styler` and column configuration for tables, and the colours of the
  chart itself, or wait for a native option.
- Parts of the screen with no key (the page header, the menu of pages, the
  toolbar) take no CSS under the rule. Only theme options and `[client]`
  options reach them.

## Changes

These notes stood before "Context" until 27 December 2026, so "below" can point
to a section that is now above.

2026-12-30: issue #877 lets one filter move the points map. Since issue #842 the view
stays at each change, so a reader who picked Cyprus still saw the whole of Europe, and on
a phone Cyprus was outside the map. A change of "Countries" now moves the map to the
picked countries, because the reader then asks for a place; no other filter names one.

- The largest zoom is 7: closer, a small state such as Malta fills the map and the reader
  no longer sees where it is.
- The view of Spain holds the Canary Islands, which the countries map does not draw,
  because some incidents are there.
- The view of Cyprus holds the north of the island, a separate shape that the file of the
  countries map does not have.
- A picked country that the countries map does not draw has no box. It does not move the
  map, and alone it gives the start view.

2026-12-29: issue #842 accepts one exception to the rule on custom components in
"Custom CSS": the module `src/app/points_map.py`, which draws the points map with a
component of Streamlit so that the zoom and the place stay when a filter changes.
Point 2 does not change; the exception is written apart, after the six points. The
component gets no CSS and no HTML, and it ends when Streamlit keeps the map by itself.
The app also serves the plotly.js file of the installed `plotly` package from
`src/static/`, for this component.

2026-12-28: issue #865 gives the GNSS layer of the points map two sizes of cell. At the
opening view (zoom 2.7) a cell of about 45 km (H3 resolution 4) is 6 px wide, so the
levels are hard to read and a cell is hard to aim at. Under zoom 3.5 the map now
draws cells of about 120 km (resolution 3), 16 px wide at zoom 2.7; from zoom 3.5 it
draws the small cells. The limit is 3.5 because at zoom 3 a small cell is still only
8 px wide. There is no third size: it would show under zoom 2 only, and cells of
about 320 km hide 21% of the high cells. A larger cell takes its share from the sums
of the counts of its small cells, not from an average of shares, and follows the same
rules for its level and its outline.

- What the larger cells hide: for all time, about 15% of the high small cells lie in a
  larger cell that is not high, and 4% to 5% for the other periods. A larger cell can
  also cover a place with no data. The legend says both, and the hover gives the small
  cell, then the larger cell around it, at every zoom. Near an edge, the hover can name
  the neighbour of the larger cell under the pointer, because about 7% of the area of
  the small cells is outside the hexagon of their larger cell.
- Why the switch is in the map style: Streamlit 1.68.0 sends no zoom event to the app,
  and a new figure puts the map back at its opening view. A trace of plotly.js 4.3.0 has
  no zoom limit, and a script on the page needs private parts of Plotly. The layers of
  the map style have `minzoom` and `maxzoom`, which are public options of MapLibre.
  `layout.map.layers` was tried: it has no hover, and it holds the shapes in the figure,
  so a cached map takes 2.30 MB (with two larger sizes) against 1.02 MB.

The decision does not change.

2026-12-30: issue #880 makes the charts of `st.plotly_chart` print whole. Streamlit
1.69.0 prints a Plotly chart at the width that it has on the screen, and its print
styles say that the drawing layers "have no viewBox, so a plot wider than the printed
column is cropped at the right edge rather than scaled". A window wider than the paper
cut the last months, the legend and the end of the bars. A script of `st.html` in
`src/app/print_charts.py`, for all the pages, gives each drawing layer (`.main-svg`) a
`viewBox` of its own size at `beforeprint` and takes it off at `afterprint`. It sets no
style. A chart then prints whole but small, with an empty band above and below,
because Streamlit says that its charts "cannot re-render before the page prints". The
points map is not in its list: it has its own print. The
[upgrade step](../checks.md#upgrade-mermaid-or-streamlit) says when to remove the
script. The decision does not change.

2026-12-28: issue #851 makes a link to a section of a page end on the section.
Streamlit 1.68.0 scrolls to the heading one time, when it draws it. The tables above
do not have their height yet, so the heading then moves down, out of the window. No
option of Streamlit changes this. A script of `st.html` in
`src/app/section_links.py`, for all the pages, scrolls to the heading again each time
the page changes its height. It stops at the first click, key or scroll of the
reader, and it sets no style. Limit: the browser keeps no record of a turn of the
wheel from before the script starts, so a reader who turns the wheel in that short
time can go back to the section once. The
[upgrade step](../checks.md#upgrade-mermaid-or-streamlit) says when to remove the
script. The decision does not change.

2026-12-26: issue #820 (Part 2) shows the whole text of each tile and each page
link in a window of 390, 430 and 1280 px. Streamlit 1.68.0 cuts a label, a link
and the description of a change that are too long, and has no option to wrap
them, so the room and the words change:

- The narrowest column of a row of tiles goes from 160 px to 190 px. A phone of
  390 px then has one tile per row and a phone of 430 px two. 190 px is the
  widest column that keeps the four headline figures on one row in a window of
  1280 px, where the page has 810 px beside the open sidebar and the scroll bar.
  A column of 250 px would hold every old text, but the four figures would then
  wrap 3 + 1 at that size.
- The base period of a change ("vs. prior 30 days") is a caption under the
  change, because a caption wraps. The front page already shows it outside the
  chip of the change.
- A name that is still too long gets shorter words with the same meaning. The
  link to the Countries affected page is "Rank countries", also in the earlier
  notes. In French, the figure "Officially attributed" is "Attribution
  officielle" and the place "In a country only" is "Pays seulement". The links
  of the Actors page no longer name the Incidents page, and the French one of a
  state no longer says "de cet État", because the link opens that page and the
  expander names the state. For the same reason, the Overview link "See all
  states named" no longer names the Actors page, whose icon it shows.

A check of each page load in the browser tests fails on a cut text. The decision
does not change.

2026-12-26: issue #820 (Part 1) keeps the buttons of a chart off its texts. On a
touch screen plotly.js always shows them, at the top right of the figure, and on a
phone they lay over an entry of the legend:

- Each chart has a strip of 28 px at its top for the buttons, on the dashboard and on
  the front page. The legend starts under the strip, and the figures are 18 to 26 px
  higher, so each plot keeps its height in a window of 1280 px. On a phone or a
  tablet, a legend of more than one line takes its other lines from the plot. Fewer
  entries on the first line of the legend was not taken: the room beside the buttons
  depends on the language and the width.
- The icons of the buttons have one grey, #898781, in both themes, also under the
  pointer and for the active button (the Pan button of the countries map no longer
  shows that it is on): 3.59:1 on the light page and 5.00:1 on the dark one (WCAG 2.2,
  1.4.11, asks 3:1). A colour for each theme was not taken: a chart that is open when
  the browser changes theme keeps the colour of the old theme, about 1:1 on the new
  page.

A check of each page load in the browser tests fails on a text under the buttons and
on an icon under 3:1. The decision does not change.

2026-12-26: issue #253 notes that the static front page, "built by the data run"
in the table under "Its two limits", is also built by the deploy workflow and by
hand (`pages.yml`). The decision does not change.

2026-12-26: issue #790 renames the Events page to Incidents, in both languages,
because the page lists incidents, one line for each incident, and the data uses
"event" for a record of a source. The earlier notes and the other texts of
the record now say Incidents. The address stays `events`, so bookmarks and
shared links open the page. The column "Events" of the Sources table on the Data
and method page becomes "Rows", because it counts the rows of a source. The texts
that name a line that the app lists or counts say "incident", not "event". The
texts about a record of a source keep "event". The decision does not change.

2026-12-26: issue #789 adds a script that moves the Incidents page to the detail of a
chosen incident, sent in an `st.iframe` with fixed text and no style. The Custom CSS
rule does not cover it, as it covers CSS and not a script that sets no style. The
script sits in an `st.iframe` because a script in `st.html` runs once per element
(measured on Streamlit 1.68.0, ticket #789). The decision does not change.

2026-12-25: issue #771 moves `CONTENT_WIDTH` from `src/streamlit_app.py` to
`src/tracker/display/design.py`, the one reader of the design values, so the
static front page can use them too. The decision does not change, only the file
that holds the width.

2026-12-23: issue #752 removes the incidents per million from the Countries
affected page. The Population and Incidents per million columns of the ranking
and the three notes under the table go, and so do the World Bank population
table, its reader, its fetch script, the credit of the World Bank and the
registry of the datasets that only the app reads. Reason: the rate gave the
reader nothing useful, and the data that only it used had no other reader. The
ranking keeps its rank, country, Incidents bar and main domain. The note of
issue #625 (2026-12-21) that names the Incidents per million column stays as
history. The decision does not change.

2026-12-22: issue #697 changes the light basemap of the points map from the
image tiles of OpenStreetMap to the `bright` vector style of OpenFreeMap, and
names the places in the language of the page in both themes. Reason: the image
tiles draw the names in the local language, so no setting translates them, and
the vector tiles hold the names as data. `bright` has a blue sea and a light
land, as the old map; `positron` is grey, and `liberty` draws an image of the
relief under the land, so no contrast can be computed on one land colour. The
dark basemap stays the `dark` style. The app serves a changed copy of each
style from `src/static/` for each theme and language, and one module names the
provider (`tracker.display.basemap`). The credit under the map is the same in
both themes. The group numbers use `Noto Sans Bold` in both themes. The contrast
of a number is checked on the land colour that the style file gives.

2026-12-22: issue #597 adds the block "Groups named by the sources" (h2) at the
end of the Actors page, after the last expander, with a caption, a field "Name
or alias" and a table of the groups that the passing rows name: aliases, the
sources that name each group, the country of origin, who gives it and the
publisher's words. The search matches the name or any alias, alone and with no
regard to case. The aliases and the countries come from `threat_actors.parquet`;
with no table the block keeps the group, the incidents and the sources, and
says that the search covers the names only. Reason: a reader finds a group by
any of its names, and a group stays a statement of a source: the block links no
group to a state and changes no count of a state.

2026-12-22: issue #626 puts a table at the top of the Actors page, under the
captions and before the expanders, with the heading "States named by the
sources" (h2). It has every state of the selection and the row "No state named"
at the place of its expander: the rows of the Overview block of the same name
with no limit, drawn by one function (`blocks.states_table`) that both pages
call. The end of each open expander of a state gets the link "List the
incidents of <state>", which opens the Incidents page with the Actor filter on that
state alone. Reason: the reader had to open each expander to compare the states,
and to set the Actor filter by hand to list the incidents of one. The expanders
and their charts stay, because the charts of a state and a level need a full
row.

2026-12-22: issue #629 draws the bars of the incidents in a country only as
horizontal stacked bars, one for each country, the largest total at the top,
with the total of all domains at the end of each bar, and a fixed height for
each bar. The chart draws the 15 countries with the most incidents; above 15
countries, a toggle "Show all <n> countries" in the card shows them all. A table
under the card gives the same countries in the same order, with the count of each
domain. The upright bars, their sideways scroll and the grid of counts under them
go, with the only custom CSS of the app. Reason: about 40 countries made the chart
wider than a phone, its least width rested on estimates of the width of digits
and letters, and thin parts of a bar cannot show a count, which a table gives in a
form that a screen reader reads.

2026-12-22: issue #624 draws every filter of the sidebar and "Reset filters"
disabled, with the caption "This page does not use the filters" under the
heading, on the pages that use none (Data and method, Credits, About), and
hides the note under Period there. The list of these pages is in
`navigation.py`; the entry point gives the answer to the sidebar, which cannot
import `navigation` (a cycle). The filters stay drawn, so the sidebar is one
panel, the same on every page, and a drawn widget keeps its value with no other
setting. The Sources filter shows the short name of each source, with a help
that names the column "Short name" of the Sources table. Reason: a control that
does nothing made the reader think that the filters apply, and the chips cut
the long names.

2026-12-22: issue #631 removes the period slider of the Geography page. The
Period filter of the sidebar alone sets the period, as on every other page,
and the note on dates known to the month or year stays under that filter only.
Reason: two controls for one value made the reader wonder whether the page and
the sidebar filter the same data.

2026-12-22: issue #594 gives the detail of an Incidents line the words of the
table: the label of each code (Domain, Category, Status, Drone presence,
Attribution), the country and actor names, and the short name of the source.
The stored values stay one click away in the expander "All fields", one row
for each published column and one column for each source. Reason: the table
and its detail spoke two vocabularies for one incident, so the reader had to
open the definitions to join them.

2026-12-26: issue #72 adds the keys to the hint of the Incidents page: "With the
keyboard, move to the line and press Shift+Space." Reason: Space and Enter open
the cell and choose nothing, and no text of the page named the keys that choose a
line. The decision does not change.

2026-12-30: issue #552 lets an incident hold several rows of one source. The detail
gives the number of records and of sources ("2 records from 1 source"), and the first
and the last day when several records of the source that dates the line give them.
"All fields" then has one column for each record. The latest incidents of the front
page give the number after the name of such a source. Reason: with "1 source" alone,
two blocks of one source under one incident look like an error.

2026-12-22: issue #628 puts the hint of the Incidents page, "Choose a line of the
table to see what each source records.", in an information box right above the
table, drawn once the list is not empty and kept when a line is chosen. Reason:
a grey caption under a table that fills the screen is not seen before the
reader scrolls, and a box that comes and goes would move the table under the
cursor. The two download buttons stand in one horizontal container, CC BY
first, and the credits of each file follow under the row with the headings
"Credits of the CC BY file:" and "Credits of the CC BY-NC file:", because with
the buttons side by side no credit line is just under its button.

2026-12-22: issue #602 cuts the Incidents table to six columns: Date, Country,
What, Status, Attribution and Attributed by, with Date pinned, and Place after
Country only when the place choice is not "All". The other columns are hidden
with `column_order`, so the data keeps them and the column menu lists them.
Reason: 16 columns with the four sources need a long sideways scroll on a
phone. The latest incidents of the Overview and the table of a place on the
Geography page are unchanged.

2026-12-22: issue #598 (Part A) sets the width of a line of text to 680 px on
the About, Credits and Data and method pages: each `st.markdown` and
`st.caption` call of these pages passes `width=TEXT_WIDTH` (`app/blocks.py`).
Reason: a line of 940 px holds more than 100 characters, and 680 px comes
closer to the 80 of WCAG 2.2 1.4.8. Streamlit caps a width in pixels at the
width of its parent, so a narrow window is unchanged. Tables and charts keep
the full width.
Part B draws the language switch, the page and the common footer in one column,
centred in the main area and at most 1440 px wide (the content width of the
approved page designs), in the entry point so that every page, also a later
one, gets it. Reason: on a 2560 px screen the timeline and the tables stretched
over about 2100 px; a window of 1400 px or 390 px is unchanged, because
Streamlit caps a width in pixels at the width of its parent. The top menu of
pages stays across the header, because no parameter sets its width and the CSS
rule allows a selector only on a `.st-key-<key>` class.

2026-12-22: issue #69 (Part 4) gives the site a mark. The logo is the name of
the site on two lines as letter paths of Atkinson Hyperlegible Next in one
colour, #606AD6 (at least 3:1 on the page and the sidebar of both themes), and
the favicon is the initials "EH" in white on a square of the same colour. Both
are SVG files of `src/static/`, made for this project under the licence of the
code, with an entry in `NOTICE.txt`. The logo is a set of paths because
Streamlit draws it as an image, which loads no font. It shows at the top of the
sidebar. With the sidebar closed, the header shows the favicon (`icon_image`
of `st.logo`) and not the wordmark, because the wordmark folded one entry of
the menu into a "more" item at 960 px (owner check). The decision does not
change.

2026-12-22: issue #69 (Part 3) keeps the menu to six entries: Credits and About
get `visibility="hidden"`, so they leave the menu but stay pages that open from
their address and that the footer, Data and method and the About page link to.
Each page has its own document title, the page title then " - Europe Hybrid
Incidents Tracker", in the language of the session, set with a second
`st.set_page_config` after `st.navigation` because the page is known only then.
The Overview has the site name alone, as its heading. The browser tab, the
history and a screen reader name a page through this title (WCAG 2.2, 2.4.2).
`[client] showErrorDetails = "type"` shows a visitor the type of an error and
not its message or its stack. The decision does not change.

2026-12-22: issue #69 makes the footer common to every page. The entry point
draws it after the page, so a page added later gets it, and it shows also when no
incident matches. It starts with the one divider of the site, then a row of six
links with their icons (Data and method, Credits, About, Report an error, Source
code, Documentation) and the data line: the revision and its date, the refresh
line, the version of the app and the licences. The Overview leaves out the refresh
line, which it shows under its figures. The links to pages carry no query
parameter, so the filters of the session stay. The notice of the Hub that the
footer of the Overview gave now shows in the footer of every page. This replaces
the footer and the links of the note of #579. The decision does not change.

2026-12-22: issue #710 (Part 2) puts the help of a tile only in its "?" (the
`help` of `st.metric`). The block "What these numbers mean" under the Overview
figures goes, because it repeated the four helps word for word, and every tile
row has the "?" on each tile, so the place tiles of the Overview and of
Geography have one too, with the same words on both pages (`texts.place_help`;
the tile "All incidents" has the help of the figure Incidents). The "?" opens on
hover, on keyboard focus and on a touch tap, so the help stays reachable with
no mouse. In the order of the blocks of the note of issue #620 below, "What
these numbers mean" is gone: the refresh line follows the note on the last 30
days. The compact expanders stay for the help blocks of charts only
("How to read the counts", "Where each source stops").

2026-12-22: issue #710 (Part 1) puts "No state named" in the table of "States
named by the sources" as a row, ranked by its incidents among the states, and
the line under the table goes. The rows are the first five entries of the
Actors list, "No state named" at the place of its expander (after the states
with more incidents, before a state with the same count, last with 0
incidents), so a reader who opens the page sees the same first rows. Its
Official, Assessed and Claimed cells are empty, not 0, because no state is
named, so no level applies. When its place is after the fifth entry it is not
in the table. With no state named it is the one row, under "top 1", so the link
of the block sits at the level of the link of "Countries affected". The heading
counts every row. This replaces the rule that the line stays in the block, in
the note of 2026-11-26 below.

2026-12-22: issue #709 (Part 1) gives every card of the Overview and the
Geography page one form and short labels, because the links of a row of cards
were not at one level (a change line under a figure pushed its link down, a
long label wrapped onto two or three lines) and not all looked the same. One
card is one cell of `blocks.tile_row` that holds one container with no border,
as high as the cell (`height="stretch"`), that spreads its elements
(`vertical_alignment="distribute"`): the figure first, its link last, full
width and with no frame. The links of a row then sit at one level, with no CSS,
because a Streamlit parameter does the job. A card with no link keeps its
figure at the top. One list has one label on every page (WCAG 2.2, 3.2.4
Consistent Identification), and a short label does not wrap: "All incidents"
(the figure Incidents, the tile "All incidents" of the Geography page and the
link under "Latest incidents"), "Last 30 days", "By an authority", "Rank
countries" (the figure Countries affected and the links under the countries
notes of the Overview and the Geography page) and, for a place tile, the label
of its tile ("At a place", "In a country only", "With no country" or "At sea
only"). The link functions of `blocks.py` build the data of a card link
(`TileLink`) and `draw_link` draws it, so a later Streamlit that frames a page
link, fixes Ctrl+click or tells a history run from a click changes these
functions, not each page. This replaces the labels "List ..." of the note of
2026-12-21 below, which wrapped.
The three tiles of the Countries affected page take the same form and the labels
of the Overview figures ("All incidents", "Last 30 days", "By an authority"),
with the Countries filter on the chosen country, because a country name does not
fit in a short label and the selector above names it; the link under "Latest
incidents" is the link of the tile Incidents. A tile of 0 has no link. The
change of "Last 30 days" reads "vs. prior 30 days" on both pages, because the
figure itself counts the last 30 days.
The decision does not change.

2026-12-22: issue #709 (Part 0) makes each link that changes a filter a page
link, so a reader can open its list in a new tab; this replaces the rule of the
note of 2026-12-21 that such a link is a button. An open session ignores the
filters of the address, so a link that changes a filter carries a one-time
token, the parameter `go`. The sidebar applies the filters of the address on a
run whose address holds a token that the session has not used yet, then counts
the token as used: a filter that the address does not name takes its default, a
value that is not an option is dropped and an empty parameter empties a list,
as for a new session. A click on the menu clears the parameters, so it carries
no token and the filters of the session stay; back and forward bring the address
of an old entry, whose token is used, so the filters of the session win, as
before. A new tab is a new session and reads its filters from the address. Only
a link that changes a filter carries a token: the links that keep the filters of
the view change nothing on a click and keep their address. The token stays in
the address, because a write of the address on the first run would add a
history entry. It decides only whether the public filters of an address apply,
so it has no security effect. The decision does not change.

2026-12-21: issue #621 gives each headline figure of the Overview one link at
the bottom of its tile and renames the links of the count tiles, because a list
of the links of a page, as a screen reader gives it, said "List them" several
times with no object (WCAG 2.2, 2.4.4 Link Purpose (In Context)). The rules:
each link names its list, and a link that opens the same list has the same label
on every page (WCAG 2.2, 3.2.4 Consistent Identification): "List all the
incidents" (the figure Incidents, the tile "All incidents" of the Geography page
and the link under "Latest incidents"), "List the incidents at a place", "List the
incidents in a country only", "List the incidents with no country" (or "at sea
only" when the tile reads "At sea only"), "List the incidents of the last 30
days", "List the incidents with an official attribution" and "Rank
countries". One icon marks one kind of target on the whole site: `:material/list:`
for a list of incidents, `:material/leaderboard:` for the Countries affected
page. Every card link is a page link (`st.page_link`), also a link that changes a
filter (note of 2026-12-22 above). A "List ..." link opens as many incidents as
its figure or tile counts, because a reader checks a figure by its list, and a link to a list that is
empty is left out, because it shows only a message. Each link to the Incidents page
carries `where`, because without it the Incidents page keeps the place and the
search of the last visit. The figure "Last 30 days" counts the incidents of the
selected sources that publish with no delay, each dated by its first row among
these sources, because the Incidents page dates an incident that way when its
Sources filter holds these sources only; the link sets that filter. The note of
2026-12-15 below that names "List them" stays as history. The decision does not
change.

2026-12-21: issue #580 adds three blocks to the end of the Overview, after the
timeline: the card "Incidents per domain", then two blocks side by side,
"Countries affected" and "States named by the sources" (a section heading, h2,
with "top N" when the block has rows). Each sums up one page and links to it
("Rank countries", "See all states named"), as the note of issue
#579 asks. They show five rows each, because the Overview is a preview and the
full ranking lives on its page. The order of the rows is the order of the
pages, so a reader who opens the page sees the same first rows. The level
counts of a state stay on the Overview, because a count of incidents alone says
nothing on how much a source states. The bars run from 0 to the incidents of
the selection, so a bar is a share of the selection. They use the text colour of
the theme and not the primary blue, which is close to the blue of the Air domain,
so a bar under the domain chart would read as Air. The counts use the format
"%,d" and not "localized", because a browser set to French would show "1 821" in
a table next to "1,821" in a sentence. The two tables are in no card, because a
table draws its own frame. "No state named" was a line under the
table (since issue #710 it is a row of the table, see the note at the top). The
note of issue #620 below is true for the top of the page; the decision does not
change.

2026-12-21: issue #620 changes the top of the Overview. The four headline
figures are now Incidents, Last 30 days, Countries affected and Officially
attributed: Incidents is the total of the view, so the base of "Officially
attributed" sits next to it, and "Latest event" goes because the first line of
"Latest incidents" gives the same date. The count tiles of the split lose the tile
"All incidents" on the Overview (the Geography page keeps it, as it has no
figure Incidents) and sit under the heading "Place given by the sources"
(a section heading, h2), followed by the link "See them on the map
(Geography)", because a heading names a block and a link label is a verb and its
object. The link to the Data and method page leaves the top of the page, because
it stood between the figures and their explanation and it tells where the data
comes from, which is footer content; the page stays in the menu. The blocks come
in this order: title and intro, the four figures, the note on the last 30 days,
"What these numbers mean" (since issue #710 the help of each figure is only in
its "?", see the note at the top), the refresh line (it stays under the figures,
because
the common footer of issue #69 will not repeat it on the Overview), the place
block, "Latest incidents", the timeline. The reasons for the order: the block that
explains the figures sits right under them; the place tiles split the first
figure, so they come after the figures and their explanation; the latest incidents
answer "what is new" before the charts. The table
of the latest incidents has the columns Date, What, Country, Domain, so that the
title of each incident shows on a narrow screen. The note of issue #579 below stays
as history. The decision does not change.

2026-12-21: issue #698 takes the control "Sort by" off the ranking of the
Countries affected page and adds the column "Main domain" after "Incidents": the
domain with the most incidents of the state, with its number. The rank follows
the number of incidents, and a click on a header sorts the rows in the browser
with the ranks unchanged. The reason: a click on a header already sorts by any
column, and the ranking did not say which kind of incident touches a state. The
decision does not change.

2026-12-21: issue #625 puts the ranking of the Countries affected page before
the figures of one country. The page now reads: title and caption, the ranking
of the states (with the sort of issue #601), then the heading "One country" with
the selector and the panels of the chosen country. The Incidents and Incidents
per million columns of the ranking become bars that end at the largest value of
the column, and a link under "Latest incidents" opens the Incidents page on that
country (the Countries filter on that country alone, `where=all`); the Actors
link to the incidents with no attribution uses the same code and also carries
`where=all`. The reason: the ranking is the comparison that the page name
promises, it was the last block of a page of about 3,400 px, its rows showed
only numbers, and the reader had to filter the Incidents page by hand. The decision
does not change.

2026-12-21: issue #688 puts the expander "No state named" in the ranking of the
Actors page. The expanders form one list, ranked by incidents: "No state named"
comes after the states with more incidents than it and before the others, and a
state with the same count comes after it. With 0 incidents it is last. The
first expander of the list is open on load, whichever it is, and the others are
closed. Before, "No state named" was always last and the expander of Russia was
open when the selection had Russian incidents. The reason: most incidents name
no state, so the largest group of the page sat under states with a few
incidents. The caption on the count of the Incidents page moves into that
expander, under its link, because it explains the count of that list. The
decision does not change.

2026-12-18: issue #633 changes two dark domain colours: espionage goes from
#f0a0c8 to #f098c8 and cyber from #3fd0a0 to #3fc8a0; the other dark colours and
the light colours stay. The colour-blind check of #36 (Machado 2009, severity
100, smallest distance in CAM02-UCS between two of the eight colours, every
pair) gave 7.3 for tritanopia (information and espionage) on the old dark
colours, and 6.7 at the marker opacity 0.85 over the dark land of the points
map. With the new colours the smallest distance is 23.9, 11.7, 12.6 and 9.0
(normal, deuteranopia, protanopia, tritanopia) on the dark page, and 21.4, 10.5,
11.5 and 8.2 at the marker opacity over the dark land; each is about 8 or more.
Each colour except the grey stays at least 38.0 from the dark page in every
vision. The decision does not change.

2026-12-18: issue #632 draws the last bar of each timeline lighter while its
period is not over, and gives the stop labels a background. The bin that holds
the date of the data (`Loaded.revision_date`, not the date of today, because the
counts stop at the date of the data) is drawn at half opacity in each domain,
its hover says "Counts up to <date>; the period is not over.", and "How to read
the counts" adds one sentence on the Overview and Countries affected pages. A
lighter bar keeps its domain colour and reads as "not complete"; the hatch is
not used, because it already means an incident that names several countries on
the Geography page. Each label "<source> ends" takes the page colour of the
theme as its background, because a dashed line or a bar that crosses a text
makes it hard to read. The decision does not change.

2026-12-18: issue #593 sets the light colours of the charts for the new theme.
The domains take #0C5FB7 (air), #DE7109 (sabotage), #6E2A1A (violence),
#0096D7 (maritime), #247046 (cyber), #D6B355 (information) and #EC9CB6
(espionage); `other` stays grey. The light countries map takes a ramp from
#98B8CC (few incidents) to #192837 (many). The colour-blind check of #36 on the
new light colours (Machado 2009, severity 100, smallest distance in CAM02-UCS)
gives 19.8 for normal vision, 13.6 for deuteranomaly, 16.2 for protanomaly and
8.1 for tritanomaly. The dark colours do not change. The decision does not
change.

2026-12-18: issues #587, #637, #638 and #639 add the subsection "Custom CSS" to
the design rules: the app may send CSS only under six points, and tests check
the CSS of the app, list its `st.html` and `st.iframe` uses and refuse a custom
component. The reason: a colour in CSS fits one theme only, and a selector on an
internal part breaks at an upgrade. The decision does not change.

2026-12-18: issue #554 changed the points map: it draws one point for each
incident, and groups the close points of one colour into a disc with their
number up to zoom 5. A place and the list under the map do not change. The
decision does not change.

2026-12-17: issue #579 makes the Overview a synthesis of the other pages, not a
copy of them. Each block of the Overview sums up one page and links to it; it
may show the head of a page's list or its counts, but not a copy of its blocks;
a map stays only if it adds a synthesis. The Where section of the Overview
copied the Geography page block for block, so it goes: the split line, the line
of the places with no country, the heading, the small points map and its notes.
The link to the Geography page and the count tiles move up, under the headline
figures, where the Geography page also opens with them. The four headline
figures sit in four columns of one row, with one width and one height. The
table of the latest incidents shows five rows and the columns Date, Country,
Domain and What, and a link to the Incidents page replaces its count tile. A link
to the Data and method page follows the refresh line. The footer ends with the
links to the source code and to the documentation. The decision does not
change.

2026-12-15: issue #577 renames the Countries page to the Countries affected
page, because the Actors page also lists countries, and the name must tell the
two pages apart and match the Overview tile that counts the same field. The name
claims no target, because the sources do not always give one: a caption under
the title says that an incident counts in each country that a source gives it,
where the source places the incident (EODI, Leiden) or the country of its target
(CEDB, EuRepoC). The address path stays `countries`, the module stays
`page_countries.py`, the address parameter `country` and the session key
`country_chosen` keep their names, so the addresses already shared keep opening
the page. The Actors page says "countries affected" for the same field. The
decision does not change.

2026-12-15: issue #570 replaces the stacked links to the Incidents page of the
Overview and the Geography page with count tiles, because a clickable count is
a better door to its list than a line of text. Under the split line (on the
Overview, under the link to the Geography page), one bordered tile for each
part of the split shows the count, the label and one link "List them", in the
order of the split line and of the filter by place: all, at a place, in a
country only, with no country. A part with no incident has no tile. One tile of
all the incidents also replaces the link under the latest incidents. The tiles set
no colour and no CSS, so the theme colours apply. The decision does not change.

2026-12-15: issue #566 renames the Map page to the Geography page, because
the page shows where the incidents happened at each level of place precision:
at a point (the points map), in a country (the countries map and the bars of
the incidents in a country only) and with no country (a link to the Incidents
page), and the name "Map" promised maps only. The address path stays `map`, so
the addresses already shared keep opening the page. The bars of the incidents
in a country only stay on the page, because they keep these incidents apart
from the points map. The role "Map: the maps" of issue #560 becomes the role
above. The decision does not change.

2026-12-15: issue #564 takes the block of the incidents with no point and no
country (a heading, a line of the places and a table) off the Map page, because
a list of incidents is the role of the Incidents page. The split line no longer
says "(listed below)". Under the link to the Incidents page, one link opens the
incidents in a country only and one the incidents with no country (`where=country`
and `where=none`), each only when its part has incidents, and the Overview shows
the same two links. The decision does not change.

2026-12-15: issue #563 gives the Incidents page a filter by place, with the
choices all, at a place, in a country only and with no country, which keep the
incidents of the parts of the split line of the Map page. The filter is in the
address as `where`, with codes that do not change with the language. The search
and the place stay after a switch to another page and back, and a link to the
Incidents page carries `where=all`. The Incidents table has a Place column. The
decision does not change.

2026-12-15: issue #560 sets the rule that each page has one role, and that only
the Overview repeats blocks of other pages, as a summary; on another page a
link opens the page that holds the block. Issue #562 applies it to two pages.
The Overview no longer draws the Explore line, because the menu of pages lists
every page on every page, and on a narrow screen it is at the top of the
sidebar, which the button of the header opens. A link under the latest incidents
opens the Incidents page with the filters of the view. The Data and method page no
longer shows the two lines of the published datasets, because the About page
gives them with their licences; a link under "Published datasets" opens the
About page. The decision does not change.

2026-12-26: issue #788 moves the two dataset lines to the section "Published
datasets" of the Data and method page, each with its link to the Hub and its
licence, because the About page is not in the menu and a reader of the section
found one sentence and a link. A statement stays in one place, so the section
"Licences" of the About page keeps the licence of the code and the link to
Credits, and names the Data and method section for the datasets. The decision
does not change.

2026-12-26: issue #72 gives each chart a name and either a table or a link, on
the dashboard and on the front page (WCAG 2.2, techniques G73 and G14). The
rules for a chart, with their reasons:

- The table of a chart on Overview and Countries affected sits in an expander
  of the default type under its card, because a table is never in a card (rule
  of the tables, below). The expander is closed on load and draws its table
  only when it is open, as the expanders of Actors do, because the free host
  has little CPU.
- On Actors the charts are already in an expander, and Streamlit advises
  against an expander in an expander. So one switch for each group of charts,
  off on load, draws the tables of the group. A group that names no country
  has no countries table.
- A table has the same counts as its chart. Where a cell can be empty, a note
  above the table says that an empty cell means no incident. For a timeline, it
  also says that a week or month with no incident has no row.
- A table that a phone cannot show whole has a last sentence in its note: when
  the table is wider than the page, scroll it sideways to see every domain. At
  a width of 390 px the table of the months ends right after "Cyber", with no
  cut column and no scrollbar, so a reader can miss the counts of the hidden
  domains. Streamlit does not tell the script the width of the screen, so the
  sentence also shows where the whole table is in view, and its first words
  keep it true there. The front page has the same sentence and shows it on a
  narrow screen only.
- The two maps have a link and not a table, because a second copy of a long
  list on the same page helps no reader.
- The card of the points map on Geography holds the link "At a place" to the
  Incidents page, with the filters of the view, because the tile above has the
  same link, and a reader who goes to the map by its heading does not pass the
  tiles. Both have the same text, because one list has one label on every
  page. The card has no link when no incident has a point.
- The static front page has the same link under its points map, with the text
  "List the incidents on the map" and the address of the Incidents page with
  the choice "located" (`where=located`), which lists the incidents that have a
  point, the ones that the map shows. The text is not "At a place": the visitor
  of the front page sees a map and the sentence "8 of 18 incidents have a point
  on the map", and "at a place" is a word of the filters of the dashboard. The
  link stands alone, with no tile or card title that names the list, so its
  text says where it goes (WCAG 2.2, 2.4.4 Link Purpose in Context; record
  rule: each link names its list). The page has no link when no incident has a
  point.
- A chart whose table or link is already on its page gets no second one: the
  bars of the incidents in a country only (their table), the coverage chart
  (the Sources table) and the countries map (the link "Rank countries").
  The GNSS layer has no table, because its data is one value for each map cell.

The decision does not change.

2026-12-02: issue #315 changed the layout of the Map page. It replaced the one
wide map with a switch between incidents and countries by four charts: two
maps and two bar charts. 2026-12-08: issues #480 and #481 put every chart one
below the other, at every width: the points map, the bars of the incidents in
a country only, the countries map and the top 15. Each chart has its detail
blocks or its note directly under it, and no column is left on the page. The
bars of the incidents in a country only have the countries on the horizontal
axis, in a chart of fixed height. On a narrow screen the reader scrolls the
chart sideways, and the page does not. The incidents with no point and no
country have their own block with a table. The note of a chart is body text in
a bordered block under the chart: it is the caption of the design rule "Every
chart has a caption that states its limit". The decision (the front end, the
pages and the design rules) does not change.

2026-12-08: issue #496 put a grid of the counts under the bars of the incidents
in a country only, in the same figure: a row "All domains", then one row for
each domain, with each number under the bar of its country. The rows of
numbers show the domain series again as numbers, so they are not more series
under the rule "At most eight series per chart". The decision does not change.

2026-12-14: issue #537 gives the points map one marker for each place, with the
colour "Several domains" for a place with several domains, so the points map may
show nine colours: the eight domains and "Several domains". The decision does
not change.

2026-12-15: issue #561 removed the top 15 from the Map page, because the
ranking of the Countries page compares all 43 states with the same counts. The
countries section keeps the subheader, the countries map and its note, and a
link under the note opens the Countries page with the filters of the view. The
decision does not change.

2026-12-18: issue #622 puts each chart in a card, one bordered block that holds
the heading of the chart, the chart, its credit, its note, its captions, its
link and its help blocks. The sentence "The note of a chart is body text in a
bordered block under the chart" of the note of 2026-12-08 stays as history: the
note is now body text in the card of its chart, with no frame of its own. A
note with no chart keeps its bordered block. The design rules gain the rules of
the cards, of the tables, of the help blocks and of the dividers. The decision
does not change.

2026-12-28: issue #855 moves the toggle "Show GNSS interference" of the points
map from under the map to the first place in its card, under the heading. A
reader who looks at the map now sees that a layer exists, and the focus reaches
the toggle before the map (WCAG 2.2, 2.4.3). The legend and the warning of the
layer stay under the credit of the map, so the map does not move when the layer
is turned on. The rule "Every chart sits in a card" names the toggle between
the heading and the chart. The decision does not change.

2026-12-28: issue #827 gives the timelines the same room for the texts of the
stop lines above 14 months as up to 14 months. Before, the texts of a line that
shows where a source ends could lie over the top of a high bar on a timeline of
more than 14 months, also with the default period "All", and the reader saw a
bar that was too low. The count axis now ends below the texts for each text that
shows, so the axis also fits the bars that stay after a click in the legend. The
owner chose this approach among four: it is the smallest change, one condition.
The cost is lower bars, by 8% of the plot for each text, so 24% with three. The
other approaches were a taller figure (a longer page), no name in the chart
above 14 months (the reader must match each line with a date), and no change.
The decision does not change.

2026-12-28: issue #867 changes the dark map and the dark look of the GNSS layer.
Before, the layer hid the map in the dark theme: the country borders were dark
lines on dark cells, the coast was missing, and the high cells were a near-white
mass that pulled the eye away from the incidents. The rule is now the one of the
night display of nautical charts (IHO S-52, edition 6.1.1, section 2.1.1): areas
are dark and only fine lines are bright. The borders and the coast are bright
lines, and the place names light texts, over cells in three dark stone greys,
the dark version of the light theme, so the layer has one identity in both
themes. The cells go just under the coast. In the dark theme, only the cells
with few aircraft have an outline. The disputed borders are dashed, as in the
light style, so the map does not draw a solid border inside Ukraine. Some tiles
of zoom 6 hold false coast lines in the open sea, so between zoom 6 and 7 the
coast comes from the tiles of zoom 5. The owner chose the look among eight.
Darkened viridis and cividis palettes separate the levels better, but they do
not match the light theme, and their yellow must be darkened to mustard, or the
country borders fade on it. The cells stay opaque, because a lower opacity shows
a light grid between them. A second dark style for the layer only was refused:
it adds two files to maintain, and the map would change its background when the
reader turns the layer on. So the dark map also changes with the layer off. The
decision does not change.

2026-12-28: issue #872 puts a key of the GNSS layer above the points map, on its
own row just under the toggle "Show GNSS interference": the three levels, each
with a square in the fill of the map for the theme and a thin edge, and the strong
outline. The reader has just turned the layer on there, and the legend of the
incidents starts just below, so the levels no longer wait under a map of 526 px.
The key has its own row, and not the row of the toggle, because a bordered square
8 px after the label of a toggle reads as an unchecked box of that toggle. The
four entries wrap together: at 1280 px they fit on one row in English and wrap to
two in French. The levels and the definition of the outline leave the text under
the map, which keeps the signal, the two sizes of cell, the sentence on the strong
outline, the citation and the warning. This changes the note of #855: the map now
moves down when the reader turns the layer on, by 34 px (English) or 67 px
(French) at 1280 px and by 101 px (English) or 135 px (French) at 390 px (measured
in a browser, with the key in the size of the toggle label, 14 px), because the
key takes room above it. The owner accepted this because the reader causes it with
their own click, the toggle does not move, and the start of the map stays on the
screen of a phone. The app draws the key, not the Plotly figure: a second Plotly
legend gave short bars and not squares, or added two buttons to the map, and its
place is fixed before the number of lines is known. The rule "Every chart sits in
a card" names the key after the toggle. The key is not in the full-screen view of
the map or in its downloaded image, as the legend before it. The squares and the
sign of the outline are one small `st.html` block for each entry, with a `style`
attribute, so the key is a listed use of `st.html` that does not follow the rule
"no `style` attribute" of the custom CSS section. The reason: the fill of a square
must be the fill of the map in the theme of the session, and its edge must follow
the colour of the text, so the square stands out from the card in both themes. A
layout property of a key class cannot set either. The fills and the colour of the
outline come from `tracker.display.gnss_look`, the same values as the map, and the
text of each entry is escaped. The decision does not change.

2026-12-28: issue #872 gives a layer of the points map a name, and the address and
the front page use it. The dashboard reads the repeatable parameter `layer` of the
address (`layer=gnss`): a name that is not in `LAYERS` of
`src/tracker/display/layers.py` is ignored, and a name given twice counts once.
The parameter only sets the start of the toggle: after that, the address follows
the toggle (which adds or removes only its own name), so a copied address opens
the map as the reader sees it. The parameter is written only when it differs from
the address, because Streamlit drops the anchor of the address when a parameter is
written. A page that does not draw the toggle (no layer data for the period)
leaves the address as it is, so the layer comes back with the data. "Reset
filters" does not touch the layer: it is a view of the map, not a filter. The card
of the map has the anchor `points-map`, so a link opens the map and not the top of
the page. The front page has one line in the Where section, just above the map and
after the count sentence, with one link for each layer of the list, opening the
dashboard map with that layer on. The line is in the Where section and not in the
summary at the top, because it speaks of the map that is below it. The front page
builds the line from the same list, and a page with no point on the map has no
line.

Note, 2026-12-29 (#873): on a phone (a window up to 48rem wide), the front page
has two figures per row, while the dashboard has one at 390 px. The reason: the
front page wraps the texts of its figures, so four short numbers do not need a
row each, and Streamlit cuts the text of a tile that is too narrow, so the
dashboard cannot do the same. The large title of the front page is hidden from
view in that width, because the logo above it holds the same words, but it stays
the level 1 heading of the page for a screen reader (a clipped box of 1 px, not
`display: none`, which removes it from the accessibility tree). The title of the
"Data and privacy" page stays visible at each width, because the logo does not say
it. The latest incidents have no box, because the lines between them already make
the block.

Note, 2026-12-29 (#874): on a touch screen, one finger on the map of the front page
scrolls the page, and two fingers move the map. Before, the map took each swipe that
started on it, so a reader on a phone was held at the map. The page turns on the
cooperative gestures of MapLibre, with no gesture code of its own, where the main
pointer is a finger (`(hover: none), (pointer: coarse)`, read once, as soon as the map
exists and before its tiles arrive). A computer with a touch screen and a mouse keeps
the old behaviour, and the dashboard map does not change. A swipe with one finger shows
a hint in the language of the page, in white on a dark veil in both themes.

Plotly has no setting for these gestures, so the page uses a private object of
plotly.js, `_fullLayout.map._subplot`, in one script (`MAP_GESTURES_SCRIPT` of
`src/tracker/display/site_charts.py`). If a new plotly.js moves it, the map works as
before, with no error on the page, and the browser tests fail. The same script ends
the drag that Plotly leaves open after a move by touch, because its zoom and reset
buttons do nothing during a drag.

The limit: no control moves the map with one finger or with single clicks. WCAG 2.2
asks for one for a gesture with two fingers (2.5.1, level A) and for a drag (2.5.7,
level AA). The gap for the drag was there before, on each screen; the gap for the two
fingers is new, on a touch screen. It is accepted, because a map that stops the scroll
affects each reader on a phone, and the link under the map, "List the incidents on the
map", gives the same incidents with no gesture. Four arrow buttons on the map would
close both gaps and worked in a trial. They were not taken, because they add a control
to the map.
