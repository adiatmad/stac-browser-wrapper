// Small parts that all screens use: making elements, copying text, and loading from the internet.

export const $ = id => document.getElementById(id);
export const STREAMLIT = "https://stac-browser-wrapper.streamlit.app/";

/** Makes an element. Text from catalogs is always put in as text, never as HTML. */
export function h(tag, props = {}, ...children) {
  const element = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) key.startsWith("aria-") || key === "for" || key === "role" ? element.setAttribute(key, value) : element[key] = value;
  element.append(...children.flat().filter(child => child != null && child !== false));
  return element;
}
/** Replaces what is in an element. Parts that are false or null stay out. */
export const fill = (element, ...children) => element.replaceChildren(...children.flat().filter(child => child != null && child !== false && child !== ""));
export const away = (text, href, className = "") => h("a", {href, className, target: "_blank", rel: "noopener"}, text, h("span", {className: "hidden-text"}, " (new tab)"));
export const fold = (title, ...children) => h("details", {}, h("summary", {}, title), ...children);

let fields = 0;
/** A size for people. Also for files smaller than a GB. */
export function sizeText(bytes) {
  if (bytes == null) return "Size unknown";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let unit = 0;
  while (bytes >= 1024 && unit < 4) { bytes /= 1024; unit++; }
  return unit ? `${bytes.toFixed(2)} ${units[unit]}` : `${bytes} B`;
}

/** A label with its field. note explains the field and is read out with it. */
export function field(label, input, note = "") {
  input.id ||= `field-${++fields}`;
  if (note) input.setAttribute("aria-describedby", input.id + "-note");
  return h("div", {className: "field"}, h("label", {for: input.id}, label), note && h("p", {className: "soft", id: input.id + "-note"}, note), input);
}

/** A text with a button that copies it. rows: more than 1 shows a long text completely. */
export function copyField(name, value, rows = 1) {
  const id = `copy-${++fields}`, input = h(rows > 1 ? "textarea" : "input", {id, readOnly: true, value, ...(rows > 1 ? {rows} : {type: "text"}), onfocus() { this.select(); }});
  return h("div", {className: "copy"}, h("label", {for: id}, name), h("div", {className: "row"}, input, h("button", {type: "button", "aria-label": `Copy: ${name}`, async onclick() {
    try { await navigator.clipboard.writeText(value); this.textContent = "Copied"; } catch { input.focus(); this.textContent = "Press Ctrl+C"; }
    setTimeout(() => { this.textContent = "Copy"; }, 2500);
  }}, "Copy")));
}

/** since: the oldest saved copy that was used, because the connection failed. */
export const saved = {since: null};
let free = 10;
const queue = [];

/** At most 10 requests at a time, so a weak connection isn't flooded. */
async function get(url, read) {
  if (free) free--; else await new Promise(next => queue.push(next));
  try {
    for (let attempt = 1; ; attempt++) {
      try {
        const answer = await fetch(url, {signal: AbortSignal.timeout(20000), credentials: "omit"});
        if (answer.status >= 500 || answer.status === 429) throw new Error(`The server answered with error ${answer.status}.`);
        if (!answer.ok) return Promise.reject(new Error(`The server answered with error ${answer.status}.`));
        const copy = answer.headers.get("x-saved");
        if (copy && (!saved.since || copy < saved.since)) saved.since = copy;
        return await read(answer);
      } catch (error) {
        if (error instanceof SyntaxError) throw new Error("This is not a STAC catalog.");
        if (attempt === 2) throw error.message.startsWith("The server") ? error : new Error("No connection, or this site doesn’t allow access from other pages.");
        await new Promise(next => setTimeout(next, 1500));
      }
    }
  } finally {
    const next = queue.shift();
    next ? next() : free++;
  }
}
export const getJson = url => get(url, answer => answer.json());
export const getText = url => get(url, answer => answer.text());
