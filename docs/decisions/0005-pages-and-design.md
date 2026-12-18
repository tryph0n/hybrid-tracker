# 0005. Front end, pages and design rules

Status: Accepted.
Date: 2026-11-26.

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
table of the latest events shows five rows and the columns Date, Country,
Domain and What, and a link to the Events page replaces its count tile. A link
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

2026-12-15: issue #570 replaces the stacked links to the Events page of the
Overview and the Geography page with count tiles, because a clickable count is
a better door to its list than a line of text. Under the split line (on the
Overview, under the link to the Geography page), one bordered tile for each
part of the split shows the count, the label and one link "List them", in the
order of the split line and of the filter by place: all, at a place, in a
country only, with no country. A part with no incident has no tile. One tile of
all the incidents also replaces the link under the latest events. The tiles set
no colour and no CSS, so the theme colours apply. The decision does not change.

2026-12-15: issue #566 renames the Map page to the Geography page, because
the page shows where the incidents happened at each level of place precision:
at a point (the points map), in a country (the countries map and the bars of
the incidents in a country only) and with no country (a link to the Events
page), and the name "Map" promised maps only. The address path stays `map`, so
the addresses already shared keep opening the page. The bars of the incidents
in a country only stay on the page, because they keep these incidents apart
from the points map. The role "Map: the maps" of issue #560 becomes the role
above. The decision does not change.

2026-12-15: issue #564 takes the block of the incidents with no point and no
country (a heading, a line of the places and a table) off the Map page, because
a list of incidents is the role of the Events page. The split line no longer
says "(listed below)". Under the link to the Events page, one link opens the
incidents in a country only and one the incidents with no country (`where=country`
and `where=none`), each only when its part has incidents, and the Overview shows
the same two links. The decision does not change.

2026-12-15: issue #563 gives the Events page a filter by place, with the
choices all, at a place, in a country only and with no country, which keep the
incidents of the parts of the split line of the Map page. The filter is in the
address as `where`, with codes that do not change with the language. The search
and the place stay after a switch to another page and back, and a link to the
Events page carries `where=all`. The Events table has a Place column. The
decision does not change.

2026-12-15: issue #560 sets the rule that each page has one role, and that only
the Overview repeats blocks of other pages, as a summary; on another page a
link opens the page that holds the block. Issue #562 applies it to two pages.
The Overview no longer draws the Explore line, because the menu of pages lists
every page on every page, and on a narrow screen it is at the top of the
sidebar, which the button of the header opens. A link under the latest events
opens the Events page with the filters of the view. The Data and method page no
longer shows the two lines of the published datasets, because the About page
gives them with their licences; a link under "Published datasets" opens the
About page. The decision does not change.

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

## Context

The dashboard grows from one page to seven pages in two languages, with a
static front page. One written record fixes the rules first. Then each page
follows the same design, and the front end can be replaced later.

Facts that the decision depends on:

- A free Render service stops after 15 minutes without traffic and needs about
  one minute to restart ([Render docs](https://render.com/docs/free)).
- Streamlit serves one fixed HTML shell, titled "Streamlit" in its
  [`index.html`](https://github.com/streamlit/streamlit/blob/1.67.0/frontend/app/index.html)
  (tag 1.67.0, the version in `uv.lock`). `st.set_page_config` cannot set a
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

- Streamlit is imported only in `src/app/`, so that replacing it later stays
  simple.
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
  figures, the count tiles of the split, a timeline by domain and the five
  latest events. The
  ticket states no filter of its own: filter values come from the shared view
  state, and the 30-day figure ignores the period filter.
- Geography ([#66](https://github.com/tryph0n/hybrid-tracker/issues/66), named
  Map until #566): where did the incidents happen, at each level of place
  precision: at a point, in a country, or with no country. Every chart one below the other, each with its detail
  blocks or its note under it: the points map, the bars of the incidents in a
  country only (the countries on the horizontal axis, scrolled sideways on a
  narrow screen, with a grid of their counts under the bars in the same figure:
  its number rows show the domain series again, so they are not more series
  under the rule "At most eight series per chart"), the countries map, with a
  link under its note to the ranking of the Countries affected page; under the split
  line, count tiles that open the Events page on all the incidents, on the
  incidents at a place, in a country only and with no country, each only when
  it has incidents; and a period slider. Both maps take the filters of the
  entry point.
- Actors ([#101](https://github.com/tryph0n/hybrid-tracker/issues/101)): what
  is linked to each state, and who made the link. One panel per state, each
  with a timeline, the domain mix and the countries affected, split by
  attribution level. The panels follow the filters of the entry point.
- Countries affected ([#67](https://github.com/tryph0n/hybrid-tracker/issues/67), named
  Countries until issue #577): how
  does one country compare with the others. A country counts the incidents that
  a source gives it, where the source places the incident or as its target. For the chosen country: figures,
  timeline, domain mix and latest events. A ranking table shows events per
  million inhabitants beside the raw count. The filter is a country selector,
  driven by the URL.
- Events ([#68](https://github.com/tryph0n/hybrid-tracker/issues/68)): how to
  reach the events behind a figure, check the source and take the selection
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
  "Events per month, by domain", not a conclusion such as "Drone incidents
  are rising". Reason: the interface shows what the data records, not an
  interpretation.
- Every chart has a caption that states its limit. A count follows source
  coverage, and a reader must not take a chart for more than it shows.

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
