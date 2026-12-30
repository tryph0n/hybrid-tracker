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

/**
 * The room between the picked countries and the edges of the map, in pixels.
 *
 * The credit of the map is at the bottom, over the lowest 54 px on a phone.
 */
const COUNTRY_ROOM = { top: 20, right: 20, left: 20, bottom: 60 };

/** The largest zoom on a country: past it, the smallest states lose their neighbours. */
const COUNTRY_MAX_ZOOM = 7;

/** The drawings of the button for the whole window: four corners, out and in. */
const CORNERS = {
  open: "M4 4h6v2H6v4H4zM14 4h6v6h-2V6h-4zM18 14h2v6h-6v-2h4zM4 14h2v4h4v2H4z",
  close: "M8 4h2v6H4V8h4zM14 4h2v4h4v2h-6zM14 14h6v2h-4v4h-2zM4 14h6v6H8v-4H4z",
};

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
 * The elements of the map. `place` is in the page, or in `dialog` when the map fills the
 * window. It has all the others in one cell of a grid:
 *
 * - `status`: the sign of loading over the map, or the text in the place of the map.
 * - `figure`: what a screen reader finds, once. It holds `plot`, the element of plotly.js,
 *   and a picture over it: `cover` during a draw, or the one in `paper` during a print.
 */
class PointsMap {
  constructor(parent) {
    this.place = document.createElement("div");
    Object.assign(this.place.style, {
      display: "grid",
      gridTemplateColumns: "minmax(0, 1fr)",
      breakInside: "avoid", // A map cut between two printed pages is hard to read.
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
    this.dialog = document.createElement("dialog");
    Object.assign(this.dialog.style, {
      boxSizing: "border-box",
      width: "100%",
      maxWidth: "none",
      height: "100%",
      maxHeight: "none",
      padding: "0.75rem",
      border: "none",
      overflow: "hidden",
    });
    // Not `requestFullscreen`: an iPhone has it for videos only.
    this.dialog.addEventListener("close", () => this.shrink());
    this.box = document.createElement("div");
    // Streamlit prints the card of a chart on one page, with its title. It finds the chart
    // by this class.
    this.box.className = "stPrintGraphic";
    this.box.append(this.place, this.dialog);
    parent.append(this.box);
    /** The countries of the last map drawn, not of the last data: some are never drawn. */
    this.countries = "[]";
    this.button = {
      name: "full-screen",
      attr: "full-screen",
      title: () => this.buttonName,
      icon: { width: 24, height: 24, path: CORNERS.open },
      click: () => (this.dialog.open ? this.shrink() : this.enlarge()),
    };
    this.say("");
    this.resizes = new ResizeObserver(() => this.fit());
    this.resizes.observe(this.plot);
    this.listening = new AbortController();
    const { signal } = this.listening;
    window.addEventListener("beforeprint", () => this.print(), { signal });
    window.addEventListener("afterprint", () => this.endPrint(), { signal });
  }

  /** Show new data. During a draw they wait, and only the last ones are drawn. */
  show(data) {
    for (const element of [this.figure, this.dialog]) {
      element.setAttribute("aria-label", data.alt);
    }
    this.names = data.full_screen;
    this.loading = data.loading;
    this.looks = data.looks;
    this.theme = data.theme;
    this.next = data;
    this.dress();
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
    // The text says to use the page, and the button is not there with it.
    if (failure) this.shrink();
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

  /** Fill the window with the map, over the page, which gets no mouse and no focus. */
  enlarge() {
    // The page behind keeps its height, so also its place.
    this.box.style.height = `${this.box.offsetHeight}px`;
    this.dialog.append(this.place);
    this.dialog.showModal();
    this.resize();
  }

  /** Put the map back in the page: the Escape key has already closed the dialog. */
  shrink() {
    this.dialog.close();
    if (!this.dialog.contains(this.place)) return;
    this.box.prepend(this.place);
    this.box.style.height = "";
    this.resize();
  }

  /** Give the map the size of the window or of the page, and the focus to its button. */
  resize() {
    this.arrange();
    this.dress();
    this.fit();
    this.fullButton?.focus({ preventScroll: true });
  }

  /** Give the elements the height of the window, or the one of the figure. */
  arrange() {
    const full = this.dialog.open;
    Object.assign(this.place.style, {
      height: full ? "100%" : "",
      gridTemplateRows: full ? "minmax(0, 1fr)" : "",
    });
    this.plot.style.height = full ? "100%" : `${this.height}px`;
  }

  /** The button for the whole window, or nothing before the first draw. */
  get fullButton() {
    return this.plot.querySelector(`[data-attr="${this.button.attr}"]`);
  }

  /** Give the dialog and the button the look and the texts of now. */
  dress() {
    const { paper_bgcolor: background, legend } = this.look().layout;
    this.dialog.style.background = background;
    const state = this.dialog.open ? "close" : "open";
    this.buttonName = this.names[state];
    const { fullButton } = this;
    if (!fullButton) return;
    fullButton.dataset.title = this.buttonName;
    fullButton.setAttribute("aria-label", this.buttonName);
    fullButton.querySelector("path").setAttribute("d", CORNERS[state]);
    // The ring of plotly.js is black, also on the dark page.
    fullButton.style.outlineColor = legend.font.color;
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

  async draw({ plotly, figure, config, countries }) {
    const { data, layout } = JSON.parse(figure);
    const codes = JSON.stringify(countries.codes);
    const style = JSON.stringify(layout.map.style);
    // Before the files, so that the page keeps the place of the first map.
    this.height = layout.height;
    this.arrange();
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
      Object.assign(layout, this.size());
      const view = this.view();
      const hidden = this.hiddenEntries();
      if (library !== this.plotly || JSON.stringify(config) !== this.config) {
        await this.make(library, layout, config);
        if (this.removed) return;
        this.dress();
      }
      const goes = codes !== this.countries;
      const goThere = () => Object.assign(layout.map, this.viewOf(countries.box));
      if (goes) goThere();
      else Object.assign(layout.map, view);
      const height = this.mapHeight();

      if (style !== this.style && hidden.size) {
        // plotly.js 4.1 fails on a new style when a trace is hidden: draw it first, with
        // one point that has no place, so the reader does not see its points.
        const empty = { lat: [null], lon: [null] };
        const seen = data.map((t) => (hidden.has(t.uid) ? { ...t, ...empty } : t));
        await this.change(seen, layout, wait);
      }
      this.style = style;
      for (const trace of data) {
        if (hidden.has(trace.uid)) trace.visible = "legendonly";
      }
      await this.change(data, layout, wait);
      // Another number of lines in the legend changes the height of the map.
      if (goes && !this.removed && height !== this.mapHeight()) {
        goThere();
        await this.change(data, layout, wait);
      }
      this.countries = codes;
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

  /** Put a picture of the map over it, which no mouse, keyboard or screen reader finds. */
  picture() {
    const picture = this.plot.cloneNode(true);
    picture.inert = true;
    Object.assign(picture.style, { position: "absolute", inset: "0", zIndex: 1 });
    // A canvas of WebGL can be read only in the task that draws it.
    this.map.redraw();
    const canvas = this.map.getCanvas();
    const copy = picture.querySelector(`.${canvas.classList[0]}`);
    copy.getContext("2d").drawImage(canvas, 0, 0);
    // Before the map: the two legends have the same ids, and the first one counts.
    this.plot.before(picture);
    return picture;
  }

  /**
   * Give a print its map: the browser prints a canvas of WebGL empty.
   *
   * The script does not know the width of the paper. So `paper` takes the place of the
   * map, and the browser gives the picture in it the scale of that place, never above 1.
   * The map keeps its size under it: plotly.js must not draw it again for the paper.
   */
  print() {
    const { width, height } = this.size();
    // During a draw, the cover is there. With the text of a failure, there is no map.
    if (!this.map || !width || this.cover || this.paper) return;
    const picture = this.picture();
    // `tan(atan2(a, b))` is a / b: not all browsers divide a length by a length.
    const scale = (place, side) => `tan(atan2(${place}, ${side}px))`;
    Object.assign(picture.style, {
      inset: "0 auto auto 0",
      width: `${width}px`,
      height: `${height}px`,
      transformOrigin: "0 0",
      transform: `scale(min(${scale("100cqw", width)}, ${scale("100cqh", height)}))`,
    });
    // The button of the source text has its look on a screen only. On the paper it is one
    // more line over the points.
    for (const button of picture.querySelectorAll("summary")) {
      button.style.display = "none"; // With no such element, the browser writes a word.
    }
    this.paper = document.createElement("div");
    Object.assign(this.paper.style, {
      position: "relative",
      containerType: "size",
      maxWidth: `${width}px`,
      maxHeight: "100%",
      aspectRatio: `${width} / ${height}`,
    });
    picture.before(this.paper);
    this.paper.append(picture);
    this.figure.style.overflow = "hidden";
    // A browser prints a fixed element on each page. Chromium then loses the places of the
    // entries of the legend.
    this.dialog.style.position = "absolute";
    Object.assign(this.plot.style, {
      position: "absolute",
      width: `${width}px`,
      height: `${height}px`,
      opacity: 0, // Not `display`: the focus stays on a button of the map.
    });
  }

  /** Put the map back in its place after a print. */
  endPrint() {
    if (!this.paper) return;
    this.paper.remove();
    this.paper = undefined;
    this.figure.style.overflow = "";
    this.dialog.style.position = "";
    Object.assign(this.plot.style, { position: "", width: "", opacity: "" });
    this.arrange();
  }

  /**
   * Cover the map with its picture, so that the reader sees no half-drawn map.
   *
   * The map under it is inert too. A first map, or one that the text replaced, has
   * nothing to show.
   */
  hide() {
    if (!this.map) return;
    // The label of a point stays when the mouse leaves the map in one jump.
    this.plotly.Fx.unhover(this.plot, {});
    const size = this.size();
    if (!size.width) return;
    const { activeElement } = document;
    if (this.plot.contains(activeElement)) this.focused = activeElement;
    this.cover = this.picture();
    this.coverSize = size;
    this.plot.inert = true;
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

  /** The view that the reader sees, or none before the first draw. */
  view() {
    const shown = this.plot.layout?.map;
    return shown && Object.fromEntries(VIEW.map((part) => [part, shown[part]]));
  }

  /**
   * The view that holds a box (west, south, east, north), with the north at the top.
   *
   * With no box, it has no place: the one of the figure, the start view, stays.
   */
  viewOf(box) {
    const view = { bearing: 0, pitch: 0 };
    const options = { padding: COUNTRY_ROOM, maxZoom: COUNTRY_MAX_ZOOM };
    // MapLibre gives no camera when the map is smaller than the room around the box.
    const camera = box && this.map.cameraForBounds(box, options);
    if (!camera) return view;
    const { lng: lon, lat } = camera.center;
    return { ...view, center: { lon, lat }, zoom: camera.zoom };
  }

  /** The height of the map itself, under the buttons and the legend. */
  mapHeight() {
    return this.map.getContainer().clientHeight;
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
   * points would wait until all its tiles answer. A copy of our button is a new config
   * too, so the next draws use the same `options`.
   */
  async make(library, layout, config) {
    this.config = undefined;
    this.style = undefined;
    // `newPlot` keeps the options of the former config. The next `react` would then make
    // the map again, at the view of the reader and with the basemap.
    this.plotly?.purge(this.plot);
    this.plotly = library;
    this.options = { ...config, modeBarButtonsToAdd: [this.button] };
    const map = { ...layout.map, style: { version: 8, sources: {}, layers: [] } };
    const empty = [{ type: "scattermap" }];
    await this.plotly.newPlot(this.plot, empty, { ...layout, map }, this.options);
    this.config = JSON.stringify(config);
  }

  /**
   * Change the map in place, and wait until it is drawn, or until the end of `wait`.
   *
   * The map is drawn at its `idle` event. `Plotly.react` ends before it, while the names
   * of the places still appear, or with an error at the first tile that is refused.
   */
  async change(data, layout, wait) {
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
      .react(this.plot, data, layout, this.options)
      .catch(noteMapError)
      .then(idle);
    await Promise.race([drawn, wait]);
  }

  /** The size that the map has in the page or in the window: no width when it is hidden. */
  size() {
    const { clientWidth, clientHeight } = this.plot;
    return { width: clientWidth || undefined, height: clientHeight || this.height };
  }

  /** Give the drawn map the size of its place. */
  fit() {
    const drawn = this.plot._fullLayout;
    const size = this.size();
    const isSize = (one) => size.width === one.width && size.height === one.height;
    // A picture of another size does not fit over the map.
    if (this.cover && !isSize(this.coverSize)) this.reveal();
    if (this.drawing || !drawn || !size.width || isSize(drawn)) return;
    this.plotly.relayout(this.plot, size).catch(noteMapError);
  }

  remove() {
    this.removed = true;
    this.next = undefined;
    clearTimeout(this.late);
    this.resizes.disconnect();
    this.listening.abort();
    this.plotly?.purge(this.plot);
    this.box.remove();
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
