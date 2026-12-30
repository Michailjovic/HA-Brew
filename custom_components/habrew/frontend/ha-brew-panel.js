/*
 * HA-Brew sidebar panel.
 * Plain web component (no build step). Talks to the integration over the WebSocket API
 * (habrew/*) and reads live install progress from the update entities.
 */

const STRINGS = {
  en: {
    tvs: "TVs",
    catalog: "Catalog",
    certificates: "Certificates",
    refresh: "Check now",
    online: "Online",
    offline: "Offline",
    not_loaded: "Not loaded",
    managed: "Managed by HA-Brew",
    app: "App",
    on_tv: "On TV",
    available: "Available",
    source: "Source",
    action: "",
    install: "Install",
    update: "Update",
    reinstall: "Reinstall",
    up_to_date: "Up to date",
    remove: "Remove",
    confirm_remove: "Really remove?",
    other_apps: "Other apps on the TV",
    manage: "Manage",
    not_in_catalog: "not in catalog",
    add_github: "Add from GitHub",
    name: "Name",
    repo: "Repository (owner/name)",
    pattern: "Release file (regex)",
    prereleases: "Pre-releases",
    search: "Search from Home Assistant",
    search_hint: "Adds a few lines to the app, so that Home Assistant can open its search with a text. Needs local control of the TV. Install the app again after changing this.",
    playback: "Report playback to Home Assistant",
    playback_hint: "Adds sensors for playing/paused, the title and the last use of the remote, and a picture of the film. Install the app again after changing this.",
    certificate: "Certificate",
    tv: "TV",
    save: "Add",
    cancel: "Cancel",
    no_tvs: "No TV added yet.",
    add_tv: "Add a TV",
    no_certs: "Add a signing certificate to this TV first.",
    add_cert: "Add certificate",
    search: "Search apps…",
    all_categories: "All categories",
    show_adult: "Show 18+",
    add_to_tv: "Add to TV",
    install_now: "Install right away",
    added: "Added",
    installed_on: "Installed",
    requires: "{os} ≥ {v}",
    partner: "Partner certificate",
    flag_root: "needs root",
    "flag_closed-source": "closed source",
    "flag_self-updating": "self-updating",
    catalog_credit: "Catalog: Apps2Samsung community packages",
    catalog_error: "The catalog could not be loaded.",
    expires: "Expires",
    days_left: "{d} days",
    expired: "expired",
    cert_type_tizenbrew: "TizenBrew Installer",
    cert_type_p12: "author.p12 + distributor.p12",
    cert_type_samsung: "Created by HA-Brew (Samsung account)",
    author: "Author",
    installing: "Installing… {p} %",
    done_install: "{app} installed.",
    done_add: "{app} added.",
    error: "Error",
    github: "GitHub",
    catalog_src: "Catalog",
    loading: "Loading…",
    no_apps: "No apps managed yet. Add one from the catalog, from GitHub, or manage an app below.",
    tv_offline_hint: "The TV is off or not reachable. Versions shown are the last known.",
    needs_tv_on: "Turn the TV on (Developer Mode must stay enabled) and press Check now.",
    launch: "Launch",
    launched: "{app} started on the TV.",
    wake: "Turn TV on",
    woke: "The TV is on.",
    wake_settings: "Wake-up settings",
    wake_hint: "The TV will be woken up automatically before installing or launching.",
    sideloaded_apps: "Other sideloaded apps (not managed)",
    store_apps: "Samsung store and system apps",
    store_hint: "These are updated by Samsung; HA-Brew does not manage them.",
    take_over: "Take over",
    takeover_hint: "Pick the variant that is installed on the TV and the certificate it was installed with, otherwise the TV refuses updates.",
    variant: "Variant",
    managed_on: "{tv}: managed ({v})",
    installed_unmanaged: "{tv}: installed {v}, not managed",
    show: "Show",
    origin_store: "Samsung store",
    origin_system: "System",
    devmode: "Developer Mode",
    devmode_left: "{h} h left",
    devmode_until: "until {d}",
    devmode_unknown: "not checked yet",
    devmode_extend: "Extend",
    devmode_extended: "Developer Mode extended.",
    devmode_hint: "LG removes all Developer Mode apps when the session runs out. HA-Brew extends it once a day.",
    takeover_hint_webos: "HA-Brew will update this app from the selected source.",
    no_certs_needed: "LG TVs do not need signing certificates.",
    platform_tizen: "Samsung",
    root_any: "Root: all apps",
    root_no: "Without root",
    root_only: "Root only",
    platform_webos: "LG",
    stop_managing: "Only stop managing",
    uninstall_tv: "Uninstall from TV",
    done_uninstall: "{app} was removed from the TV.",
    reinstall_hint: "The app on the TV was installed with another certificate. Uninstalling it and installing it again fixes this, but the app loses its data (logins, settings).",
    reinstall_clean: "Uninstall and install again",
    update_all: "Update all ({n})",
    restore_missing: "Restore missing apps ({n})",
    restore_hint: "These apps were on the TV and are gone (Developer Mode expired, or the TV was reset): {apps}.",
    bulk_done: "Installed: {n}.",
    bulk_failed: "Failed: {apps}",
    missing: "missing on the TV",
    pinned: "stays on {v}",
    edit: "Edit",
    edit_title: "Edit {app}",
    save_changes: "Save",
    saved: "Saved.",
    saved_reinstall: "Saved. Install the app again to apply the change.",
    cert_change_hint: "The TV refuses an update signed by another author. If that happens, HA-Brew offers to uninstall the app and install it again (its data is lost).",
    version: "Version",
    version_latest: "Always the newest",
    version_previous: "{v} (previously installed, kept in Home Assistant)",
    version_loading: "Loading versions…",
    prerelease: "pre-release",
    install_version: "Install {v}",
    settings: "App settings",
    settings_hint: "These values are written into the package before it is installed. They stay in Home Assistant and are used for every update.",
    settings_missing: "Fill in the app settings first",
    settings_fill: "Fill in",
    settings_stored: "stored, leave empty to keep",
    settings_help: "Help",
    optional: "optional",
    partner_warning: "The author asks for a Partner certificate, yours is Public. The app may refuse to install or work only partly.",
    too_old: "{tv} runs {os} {v}, the app needs {r} or newer.",
    whats_new: "What's new in {v}",
    no_notes: "The author published no notes.",
    open_page: "Open the project page",
    close: "Close",
    sort: "Sort",
    sort_name: "By name",
    sort_added: "Newest first",
    sort_downloads: "Most downloaded",
    new: "new",
    downloads: "{n} downloads",
    screenshots: "Screenshots",
    nothing_found: "No app matches the filter.",
    other_variant: "{tv}: another variant is managed ({app})",
    repos_hint: "More LG repositories can be added in the TV's settings (Configure).",
    no_release_yet: "{app} was added, but its package could not be loaded yet. Install it from the TVs tab later.",
    variants_one: "{n} variant",
    variants_other: "{n} variants",
    count_one: "{n} app",
    count_other: "{n} apps",
    flag_paid: "paid",
    flag_freemium: "partly paid",
    messages_add: "Messages on the TV screen",
    messages_hint: "Installs HA-Brew Messages, a small app that shows messages from Home Assistant over whatever is on screen. You get an action and a notify entity for your automations. It needs a Samsung certificate with the Partner level.",
    messages_src: "Part of HA-Brew",
    power_on: "Open when the TV turns on",
    power_on_none: "Nothing",
    power_on_hint: "The TV opens the app by itself, without Home Assistant. Needs HA-Brew Messages 1.1.0 or newer.",
    return_to_app: "Return to it when another app closes",
    return_hint: "For example after leaving YouTube with the Back button. The Home button still shows the TV's home screen. Needs HA-Brew Messages 1.2.0 or newer.",
    power_on_chip: "At power-on: {app}",
    messages_test: "Show a test message",
    messages_test_text: "Messages from Home Assistant work.",
    messages_sent: "Message sent, look at the TV.",
    messages_no_partner: "None of your certificates has the Partner level. Create one: Add certificate → Samsung account → Partner.",
    stremio_hint: "Connect your Stremio account and every TV gets a sensor with the film that Stremio plays, and its picture. HA-Brew reads your library from Stremio's servers, only while Stremio is open on a TV. It never sees your password.",
    stremio_connect: "Connect Stremio",
    stremio_disconnect: "Disconnect",
    stremio_connected: "Connected",
    stremio_step: "Open Stremio's page, sign in there and confirm the code:",
    stremio_open: "Open Stremio's page",
    stremio_waiting: "Waiting for your confirmation …",
    stremio_expired: "The code was not confirmed in time. Try it again.",
    stremio_done: "Stremio is connected.",
    stremio_need_messages: "{tv}: needs HA-Brew Messages (Messages on the TV screen).",
    stremio_need_webostv: "{tv}: needs Home Assistant's LG webOS TV integration.",
  },
  cs: {
    tvs: "Televize",
    catalog: "Katalog",
    certificates: "Certifikáty",
    refresh: "Zkontrolovat",
    online: "Online",
    offline: "Offline",
    not_loaded: "Nenačteno",
    managed: "Spravováno HA-Brew",
    app: "Aplikace",
    on_tv: "V TV",
    available: "Dostupná",
    source: "Zdroj",
    action: "",
    install: "Nainstalovat",
    update: "Aktualizovat",
    reinstall: "Přeinstalovat",
    up_to_date: "Aktuální",
    remove: "Odebrat",
    confirm_remove: "Opravdu odebrat?",
    other_apps: "Další aplikace v televizi",
    manage: "Spravovat",
    not_in_catalog: "není v katalogu",
    add_github: "Přidat z GitHubu",
    name: "Název",
    repo: "Repozitář (vlastník/název)",
    pattern: "Soubor z release (regex)",
    prereleases: "Předběžné verze",
    search: "Hledat z Home Assistantu",
    search_hint: "Přidá do aplikace pár řádků, aby Home Assistant mohl otevřít její vyhledávání s napsaným textem. Potřebuje místní ovládání televize. Po změně aplikaci znovu nainstaluj.",
    playback: "Hlásit přehrávání do Home Assistantu",
    playback_hint: "Přidá senzory přehrávání, názvu a posledního použití ovladače a obrázek filmu. Po změně aplikaci znovu nainstaluj.",
    certificate: "Certifikát",
    tv: "Televize",
    save: "Přidat",
    cancel: "Zrušit",
    no_tvs: "Zatím není přidaná žádná televize.",
    add_tv: "Přidat televizi",
    no_certs: "Nejdřív k této televizi přidej podpisový certifikát.",
    add_cert: "Přidat certifikát",
    search: "Hledat aplikace…",
    all_categories: "Všechny kategorie",
    show_adult: "Zobrazit 18+",
    add_to_tv: "Přidat do TV",
    install_now: "Rovnou nainstalovat",
    added: "Přidáno",
    installed_on: "Nainstalováno",
    requires: "{os} ≥ {v}",
    partner: "Partner certifikát",
    flag_root: "vyžaduje root",
    "flag_closed-source": "uzavřený kód",
    "flag_self-updating": "aktualizuje se sama",
    catalog_credit: "Katalog: Apps2Samsung community packages",
    catalog_error: "Katalog se nepodařilo načíst.",
    expires: "Platnost do",
    days_left: "{d} dní",
    expired: "vypršel",
    cert_type_tizenbrew: "TizenBrew Installer",
    cert_type_p12: "author.p12 + distributor.p12",
    cert_type_samsung: "Vytvořený v HA-Brew (účet Samsung)",
    author: "Autor",
    installing: "Instaluji… {p} %",
    done_install: "{app} nainstalováno.",
    done_add: "{app} přidáno.",
    error: "Chyba",
    github: "GitHub",
    catalog_src: "Katalog",
    loading: "Načítám…",
    no_apps: "Zatím žádné spravované aplikace. Přidej je z katalogu, z GitHubu nebo převezmi aplikaci níže.",
    tv_offline_hint: "Televize je vypnutá nebo nedostupná. Zobrazené verze jsou poslední známé.",
    needs_tv_on: "Zapni televizi (Developer Mode musí zůstat zapnutý) a dej Zkontrolovat.",
    launch: "Spustit",
    launched: "{app} spuštěno v televizi.",
    wake: "Zapnout TV",
    woke: "Televize je zapnutá.",
    wake_settings: "Nastavení probuzení",
    wake_hint: "Před instalací nebo spuštěním se televize sama probudí.",
    sideloaded_apps: "Další nahrané aplikace (mimo HA-Brew)",
    store_apps: "Aplikace z obchodu Samsung a systémové",
    store_hint: "Aktualizuje je Samsung, HA-Brew je nespravuje.",
    take_over: "Převzít do správy",
    takeover_hint: "Vyber variantu, která je v televizi, a certifikát, kterým byla nainstalována – jinak televize aktualizace odmítne.",
    variant: "Varianta",
    managed_on: "{tv}: spravováno ({v})",
    installed_unmanaged: "{tv}: nainstalováno {v}, mimo HA-Brew",
    show: "Zobrazit",
    origin_store: "Obchod Samsung",
    origin_system: "Systémová",
    devmode: "Developer Mode",
    devmode_left: "zbývá {h} h",
    devmode_until: "do {d}",
    devmode_unknown: "zatím neověřeno",
    devmode_extend: "Prodloužit",
    devmode_extended: "Developer Mode prodloužen.",
    devmode_hint: "Po vypršení relace LG smaže všechny aplikace z Developer Mode. HA-Brew ji prodlužuje jednou denně.",
    takeover_hint_webos: "HA-Brew bude aplikaci aktualizovat z vybraného zdroje.",
    no_certs_needed: "Televize LG podpisové certifikáty nepotřebují.",
    platform_tizen: "Samsung",
    root_any: "Root: všechny aplikace",
    root_no: "Bez rootu",
    root_only: "Jen s rootem",
    platform_webos: "LG",
    stop_managing: "Jen přestat spravovat",
    uninstall_tv: "Odinstalovat z TV",
    done_uninstall: "{app} byla z televize odinstalována.",
    reinstall_hint: "Aplikace v TV byla nainstalována jiným certifikátem. Pomůže ji odinstalovat a nainstalovat znovu, aplikace ale přijde o svá data (přihlášení, nastavení).",
    reinstall_clean: "Odinstalovat a nainstalovat znovu",
    update_all: "Aktualizovat vše ({n})",
    restore_missing: "Obnovit chybějící aplikace ({n})",
    restore_hint: "Tyto aplikace v televizi byly a zmizely (vypršel Developer Mode, nebo se televize resetovala): {apps}.",
    bulk_done: "Nainstalováno: {n}.",
    bulk_failed: "Nepodařilo se: {apps}",
    missing: "v TV chybí",
    pinned: "zůstává na {v}",
    edit: "Upravit",
    edit_title: "Upravit {app}",
    save_changes: "Uložit",
    saved: "Uloženo.",
    saved_reinstall: "Uloženo. Změna se projeví po nové instalaci aplikace.",
    cert_change_hint: "Televize odmítne aktualizaci podepsanou jiným autorem. HA-Brew pak nabídne odinstalaci a novou instalaci (aplikace přijde o data).",
    version: "Verze",
    version_latest: "Vždy nejnovější",
    version_previous: "{v} (předchozí instalace, uložená v Home Assistantu)",
    version_loading: "Načítám verze…",
    prerelease: "předběžná",
    install_version: "Nainstalovat {v}",
    settings: "Nastavení aplikace",
    settings_hint: "Hodnoty se zapíšou do balíčku před instalací. Zůstávají v Home Assistantu a použijí se při každé aktualizaci.",
    settings_missing: "Nejdřív vyplň nastavení aplikace",
    settings_fill: "Vyplnit",
    settings_stored: "uloženo, prázdné = beze změny",
    settings_help: "Nápověda",
    optional: "nepovinné",
    partner_warning: "Autor požaduje certifikát Partner, tvůj je Public. Aplikace se nemusí nainstalovat nebo může fungovat jen částečně.",
    too_old: "{tv} má {os} {v}, aplikace potřebuje {r} nebo novější.",
    whats_new: "Co je nového v {v}",
    no_notes: "Autor k verzi nic nenapsal.",
    open_page: "Otevřít stránku projektu",
    close: "Zavřít",
    sort: "Řazení",
    sort_name: "Podle názvu",
    sort_added: "Nejnovější",
    sort_downloads: "Nejstahovanější",
    new: "nové",
    downloads: "{n} stažení",
    screenshots: "Snímky obrazovky",
    nothing_found: "Filtru neodpovídá žádná aplikace.",
    other_variant: "{tv}: spravuje se jiná varianta ({app})",
    repos_hint: "Další LG repozitáře se přidávají v nastavení televize (Konfigurovat).",
    no_release_yet: "{app} je přidaná, ale balíček se zatím nepodařilo načíst. Nainstaluj ji později v záložce Televize.",
    variants_one: "{n} varianta",
    variants_few: "{n} varianty",
    variants_other: "{n} variant",
    count_one: "{n} aplikace",
    count_few: "{n} aplikace",
    count_other: "{n} aplikací",
    flag_paid: "placené",
    flag_freemium: "částečně placené",
    messages_add: "Zprávy na obrazovce TV",
    messages_hint: "Nainstaluje HA-Brew Messages, malou aplikaci, která ukazuje zprávy z Home Assistantu přes cokoliv, co je zrovna na obrazovce. Pro automatizace dostaneš akci a notify entitu. Potřebuje certifikát Samsung úrovně Partner.",
    messages_src: "Součást HA-Brew",
    power_on: "Po zapnutí TV otevřít",
    power_on_none: "Nic",
    power_on_hint: "Televize aplikaci otevře sama, bez Home Assistantu. Potřebuje HA-Brew Messages 1.1.0 nebo novější.",
    return_to_app: "Vracet se do ní po zavření jiné aplikace",
    return_hint: "Třeba když opustíš YouTube tlačítkem Zpět. Tlačítko Domů dál ukáže domovskou obrazovku televize. Potřebuje HA-Brew Messages 1.2.0 nebo novější.",
    power_on_chip: "Po zapnutí: {app}",
    messages_test: "Ukázat zkušební zprávu",
    messages_test_text: "Zprávy z Home Assistantu fungují. Příliš žluťoučký kůň.",
    messages_sent: "Zpráva odeslaná, podívej se na TV.",
    messages_no_partner: "Žádný certifikát nemá úroveň Partner. Vytvoř nový: Přidat certifikát → účet Samsung → Partner.",
    stremio_hint: "Připoj svůj účet Stremia a každá televize dostane senzor s filmem, který Stremio přehrává, a jeho obrázek. HA-Brew čte tvoji knihovnu ze serverů Stremia, jen když je Stremio na některé televizi otevřené. Tvoje heslo nikdy nevidí.",
    stremio_connect: "Připojit Stremio",
    stremio_disconnect: "Odpojit",
    stremio_connected: "Připojeno",
    stremio_step: "Otevři stránku Stremia, přihlas se tam a potvrď kód:",
    stremio_open: "Otevřít stránku Stremia",
    stremio_waiting: "Čekám na tvoje potvrzení …",
    stremio_expired: "Kód nebyl včas potvrzen. Zkus to znovu.",
    stremio_done: "Stremio je připojené.",
    stremio_need_messages: "{tv}: potřebuje HA-Brew Messages (Zprávy na obrazovce TV).",
    stremio_need_webostv: "{tv}: potřebuje integraci LG webOS TV v Home Assistantu.",
  },
};

const esc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const NEW_DAYS = 30;
const SECRET_RX = /token|key|pass|secret/i;

/** Compare versions part by part: 1.10.0 is newer than 1.9.0. */
const compareVersions = (a, b) => {
  const parts = (v) => String(v ?? "").split(/[^0-9]+/).filter(Boolean).map(Number);
  const [x, y] = [parts(a), parts(b)];
  for (let i = 0; i < Math.max(x.length, y.length); i++) {
    const d = (x[i] ?? 0) - (y[i] ?? 0);
    if (d) return d;
  }
  return 0;
};

class HaBrewPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._tab = "tvs";
    this._overview = null;
    this._catalog = null;
    this._catalogs = {};
    this._catalogPlatform = null;
    this._catalogError = null;
    this._busy = {};
    this._form = null; // {kind, entry, ...}
    this._confirm = null;
    this._reinstall = new Set(); // apps the TV refused because of another author certificate
    this._stremio = null; // {code, link} while the user confirms it on Stremio's page
    this._notes = null; // {sub, notes, url, version}
    this._sound = new Map(); // cards of AV receivers by entity; kept so that they are not drawn again
    this._open = new Set(); // <details> the user opened
    this._filter = { q: "", cat: "", adult: false, root: "", sort: "name" };
    this.shadowRoot.addEventListener("click", (ev) => this._onClick(ev));
    this.shadowRoot.addEventListener("input", (ev) => this._onInput(ev));
    this.shadowRoot.addEventListener("change", (ev) => this._onChange(ev));
  }

  // ------------------------------------------------------------------ HA properties
  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) {
      this._load();
      this._timer = setInterval(() => this._load(true), 60000);
      return;
    }
    for (const card of this._sound.values()) card.hass = hass;
    this._watchStates();
  }

  get hass() {
    return this._hass;
  }

  set narrow(value) {
    this._narrow = value;
    this._render();
  }

  set panel(_value) {}

  disconnectedCallback() {
    clearInterval(this._timer);
  }

  // ------------------------------------------------------------------ helpers
  t(key, vars = {}) {
    const lang = (this._hass?.language || "en").startsWith("cs") ? "cs" : "en";
    let s = STRINGS[lang][key] ?? STRINGS.en[key] ?? key;
    for (const [k, v] of Object.entries(vars)) s = s.replace(`{${k}}`, () => v);
    return s;
  }

  /** Text with a number in the right plural form. */
  tn(key, n) {
    const lang = (this._hass?.language || "en").startsWith("cs") ? "cs" : "en";
    const form = new Intl.PluralRules(lang).select(n);
    return this.t(STRINGS[lang][`${key}_${form}`] ? `${key}_${form}` : `${key}_other`, { n });
  }

  _date(value) {
    return new Date(value).toLocaleDateString(this._hass?.locale?.language || this._hass?.language);
  }

  _flag(flag) {
    const key = `flag_${flag}`;
    return STRINGS.en[key] ? this.t(key) : flag;
  }

  _ws(type, data = {}) {
    return this._hass.callWS({ type: `habrew/${type}`, ...data });
  }

  _toast(message) {
    this.dispatchEvent(new CustomEvent("hass-notification", { detail: { message }, bubbles: true, composed: true }));
  }

  _navigate(path) {
    history.pushState(null, "", path);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }

  _entityProgress(app) {
    const st = app.entity_id && this._hass?.states[app.entity_id];
    // the entity is live; the overview may still hold a value from an install that has ended
    if (st && "in_progress" in st.attributes) return st.attributes.in_progress ? (st.attributes.update_percentage ?? 0) : null;
    return app.progress ?? null;
  }

  _watchStates() {
    if (!this._overview) return;
    const ids = this._overview.tvs.flatMap((tv) => tv.apps.map((a) => a.entity_id)).filter(Boolean);
    const versions = [];
    const progress = [];
    for (const id of ids) {
      const s = this._hass.states[id];
      if (!s) continue;
      const a = s.attributes;
      versions.push(`${s.state}|${a.installed_version}|${a.latest_version}|${a.tv_reachable}`);
      progress.push(`${a.in_progress}|${a.update_percentage}`);
    }
    const vSig = versions.join(";");
    const pSig = progress.join(";");
    if (vSig !== this._vSig) {
      const initial = this._vSig === undefined;
      this._vSig = vSig;
      this._pSig = pSig;
      if (!initial) this._load();
      return;
    }
    if (pSig !== this._pSig) {
      this._pSig = pSig;
      this._render();
    }
  }

  /** Read the overview again; with onlyChanges nothing is drawn when it is the same. */
  async _load(onlyChanges = false) {
    const seq = (this._seq = (this._seq || 0) + 1);
    try {
      const overview = await this._ws("overview");
      if (seq !== this._seq) return; // a newer request is on its way
      const json = JSON.stringify(overview);
      if (onlyChanges && json === this._overviewJson) return;
      this._overviewJson = json;
      this._overview = overview;
    } catch (err) {
      if (onlyChanges) return;
      this._toast(`${this.t("error")}: ${err.message || err}`);
    }
    if (this._tab === "catalog" && !this._catalog) await this._loadCatalog();
    this._render();
  }

  _platforms() {
    return [...new Set((this._overview?.tvs || []).map((tv) => tv.platform))];
  }

  async _loadCatalog(refresh = false) {
    const platforms = this._platforms();
    if (!platforms.includes(this._catalogPlatform)) this._catalogPlatform = platforms[0] || "tizen";
    const platform = this._catalogPlatform;
    try {
      if (refresh || !this._catalogs[platform]) this._catalogs[platform] = await this._ws("catalog", { refresh, platform });
      if (platform !== this._catalogPlatform) return; // the user switched meanwhile
      this._catalog = this._catalogs[platform];
      this._catalogError = null;
      if (!this._sorts().includes(this._filter.sort)) this._filter.sort = "name";
    } catch (err) {
      if (platform !== this._catalogPlatform) return;
      this._catalog = null;
      this._catalogError = err.message || String(err);
    }
  }

  _sorts() {
    const entries = this._catalog?.entries || [];
    return ["name", ...(entries.some((e) => e.added) ? ["added"] : []), ...(entries.some((e) => e.downloads) ? ["downloads"] : [])];
  }

  // ------------------------------------------------------------------ events
  async _onClick(ev) {
    const el = ev.target.closest("[data-action]");
    if (!el) return;
    const { action, entry, sub, key, pkg, tab } = el.dataset;
    switch (action) {
      case "menu":
        this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true }));
        break;
      case "tab":
        this._tab = tab;
        this._form = null;
        if (tab === "catalog" && !this._catalog) {
          this._render();
          await this._loadCatalog();
        }
        this._render();
        break;
      case "refresh":
        await this._run(`refresh:${entry}`, () => this._ws("refresh", { entry_id: entry }));
        break;
      case "refresh-catalog":
        await this._run("catalog", () => this._loadCatalog(true));
        break;
      case "catalog-platform":
        this._catalogPlatform = el.dataset.platform;
        this._form = null;
        this._catalog = null;
        this._filter.cat = ""; // every platform has its own categories
        this._render();
        await this._loadCatalog();
        this._render();
        break;
      case "stremio-connect":
        this._connectStremio().catch((err) => this._toast(`${this.t("error")}: ${err.message || err}`));
        return;
      case "stremio-cancel":
        this._stremio = null;
        this._render();
        break;
      case "stremio-disconnect":
        await this._run("stremio", () => this._ws("stremio/disconnect"));
        break;
      case "devmode-extend":
        await this._run(`devmode:${entry}`, () => this._ws("devmode/extend", { entry_id: entry }), this.t("devmode_extended"));
        break;
      case "install":
        await this._install(entry, sub);
        break;
      case "remove": {
        const key = sub || `app:${el.dataset.app}`;
        this._confirm = key;
        this._render();
        setTimeout(() => {
          if (this._confirm === key) {
            this._confirm = null;
            this._render();
          }
        }, 8000);
        return;
      }
      case "remove-confirmed":
        this._confirm = null;
        await this._run(`remove:${sub}`, () => this._ws("app/remove", { entry_id: entry, subentry_id: sub }));
        break;
      case "uninstall": {
        this._confirm = null;
        const payload = { entry_id: entry, app_id: el.dataset.app };
        if (sub) payload.subentry_id = sub;
        await this._run(`uninstall:${el.dataset.app}`, () => this._ws("app/uninstall", payload), this.t("done_uninstall", { app: el.dataset.title || el.dataset.app }));
        break;
      }
      case "reinstall-clean":
        this._reinstall.delete(sub);
        await this._run(
          `install:${sub}`,
          () => this._ws("app/uninstall", { entry_id: entry, subentry_id: sub, app_id: el.dataset.app, reinstall: true }),
          this.t("done_install", { app: el.dataset.title || "" }),
        );
        break;
      case "form-manage":
        this._form = { kind: "manage", entry, pkg };
        this._render();
        break;
      case "form-github":
        this._form = { kind: "github", entry, name: el.dataset.name || "", repo: el.dataset.repo || "", pattern: el.dataset.pattern || "" };
        this._render();
        break;
      case "form-messages":
        this._form = { kind: "messages", entry };
        this._render();
        break;
      case "messages-test":
        await this._run(`messages:${entry}`, () => this._ws("messages/test", { entry_id: entry, message: this.t("messages_test_text") }), this.t("messages_sent"));
        break;
      case "form-edit":
        this._form = { kind: "edit", entry, sub };
        this._render();
        this._loadVersions(entry, sub);
        break;
      case "install-all":
        await this._installAll(entry, el.dataset.mode);
        break;
      case "notes":
        await this._showNotes(entry, sub);
        break;
      case "form-catalog":
        this._form = { kind: "catalog", key, mode: el.dataset.mode || "add" };
        this._render();
        break;
      case "form-cancel":
        this._form = null;
        this._render();
        break;
      case "form-submit":
        await this._submitForm(el.closest("form"));
        break;
      case "launch":
        await this._run(`launch:${el.dataset.app}`, () => this._ws("app/launch", { entry_id: entry, app_id: el.dataset.app }), this.t("launched", { app: el.dataset.title || "" }));
        break;
      case "wake":
        await this._run(`wake:${entry}`, () => this._ws("wake", { entry_id: entry }), this.t("woke"));
        break;
      case "wake-settings":
        this._navigate(`/config/integrations/integration/habrew`);
        break;
      case "open-config":
        this._navigate(`/config/integrations/integration/habrew`);
        break;
      case "add-tv":
        this._navigate(`/config/integrations/dashboard/add?domain=habrew`);
        break;
      default:
        break;
    }
  }

  _onInput(ev) {
    const el = ev.target;
    if (!el.dataset.filter) return;
    if (el.dataset.filter === "adult") this._filter.adult = el.checked;
    else this._filter[el.dataset.filter] = el.value;
    const list = this.shadowRoot.getElementById("catalog-list");
    if (!list) return;
    const typed = this._formState();
    this._keepOpen();
    list.innerHTML = this._catalogItems();
    this._restoreForm(typed);
  }

  // Filters react to "input" only: "change" fires when the search field loses focus, and redrawing
  // the list at that moment would swallow the click that caused it.
  _onChange(ev) {
    const el = ev.target;
    if (!["catalog", "manage"].includes(this._form?.kind) || !["entry_id", "catalog_key"].includes(el.name)) return;
    if (el.name === "entry_id") this._form.entry = el.value;
    else this._form.variant = el.value;
    this._render();
  }

  /** Remember which <details> are open before they are drawn again. */
  _keepOpen() {
    for (const el of this.shadowRoot.querySelectorAll("details[data-open]")) {
      if (el.open) this._open.add(el.dataset.open);
      else this._open.delete(el.dataset.open);
    }
  }

  async _run(busyKey, fn, okMessage, onError) {
    this._busy[busyKey] = true;
    this._render();
    try {
      const result = await fn();
      if (okMessage) this._toast(okMessage);
      return result;
    } catch (err) {
      this._toast(`${this.t("error")}: ${err.message || err}`);
      if (onError) onError(err);
      return undefined;
    } finally {
      delete this._busy[busyKey];
      await this._load();
    }
  }

  async _install(entry, sub) {
    const app = this._findApp(entry, sub);
    this._reinstall.delete(sub);
    await this._run(
      `install:${sub}`,
      () => this._ws("app/install", { entry_id: entry, subentry_id: sub }),
      this.t("done_install", { app: app?.title || "" }),
      (err) => {
        if (err.code === "install_author_mismatch") this._reinstall.add(sub);
        if (err.code === "settings_missing") this._form = { kind: "edit", entry, sub };
      },
    );
  }

  async _installAll(entry, mode) {
    const result = await this._run(`all:${entry}`, () => this._ws("install_all", { entry_id: entry, mode }));
    if (!result) return;
    for (const f of result.failed) if (f.code === "install_author_mismatch") this._reinstall.add(f.subentry_id);
    const failed = result.failed.map((f) => `${f.title} (${f.error})`).join(", ");
    this._toast([this.t("bulk_done", { n: result.installed.length }), failed && this.t("bulk_failed", { apps: failed })].filter(Boolean).join(" "));
    this._render();
  }

  async _showNotes(entry, sub) {
    if (this._notes?.sub === sub) {
      this._notes = null;
    } else {
      try {
        this._notes = { sub, ...(await this._ws("app/notes", { entry_id: entry, subentry_id: sub })) };
      } catch (err) {
        this._toast(`${this.t("error")}: ${err.message || err}`);
      }
    }
    this._render();
  }

  async _loadVersions(entry, sub) {
    const form = this._form;
    try {
      form.versions = (await this._ws("app/versions", { entry_id: entry, subentry_id: sub })).versions;
    } catch (_err) {
      form.versions = []; // GitHub not reachable: the rest of the form still works
    }
    if (this._form === form) this._render();
  }

  _findApp(entry, sub) {
    return this._overview?.tvs.find((t) => t.entry_id === entry)?.apps.find((a) => a.subentry_id === sub);
  }

  async _submitForm(form) {
    if (!form || !form.reportValidity()) return;
    const kind = this._form.kind;
    const fd = Object.fromEntries(new FormData(form).entries());
    const entry = fd.entry_id;
    const settings = {};
    for (const [k, v] of Object.entries(fd)) if (k.startsWith("set:")) settings[k.slice(4)] = v;
    this._form.error = null;
    const onError = (err) => {
      if (this._form) this._form.error = err.message || String(err);
    };
    if (kind === "edit") {
      const app = this._findApp(entry, fd.subentry_id);
      const payload = { entry_id: entry, subentry_id: fd.subentry_id, name: fd.name || app.title };
      if (fd.certificate && fd.certificate !== app.certificate_id) payload.certificate = fd.certificate;
      if (app.source === "github") {
        const pre = fd.include_prereleases === "on";
        if (fd.repo !== app.repo) payload.repo = fd.repo;
        if (fd.asset_pattern !== app.asset_pattern) payload.asset_pattern = fd.asset_pattern;
        if (pre !== app.prereleases) payload.include_prereleases = pre;
      }
      const typed = Object.values(settings).some((v) => v.trim());
      if (typed) payload.settings = settings;
      const playback = fd.playback === "on";
      if (app.playback_supported && playback !== app.playback) payload.playback = playback;
      if (app.search_supported && (fd.search === "on") !== app.search) payload.search = fd.search === "on";
      if ("power_on_app" in fd && (fd.power_on_app || null) !== (app.power_on_app || null)) payload.power_on_app = fd.power_on_app || null;
      if ("power_on_app" in fd && (fd.return_to_app === "on") !== !!app.return_to_app) payload.return_to_app = fd.return_to_app === "on";
      if ("pin" in fd && fd.pin !== "keep" && (fd.pin || null) !== (app.pin || null)) payload.pin = fd.pin || null;
      const result = await this._run("form", () => this._ws("app/update", payload), null, onError);
      if (!result) return;
      this._form = null;
      this._toast(this.t(app.installed_version && (typed || payload.certificate || "playback" in payload || "search" in payload) ? "saved_reinstall" : "saved"));
      this._render();
      return;
    }
    let payload;
    if (kind === "github") {
      payload = {
        entry_id: entry,
        source: "github",
        name: fd.name || undefined,
        repo: fd.repo,
        asset_pattern: fd.asset_pattern || undefined,
        include_prereleases: fd.include_prereleases === "on",
      };
    } else if (kind === "messages") {
      payload = { entry_id: entry, source: "messages" };
    } else {
      payload = { entry_id: entry, source: "catalog", catalog_key: fd.catalog_key, settings };
    }
    if (fd.certificate) payload.certificate = fd.certificate;
    const installNow = fd.install_now === "on";
    const result = await this._run("form", () => this._ws("app/add", payload), null, onError);
    if (!result) return;
    this._form = null;
    const label = fd.name || fd.catalog_label || payload.repo || (kind === "messages" ? "HA-Brew Messages" : "");
    this._toast(this.t("done_add", { app: label }));
    this._render();
    if (!installNow) return;
    // the TV entry reloads after a subentry is added (and first waits for a running install)
    for (let i = 0; i < 90; i++) {
      await new Promise((resolve) => setTimeout(resolve, 1000));
      if (!this.isConnected) return;
      await this._load(true);
      const app = this._findApp(entry, result.subentry_id);
      if (app?.latest_version) {
        await this._install(entry, result.subentry_id);
        return;
      }
      if (app?.error) break;
    }
    this._toast(this.t("no_release_yet", { app: label }));
  }

  // ------------------------------------------------------------------ rendering
  /** What the user typed into the open form, to keep it across redraws of the same form. */
  _formState() {
    const form = this.shadowRoot.querySelector(".inline-form");
    if (!form) return null;
    const active = this.shadowRoot.activeElement;
    const state = { id: form.dataset.form, values: {}, focus: null, pos: null };
    for (const el of form.querySelectorAll("[name]")) {
      if (el.type === "hidden") continue;
      state.values[el.name] = el.type === "checkbox" ? el.checked : el.value;
      if (el === active) {
        state.focus = el.name;
        if (["text", "password", "url"].includes(el.type)) state.pos = el.selectionStart;
      }
    }
    return state;
  }

  _restoreForm(state) {
    const form = this.shadowRoot.querySelector(".inline-form");
    if (!state || !form || form.dataset.form !== state.id) return;
    for (const el of form.querySelectorAll("[name]")) {
      if (!(el.name in state.values)) continue;
      const value = state.values[el.name];
      if (el.type === "checkbox") el.checked = value;
      else if (el.tagName !== "SELECT" || [...el.options].some((o) => o.value === value)) el.value = value;
      if (el.name === state.focus) {
        el.focus();
        if (state.pos != null) el.setSelectionRange(state.pos, state.pos);
      }
    }
  }

  _render() {
    if (!this._hass) return;
    const focused = this.shadowRoot.activeElement;
    const keep = focused && focused.dataset?.filter ? { f: focused.dataset.filter, pos: focused.selectionStart } : null;
    const typed = this._formState();
    this._keepOpen();
    this.shadowRoot.innerHTML = `<style>${STYLE}</style>
      <div class="toolbar">
        ${this._narrow ? `<button class="icon-btn" title="Menu" data-action="menu"><ha-icon icon="mdi:menu"></ha-icon></button>` : ""}
        <div class="title">HA-Brew</div>
      </div>
      <div class="tabs" role="tablist">
        ${["tvs", "catalog", "certificates"]
          .map((t) => `<button class="tab ${this._tab === t ? "active" : ""}" role="tab" aria-selected="${this._tab === t}" data-action="tab" data-tab="${t}">${this.t(t)}</button>`)
          .join("")}
      </div>
      <div class="content">${this._content()}</div>`;
    for (const el of this.shadowRoot.querySelectorAll(".icon-btn[title]")) el.setAttribute("aria-label", el.title);
    this._soundCards();
    this._restoreForm(typed);
    if (keep) {
      const el = this.shadowRoot.querySelector(`[data-filter="${keep.f}"]`);
      if (el) {
        el.focus();
        if (keep.pos != null && el.setSelectionRange) el.setSelectionRange(keep.pos, keep.pos);
      }
    }
  }

  _details(id, cls, summary, body) {
    return `<details class="${cls}" data-open="${esc(id)}" ${this._open.has(id) ? "open" : ""}><summary>${summary}</summary>${body}</details>`;
  }

  _content() {
    if (!this._overview) return `<div class="empty">${this.t("loading")}</div>`;
    if (!this._overview.tvs.length) {
      return `<div class="card empty">${this.t("no_tvs")}<br><br><button class="btn primary" data-action="add-tv">${this.t("add_tv")}</button></div><div class="sound"></div>`;
    }
    if (this._tab === "catalog") return this._catalogView();
    if (this._tab === "certificates") return this._certView();
    return this._overview.tvs.map((tv) => this._tvCard(tv)).join("") + this._stremioCard() + `<div class="sound"></div>`;
  }

  /** AV receivers: the same card as for dashboards, loaded by the integration. */
  _soundCards() {
    const place = this.shadowRoot.querySelector(".sound");
    const Card = customElements.get("ha-brew-sound-card");
    if (!place || !Card) return;
    for (const entity of Card.entities(this._hass)) {
      if (!this._sound.has(entity)) {
        const card = document.createElement("ha-brew-sound-card");
        card.setConfig({ entity });
        this._sound.set(entity, card);
      }
      const card = this._sound.get(entity);
      card.hass = this._hass;
      place.append(card);
    }
  }

  _stremioCard() {
    const connected = this._overview.stremio?.connected;
    const link = this._stremio;
    const needs = this._overview.tvs
      .filter((tv) => tv.stremio_missing)
      .map((tv) => `<div class="muted small">${this.t(`stremio_need_${tv.stremio_missing}`, { tv: esc(tv.title) })}</div>`)
      .join("");
    const button = connected
      ? `<button class="btn" data-action="stremio-disconnect" ${this._busy.stremio ? "disabled" : ""}>${this.t("stremio_disconnect")}</button>`
      : link
        ? `<button class="btn" data-action="stremio-cancel">${this.t("cancel")}</button>`
        : `<button class="btn" data-action="stremio-connect" ${this._busy.stremio ? "disabled" : ""}><ha-icon icon="mdi:link-variant"></ha-icon>${this.t("stremio_connect")}</button>`;
    return `<div class="card stremio">
      <div class="card-head"><div class="h1">Stremio ${connected ? `<span class="chip ok">${this.t("stremio_connected")}</span>` : ""}</div><div class="actions">${button}</div></div>
      <div class="hint">${this.t("stremio_hint")}</div>
      ${link && !connected ? `<div class="hint warn"><div>${this.t("stremio_step")} <b>${esc(link.code)}</b></div>
        <p><a class="btn primary" href="${esc(link.link)}" target="_blank" rel="noreferrer noopener">${this.t("stremio_open")}</a></p>
        <div class="small">${this.t("stremio_waiting")}</div></div>` : ""}
      ${needs}
    </div>`;
  }

  /** Get a code and ask every 3 seconds whether the user has confirmed it. */
  async _connectStremio() {
    const link = await this._ws("stremio/link");
    this._stremio = link;
    this._render();
    for (let i = 0; i < 200; i++) {
      await new Promise((resolve) => setTimeout(resolve, 3000));
      if (this._stremio !== link || !this.isConnected) return;
      const answer = await this._ws("stremio/read", { code: link.code }).catch(() => null); // tried again
      if (this._stremio !== link) return;
      if (answer?.connected) {
        this._stremio = null;
        this._toast(this.t("stremio_done"));
        await this._load();
        return;
      }
    }
    this._stremio = null;
    this._toast(this.t("stremio_expired"));
    this._render();
  }

  _status(tv) {
    if (!tv.loaded) return `<span class="chip warn">${this.t("not_loaded")}</span>`;
    return tv.reachable ? `<span class="chip ok">${this.t("online")}</span>` : `<span class="chip off">${this.t("offline")}</span>`;
  }

  _tvCard(tv) {
    const busy = this._busy[`refresh:${tv.entry_id}`];
    const sub = [tv.model, tv.platform_version ? `${tv.os_name} ${tv.platform_version}` : "", tv.host].filter(Boolean).join(" · ");
    const managed = tv.apps.length
      ? `<div class="table">
          <div class="row head"><div>${this.t("app")}</div><div>${this.t("on_tv")}</div><div>${this.t("available")}</div><div></div></div>
          ${tv.apps.map((a) => this._appRow(tv, a)).join("")}
        </div>`
      : `<div class="hint">${this.t("no_apps")}</div>`;
    const unmanaged = tv.tv_apps.filter((a) => !a.managed_by);
    const sideloaded = unmanaged.filter((a) => a.origin === "sideload");
    const store = unmanaged.filter((a) => a.origin !== "sideload");
    const updates = tv.apps.filter((a) => a.update_available);
    const missing = tv.apps.filter((a) => a.missing);
    const allBusy = this._busy[`all:${tv.entry_id}`] || tv.apps.some((a) => this._entityProgress(a) != null);
    const canReach = tv.loaded && (tv.reachable || tv.wake_method !== "none");
    const bulk = (mode, label) =>
      `<button class="btn primary" data-action="install-all" data-mode="${mode}" data-entry="${tv.entry_id}" ${allBusy || !canReach ? "disabled" : ""}>${label}</button>`;
    return `<div class="card">
      <div class="card-head">
        <div><div class="h1">${esc(tv.title)} ${this._status(tv)}</div><div class="muted">${esc(sub)}</div></div>
        <div class="actions">
          ${tv.loaded && !tv.reachable && tv.wake_method !== "none" ? `<button class="btn primary" data-action="wake" data-entry="${tv.entry_id}" ${this._busy[`wake:${tv.entry_id}`] ? "disabled" : ""}><ha-icon icon="mdi:power"></ha-icon>${this.t("wake")}</button>` : ""}
          <button class="btn" data-action="refresh" data-entry="${tv.entry_id}" ${busy ? "disabled" : ""}>
            <ha-icon icon="mdi:refresh"></ha-icon>${this.t("refresh")}</button>
          <button class="icon-btn" title="${this.t("wake_settings")}" data-action="wake-settings"><ha-icon icon="mdi:cog-outline"></ha-icon></button>
        </div>
      </div>
      ${tv.loaded && !tv.reachable ? `<div class="hint warn">${this.t("tv_offline_hint")} ${tv.wake_method !== "none" ? this.t("wake_hint") : this.t("needs_tv_on")}</div>` : ""}
      ${tv.platform === "webos" && tv.loaded ? this._devmodeRow(tv) : ""}
      ${missing.length ? `<div class="hint warn bulk"><span>${this.t("restore_hint", { apps: esc(missing.map((a) => a.title).join(", ")) })}</span>${bulk("missing", this.t("restore_missing", { n: missing.length }))}</div>` : ""}
      <div class="section-title bulk"><span>${this.t("managed")}</span>${updates.length > 1 ? bulk("updates", this.t("update_all", { n: updates.length })) : ""}</div>
      ${managed}
      ${this._addRow(tv)}
      ${sideloaded.length ? `<div class="section-title">${this.t("sideloaded_apps")}</div>
        <div class="table">${sideloaded.map((a) => this._otherRow(tv, a)).join("")}</div>` : ""}
      ${store.length ? this._details(`store:${tv.entry_id}`, "store", `<span class="section-title">${this.t("store_apps")} <span class="muted">(${this.tn("count", store.length)})</span></span>`,
        `<div class="hint">${this.t("store_hint")}</div><div class="table">${store.map((a) => this._storeRow(tv, a)).join("")}</div>`) : ""}
    </div>`;
  }

  _addRow(tv) {
    const form = this._form?.entry === tv.entry_id ? this._form.kind : "";
    if (form === "github") return this._githubForm(tv);
    if (form === "messages") return this._messagesForm(tv);
    const messages = tv.platform === "tizen" && tv.loaded && !tv.apps.some((a) => a.source === "messages");
    return `<div class="add-row"><button class="btn" data-action="form-github" data-entry="${tv.entry_id}"><ha-icon icon="mdi:github"></ha-icon>${this.t("add_github")}</button>
      ${messages ? `<button class="btn" data-action="form-messages" data-entry="${tv.entry_id}"><ha-icon icon="mdi:message-text-outline"></ha-icon>${this.t("messages_add")}</button>` : ""}</div>`;
  }

  _messagesForm(tv) {
    const partner = tv.certificates.find((c) => c.privilege === "Partner");
    const certs = this._certSelect(tv, partner?.id);
    if (certs === null) return this._noCert(tv);
    return `<form class="inline-form" data-form="messages:${tv.entry_id}">
      <input type="hidden" name="entry_id" value="${tv.entry_id}">
      <div class="form-title"><ha-icon icon="mdi:message-text-outline"></ha-icon> ${this.t("messages_add")}</div>
      <div class="hint form-hint">${this.t("messages_hint")}</div>
      ${partner ? "" : `<div class="hint warn form-hint">${this.t("messages_no_partner")}</div>`}
      ${certs}
      ${this._formButtons(true)}
    </form>`;
  }

  _devmodeRow(tv) {
    const dm = tv.devmode || {};
    const h = dm.remaining_hours;
    const cls = h == null ? "warn" : h < 72 ? "err-chip" : h < 168 ? "warn" : "ok";
    const until = dm.expires_at ? this.t("devmode_until", { d: this._date(dm.expires_at) }) : "";
    const busy = this._busy[`devmode:${tv.entry_id}`];
    return `<div class="devmode">
      <ha-icon icon="mdi:timer-sand"></ha-icon>
      <div class="devmode-text"><div><b>${this.t("devmode")}</b>
        <span class="chip ${cls}">${h == null ? this.t("devmode_unknown") : this.t("devmode_left", { h: Math.floor(h) })}</span>
        <span class="muted small">${esc(until)}</span></div>
        ${dm.error ? `<div class="err small">${esc(dm.error)}</div>` : `<div class="muted small">${this.t("devmode_hint")}</div>`}
      </div>
      <button class="btn small" data-action="devmode-extend" data-entry="${tv.entry_id}" ${busy ? "disabled" : ""}><ha-icon icon="mdi:timer-refresh-outline"></ha-icon>${this.t("devmode_extend")}</button>
    </div>`;
  }

  _appRow(tv, a) {
    const progress = this._entityProgress(a);
    const busy = this._busy[`install:${a.subentry_id}`] || progress != null;
    const off = tv.reachable || tv.wake_method !== "none" ? "" : `disabled title="${this.t("needs_tv_on")}"`;
    const launchBtn = a.installed_version && a.app_id
      ? `<button class="icon-btn" title="${this.t("launch")}" data-action="launch" data-entry="${tv.entry_id}" data-app="${esc(a.app_id)}" data-title="${esc(a.title)}" ${off} ${this._busy[`launch:${a.app_id}`] ? "disabled" : ""}><ha-icon icon="mdi:play-circle-outline"></ha-icon></button>`
      : "";
    const icon = a.icon ? `<img class="app-icon" src="${esc(a.icon)}" alt="">` : `<div class="app-icon ph"><ha-icon icon="mdi:application"></ha-icon></div>`;
    const src = a.source === "messages" ? this.t("messages_src") : a.source === "catalog" ? this.t("catalog_src") : a.repo ? esc(a.repo) : this.t("github");
    let action;
    if (busy) {
      const p = progress ?? 0;
      action = `<div class="progress"><div class="bar" style="width:${p}%"></div><span>${this.t("installing", { p })}</span></div>`;
    } else if (!a.latest_version) {
      action = `<span class="muted">—</span>`;
    } else if (a.settings_missing) {
      action = `<button class="btn primary" data-action="form-edit" data-entry="${tv.entry_id}" data-sub="${a.subentry_id}">${this.t("settings_fill")}</button>`;
    } else if (!a.installed_version) {
      action = `<button class="btn primary" data-action="install" data-entry="${tv.entry_id}" data-sub="${a.subentry_id}" ${off}>${this.t("install")}</button>`;
    } else if (a.update_available) {
      action = `<button class="btn primary" data-action="install" data-entry="${tv.entry_id}" data-sub="${a.subentry_id}" ${off}>${a.pin ? this.t("install_version", { v: esc(a.latest_version) }) : this.t("update")}</button>`;
    } else {
      action = `<span class="chip ok">${this.t("up_to_date")}</span>
        <button class="icon-btn" title="${this.t("reinstall")}" data-action="install" data-entry="${tv.entry_id}" data-sub="${a.subentry_id}" ${off}><ha-icon icon="mdi:reload"></ha-icon></button>`;
    }
    const ids = `data-entry="${tv.entry_id}" data-sub="${a.subentry_id}" data-app="${esc(a.app_id || "")}" data-title="${esc(a.title)}"`;
    const uninstallBusy = this._busy[`uninstall:${a.app_id}`];
    const removeBtn =
      this._confirm === a.subentry_id
        ? `<button class="btn small" data-action="remove-confirmed" ${ids}>${this.t("stop_managing")}</button>
           ${a.installed_version && a.app_id ? `<button class="btn danger small" data-action="uninstall" ${ids} ${off}>${this.t("uninstall_tv")}</button>` : ""}`
        : `<button class="icon-btn" title="${this.t("remove")}" data-action="remove" ${ids} ${busy || uninstallBusy ? "disabled" : ""}><ha-icon icon="mdi:delete-outline"></ha-icon></button>`;
    const reinstallHint =
      this._reinstall.has(a.subentry_id) && !busy
        ? `<div class="hint warn small">${this.t("reinstall_hint")}
            <button class="btn danger small" data-action="reinstall-clean" ${ids} ${off}>${this.t("reinstall_clean")}</button></div>`
        : "";
    const testBtn = a.source === "messages" && a.installed_version
      ? `<button class="icon-btn" title="${this.t("messages_test")}" data-action="messages-test" data-entry="${tv.entry_id}" ${off} ${this._busy[`messages:${tv.entry_id}`] ? "disabled" : ""}><ha-icon icon="mdi:message-text-outline"></ha-icon></button>`
      : "";
    const editing = this._form?.kind === "edit" && this._form.sub === a.subentry_id;
    const editBtn = `<button class="icon-btn" title="${this.t("edit")}" data-action="${editing ? "form-cancel" : "form-edit"}" data-entry="${tv.entry_id}" data-sub="${a.subentry_id}"><ha-icon icon="mdi:pencil-outline"></ha-icon></button>`;
    const chips = [
      a.missing ? `<span class="chip warn">${this.t("missing")}</span>` : "",
      a.power_on_app ? `<span class="chip">${this.t("power_on_chip", { app: esc(tv.apps.find((o) => o.subentry_id === a.power_on_app)?.title || "?") })}</span>` : "",
      a.pin ? `<span class="chip">${this.t("pinned", { v: esc(a.latest_version || "?") })}</span>` : "",
    ].join("");
    const latest = a.latest_version
      ? `<button class="ver link ${a.update_available ? "new" : ""}" title="${esc(this.t("whats_new", { v: a.latest_version }))}" data-action="notes" data-entry="${tv.entry_id}" data-sub="${a.subentry_id}">${esc(a.latest_version)}</button>`
      : `<span class="ver">—</span>`;
    return `<div class="row">
      <div class="app">${icon}<div><div class="app-name">${esc(a.title)} ${chips}</div>
        <div class="muted small">${src}${tv.needs_certificate ? ` · ${esc(a.certificate || "?")}` : ""}</div>
        ${a.settings_missing ? `<div class="err small">${this.t("settings_missing")}</div>` : ""}
        ${a.partner_warning ? `<div class="warn-text small">${this.t("partner_warning")}</div>` : ""}
        ${a.error ? `<div class="err small">${esc(a.error)}</div>` : ""}${reinstallHint}</div></div>
      <div><span class="ver">${esc(a.installed_version || "—")}</span></div>
      <div>${latest}</div>
      <div class="actions">${action}${busy ? "" : testBtn + launchBtn}${busy ? "" : editBtn}${removeBtn}</div>
    </div>
    ${this._notes?.sub === a.subentry_id ? this._notesBox(a) : ""}
    ${editing ? this._editForm(tv, a) : ""}`;
  }

  _notesBox(a) {
    const n = this._notes;
    const link = /^https:\/\//.test(n.url || "") ? `<a href="${esc(n.url)}" target="_blank" rel="noreferrer">${this.t("open_page")}</a>` : "";
    return `<div class="notes"><div class="bulk"><b>${esc(a.title)} ${esc(n.version || "")}</b>
        <button class="icon-btn" title="${this.t("close")}" data-action="notes" data-sub="${a.subentry_id}"><ha-icon icon="mdi:close"></ha-icon></button></div>
      <div class="notes-text">${esc((n.notes || "").trim() || this.t("no_notes"))}</div>${link}</div>`;
  }

  _otherRow(tv, a) {
    if (this._form?.kind === "manage" && this._form.entry === tv.entry_id && this._form.pkg === a.package_id) {
      return `<div class="row form-row">${this._manageForm(tv, a)}</div>`;
    }
    const action = a.catalog.length
      ? `<button class="btn" data-action="form-manage" data-entry="${tv.entry_id}" data-pkg="${esc(a.package_id)}">${this.t("take_over")}</button>`
      : a.preset
        ? `<button class="btn" data-action="form-github" data-entry="${tv.entry_id}" data-name="${esc(a.preset.name)}" data-repo="${esc(a.preset.repo)}" data-pattern="${esc(a.preset.asset_pattern)}"><ha-icon icon="mdi:github"></ha-icon>${this.t("take_over")}</button>`
        : `<span class="muted small">${this.t("not_in_catalog")}</span>
         <button class="btn small" data-action="form-github" data-entry="${tv.entry_id}" data-name="${esc(a.title)}"><ha-icon icon="mdi:github"></ha-icon>${this.t("add_github")}</button>`;
    const newest = a.catalog.map((c) => c.version).filter(Boolean).sort(compareVersions).pop();
    const launchBtn = this._launchBtn(tv, a);
    const off = tv.reachable || tv.wake_method !== "none" ? "" : "disabled";
    const ids = `data-entry="${tv.entry_id}" data-app="${esc(a.app_id)}" data-title="${esc(a.title || a.app_id)}"`;
    const uninstallBtn =
      this._confirm === `app:${a.app_id}`
        ? `<button class="btn danger small" data-action="uninstall" ${ids} ${off}>${this.t("uninstall_tv")}</button>`
        : `<button class="icon-btn" title="${this.t("uninstall_tv")}" data-action="remove" ${ids} ${this._busy[`uninstall:${a.app_id}`] ? "disabled" : ""}><ha-icon icon="mdi:delete-outline"></ha-icon></button>`;
    return `<div class="row">
      <div class="app"><div class="app-icon ph"><ha-icon icon="mdi:television-play"></ha-icon></div>
        <div><div class="app-name">${esc(a.title || a.app_id)}</div><div class="muted small">${esc(a.app_id)}</div></div></div>
      <div><span class="ver">${esc(a.version || "—")}</span></div>
      <div><span class="ver">${esc(newest || "—")}</span></div>
      <div class="actions">${action}${launchBtn}${uninstallBtn}</div>
    </div>`;
  }

  _launchBtn(tv, a) {
    const off = tv.reachable || tv.wake_method !== "none" ? "" : `disabled title="${this.t("needs_tv_on")}"`;
    return `<button class="icon-btn" title="${this.t("launch")}" data-action="launch" data-entry="${tv.entry_id}" data-app="${esc(a.app_id)}" data-title="${esc(a.title)}" ${off} ${this._busy[`launch:${a.app_id}`] ? "disabled" : ""}><ha-icon icon="mdi:play-circle-outline"></ha-icon></button>`;
  }

  _storeRow(tv, a) {
    return `<div class="row">
      <div class="app"><div class="app-icon ph"><ha-icon icon="mdi:storefront-outline"></ha-icon></div>
        <div><div class="app-name">${esc(a.title || a.app_id)}</div><div class="muted small">${esc(a.app_id)}</div></div></div>
      <div><span class="ver">${esc(a.version || "—")}</span></div>
      <div></div>
      <div class="actions"><span class="chip">${this.t(a.origin === "store" ? "origin_store" : "origin_system")}</span>${this._launchBtn(tv, a)}</div>
    </div>`;
  }

  _certSelect(tv, selected = null) {
    if (!tv.needs_certificate) return "";
    if (!tv.certificates.length) return null;
    return `<label>${this.t("certificate")}<select name="certificate">${tv.certificates
      .map((c) => `<option value="${c.id}" ${c.id === selected ? "selected" : ""}>${esc(c.title)}${c.author_cn ? ` (${esc([c.author_cn, c.privilege].filter(Boolean).join(", "))})` : ""}</option>`)
      .join("")}</select></label>`;
  }

  _noCert(tv) {
    return `<div class="hint warn">${this.t("no_certs")} <button class="btn small" data-action="open-config">${this.t("add_cert")}</button></div>`;
  }

  _formButtons(withInstall = true, label = null) {
    const busy = this._busy.form;
    return `${this._form?.error ? `<div class="form-error err">${esc(this._form.error)}</div>` : ""}<div class="form-actions">
      ${withInstall ? `<label class="check"><input type="checkbox" name="install_now"> ${this.t("install_now")}</label>` : ""}
      <button type="button" class="btn" data-action="form-cancel">${this.t("cancel")}</button>
      <button type="button" class="btn primary" data-action="form-submit" ${busy ? "disabled" : ""}>${label || this.t("save")}</button>
    </div>`;
  }

  /** Values the catalog wants to have written into the package (server address, API key …). */
  _settingsFields(spec, stored = []) {
    if (!spec?.fields?.length) return "";
    const help = /^https:\/\//.test(spec.help_url || "") ? ` <a href="${esc(spec.help_url)}" target="_blank" rel="noreferrer">${this.t("settings_help")}</a>` : "";
    const inputs = spec.fields.map((f) => {
      const has = stored.includes(f.key);
      const required = f.required !== false;
      const number = f.type === "number";
      const attrs = [
        `type="${number ? "number" : SECRET_RX.test(f.key) ? "password" : "text"}"`,
        number && f.min != null ? `min="${Number(f.min)}"` : "",
        number && f.max != null ? `max="${Number(f.max)}"` : "",
        required && !has ? "required" : "",
        `placeholder="${esc(has ? this.t("settings_stored") : required ? "" : number && f.default ? f.default : this.t("optional"))}"`,
      ].join(" ");
      return `<label class="wide">${esc(f.label || f.key)}<input name="set:${esc(f.key)}" autocomplete="off" spellcheck="false" ${attrs}></label>`;
    });
    return `<div class="form-title">${this.t("settings")}</div><div class="hint form-hint">${this.t("settings_hint")}${help}</div>${inputs.join("")}`;
  }

  _editForm(tv, a) {
    const f = this._form;
    const versions = f.versions;
    const known = (versions || []).some((v) => v.pin === a.pin);
    const versionSelect = versions
      ? `<select name="pin"><option value="">${this.t("version_latest")}</option>
          ${a.pin && !known ? `<option value="keep" selected>${esc(a.latest_version || "?")}</option>` : ""}
          ${versions
            .map((v) => `<option value="${esc(v.pin)}" ${v.pin === a.pin ? "selected" : ""}>${v.pin.startsWith("local:") ? this.t("version_previous", { v: esc(v.version) }) : `${esc(v.version)}${v.published ? ` · ${this._date(v.published)}` : ""}${v.prerelease ? ` · ${this.t("prerelease")}` : ""}`}</option>`)
            .join("")}</select>`
      : `<select disabled><option>${this.t("version_loading")}</option></select>`;
    return `<form class="inline-form" data-form="edit:${a.subentry_id}">
      <input type="hidden" name="entry_id" value="${tv.entry_id}">
      <input type="hidden" name="subentry_id" value="${a.subentry_id}">
      <div class="form-title">${this.t("edit_title", { app: esc(a.title) })}</div>
      <label>${this.t("name")}<input name="name" value="${esc(a.title)}" required></label>
      ${a.source === "github"
        ? `<label>${this.t("repo")}<input name="repo" value="${esc(a.repo || "")}" required></label>
           <label>${this.t("pattern")}<input name="asset_pattern" value="${esc(a.asset_pattern || "")}" required></label>`
        : ""}
      ${a.source === "messages" ? "" : `<label>${this.t("version")}${versionSelect}</label>`}
      ${this._certSelect(tv, a.certificate_id) || ""}
      ${a.source === "github" ? `<label class="check"><input type="checkbox" name="include_prereleases" ${a.prereleases ? "checked" : ""}> ${this.t("prereleases")}</label>` : ""}
      ${tv.certificates.length > 1 ? `<div class="hint form-hint">${this.t("cert_change_hint")}</div>` : ""}
      ${a.search_supported ? `<label class="check"><input type="checkbox" name="search" ${a.search ? "checked" : ""}> ${this.t("search")}</label><div class="hint form-hint">${this.t("search_hint")}</div>` : ""}
      ${a.playback_supported ? `<label class="check"><input type="checkbox" name="playback" ${a.playback ? "checked" : ""}> ${this.t("playback")}</label><div class="hint form-hint">${this.t("playback_hint")}</div>` : ""}
      ${a.source === "messages" ? this._powerOnField(tv, a) : ""}
      ${this._settingsFields(a.settings_spec, a.settings_set)}
      ${this._formButtons(false, this.t("save_changes"))}
    </form>`;
  }

  _powerOnField(tv, a) {
    const options = tv.apps
      .filter((o) => o.subentry_id !== a.subentry_id)
      .map((o) => `<option value="${esc(o.subentry_id)}" ${o.subentry_id === a.power_on_app ? "selected" : ""}>${esc(o.title)}</option>`)
      .join("");
    return `<label>${this.t("power_on")}<select name="power_on_app"><option value="">${this.t("power_on_none")}</option>${options}</select></label>
      <div class="hint form-hint">${this.t("power_on_hint")}</div>
      <label class="check"><input type="checkbox" name="return_to_app" ${a.return_to_app ? "checked" : ""}> ${this.t("return_to_app")}</label>
      <div class="hint form-hint">${this.t("return_hint")}</div>`;
  }

  _manageForm(tv, a) {
    const certs = this._certSelect(tv);
    if (certs === null) return this._noCert(tv);
    const chosen = this._form.variant ? a.catalog.find((c) => c.key === this._form.variant) : a.catalog[0];
    return `<form class="inline-form" data-form="manage:${tv.entry_id}:${esc(a.package_id)}">
      <input type="hidden" name="entry_id" value="${tv.entry_id}">
      <input type="hidden" name="catalog_label" value="${esc(a.title)}">
      <div class="form-title">${this.t("take_over")}: ${esc(a.title)} <span class="ver muted">${esc(a.version)}</span></div>
      <div class="hint form-hint">${this.t(tv.needs_certificate ? "takeover_hint" : "takeover_hint_webos")}</div>
      <label>${this.t("variant")}<select name="catalog_key">${a.catalog
        .map((c) => `<option value="${esc(c.key)}">${esc(c.name)}${c.variant && c.variant !== c.name ? ` – ${esc(c.variant)}` : ""} (${esc(c.version)})</option>`)
        .join("")}</select></label>
      ${certs}
      ${this._settingsFields(chosen?.user_settings)}
      ${this._formButtons(false, this.t("take_over"))}
    </form>`;
  }

  _githubForm(tv) {
    const certs = this._certSelect(tv);
    if (certs === null) return this._noCert(tv);
    return `<form class="inline-form" data-form="github:${tv.entry_id}:${esc(this._form?.repo || "")}:${esc(this._form?.name || "")}">
      <input type="hidden" name="entry_id" value="${tv.entry_id}">
      <div class="form-title"><ha-icon icon="mdi:github"></ha-icon> ${this.t("add_github")}</div>
      <label>${this.t("name")}<input name="name" placeholder="Nuvio TV" value="${esc(this._form?.name || "")}"></label>
      <label>${this.t("repo")}<input name="repo" placeholder="NuvioMedia/NuvioTVSmart" value="${esc(this._form?.repo || "")}" required></label>
      <label>${this.t("pattern")}<input name="asset_pattern" value="${esc(this._form?.pattern || tv.default_pattern || "")}"></label>
      ${certs}
      <label class="check"><input type="checkbox" name="include_prereleases"> ${this.t("prereleases")}</label>
      ${this._formButtons(true)}
    </form>`;
  }

  // ------------------------------------------------------------------ catalog
  _catalogView() {
    if (!this._catalog && !this._catalogError) return `<div class="empty">${this.t("loading")}</div>`;
    if (this._catalogError) {
      return `${this._catalogSwitcher()}<div class="card empty">${this.t("catalog_error")}<br><span class="muted small">${esc(this._catalogError)}</span><br><br>
        <button class="btn" data-action="refresh-catalog">${this.t("refresh")}</button></div>`;
    }
    const cats = this._catalog.categories || {};
    return `<div class="filters">${this._catalogSwitcher()}
        <input class="search" data-filter="q" placeholder="${this.t("search")}" value="${esc(this._filter.q)}">
        <select data-filter="cat"><option value="">${this.t("all_categories")}</option>
          ${Object.entries(cats).map(([k, v]) => `<option value="${esc(k)}" ${this._filter.cat === k ? "selected" : ""}>${esc(v)}</option>`).join("")}
        </select>
        <select data-filter="root">
          ${["", "no", "only"].map((v) => `<option value="${v}" ${this._filter.root === v ? "selected" : ""}>${this.t(`root_${v || "any"}`)}</option>`).join("")}
        </select>
        ${this._sorts().length > 1 ? `<select data-filter="sort" aria-label="${this.t("sort")}">${this._sorts().map((v) => `<option value="${v}" ${this._filter.sort === v ? "selected" : ""}>${this.t(`sort_${v}`)}</option>`).join("")}</select>` : ""}
        <label class="check"><input type="checkbox" data-filter="adult" ${this._filter.adult ? "checked" : ""}> ${this.t("show_adult")}</label>
        <button class="icon-btn" title="${this.t("refresh")}" data-action="refresh-catalog" ${this._busy.catalog ? "disabled" : ""}><ha-icon icon="mdi:refresh"></ha-icon></button>
      </div>
      <div class="grid" id="catalog-list">${this._catalogItems()}</div>
      <div class="credit"><a href="${esc(this._catalog.credit_url || "")}" target="_blank" rel="noreferrer">${this.t("catalog")}: ${esc(this._catalog.credit || "")}</a>
        ${this._catalog.platform === "webos" ? `<br><button class="btn small" data-action="open-config">${this.t("repos_hint")}</button>` : ""}</div>`;
  }

  _catalogSwitcher() {
    const platforms = this._platforms();
    if (platforms.length < 2) return "";
    return `<div class="seg">${platforms
      .map((p) => `<button class="seg-btn ${p === this._catalogPlatform ? "active" : ""}" data-action="catalog-platform" data-platform="${esc(p)}">${esc(this.t(`platform_${p}`))}</button>`)
      .join("")}</div>`;
  }

  _catalogGroups() {
    const groups = new Map();
    for (const e of this._catalog.entries) {
      const id = `${e.provider}|${e.group || e.name}`;
      if (!groups.has(id)) groups.set(id, { id, name: e.group || e.name, entries: [] });
      groups.get(id).entries.push(e);
    }
    for (const g of groups.values()) {
      g.entries.sort((a, b) => a.variant.localeCompare(b.variant));
      // a new variant of an old app is not a new app; entries without a date are old
      g.added = g.entries.every((e) => e.added) ? g.entries.map((e) => e.added).sort()[0] : "";
      g.downloads = Math.max(...g.entries.map((e) => e.downloads || 0));
    }
    return [...groups.values()];
  }

  _groupStatus(g, tv) {
    const keys = new Set(g.entries.map((e) => e.key));
    const pkgs = new Set(g.entries.map((e) => e.package_id).filter(Boolean));
    const managed = tv.apps.find((a) => keys.has(a.catalog_key));
    if (managed) return { state: "managed", version: managed.installed_version || managed.latest_version || "" };
    // the same package from another source (a fork, GitHub): the TV can hold only one of them
    const other = tv.apps.find((a) => a.package_id && pkgs.has(a.package_id));
    if (other) return { state: "other", app: other.title };
    const installed = tv.tv_apps.find((a) => a.origin === "sideload" && !a.managed_by && pkgs.has(a.package_id));
    if (installed) return { state: "installed", version: installed.version, package_id: installed.package_id };
    return { state: "none" };
  }

  _catalogItems() {
    if (!this._catalog) return "";
    const q = this._filter.q.trim().toLowerCase();
    const tvs = (this._overview?.tvs || []).filter((tv) => tv.loaded && tv.platform === this._catalog.platform);
    const groups = this._catalogGroups()
      .map((g) => ({
        ...g,
        entries: g.entries.filter((e) => {
          const root = (e.flags || []).includes("root");
          return (this._filter.adult || !e.adult) && (!this._filter.root || (this._filter.root === "only") === root);
        }),
      }))
      .filter((g) => g.entries.length && (!this._filter.cat || g.entries.some((e) => e.category === this._filter.cat)))
      .filter((g) => !q || g.entries.some((e) => `${e.name} ${e.variant} ${e.description} ${e.repo}`.toLowerCase().includes(q)))
      .sort((a, b) => {
        const by = this._filter.sort;
        return (by === "added" ? b.added.localeCompare(a.added) : by === "downloads" ? b.downloads - a.downloads : 0) || a.name.localeCompare(b.name);
      });
    if (!groups.length) return `<div class="empty wide">${this.t("nothing_found")}</div>`;
    const newSince = new Date(Date.now() - NEW_DAYS * 86400000).toISOString().slice(0, 10);
    const osName = this._catalog.platform === "webos" ? "webOS" : "Tizen";
    return groups
      .map((g) => {
        const e = g.entries[0];
        const statuses = tvs.map((tv) => ({ tv, ...this._groupStatus(g, tv) }));
        const chips = statuses
          .map((st) =>
            st.state === "managed"
              ? `<span class="chip ok">${this.t("managed_on", { tv: esc(st.tv.title), v: esc(st.version) })}</span>`
              : st.state === "installed"
                ? `<span class="chip warn">${this.t("installed_unmanaged", { tv: esc(st.tv.title), v: esc(st.version) })}</span>`
                : st.state === "other"
                  ? `<span class="chip">${this.t("other_variant", { tv: esc(st.tv.title), app: esc(st.app) })}</span>`
                  : "",
          )
          .join("");
        let button;
        if (statuses.some((st) => st.state === "installed")) {
          button = `<button class="btn primary small" data-action="form-catalog" data-mode="takeover" data-key="${esc(g.id)}">${this.t("take_over")}</button>`;
        } else if (statuses.length && statuses.every((st) => ["managed", "other"].includes(st.state))) {
          button = `<button class="btn small" data-action="tab" data-tab="tvs">${this.t("show")}</button>`;
        } else {
          button = `<button class="btn primary small" data-action="form-catalog" data-mode="add" data-key="${esc(g.id)}">${this.t("add_to_tv")}</button>`;
        }
        const flags = [...new Set(g.entries.flatMap((x) => x.flags || []))].map((f) => `<span class="chip warn">${esc(this._flag(f))}</span>`).join("");
        const versions = [...new Set(g.entries.map((x) => x.version).filter(Boolean))];
        const minReq = g.entries.map((x) => x.required_version).filter(Boolean).sort(compareVersions)[0];
        const form = this._form?.kind === "catalog" && this._form.key === g.id ? this._catalogForm(g, statuses) : "";
        const shots = [...new Set(g.entries.flatMap((x) => x.screenshots || []))].slice(0, 4);
        const subtitle = g.entries.length > 1 ? this.tn("variants", g.entries.length) : e.variant && e.variant !== e.name ? esc(e.variant) : "";
        return `<div class="card item">
          <div class="item-head">
            ${e.icon ? `<img class="app-icon big" src="${esc(e.icon)}" alt="" loading="lazy">` : `<div class="app-icon big ph"><ha-icon icon="mdi:application"></ha-icon></div>`}
            <div><div class="app-name">${esc(g.name)} ${g.added && g.added >= newSince ? `<span class="chip ok">${this.t("new")}</span>` : ""}${e.repo_label ? `<span class="chip">${esc(e.repo_label)}</span>` : ""}</div>${subtitle ? `<div class="muted small">${subtitle}</div>` : ""}</div>
          </div>
          <div class="desc">${esc(e.description)}</div>
          <div class="meta"><span class="ver">${esc(versions.join(" / ") || "?")}</span>
            ${minReq ? `<span class="chip">${this.t("requires", { os: osName, v: esc(minReq) })}</span>` : ""}
            ${g.downloads ? `<span class="chip">${this.t("downloads", { n: g.downloads.toLocaleString(this._hass?.language) })}</span>` : ""}
            ${g.entries.some((x) => x.cert_level === "partner") ? `<span class="chip warn">${this.t("partner")}</span>` : ""}${flags}</div>
          ${chips ? `<div class="meta">${chips}</div>` : ""}
          ${shots.length ? this._details(`shots:${g.id}`, "shots", this.t("screenshots"), shots.map((u) => `<a href="${esc(u)}" target="_blank" rel="noreferrer"><img src="${esc(u)}" alt="" loading="lazy"></a>`).join("")) : ""}
          <div class="item-foot">
            ${e.repo ? `<a class="muted small" href="https://github.com/${esc(e.repo)}" target="_blank" rel="noreferrer">${esc(e.repo)}</a>` : "<span></span>"}
            ${form ? "" : button}
          </div>
          ${form}
        </div>`;
      })
      .join("");
  }

  _catalogForm(g, statuses) {
    const takeover = this._form.mode === "takeover";
    const candidates = statuses.filter(
      (st) => (!st.tv.needs_certificate || st.tv.certificates.length) && st.state === (takeover ? "installed" : "none"),
    );
    if (!candidates.length) return statuses.length && statuses[0].tv.needs_certificate ? this._noCert(statuses[0].tv) : "";
    const current = candidates.find((st) => st.tv.entry_id === this._form.entry) || candidates[0];
    const tv = current.tv;
    const tooNew = (e) => e.required_version && tv.platform_version && compareVersions(tv.platform_version, e.required_version) < 0;
    const variants = takeover ? g.entries.filter((e) => e.package_id === current.package_id) : g.entries;
    // offer a variant that runs on this TV first
    const chosen = variants.find((e) => e.key === this._form.variant) || variants.find((e) => !tooNew(e)) || variants[0];
    const label = (e) => `${esc(e.variant && e.variant !== e.name ? e.variant : e.name)} (${esc(e.version)}${e.required_version ? `, ${esc(tv.os_name)} ≥ ${esc(e.required_version)}` : ""})`;
    const warnings = [
      tooNew(chosen) ? this.t("too_old", { tv: esc(tv.title), os: esc(tv.os_name), v: esc(tv.platform_version), r: esc(chosen.required_version) }) : "",
      chosen.cert_level === "partner" && tv.certificates.length && tv.certificates.every((c) => c.privilege === "Public") ? this.t("partner_warning") : "",
    ].filter(Boolean);
    return `<form class="inline-form" data-form="catalog:${esc(g.id)}:${takeover}">
      <input type="hidden" name="catalog_label" value="${esc(g.name)}">
      ${takeover ? `<div class="hint form-hint">${this.t(tv.needs_certificate ? "takeover_hint" : "takeover_hint_webos")}</div>` : ""}
      <label>${this.t("tv")}<select name="entry_id">${candidates
        .map((st) => `<option value="${st.tv.entry_id}" ${st.tv.entry_id === tv.entry_id ? "selected" : ""}>${esc(st.tv.title)}</option>`)
        .join("")}</select></label>
      ${variants.length > 1 || takeover ? `<label>${this.t("variant")}<select name="catalog_key">${variants.map((e) => `<option value="${esc(e.key)}" ${e === chosen ? "selected" : ""}>${label(e)}</option>`).join("")}</select></label>` : `<input type="hidden" name="catalog_key" value="${esc(chosen.key)}">`}
      ${this._certSelect(tv)}
      ${warnings.map((w) => `<div class="hint warn form-hint">${w}</div>`).join("")}
      ${this._settingsFields(chosen.user_settings)}
      ${this._formButtons(!takeover, takeover ? this.t("take_over") : null)}
    </form>`;
  }

  // ------------------------------------------------------------------ certificates
  _certView() {
    const tvs = this._overview.tvs.filter((tv) => tv.needs_certificate);
    if (!tvs.length) return `<div class="card empty">${this.t("no_certs_needed")}</div>`;
    return tvs
      .map(
        (tv) => `<div class="card">
        <div class="card-head"><div class="h1">${esc(tv.title)}</div>
          <div class="actions"><button class="btn" data-action="open-config"><ha-icon icon="mdi:plus"></ha-icon>${this.t("add_cert")}</button></div></div>
        ${
          tv.certificates.length
            ? `<div class="table">${tv.certificates
                .map((c) => {
                  const exp = c.expires ? new Date(c.expires) : null;
                  const days = exp ? Math.floor((exp - Date.now()) / 86400000) : null;
                  const cls = days == null ? "" : days < 0 ? "err" : days < 30 ? "err" : days < 90 ? "warn-text" : "";
                  const used = tv.apps.filter((a) => a.certificate_id === c.id).map((a) => esc(a.title)).join(", ");
                  return `<div class="row cert">
                    <div><div class="app-name">${esc(c.title)}</div><div class="muted small">${this.t(`cert_type_${c.cert_type}`)}${c.privilege ? ` · ${esc(c.privilege)}` : ""}</div></div>
                    <div class="small">${this.t("author")}: ${esc(c.author_cn || "?")}</div>
                    <div class="small ${cls}">${this.t("expires")}: ${exp ? this._date(exp) : "?"}${days != null ? ` (${days < 0 ? this.t("expired") : this.t("days_left", { d: days })})` : ""}</div>
                    <div class="muted small">${used}</div>
                  </div>`;
                })
                .join("")}</div>`
            : `<div class="hint">${this.t("no_certs")}</div>`
        }
      </div>`,
      )
      .join("");
  }
}

const STYLE = `
:host { display:block; min-height:100vh; background: var(--primary-background-color); color: var(--primary-text-color);
  font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif); }
.toolbar { display:flex; align-items:center; gap:8px; height:56px; padding:0 16px; background: var(--app-header-background-color, var(--primary-color));
  color: var(--app-header-text-color, var(--text-primary-color)); font-size:20px; }
.title { font-weight:400; }
.tabs { display:flex; gap:4px; padding:0 16px; background: var(--app-header-background-color, var(--primary-color)); overflow-x:auto; }
.tab { background:none; border:none; color: var(--app-header-text-color, var(--text-primary-color)); opacity:.75; padding:12px 16px; font-size:14px;
  cursor:pointer; border-bottom:2px solid transparent; text-transform:uppercase; letter-spacing:.05em; }
.tab.active { opacity:1; border-bottom-color: currentColor; }
.content { max-width:1100px; margin:0 auto; padding:16px; box-sizing:border-box; }
.card { background: var(--ha-card-background, var(--card-background-color)); border-radius: var(--ha-card-border-radius, 12px);
  box-shadow: var(--ha-card-box-shadow, none); border: 1px solid var(--divider-color); padding:16px; margin-bottom:16px; }
.card-head { display:flex; justify-content:space-between; align-items:flex-start; gap:12px; flex-wrap:wrap; }
.h1 { font-size:20px; display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
.muted { color: var(--secondary-text-color); }
.small { font-size:12px; }
.err { color: var(--error-color); }
.warn-text { color: var(--warning-color); }
.section-title { margin:18px 0 6px; font-weight:500; font-size:14px; text-transform:uppercase; letter-spacing:.04em; color: var(--secondary-text-color); }
.table { display:flex; flex-direction:column; }
.row { display:grid; grid-template-columns: minmax(0,3fr) 1fr 1fr minmax(0,2fr); gap:12px; align-items:center; padding:10px 0; border-top:1px solid var(--divider-color); }
.row.head { font-size:12px; color: var(--secondary-text-color); border-top:none; padding-bottom:4px; }
.row.cert { grid-template-columns: minmax(0,2fr) 1fr 1.4fr 1fr; }
.row.form-row { display:block; }
.app { display:flex; align-items:center; gap:12px; min-width:0; }
.app > div { min-width:0; }
.app-name { font-weight:500; overflow:hidden; text-overflow:ellipsis; }
.app-icon { width:36px; height:36px; border-radius:8px; object-fit:cover; flex:none; background: var(--secondary-background-color); }
.app-icon.big { width:48px; height:48px; }
.app-icon.ph { display:flex; align-items:center; justify-content:center; color: var(--secondary-text-color); }
.ver { font-family: var(--code-font-family, monospace); font-size:13px; }
.ver.new { color: var(--warning-color); font-weight:600; }
.actions { display:flex; align-items:center; justify-content:flex-end; gap:6px; flex-wrap:wrap; }
.btn { display:inline-flex; align-items:center; gap:6px; border-radius:18px; padding:6px 14px; font-size:14px; cursor:pointer;
  border:1px solid var(--divider-color); background:transparent; color: var(--primary-color); font-family:inherit; }
.btn ha-icon { --mdc-icon-size:18px; }
.btn.primary { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
.btn.danger { background: var(--error-color); border-color: var(--error-color); color:#fff; }
.btn.small { padding:3px 10px; font-size:12px; }
.btn[disabled], .icon-btn[disabled] { opacity:.5; cursor:default; }
.icon-btn { background:none; border:none; color: inherit; cursor:pointer; padding:6px; border-radius:50%; display:inline-flex; }
.icon-btn:hover { background: var(--secondary-background-color); }
.chip { display:inline-block; padding:2px 8px; border-radius:10px; font-size:11px; background: var(--secondary-background-color); color: var(--secondary-text-color); }
.chip.ok { background: rgba(76,175,80,.15); color: var(--success-color, #4caf50); }
.chip.off { background: rgba(158,158,158,.2); }
.chip.warn { background: rgba(255,152,0,.15); color: var(--warning-color, #ff9800); }
.hint { padding:10px 12px; border-radius:8px; background: var(--secondary-background-color); color: var(--secondary-text-color); font-size:13px; margin-top:8px; }
.hint.warn { background: rgba(255,152,0,.12); color: var(--primary-text-color); }
.add-row { margin-top:10px; display:flex; flex-wrap:wrap; gap:8px; }
.progress { position:relative; min-width:150px; height:24px; border-radius:12px; background: var(--secondary-background-color); overflow:hidden; font-size:12px; }
.progress .bar { position:absolute; inset:0 auto 0 0; background: var(--primary-color); opacity:.35; transition: width .4s; }
.progress span { position:relative; display:block; text-align:center; line-height:24px; }
.inline-form { display:grid; grid-template-columns: repeat(auto-fit, minmax(200px,1fr)); gap:10px 14px; padding:12px; margin-top:10px;
  border-radius:10px; background: var(--secondary-background-color); }
.form-title { grid-column:1/-1; font-weight:500; display:flex; align-items:center; gap:6px; }
.inline-form label { display:flex; flex-direction:column; gap:4px; font-size:12px; color: var(--secondary-text-color); }
.inline-form label.check, label.check { flex-direction:row; align-items:center; gap:6px; font-size:13px; color: var(--primary-text-color); }
input, select { font: inherit; padding:8px 10px; border-radius:8px; border:1px solid var(--divider-color); background: var(--card-background-color);
  color: var(--primary-text-color); }
.form-actions { grid-column:1/-1; display:flex; justify-content:flex-end; align-items:center; gap:8px; flex-wrap:wrap; }
.form-actions .check { margin-right:auto; }
.filters { display:flex; gap:10px; align-items:center; flex-wrap:wrap; margin-bottom:14px; }
.search { flex:1; min-width:200px; }
.grid { display:grid; grid-template-columns: repeat(auto-fill, minmax(280px,1fr)); gap:14px; }
.item { margin:0; display:flex; flex-direction:column; gap:8px; }
.item-head { display:flex; gap:12px; align-items:center; }
.desc { font-size:13px; color: var(--secondary-text-color); display:-webkit-box; -webkit-line-clamp:3; -webkit-box-orient:vertical; overflow:hidden; }
.meta { display:flex; gap:6px; flex-wrap:wrap; align-items:center; }
.item-foot { display:flex; justify-content:space-between; align-items:center; margin-top:auto; gap:8px; }
.item-foot a { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.credit { text-align:center; margin:18px 0; font-size:12px; }
.credit a, a { color: var(--primary-color); }
details summary { cursor:pointer; list-style:revert; }
details.store { margin-top:18px; }
details.store .section-title { margin:0; }
details.shots { font-size:12px; color: var(--secondary-text-color); }
details.shots img { width:100%; border-radius:8px; margin-top:8px; display:block; }
.bulk { display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap; }
a.btn { text-decoration:none; }
.section-title .btn { text-transform:none; letter-spacing:0; }
.ver.link { background:none; border:none; padding:0; cursor:pointer; color:inherit; text-decoration:underline dotted; text-underline-offset:3px; }
.ver.link.new { color: var(--warning-color); }
.notes { padding:10px 12px; margin-bottom:10px; border-radius:8px; background: var(--secondary-background-color); font-size:13px; }
.notes-text { white-space:pre-wrap; overflow-wrap:anywhere; max-height:320px; overflow-y:auto; margin:6px 0; }
.form-error { grid-column:1/-1; font-size:13px; }
.inline-form label.wide { grid-column:1/-1; }
.empty.wide { grid-column:1/-1; }
.app-name .chip { font-weight:400; vertical-align:middle; }
.form-hint { grid-column:1/-1; margin:0; }
.empty { text-align:center; padding:40px 16px; color: var(--secondary-text-color); }
.devmode { display:flex; align-items:center; gap:12px; margin-top:12px; padding:10px 12px; border-radius:8px; background: var(--secondary-background-color); }
.devmode > ha-icon { color: var(--secondary-text-color); }
.devmode-text { flex:1; min-width:0; display:flex; flex-direction:column; gap:2px; }
.devmode-text .chip { margin-left:6px; }
.chip.err-chip { background: rgba(244,67,54,.15); color: var(--error-color, #f44336); }
.seg { display:inline-flex; border:1px solid var(--divider-color); border-radius:18px; overflow:hidden; }
.seg-btn { background:none; border:none; padding:7px 14px; cursor:pointer; color: var(--primary-text-color); font:inherit; }
.seg-btn.active { background: var(--primary-color); color: var(--text-primary-color, #fff); }
@media (max-width: 700px) {
  .row { grid-template-columns: minmax(0,1fr) auto auto; }
  .row.head { display:none; }
  .row > .actions { grid-column: 1 / -1; justify-content:flex-start; }
  .row.cert { grid-template-columns: 1fr; }
}
`;

if (!customElements.get("ha-brew-panel")) {
  customElements.define("ha-brew-panel", HaBrewPanel);
}
