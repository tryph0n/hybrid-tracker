/**
 * Draws the points map and keeps it in the page when its data change.
 *
 * Python (`points_map.py`) decides the figure, the config and the texts; this script
 * only draws them. It sets styles on its own elements only, writes no text of the data
 * as HTML, and sends nothing to Python.
 */

/** The longest wait for the tiles of a draw, because a tile may never answer. */
const TILES_WAIT_MS = 5000;

/** The parts of the view that a reader changes, as plotly.js names them. */
const VIEW = ["center", "zoom", "bearing", "pitch"];

let library;
const styles = new Map();

/**
 * Load the plotly.js file of the app, once for the page.
 *
 * The file puts its library in `window.Plotly`, where the other charts of the page put
 * theirs, of another version. The map keeps its own reference, because another chart
 * can replace the name later. After a failure, the next call loads the file again.
 */
function loadPlotly({ url, version }) {
  library ??= new Promise((resolve, reject) => {
    const script = document.createElement("script");
    const fail = () => {
      library = undefined;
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

class PointsMap {
  constructor(parent) {
    this.failure = document.createElement("p");
    this.failure.setAttribute("role", "status");
    // The empty text must not push the map down.
    this.failure.style.margin = "0";
    this.plot = document.createElement("div");
    parent.append(this.failure, this.plot);
    this.resizes = new ResizeObserver(() => this.fit());
    this.resizes.observe(this.plot);
  }

  /** Show new data. During a draw they wait, and only the last ones are drawn. */
  show(data) {
    this.plot.setAttribute("role", "figure");
    this.plot.setAttribute("aria-label", data.alt);
    this.next = data;
    this.drawing ??= this.drawAll().finally(() => {
      this.drawing = undefined;
      this.fit();
    });
  }

  /** Draw until no data wait. An error ends one draw only: the next data try again. */
  async drawAll() {
    while (this.next) {
      const data = this.next;
      this.next = undefined;
      try {
        await this.draw(data);
      } catch (error) {
        // A page left during a draw has no map to show.
        if (this.removed) return;
        console.error("The points map was not drawn", error);
        this.tell(data.failure);
      }
    }
  }

  /** Show a text in the place of the map, or the map when there is no text. */
  tell(text) {
    this.failure.textContent = text;
    this.plot.style.display = text ? "none" : "";
  }

  async draw({ plotly, figure, config }) {
    const { data, layout } = JSON.parse(figure);
    const style = JSON.stringify(layout.map.style);
    [this.plotly, layout.map.style] = await Promise.all([
      loadPlotly(plotly),
      loadStyle(layout.map.style),
    ]);
    if (this.removed) return;
    this.tell("");
    this.plot.style.height = `${layout.height}px`;
    layout.width = this.plot.clientWidth || undefined;

    const view = this.view();
    const hidden = this.hiddenEntries();
    if (JSON.stringify(config) !== this.config) await this.make(layout, config);
    Object.assign(layout.map, view);

    const wait = new Promise((resolve) => setTimeout(resolve, TILES_WAIT_MS));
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
   * plotly.js makes a new map for each new config. "Reset view" goes to the view that
   * the map has now. With a basemap, the points would wait until all its tiles answer.
   */
  async make(layout, config) {
    this.config = undefined;
    this.style = undefined;
    // `newPlot` keeps the options of the former config. The next `react` would then make
    // the map again, at the view of the reader and with the basemap.
    this.plotly.purge(this.plot);
    const map = { ...layout.map, style: { version: 8, sources: {}, layers: [] } };
    await this.plotly.newPlot(this.plot, [{ type: "scattermap" }], { ...layout, map }, config);
    this.config = JSON.stringify(config);
  }

  /**
   * Change the map in place, and wait until it is drawn, or until the end of `wait`.
   *
   * `Plotly.react` ends with an error at the first tile that is refused, but the map
   * goes on: it is drawn at its next `idle` event.
   */
  async change(data, layout, config, wait) {
    if (this.removed) return;
    const drawn = this.plotly.react(this.plot, data, layout, config).catch((error) => {
      noteMapError(error);
      return new Promise((resolve) => {
        const map = this.plot._fullLayout.map._subplot.map;
        // After the work that plotly.js does at the same event.
        map.once("idle", () => setTimeout(resolve));
        map.triggerRepaint();
      });
    });
    await Promise.race([drawn, wait]);
  }

  /** Give the drawn map the width of its place in the page. */
  fit() {
    const drawn = this.plot._fullLayout;
    const width = this.plot.clientWidth;
    if (this.drawing || !drawn || !width || width === drawn.width) return;
    this.plotly.relayout(this.plot, { width }).catch(noteMapError);
  }

  remove() {
    this.removed = true;
    this.next = undefined;
    this.resizes.disconnect();
    this.plotly?.purge(this.plot);
    this.failure.remove();
    this.plot.remove();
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
