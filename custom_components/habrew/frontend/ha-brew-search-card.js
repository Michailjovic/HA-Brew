/*
 * HA-Brew search card: a text field and the apps of a Samsung TV with local control; a tap on an app opens it with
 * the results. Loaded by the integration itself. It needs only the media player of the TV and the standard action
 * media_player.play_media.
 */

const SEARCH_STRINGS = {
  en: {
    name: "HA-Brew: search on the TV",
    description: "Type what you want to watch and choose the app that opens with the results.",
    entity: "Media player of the TV",
    title: "Title",
    icons: "Own icons (name of the app: mdi:icon)",
    focus: "Open the keyboard with the card",
    placeholder: "What are you looking for?",
    clear: "Clear",
    in: "Search in {app}",
    none: "No TV to search on. It needs a Samsung TV with local control: Settings → Devices & services → HA-Brew → Configure → Local control.",
    stremio: "Stremio is open. Go to its search field on the TV and the text types itself.",
    error: "Error",
  },
  cs: {
    name: "HA-Brew: hledání na televizi",
    description: "Napiš, na co se chceš dívat, a vyber aplikaci, která se otevře s výsledky.",
    entity: "Přehrávač televize",
    title: "Nadpis",
    icons: "Vlastní ikony (název aplikace: mdi:ikona)",
    focus: "Otevřít klávesnici hned s kartou",
    placeholder: "Co hledáš?",
    clear: "Smazat",
    in: "Hledat v {app}",
    none: "Není na čem hledat. Je potřeba televize Samsung s místním ovládáním: Nastavení → Zařízení a služby → HA-Brew → Nastavit → Místní ovládání.",
    stremio: "Stremio je otevřené. Přejdi na televizi do jeho vyhledávání a text se napíše sám.",
    error: "Chyba",
  },
};
const SEARCH_ICONS = { youtube: "mdi:youtube", nuvio: "mdi:movie-search", stremio: "mdi:movie-open-play", browser: "mdi:web" };
const SEARCH_LAST = "ha-brew-search-last"; // the app used last, in this browser

const searchLang = (hass) => ((hass?.language || document.documentElement.lang || "en").startsWith("cs") ? "cs" : "en");
const searchText = (hass, key, vars = {}) => {
  let s = SEARCH_STRINGS[searchLang(hass)][key] ?? key;
  for (const [k, v] of Object.entries(vars)) s = s.replace(`{${k}}`, () => v);
  return s;
};
const searchEsc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

/** Media players of HA-Brew that can search. */
const searchEntities = (hass) =>
  Object.keys(hass?.entities || {})
    .filter((id) => id.startsWith("media_player.") && hass.entities[id].platform === "habrew" && hass.states[id]?.attributes.search_sources)
    .sort();

class HaBrewSearchCard extends HTMLElement {
  constructor() {
    super();
    this._config = {};
    this._busy = null; // the app that is being opened
    this._last = null;
    try {
      this._last = window.localStorage.getItem(SEARCH_LAST);
    } catch (err) {
      /* private window */
    }
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `<style>${SEARCH_STYLE}</style><ha-card>
      <div class="title"></div>
      <form><ha-icon icon="mdi:magnify"></ha-icon>
        <input type="text" enterkeyhint="search" autocomplete="off" autocorrect="off" spellcheck="false" maxlength="200">
        <button type="button" class="clear"><ha-icon icon="mdi:close"></ha-icon></button></form>
      <div class="apps"></div><div class="note" role="status"></div></ha-card>`;
    this._input = this.shadowRoot.querySelector("input");
    this.shadowRoot.querySelector("form").addEventListener("submit", (ev) => {
      ev.preventDefault();
      this._search(this._default());
    });
    this._input.addEventListener("input", () => this._update());
    this._input.addEventListener("keydown", (ev) => ev.stopPropagation()); // no shortcuts of Home Assistant
    this.shadowRoot.querySelector(".clear").addEventListener("click", () => {
      this._input.value = "";
      this._input.focus();
      this._update();
    });
    this.shadowRoot.querySelector(".apps").addEventListener("click", (ev) => {
      const name = ev.target.closest("[data-app]")?.dataset.app;
      if (name) this._search(name);
    });
  }

  static getStubConfig(hass) {
    const [entity] = searchEntities(hass);
    return entity ? { entity } : {};
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "entity", selector: { entity: { filter: { integration: "habrew", domain: "media_player" } } } },
        { name: "title", selector: { text: {} } },
        { name: "focus", selector: { boolean: {} } },
        { name: "icons", selector: { object: {} } },
      ],
      computeLabel: (field) => searchText(null, field.name),
    };
  }

  setConfig(config) {
    this._config = config || {};
    this._signature = null;
    if (this._hass) this._update();
  }

  set hass(hass) {
    this._hass = hass;
    this._update();
  }

  connectedCallback() {
    if (this._config.focus) setTimeout(() => this.isConnected && this._input.focus(), 300); // after a pop-up has opened
  }

  getCardSize() {
    return 3;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  _data() {
    const id = this._config.entity || searchEntities(this._hass)[0];
    const state = this._hass.states[id];
    return { id, apps: state?.attributes.search_sources || [], shown: state?.attributes.source };
  }

  /** What Enter searches: the app on screen, else the one used last. */
  _default() {
    const { apps, shown } = this._data();
    const known = (name) => apps.find((app) => app.name === name)?.name;
    return known(shown) ?? known(this._last) ?? apps[0]?.name;
  }

  _update() {
    if (!this._hass) return;
    const { apps } = this._data();
    const text = this._input.value.trim();
    const first = this._default();
    const icons = this._config.icons || {};
    const signature = JSON.stringify([apps, first, Boolean(text), this._busy, this._config, searchLang(this._hass)]);
    if (signature === this._signature) return; // every state change of the house comes through here
    this._signature = signature;
    const t = (key, vars) => searchText(this._hass, key, vars);
    const root = this.shadowRoot;
    root.querySelector(".title").textContent = this._config.title || "";
    root.querySelector("form").hidden = !apps.length;
    root.querySelector(".clear").hidden = !this._input.value;
    root.querySelector(".clear").setAttribute("aria-label", t("clear"));
    this._input.placeholder = t("placeholder");
    this._input.setAttribute("aria-label", t("placeholder"));
    if (!apps.length) root.querySelector(".note").textContent = t("none");
    else if (this._noApps) root.querySelector(".note").textContent = "";
    this._noApps = !apps.length;
    root.querySelector(".apps").innerHTML = apps
      .map((app) => {
        const label = searchEsc(t("in", { app: app.name }));
        const own = icons[app.name] || icons[app.kind];
        const picture = !own && app.picture ? `<img src="${searchEsc(app.picture)}" alt="" loading="lazy">` : "";
        return `<button class="app ${app.name === first ? "first" : ""} ${this._busy === app.name ? "busy" : ""}" data-app="${searchEsc(app.name)}"
          title="${label}" aria-label="${label}" ${text && !this._busy ? "" : "disabled"}>
          ${picture || `<ha-icon icon="${searchEsc(own || SEARCH_ICONS[app.kind] || "mdi:magnify")}"></ha-icon>`}<span>${searchEsc(app.name)}</span></button>`;
      })
      .join("");
  }

  async _search(name) {
    const text = this._input.value.trim();
    const { id, apps } = this._data();
    const app = apps.find((other) => other.name === name);
    if (!text || !app || this._busy) return;
    const note = this.shadowRoot.querySelector(".note");
    note.textContent = "";
    this._busy = name;
    this._last = name;
    try {
      window.localStorage.setItem(SEARCH_LAST, name);
    } catch (err) {
      /* private window */
    }
    this._input.blur(); // puts the keyboard of the phone away
    this._update();
    try {
      await this._hass.callService("media_player", "play_media", {
        entity_id: id,
        media_content_type: "search",
        media_content_id: text,
        extra: { source: name },
      });
      if (app.kind === "stremio") note.textContent = searchText(this._hass, "stremio");
    } catch (err) {
      const message = `${searchText(this._hass, "error")}: ${err.message || err}`;
      this.dispatchEvent(new CustomEvent("hass-notification", { detail: { message }, bubbles: true, composed: true }));
    }
    this._busy = null;
    this._update();
  }
}

const SEARCH_STYLE = `
:host { display: block; }
[hidden] { display: none !important; }
ha-card { display: block; padding: 16px; }
.title { font-size: 18px; font-weight: 500; margin-bottom: 12px; }
.title:empty, .note:empty { display: none; }
form { display: flex; align-items: center; gap: 10px; padding: 0 6px 0 14px; height: 48px; border-radius: 24px; background: var(--secondary-background-color); }
form:focus-within { box-shadow: inset 0 0 0 2px var(--primary-color); }
form > ha-icon { flex: none; color: var(--secondary-text-color); }
input { flex: 1; min-width: 0; height: 100%; border: none; outline: none; background: none; color: var(--primary-text-color); font: inherit; font-size: 16px; }
input::placeholder { color: var(--secondary-text-color); }
.clear { flex: none; width: 36px; height: 36px; padding: 0; border: none; border-radius: 50%; background: none; color: var(--secondary-text-color); cursor: pointer; }
.apps { display: grid; grid-template-columns: repeat(auto-fit, minmax(72px, 1fr)); gap: 8px; margin-top: 12px; }
.app { display: flex; flex-direction: column; align-items: center; gap: 6px; min-width: 0; padding: 12px 4px 10px; border: none; border-radius: 12px;
  background: var(--secondary-background-color); color: var(--primary-text-color); font: inherit; font-size: 13px; cursor: pointer; }
.app span { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.app img { width: 32px; height: 32px; border-radius: 6px; object-fit: cover; }
.app ha-icon { --mdc-icon-size: 28px; height: 32px; display: flex; align-items: center; color: var(--primary-color); }
.app:disabled { opacity: .5; cursor: default; }
.app.first:not(:disabled) { box-shadow: inset 0 0 0 2px var(--primary-color); }
.app.busy { opacity: 1; animation: busy 1s ease-in-out infinite alternate; }
@keyframes busy { to { opacity: .45; } }
@media (prefers-reduced-motion: reduce) { .app.busy { animation: none; opacity: .7; } }
.note { margin-top: 10px; font-size: 13px; line-height: 1.4; color: var(--secondary-text-color); }
button:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
`;

if (!customElements.get("ha-brew-search-card")) {
  customElements.define("ha-brew-search-card", HaBrewSearchCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "ha-brew-search-card",
    name: searchText(null, "name"),
    description: searchText(null, "description"),
    preview: true,
    documentationURL: "https://github.com/Michailjovic/HA-Brew#searching-on-the-tv",
  });
}
