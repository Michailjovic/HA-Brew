/*
 * HA-Brew dashboard card: apps of one or all TVs, start them, install updates.
 * Loaded by the integration itself (no dashboard resource needed). It only uses entities and
 * standard actions, so it also works for users who are not administrators.
 */

const CARD_STRINGS = {
  en: {
    name: "HA-Brew: TV apps",
    description: "Start homebrew apps on your TV and install their updates.",
    no_apps: "No HA-Brew apps yet. Add them in the HA-Brew panel.",
    no_tv: "This TV was not found. Choose another one in the card settings.",
    on: "On",
    off: "Off",
    launch: "Start {app}",
    update: "Update {app} to {v}",
    update_all: "Update all ({n})",
    installing: "Installing {p} %",
    missing: "missing on the TV",
    playing: "on screen",
    panel: "Open HA-Brew",
    error: "Error",
    device: "TV",
    title: "Title",
    show_versions: "Show versions",
    show_updates: "Show update buttons",
    device_helper: "Empty = all TVs in HA-Brew",
  },
  cs: {
    name: "HA-Brew: aplikace v TV",
    description: "Spouštění homebrew aplikací v televizi a jejich aktualizace.",
    no_apps: "Zatím žádné aplikace HA-Brew. Přidej je v panelu HA-Brew.",
    no_tv: "Tahle televize nebyla nalezena. Vyber v nastavení karty jinou.",
    on: "Zapnutá",
    off: "Vypnutá",
    launch: "Spustit {app}",
    update: "Aktualizovat {app} na {v}",
    update_all: "Aktualizovat vše ({n})",
    installing: "Instaluji {p} %",
    missing: "v TV chybí",
    playing: "na obrazovce",
    panel: "Otevřít HA-Brew",
    error: "Chyba",
    device: "Televize",
    title: "Nadpis",
    show_versions: "Zobrazit verze",
    show_updates: "Zobrazit tlačítka aktualizací",
    device_helper: "Prázdné = všechny televize v HA-Brew",
  },
};

const cardLang = (hass) => ((hass?.language || document.documentElement.lang || "en").startsWith("cs") ? "cs" : "en");
const cardText = (hass, key, vars = {}) => {
  let s = CARD_STRINGS[cardLang(hass)][key] ?? CARD_STRINGS.en[key] ?? key;
  for (const [k, v] of Object.entries(vars)) s = s.replace(`{${k}}`, () => v);
  return s;
};
const escHtml = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

class HaBrewCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.shadowRoot.addEventListener("click", (ev) => this._onClick(ev));
  }

  static getStubConfig() {
    return {};
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "device_id", selector: { device: { integration: "habrew" } } },
        { name: "title", selector: { text: {} } },
        { name: "show_versions", default: true, selector: { boolean: {} } },
        { name: "show_updates", default: true, selector: { boolean: {} } },
      ],
      computeLabel: (field) => cardText(null, field.name === "device_id" ? "device" : field.name),
      computeHelper: (field) => (field.name === "device_id" ? cardText(null, "device_helper") : undefined),
    };
  }

  setConfig(config) {
    this._config = { show_versions: true, show_updates: true, ...config };
    this._signature = null;
    if (this._hass) this._update();
  }

  set hass(hass) {
    this._hass = hass;
    this._update();
  }

  getCardSize() {
    return 1 + this._tvs().reduce((n, tv) => n + 1 + Math.ceil(tv.apps.length / 3), 0);
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  /** TVs with their apps, put together from the entity registry and the states. */
  _tvs() {
    const hass = this._hass;
    if (!hass?.entities) return [];
    const tvs = new Map();
    const launch = {};
    for (const [id, ent] of Object.entries(hass.entities)) {
      if (ent.platform !== "habrew" || !ent.device_id || ent.hidden) continue;
      if (this._config.device_id && ent.device_id !== this._config.device_id) continue;
      const st = hass.states[id];
      if (!st) continue;
      if (!tvs.has(ent.device_id)) {
        const dev = hass.devices?.[ent.device_id];
        tvs.set(ent.device_id, { id: ent.device_id, name: dev?.name_by_user || dev?.name || "TV", apps: [], active: null });
      }
      const tv = tvs.get(ent.device_id);
      const a = st.attributes;
      if (id.startsWith("button.") && a.app_key) launch[a.app_key] = id;
      else if (id.startsWith("sensor.") && "running" in a) tv.active = a.active_app_key;
      else if (id.startsWith("update.") && a.app_key) {
        tv.apps.push({
          key: a.app_key,
          entity: id,
          name: ent.name || String(a.friendly_name || id).replace(`${tv.name} `, ""),
          icon: a.entity_picture,
          installed: a.installed_version,
          latest: a.latest_version,
          update: st.state === "on",
          progress: a.in_progress ? (a.update_percentage ?? 0) : null,
          reachable: a.tv_reachable,
          missing: a.missing_on_tv,
        });
      }
    }
    for (const tv of tvs.values()) {
      tv.reachable = tv.apps.some((a) => a.reachable);
      tv.apps.sort((a, b) => a.name.localeCompare(b.name));
      for (const app of tv.apps) app.launch = launch[app.key];
    }
    // an AV receiver and a projector are HA-Brew devices too, but they have no apps
    return [...tvs.values()].filter((tv) => tv.apps.length).sort((a, b) => a.name.localeCompare(b.name));
  }

  _update() {
    if (!this._config || !this._hass) return;
    const tvs = this._tvs();
    const signature = JSON.stringify([tvs, this._config, this._hass.language]);
    if (signature === this._signature) return; // every state change of the house comes through here
    this._signature = signature;
    const t = (key, vars) => escHtml(cardText(this._hass, key, vars));
    const body = tvs.length ? tvs.map((tv) => this._tv(tv, t)).join("") : `<div class="empty">${t(this._config.device_id ? "no_tv" : "no_apps")}</div>`;
    this.shadowRoot.innerHTML = `<style>${CARD_STYLE}</style><ha-card>${this._config.title ? `<h1>${escHtml(this._config.title)}</h1>` : ""}${body}</ha-card>`;
  }

  _tv(tv, t) {
    const updates = tv.apps.filter((a) => a.update && a.progress == null);
    return `<section>
      <header><span class="dot ${tv.reachable ? "on" : ""}"></span><span class="tv">${escHtml(tv.name)}</span>
        <span class="state">${t(tv.reachable ? "on" : "off")}</span>
        ${this._config.show_updates && updates.length > 1 ? `<button class="all" data-update="${escHtml(updates.map((a) => a.entity).join(","))}">${t("update_all", { n: updates.length })}</button>` : ""}
        ${this._hass.user?.is_admin ? `<a class="panel" href="/ha-brew" title="${t("panel")}" aria-label="${t("panel")}"><ha-icon icon="mdi:cog-outline"></ha-icon></a>` : ""}
      </header>
      ${tv.apps.length ? `<div class="apps">${tv.apps.map((a) => this._app(tv, a, t)).join("")}</div>` : `<div class="empty">${t("no_apps")}</div>`}
    </section>`;
  }

  _app(tv, a, t) {
    const active = tv.active === a.key;
    const sub = a.progress != null ? t("installing", { p: a.progress })
      : a.missing ? t("missing")
      : active ? t("playing")
      : this._config.show_versions ? escHtml(a.installed || "–") : "";
    const canLaunch = a.launch && a.installed;
    return `<div class="app ${active ? "active" : ""}">
      <button class="launch" ${canLaunch ? `data-launch="${escHtml(a.launch)}"` : "disabled"} title="${t("launch", { app: a.name })}" aria-label="${t("launch", { app: a.name })}">
        ${a.icon ? `<img src="${escHtml(a.icon)}" alt="" loading="lazy">` : `<ha-icon icon="mdi:television-play"></ha-icon>`}
        <span class="text"><span class="name">${escHtml(a.name)}</span>${sub ? `<span class="sub">${sub}</span>` : ""}</span>
      </button>
      ${this._config.show_updates && a.update && a.progress == null
        ? `<button class="update" data-update="${escHtml(a.entity)}" title="${t("update", { app: a.name, v: a.latest })}" aria-label="${t("update", { app: a.name, v: a.latest })}"><ha-icon icon="mdi:arrow-up-bold-circle-outline"></ha-icon></button>`
        : ""}
      ${a.progress != null ? `<span class="bar" style="width:${Number(a.progress)}%"></span>` : ""}
    </div>`;
  }

  async _onClick(ev) {
    const link = ev.target.closest("a.panel");
    if (link && !ev.ctrlKey && !ev.metaKey && !ev.shiftKey) {
      ev.preventDefault(); // without loading Home Assistant again
      history.pushState(null, "", link.getAttribute("href"));
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
      return;
    }
    const el = ev.target.closest("[data-launch],[data-update]");
    if (!el) return;
    try {
      if (el.dataset.launch) await this._hass.callService("button", "press", { entity_id: el.dataset.launch });
      // one after another: the TV installs only one app at a time
      else for (const id of el.dataset.update.split(",")) await this._hass.callService("update", "install", { entity_id: id });
    } catch (err) {
      const message = `${cardText(this._hass, "error")}: ${err.message || err}`;
      this.dispatchEvent(new CustomEvent("hass-notification", { detail: { message }, bubbles: true, composed: true }));
    }
  }
}

const CARD_STYLE = `
ha-card { padding: 12px 16px 16px; }
h1 { font-size: 20px; font-weight: 500; margin: 4px 0 8px; }
section + section { margin-top: 16px; }
header { display: flex; align-items: center; gap: 8px; min-height: 36px; }
.dot { width: 9px; height: 9px; border-radius: 50%; background: var(--disabled-text-color, #9e9e9e); flex: none; }
.dot.on { background: var(--success-color, #4caf50); }
.tv { font-weight: 500; }
.state { color: var(--secondary-text-color); font-size: 12px; margin-right: auto; }
.all { border: none; border-radius: 16px; padding: 6px 12px; cursor: pointer; font: inherit; font-size: 13px;
  background: var(--primary-color); color: var(--text-primary-color, #fff); }
.panel { flex: none; display: flex; align-items: center; justify-content: center; width: 36px; height: 36px; border-radius: 50%; color: var(--secondary-text-color); --mdc-icon-size: 20px; }
.apps { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 8px; margin-top: 6px; }
.app { position: relative; display: flex; align-items: center; border-radius: 12px; overflow: hidden; background: var(--secondary-background-color); }
.app.active { box-shadow: inset 0 0 0 2px var(--primary-color); }
.launch { flex: 1; min-width: 0; display: flex; align-items: center; gap: 10px; padding: 10px; min-height: 52px; border: none; background: none;
  color: var(--primary-text-color); font: inherit; text-align: left; cursor: pointer; }
.launch[disabled] { cursor: default; opacity: .6; }
.launch img, .launch ha-icon { width: 32px; height: 32px; border-radius: 6px; flex: none; object-fit: cover; }
.launch ha-icon { --mdc-icon-size: 28px; display: flex; align-items: center; justify-content: center; color: var(--secondary-text-color); }
.text { min-width: 0; display: flex; flex-direction: column; }
.name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 14px; }
.sub { font-size: 12px; color: var(--secondary-text-color); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.update { border: none; background: none; color: var(--warning-color, #ffa600); cursor: pointer; padding: 0 10px; align-self: stretch; display: flex; align-items: center; }
.bar { position: absolute; left: 0; bottom: 0; height: 3px; background: var(--primary-color); transition: width .4s; }
button:focus-visible { outline: 2px solid var(--primary-color); outline-offset: -2px; }
.empty { color: var(--secondary-text-color); padding: 8px 0; }
`;

if (!customElements.get("ha-brew-card")) {
  customElements.define("ha-brew-card", HaBrewCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "ha-brew-card",
    name: cardText(null, "name"),
    description: cardText(null, "description"),
    preview: true,
    documentationURL: "https://github.com/Michailjovic/HA-Brew#dashboard-card",
  });
}
