/**
 * Draws the points map and keeps it in the page when its data change.
 *
 * Python (`points_map.py`) decides the figure, the look in each theme, the config and the
 * texts; this script only draws them. It sets styles on its own elements only, writes no
 * text of the data as HTML, and sends nothing to Python.
 */

/** The longest time of a draw: a tile may never answer. The browser tests read this line. */
const LONGEST_WAIT_MS = 5000;

/** The wait before the sign of loading: a sign that shows for a moment only distracts. */
const SIGN_WAIT_MS = 1000;

/** The parts of the view that a reader changes, as plotly.js names them. */
const VIEW = ["center", "zoom", "bearing", "pitch"];

/** The libraries of the page by the URL of their file: a new release has a new one. */
const libraries = new Map();
const styles = new Map();

/**
 * Load a plotly.js file of the app, once for the page.
 *
 * The file puts its library in `window.Plotly`, where the other charts of the page put
 * theirs, of another version. The map keeps its own reference, because another chart
 * can replace the name later. After a failure, the next call loads the file again.
 */
function loadPlotly({ url, version }) {
  if (libraries.has(url)) return libraries.get(url);
  const library = new Promise((resolve, reject) => {
    const script = document.createElement("script");
    const fail = () => {
      libraries.delete(url);
      script.remove();
      reject(new Error(`${url} did not load`));
    };
    script.src = url;
    // A file that is not plotly.js, for example the page of a proxy, loads too. The name
    // can then hold the library of another chart.
    script.onload = () =>
      window.Plotly?.version === version ? resolve(window.Plotly) : fail();
    script.onerror = fail;
    document.head.append(script);
  });
  libraries.set(url, library);
  return library;
}

/**
 * Load the style of the basemap: an object, or the URL of its file.
 *
 * MapLibre could load the file by itself. After a failure it would then show no point
 * until the style changes, and an error of a tile could end a draw before its style.
 */
async function loadStyle(style) {
  if (typeof style !== "string") return style;
  if (styles.has(style)) return JSON.parse(styles.get(style));
  const answer = await fetch(style);
  if (!answer.ok) throw new Error(`${style} answered ${answer.status}`);
  const text = await answer.text();
  const parsed = JSON.parse(text);
  styles.set(style, text); // Only now: a file that is not JSON must load again.
  return parsed;
}

/** Note an error of the basemap, for example a refused tile: the map goes on. */
function noteMapError(error) {
  console.warn("The points map goes on after an error", error);
}

/**
 * The elements of the map, all in one cell of a grid:
 *
 * - `status`: the sign of loading over the map, or the text in the place of the map.
 * - `figure`: what a screen reader finds, once. It holds `plot`, the element of plotly.js,
 *   and during a draw `cover`, a picture of the former map.
 */
class PointsMap {
  constructor(parent) {
    this.place = document.createElement("div");
    Object.assign(this.place.style, {
      display: "grid",
      gridTemplateColumns: "minmax(0, 1fr)",
    });
    this.status = document.createElement("p");
    this.status.setAttribute("role", "status");
    this.figure = document.createElement("div");
    this.figure.setAttribute("role", "figure");
    for (const element of [this.status, this.figure]) element.style.gridArea = "1 / 1";
    this.figure.style.position = "relative";
    this.plot = document.createElement("div");
    this.figure.append(this.plot);
    this.place.append(this.status, this.figure);
    parent.append(this.place);
    this.say("");
    this.resizes = new ResizeObserver(() => this.fit());
    this.resizes.observe(this.plot);
  }

  /** Show new data. During a draw they wait, and only the last ones are drawn. */
  show(data) {
    this.figure.setAttribute("aria-label", data.alt);
    this.loading = data.loading;
    this.looks = data.looks;
    this.theme = data.theme;
    this.next = data;
    // The language or the theme can change while the sign shows.
    if (this.drawing && this.status.textContent) this.sign();
    this.figure.setAttribute("aria-busy", "true");
    this.drawing ??= this.drawAll().finally(() => {
      this.drawing = undefined;
      this.figure.setAttribute("aria-busy", "false");
      this.fit();
    });
  }

  /** Draw until no data wait. An error ends one draw only: the next data try again. */
  async drawAll() {
    this.late = setTimeout(() => this.sign(), SIGN_WAIT_MS);
    let failure;
    while (this.next) {
      const data = this.next;
      this.next = undefined;
      failure = "";
      try {
        await this.draw(data);
      } catch (error) {
        console.error("The points map was not drawn", error);
        failure = data.failure;
      }
    }
    clearTimeout(this.late);
    this.say(failure);
    // After a failure, the next draw gives the map its size, but the text stays alone in
    // view until the end of that draw.
    this.figure.style.display = failure ? "none" : "";
    this.figure.style.visibility = failure ? "hidden" : "";
  }

  /** Say a text, which a screen reader reads with no move of the focus. */
  say(text, look = {}) {
    // A text that is written again is read again.
    if (this.status.textContent !== text) this.status.textContent = text;
    this.status.style.cssText = "grid-area: 1 / 1; margin: 0";
    Object.assign(this.status.style, look);
  }

  /** Show the sign of loading, over the map if there is one. */
  sign() {
    const { paper_bgcolor: background, legend } = this.look().layout;
    this.say(this.loading, {
      placeSelf: "center",
      zIndex: 2,
      padding: "0.25rem 0.75rem",
      border: "1px solid",
      background,
      color: legend.font.color,
      pointerEvents: "none",
    });
  }

  /**
   * The template of the figure in the theme that the page has now.
   *
   * Streamlit runs no Python at a change of the theme: it calls the script again with the
   * same data. The points and the basemap keep the former theme until the next run. A
   * page that names no single theme, for example `normal`, has the one of the run.
   */
  look() {
    const { colorScheme } = getComputedStyle(this.place);
    return structuredClone(this.looks[colorScheme] ?? this.looks[this.theme]);
  }

  async draw({ plotly, figure, config }) {
    const { data, layout } = JSON.parse(figure);
    const style = JSON.stringify(layout.map.style);
    // Before the files, so that the page keeps the place of the first map.
    this.plot.style.height = `${layout.height}px`;
    const [library, map] = await Promise.all([
      loadPlotly(plotly),
      loadStyle(layout.map.style),
    ]);
    layout.map.style = map;
    await this.rest();
    if (this.removed) return;

    layout.template = this.look();
    const wait = new Promise((resolve) => setTimeout(resolve, LONGEST_WAIT_MS));
    try {
      this.hide();
      this.figure.style.display = "";
      layout.width = this.plot.clientWidth || undefined;
      const view = this.view();
      const hidden = this.hiddenEntries();
      if (library !== this.plotly || JSON.stringify(config) !== this.config) {
        await this.make(library, layout, config);
      }
      Object.assign(layout.map, view);

      if (style !== this.style && hidden.size) {
        // plotly.js 4.1 fails on a new style when a trace is hidden: draw it first, with
        // one point that has no place, so the reader does not see its points.
        const empty = { lat: [null], lon: [null] };
        const seen = data.map((t) => (hidden.has(t.uid) ? { ...t, ...empty } : t));
        await this.change(seen, layout, config, wait);
      }
      this.style = style;
      for (const trace of data) {
        if (hidden.has(trace.uid)) trace.visible = "legendonly";
      }
      await this.change(data, layout, config, wait);
    } finally {
      this.reveal();
    }
  }

  /** The map of MapLibre, or nothing before the first draw. */
  get map() {
    return this.plot._fullLayout?.map?._subplot?.map;
  }

  /** Wait until the reader has moved the map: plotly.js notes the view at the end. */
  async rest() {
    if (!this.map?.isMoving()) return;
    await new Promise((resolve) => this.map.once("moveend", resolve));
  }

  /**
   * Put a picture of the map over it, so that the reader sees no half-drawn map.
   *
   * The picture and the map are inert: no mouse, finger, keyboard or screen reader gets
   * to them. A first map, or one that the text replaced, has nothing to show.
   */
  hide() {
    if (!this.map) return;
    // The label of a point stays when the mouse leaves the map in one jump.
    this.plotly.Fx.unhover(this.plot, {});
    const width = this.plot.clientWidth;
    if (!width) return;
    const { activeElement } = document;
    if (this.plot.contains(activeElement)) this.focused = activeElement;
    this.cover = this.plot.cloneNode(true);
    this.cover.inert = this.plot.inert = true;
    Object.assign(this.cover.style, { position: "absolute", inset: "0", zIndex: 1 });
    // A canvas of WebGL can be read only in the task that draws it.
    this.map.redraw();
    const canvas = this.map.getCanvas();
    const picture = this.cover.querySelector(`.${canvas.classList[0]}`);
    picture.getContext("2d").drawImage(canvas, 0, 0);
    // Before the map: the two legends have the same ids, and the first one counts.
    this.plot.before(this.cover);
    this.coverWidth = width;
  }

  /** Show the map again, and give the focus back to its element. */
  reveal() {
    this.cover?.remove();
    this.cover = undefined;
    this.plot.inert = false;
    if (document.activeElement === document.body) {
      this.focused?.focus({ preventScroll: true });
    }
    this.focused = undefined;
  }

  /** The view to draw: the one that the reader sees, or none for the start view. */
  view() {
    const shown = this.plot.layout?.map;
    return shown && Object.fromEntries(VIEW.map((part) => [part, shown[part]]));
  }

  /** The `uid` of each trace that the reader hid in the legend. */
  hiddenEntries() {
    const traces = this.plot.data ?? [];
    return new Set(traces.filter((t) => t.visible === "legendonly").map((t) => t.uid));
  }

  /**
   * Make a map at the start view, with no basemap and no point.
   *
   * plotly.js makes a new map for each new config, and a library cannot change the map of
   * another one. "Reset view" goes to the view that the map has now. With a basemap, the
   * points would wait until all its tiles answer.
   */
  async make(library, layout, config) {
    this.config = undefined;
    this.style = undefined;
    // `newPlot` keeps the options of the former config. The next `react` would then make
    // the map again, at the view of the reader and with the basemap.
    this.plotly?.purge(this.plot);
    this.plotly = library;
    const map = { ...layout.map, style: { version: 8, sources: {}, layers: [] } };
    await this.plotly.newPlot(this.plot, [{ type: "scattermap" }], { ...layout, map }, config);
    this.config = JSON.stringify(config);
  }

  /**
   * Change the map in place, and wait until it is drawn, or until the end of `wait`.
   *
   * The map is drawn at its `idle` event. `Plotly.react` ends before it, while the names
   * of the places still appear, or with an error at the first tile that is refused.
   */
  async change(data, layout, config, wait) {
    if (this.removed) return; // A map made now would stay in the memory of the page.
    const idle = async () => {
      if (this.removed) return; // The reader left the page during `react`.
      await new Promise((resolve) => {
        // After the work that plotly.js does at the same event.
        this.map.once("idle", () => setTimeout(resolve));
        this.map.triggerRepaint();
      });
    };
    const drawn = this.plotly
      .react(this.plot, data, layout, config)
      .catch(noteMapError)
      .then(idle);
    await Promise.race([drawn, wait]);
  }

  /** Give the drawn map the width of its place in the page. */
  fit() {
    const drawn = this.plot._fullLayout;
    const width = this.plot.clientWidth;
    // A picture of another width does not fit over the map.
    if (this.cover && width !== this.coverWidth) this.reveal();
    if (this.drawing || !drawn || !width || width === drawn.width) return;
    this.plotly.relayout(this.plot, { width }).catch(noteMapError);
  }

  remove() {
    this.removed = true;
    this.next = undefined;
    clearTimeout(this.late);
    this.resizes.disconnect();
    this.plotly?.purge(this.plot);
    this.place.remove();
  }
}

const maps = new WeakMap();

/** Called by Streamlit for the first data and for each change, with the same parent. */
export default function ({ data, parentElement }) {
  let map = maps.get(parentElement);
  if (!map) {
    map = new PointsMap(parentElement);
    maps.set(parentElement, map);
  }
  map.show(data);
  return () => {
    maps.delete(parentElement);
    map.remove();
  };
}
