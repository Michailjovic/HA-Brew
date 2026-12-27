/*
 * HA-Brew sound mode card: the modes an AV receiver offers for the sound that plays now, each with a short
 * explanation and the one recommended for films. Loaded by the integration itself; the HA-Brew panel uses it too.
 * It needs only entities and the standard action select.select_option.
 */

const SOUND_STRINGS = {
  en: {
    name: "HA-Brew: sound mode",
    description: "Sound modes of an AV receiver with explanations; tap one to choose it.",
    entity: "Sound mode of the receiver",
    title: "Title",
    show_others: "Explain the other modes as well",
    none: "No AV receiver yet. Add it: Settings → Devices & services → Add integration → HA-Brew → AV receiver.",
    off: "The receiver is off or does not answer.",
    incoming: "Incoming sound: {signal}",
    recommended: "Recommended for films",
    others: "Other modes",
    others_hint: "Not offered now: the receiver has them for other sound; Direct and Pure Direct only on its remote.",
    error: "Error",
  },
  cs: {
    name: "HA-Brew: zvukový režim",
    description: "Zvukové režimy AV receiveru s vysvětlením, klepnutím vybereš.",
    entity: "Zvukový režim receiveru",
    title: "Nadpis",
    show_others: "Vysvětlit i ostatní režimy",
    none: "Zatím žádný AV receiver. Přidej ho: Nastavení → Zařízení a služby → Přidat integraci → HA-Brew → AV receiver.",
    off: "Receiver je vypnutý nebo neodpovídá.",
    incoming: "Přichází: {signal}",
    recommended: "Doporučeno na film",
    others: "Další režimy",
    others_hint: "Teď v nabídce nejsou. Receiver je má pro jiný zvuk, Direct a Pure Direct jen na svém ovladači.",
    error: "Chyba",
  },
};

/* The first rule that fits the name wins; receivers put the names together, e.g. "Dolby Audio - DD +   + Neural:X". */
const SOUND_MODES = [
  { id: "pure_direct", rx: /pure direct/, label: "Pure Direct",
    en: "Like Direct, and also turns off the display and some circuits. For listening to music.",
    cs: "Jako Direct a navíc zhasne displej a vypne část obvodů. Na poslech hudby." },
  { id: "direct", rx: /^direct/, label: "Direct",
    en: "The sound as recorded, without any adjustments. For music.",
    cs: "Zvuk tak, jak je nahraný, bez úprav. Na hudbu." },
  { id: "multi_stereo", rx: /multi ch stereo|mch stereo/, label: "Multi Ch Stereo",
    en: "The same stereo from all speakers. For music all over the room, not for films.",
    cs: "Stejné stereo ze všech reproduktorů. Na hudbu po celé místnosti, na film ne." },
  { id: "stereo", rx: /^stereo/, label: "Stereo",
    en: "Only the two front speakers. For music; films lose their surround sound.",
    cs: "Jen dva přední reproduktory. Na hudbu, film přijde o prostorový zvuk." },
  { id: "virtual_x", rx: /virtual:x/, label: "DTS Virtual:X",
    en: "Only imitates height and space. For sets without ceiling or rear speakers.",
    cs: "Výšku a prostor jen napodobuje. Pro sestavy bez stropních nebo zadních reproduktorů." },
  { id: "neural_x", rx: /neural:x/, label: "+ Neural:X",
    en: "Keeps the channels of the film and adds the missing speakers the DTS way. Effects from behind tend to be stronger; worth a try with action films.",
    cs: "Kanály z filmu nechá a chybějící reproduktory dopočítá po způsobu DTS. Efekty zezadu bývají výraznější, zkus na akční film." },
  { id: "auro", rx: /auro/, label: "Auro-3D",
    en: "Adds space and height. Mostly for music.",
    cs: "Dopočítá prostor a výšku. Hlavně na hudbu." },
  { id: "atmos", rx: /atmos/, label: "Dolby Atmos",
    en: "The film as it was mixed: sounds are placed into all the speakers you have, also without ceiling ones. The best choice when the film has Atmos.",
    cs: "Film tak, jak byl namíchaný: zvuky rozmístí do všech reproduktorů, které máš, i bez stropních. Nejlepší volba, když film Atmos má." },
  { id: "dtsx", rx: /dts:x/, label: "DTS:X",
    en: "The film as it was mixed, DTS's counterpart of Atmos. The best choice when the film has DTS:X.",
    cs: "Film tak, jak byl namíchaný, obdoba Atmosu od DTS. Nejlepší volba, když film DTS:X má." },
  { id: "dolby_surround", rx: /dsurr?|dolby surround/, label: "+ Dolby Surround",
    en: "Keeps the channels of the film and gently adds the missing speakers. A safe choice for films and series.",
    cs: "Kanály z filmu nechá a chybějící reproduktory citlivě dopočítá. Jistota na filmy i seriály." },
  { id: "plain", rx: /dolby|dts|multi ch in|m ch in|imax|aac|mpeg/, label: "Dolby Digital, Dolby TrueHD, DTS, DTS-HD, Multi Ch In",
    en: "Only the channels of the film, nothing added. Ideal for 7.1; with 5.1 the rear speakers stay silent.",
    cs: "Jen kanály z filmu, nic nepřidává. Ideální pro 7.1, u 5.1 zadní reproduktory mlčí." },
];

const soundLang = (hass) => ((hass?.language || document.documentElement.lang || "en").startsWith("cs") ? "cs" : "en");
const soundText = (hass, key, vars = {}) => {
  let s = SOUND_STRINGS[soundLang(hass)][key] ?? key;
  for (const [k, v] of Object.entries(vars)) s = s.replace(`{${k}}`, () => v);
  return s;
};
const soundEsc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

/** What kind of mode a name of the receiver means; null = unknown. */
const soundMode = (name) => SOUND_MODES.find((mode) => mode.rx.test(String(name).toLowerCase())) ?? null;

/** The mode for films: what the film was mixed for, otherwise add the speakers it has no sound for. */
const recommendedMode = (options, signal = {}) => {
  const pick = (id) => options.find((name) => soundMode(name)?.id === id);
  const full = (signal.channels || []).includes("SBL");
  const dts = /dts/i.test(signal.format || "");
  const order = ["atmos", "dtsx", ...(full ? ["plain"] : []), ...(dts ? ["neural_x", "dolby_surround"] : ["dolby_surround", "neural_x"]), "plain"];
  return order.map(pick).find(Boolean) ?? null;
};

/** Selects with the sound mode of HA-Brew's receivers. */
const soundEntities = (hass) =>
  Object.entries(hass?.entities || {})
    .filter(([id, e]) => id.startsWith("select.") && e.platform === "habrew" && e.translation_key === "sound_mode")
    .map(([id]) => id)
    .sort();

class HaBrewSoundCard extends HTMLElement {
  constructor() {
    super();
    this._config = {};
    this._open = false;
    this._waiting = null; // the mode on its way
    this.attachShadow({ mode: "open" });
    this.shadowRoot.addEventListener("click", (ev) => this._onClick(ev));
  }

  static getStubConfig(hass) {
    const [entity] = soundEntities(hass);
    return entity ? { entity } : {};
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "entity", selector: { entity: { filter: { integration: "habrew", domain: "select" } } } },
        { name: "title", selector: { text: {} } },
        { name: "show_others", default: true, selector: { boolean: {} } },
      ],
      computeLabel: (field) => soundText(null, field.name),
    };
  }

  static entities(hass) {
    return soundEntities(hass);
  }

  setConfig(config) {
    this._config = { show_others: true, ...config };
    this._signature = null;
    if (this._hass) this._update();
  }

  set hass(hass) {
    this._hass = hass;
    this._update();
  }

  getCardSize() {
    return 6;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  _data() {
    const hass = this._hass;
    const id = this._config.entity || soundEntities(hass)[0];
    const state = hass.states[id];
    const device = hass.entities?.[id]?.device_id;
    const sensor = Object.entries(hass.entities || {}).find(
      ([other, e]) => device && e.device_id === device && other.startsWith("sensor.") && e.translation_key === "input_signal",
    )?.[0];
    const signal = hass.states[sensor];
    const dev = hass.devices?.[device];
    return {
      id: state ? id : null,
      name: this._config.title || dev?.name_by_user || dev?.name || state?.attributes.friendly_name || "",
      on: Boolean(state) && state.state !== "unavailable",
      current: state?.state,
      options: state?.attributes.options || [],
      signal: !signal || ["unknown", "unavailable", "off"].includes(signal.state) ? "" : (hass.formatEntityState?.(signal) ?? signal.state),
      format: signal?.attributes.format,
      channels: signal?.attributes.channels || [],
    };
  }

  _update() {
    if (!this._hass) return;
    const d = this._data();
    if (this._waiting && (d.current === this._waiting || !d.options.includes(this._waiting))) this._waiting = null;
    const signature = JSON.stringify([d, this._config, this._waiting, this._open, soundLang(this._hass)]);
    if (signature === this._signature) return; // every state change of the house comes through here
    this._signature = signature;
    const focused = this.shadowRoot.activeElement?.dataset?.mode;
    const t = (key, vars) => soundEsc(soundText(this._hass, key, vars));
    const best = recommendedMode(d.options, d);
    const offered = new Set(d.options.map((name) => soundMode(name)?.id));
    const others = SOUND_MODES.filter((mode) => !offered.has(mode.id));
    const text = (mode) => soundEsc(mode?.[soundLang(this._hass)] || "");
    const body = !d.id
      ? `<div class="empty">${t("none")}</div>`
      : `<header><ha-icon icon="mdi:surround-sound"></ha-icon><div><div class="title">${soundEsc(d.name)}</div>
          <div class="sub">${d.on ? (d.signal ? t("incoming", { signal: d.signal }) : "") : t("off")}</div></div></header>
        ${d.on ? `<div class="modes" role="radiogroup" aria-label="${t("entity")}">${d.options
          .map((name) => {
            const on = (this._waiting ?? d.current) === name;
            return `<button class="mode ${on ? "on" : ""} ${this._waiting === name ? "waiting" : ""}" role="radio" aria-checked="${on}" data-mode="${soundEsc(name)}">
              <ha-icon icon="${on ? "mdi:radiobox-marked" : "mdi:radiobox-blank"}"></ha-icon>
              <span class="text"><span class="name">${soundEsc(name.replace(/\s+/g, " "))}${name === best ? `<span class="best">${t("recommended")}</span>` : ""}</span>
              <span class="sub">${text(soundMode(name))}</span></span></button>`;
          })
          .join("")}</div>` : ""}
        ${this._config.show_others !== false && others.length ? `<details ${this._open ? "open" : ""}><summary>${t("others")}</summary>
          <p class="sub">${t("others_hint")}</p>
          ${others.map((mode) => `<div class="other"><div class="name">${soundEsc(mode.label)}</div><div class="sub">${text(mode)}</div></div>`).join("")}</details>` : ""}`;
    this.shadowRoot.innerHTML = `<style>${SOUND_STYLE}</style><ha-card>${body}</ha-card>`;
    if (focused) [...this.shadowRoot.querySelectorAll("[data-mode]")].find((el) => el.dataset.mode === focused)?.focus();
  }

  async _onClick(ev) {
    if (ev.target.closest("summary")) {
      ev.preventDefault(); // drawn again by _update, which remembers it
      this._open = !this._open;
      this._update();
      return;
    }
    const mode = ev.target.closest("[data-mode]")?.dataset.mode;
    const { id, current } = this._data();
    if (!mode || !id || this._waiting || mode === current) return;
    this._waiting = mode;
    this._update();
    try {
      await this._hass.callService("select", "select_option", { entity_id: id, option: mode });
    } catch (err) {
      const message = `${soundText(this._hass, "error")}: ${err.message || err}`;
      this.dispatchEvent(new CustomEvent("hass-notification", { detail: { message }, bubbles: true, composed: true }));
    }
    this._waiting = null;
    this._update();
  }
}

const SOUND_STYLE = `
:host { display: block; }
ha-card { display: block; padding: 12px 16px 16px; }
header { display: flex; align-items: center; gap: 12px; margin-bottom: 10px; }
header ha-icon { color: var(--primary-color); --mdc-icon-size: 28px; }
.title { font-size: 18px; font-weight: 500; }
.sub { font-size: 13px; line-height: 1.4; color: var(--secondary-text-color); }
.modes { display: grid; gap: 8px; }
.mode { display: flex; align-items: flex-start; gap: 12px; width: 100%; padding: 12px; border: none; border-radius: 12px; cursor: pointer;
  background: var(--secondary-background-color); color: var(--primary-text-color); font: inherit; text-align: left; }
.mode.on { box-shadow: inset 0 0 0 2px var(--primary-color); cursor: default; }
.mode ha-icon { flex: none; color: var(--secondary-text-color); }
.mode.on ha-icon { color: var(--primary-color); }
.mode.waiting { opacity: .7; }
.text { min-width: 0; display: flex; flex-direction: column; gap: 3px; }
.name { font-size: 15px; font-weight: 500; display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; }
.best { font-size: 12px; font-weight: 500; padding: 2px 8px; border-radius: 10px; background: var(--primary-color); color: var(--text-primary-color, #fff); }
details { margin-top: 12px; }
summary { cursor: pointer; padding: 6px 0; font-weight: 500; }
details p { margin: 0 0 4px; }
.other { padding: 8px 0; border-top: 1px solid var(--divider-color); }
button:focus-visible, summary:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
.empty { color: var(--secondary-text-color); padding: 8px 0; }
`;

if (!customElements.get("ha-brew-sound-card")) {
  customElements.define("ha-brew-sound-card", HaBrewSoundCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "ha-brew-sound-card",
    name: soundText(null, "name"),
    description: soundText(null, "description"),
    preview: true,
    documentationURL: "https://github.com/Michailjovic/HA-Brew#dashboard-card",
  });
}
