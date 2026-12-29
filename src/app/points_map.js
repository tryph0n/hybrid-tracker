/**
 * Draws the points map and keeps it in the page when its data change.
 *
 * Python (`points_map.py`) decides the figure, the config and the texts; this script
 * only draws them. It sets styles on its own elements only, writes no text of the data
 * as HTML, and sends nothing to Python.
 */

let library;

/**
 * Load the plotly.js file of the app, once for the page.
 *
 * The file puts its library in `window.Plotly`, where the other charts of the page put
 * theirs, of another version. The map keeps its own reference, because another chart
 * can replace the name later.
 */
function loadPlotly(url) {
  library ??= new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = url;
    script.onload = () => resolve(window.Plotly);
    script.onerror = () => {
      library = undefined;
      script.remove();
      reject(new Error(`${url} did not load`));
    };
    document.head.append(script);
  });
  return library;
}

class PointsMap {
  constructor(parent) {
    this.plot = document.createElement("div");
    parent.append(this.plot);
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

  async drawAll() {
    while (this.next) {
      const data = this.next;
      this.next = undefined;
      try {
        await this.draw(data);
      } catch (error) {
        // A page left during a draw has no map to show.
        if (!this.removed) console.error("The points map was not drawn", error);
      }
    }
  }

  async draw({ plotly, figure, config }) {
    const { data, layout } = JSON.parse(figure);
    this.plot.style.height = `${layout.height}px`;
    this.plotly = await loadPlotly(plotly);
    if (this.removed) return;
    layout.width = this.plot.clientWidth || undefined;
    await this.plotly.react(this.plot, data, layout, config);
  }

  /** Give the drawn map the width of its place in the page. */
  fit() {
    const drawn = this.plot._fullLayout;
    const width = this.plot.clientWidth;
    if (this.drawing || !drawn || !width || width === drawn.width) return;
    this.plotly.relayout(this.plot, { width });
  }

  remove() {
    this.removed = true;
    this.next = undefined;
    this.resizes.disconnect();
    this.plotly?.purge(this.plot);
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
