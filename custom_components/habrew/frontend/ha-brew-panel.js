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
    panel_settings: "HA-Brew settings",
    sidebar: "Sidebar",
    sidebar_show: "Show HA-Brew in the sidebar",
    sidebar_hint: "Applies to everyone who manages this Home Assistant.",
    sidebar_old: "Your version of Home Assistant cannot do this for everybody. You can hide HA-Brew for yourself: edit the sidebar in Home Assistant.",
    sidebar_hidden: "HA-Brew is not in the sidebar now. You open it here:",
    sidebar_way_device: "Settings → Devices & services → HA-Brew → your TV → Visit",
    sidebar_way_card: "the cog on the card HA-Brew: TV apps on a dashboard",
    refresh: "Check now",
    not_loaded: "Not loaded",
    source: "Source",
    install: "Install",
    update: "Update",
    reinstall: "Reinstall",
    remove: "Remove",
    add_github: "Add from GitHub",
    name: "Name",
    repo: "Repository (owner/name)",
    pattern: "Release file (regex)",
    prereleases: "Pre-releases",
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
    requires: "{os} ≥ {v}",
    partner: "Partner certificate",
    flag_root: "needs root",
    "flag_closed-source": "closed source",
    "flag_self-updating": "self-updating",
    catalog_error: "The catalog could not be loaded.",
    expires: "Expires",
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
    no_apps: "No apps yet. Add one, or take over an app that is already on the TV.",
    needs_tv_on: "Turn the TV on first. Developer Mode must stay enabled.",
    launch: "Launch",
    launched: "{app} started on the TV.",
    sideloaded_apps: "Installed outside HA-Brew",
    store_apps: "From the TV's store and system",
    store_hint: "The maker of the TV updates these.",
    take_over: "Take over",
    takeover_hint: "Pick the variant that is installed on the TV and the certificate it was installed with, otherwise the TV refuses updates.",
    variant: "Variant",
    managed_on: "{tv}: managed ({v})",
    installed_unmanaged: "{tv}: installed {v}, not managed",
    show: "Show",
    origin_store: "From the store",
    origin_system: "System",
    devmode: "Developer Mode",
    devmode_left: "{h} h left",
    devmode_until: "until {d}",
    devmode_unknown: "not checked yet",
    devmode_extend: "Extend",
    devmode_extended: "Developer Mode extended.",
    devmode_hint: "LG removes all Developer Mode apps when the session runs out. HA-Brew extends it once a day.",
    takeover_hint_webos: "HA-Brew will update this app from the selected source.",
    platform_tizen: "Samsung",
    root_any: "Root: all apps",
    root_no: "Without root",
    root_only: "Root only",
    platform_webos: "LG",
    stop_managing: "Stop managing",
    uninstall_tv: "Uninstall from the TV",
    done_uninstall: "{app} was removed from the TV.",
    reinstall_hint: "The app on the TV was installed with another certificate. Uninstalling it and installing it again fixes this, but the app loses its data (logins, settings).",
    reinstall_clean: "Uninstall and install again",
    update_all: "Update all",
    restore_missing: "Install again",
    restore_hint: "They were on the TV and are gone (Developer Mode expired, or the TV was reset): {apps}.",
    bulk_done: "Installed: {n}.",
    bulk_failed: "Failed: {apps}",
    missing: "Missing on the TV",
    save_changes: "Save",
    saved: "Saved.",
    cert_change_hint: "The TV refuses an update signed by another author. If that happens, HA-Brew offers to uninstall the app and install it again (its data is lost).",
    version: "Version",
    version_latest: "Always the newest",
    version_previous: "Back to {v} (kept in Home Assistant)",
    version_loading: "Loading versions…",
    prerelease: "pre-release",
    install_version: "Install {v}",
    settings: "App settings",
    settings_hint: "These values are written into the package before it is installed. They stay in Home Assistant and are used for every update.",
    settings_missing: "Fill in the app settings first",
    settings_stored: "stored, leave empty to keep",
    settings_help: "Help",
    optional: "optional",
    partner_warning: "The author asks for a Partner certificate, yours is Public. The app may refuse to install or work only partly.",
    too_old: "{tv} runs {os} {v}, the app needs {r} or newer.",
    whats_new: "What is new in {v}",
    no_notes: "The author published no notes.",
    open_page: "Open the project page",
    sort: "Sort",
    sort_name: "By name",
    sort_added: "Newest first",
    sort_downloads: "Most downloaded",
    sort_updated: "Recently updated",
    updated: "updated {d}",
    switch_to: "Switch to this one",
    switch_hint: "The TV can hold only one of them, so {app} is uninstalled first and this one is installed clean. You have to sign in and set the app up again. Entities, playback reports and other settings in Home Assistant stay.",
    switch_hint_on: "The TV has to be on.",
    done_switch: "{app} now comes from {repo}",
    "about_webosbrew/youtube-webos": "The original: no ads, SponsorBlock. It takes the place of LG's own YouTube, uninstall that one on the TV first.",
    "about_NicholasBly/youtube-webos": "Made from the one by webosbrew, with more in it: always the highest quality, DeArrow, dislike counts, the screen of an OLED off with the red button. The TV can hold only one YouTube AdFree, and LG's own YouTube has to be uninstalled first too.",
    "about_foxi69/youtube-webos": "Made from the one by NicholasBly, with the most in it, such as filters of what YouTube offers, and themes. An app of its own, so it can be next to YouTube AdFree. Uninstalling one of them can sign you out of the other.",
    new: "new",
    downloads: "{n} downloads",
    screenshots: "Screenshots",
    nothing_found: "No app matches the filter.",
    other_variant: "{tv}: another variant is managed ({app})",
    repos_hint: "More LG repositories can be added in the settings of the TV (Configure).",
    no_release_yet: "{app} was added, but its package could not be loaded yet. Install it from the TVs tab later.",
    variants_one: "{n} variant",
    variants_other: "{n} variants",
    count_one: "{n} app",
    count_other: "{n} apps",
    flag_paid: "paid",
    flag_freemium: "partly paid",
    messages_add: "Messages on the screen",
    messages_hint: "Installs HA-Brew Messages, a small app that shows messages from Home Assistant over whatever is on screen. You get an action and a notify entity for your automations. It needs a Samsung certificate with the Partner level.",
    messages_src: "Part of HA-Brew",
    power_on: "Open when the TV turns on",
    power_on_none: "Nothing",
    power_on_hint: "The TV does it by itself, without Home Assistant.",
    return_to_app: "Return to it when another app closes",
    return_hint: "For example after leaving YouTube with the Back button. The Home button still shows the home screen of the TV.",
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
    stremio_need_messages: "{tv}: needs Messages on the screen.",
    stremio_need_webostv: "{tv}: needs Home Assistant's LG webOS TV integration.",
    about_tv: "About the TV",
    add_app: "Add an app",
    add_catalog: "From the catalog",
    add_device: "Add a TV or an AV receiver",
    address: "Address",
    all_current: "Everything is up to date",
    app_gone: "This app is not managed any more.",
    applies_after: "The change applies after the app is installed again.",
    at_start: "opens when the TV turns on",
    back: "Back",
    cert_ending: "{tv}: a certificate ends soon",
    cert_unused: "Not used by any app",
    cert_used: "Used by: {apps}",
    change_in_ha: "Change in Home Assistant",
    checking: "Checking…",
    chosen_version: "You chose {latest}, the TV has {v}",
    control: "Control",
    devices: "TVs and receivers",
    devices_hint: "They are added and removed in Home Assistant, under Devices & services.",
    devmode_ending: "{tv}: Developer Mode ends soon",
    devmode_rest: "Time left",
    in_catalog: "{v} in the catalog",
    installing_now: "Installing…",
    keeps_login: "You stay signed in in the app.",
    launch_app: "Start {app}",
    link: "Home Assistant",
    link_nuvio: "Playback and search",
    link_nuvio_hint: "The player shows the film, its picture and the time. Home Assistant can pause it, move to another time and open the search.",
    link_playback: "Playback",
    link_playback_hint: "The player shows the film, its picture and the time. Home Assistant can pause it and move to another time.",
    link_youtube: "Playback",
    link_youtube_hint: "The player shows the video, its picture and the time, and knows when it ends. Home Assistant can pause it and move to another time.",
    link_search: "Search",
    link_search_hint: "Home Assistant opens the search of the app with a text. Needs local control of the TV.",
    local_control: "Local control",
    local_connected: "Connected",
    local_waiting: "Waiting for the TV",
    local_off: "Off",
    local_hint: "Turning on and off, volume, keys and search straight from Home Assistant, without Samsung's cloud.",
    model: "Model",
    new_version: "New version {latest}, the TV has {v}",
    no_package: "The package could not be loaded yet",
    not_installed: "Not on the TV yet, version {v} is ready",
    not_loaded_title: "{tv} is not loaded",
    not_loaded_hint: "Home Assistant could not load this TV. The reason is under Devices & services → HA-Brew.",
    on: "On",
    off: "Off",
    other_devices: "Other devices",
    others_none: "There are no other apps on the TV.",
    others_open: "Others on the TV ({n})",
    prereleases_offer: "Offer pre-releases, too",
    refused: "The TV refused the update",
    restore_title: "Apps are missing on {tv}",
    save_install: "Save and install",
    screen: "Screen",
    source_cert: "Source and certificate",
    stays: "stays on it",
    stop_hint: "The app stays on the TV, HA-Brew only stops updating it.",
    system: "System",
    turn_on: "Turn the TV on",
    turn_off: "Turn the TV off",
    tv_settings: "Settings of {tv}",
    undo: "Undo",
    uninstall_sure: "Uninstall {app}? It loses its data on the TV.",
    update_needs_on: "{tv} is off, turn it on first.",
    update_ready: "New version {app}",
    update_wakes: "{tv} is off. HA-Brew turns it on.",
    update_wakes_off: "{tv} is off. HA-Brew turns it on and off again afterwards.",
    updates_one: "{n} update is waiting",
    updates_other: "{n} updates are waiting",
    version_install: "Install",
    version_is: "Version {v}",
    version_stay: "Stay on {v}",
    waking: "Turning on for installing",
    waking_none: "You turn the TV on",
    waking_on: "HA-Brew turns the TV on",
    waking_both: "HA-Brew turns the TV on and off again",
    waking_hint: "HA-Brew can turn the TV on by itself, so that updates do not wait for you.",
  },
  cs: {
    tvs: "Televize",
    catalog: "Katalog",
    certificates: "Certifikáty",
    panel_settings: "Nastavení HA-Brew",
    sidebar: "Boční panel",
    sidebar_show: "Zobrazit HA-Brew v bočním panelu",
    sidebar_hint: "Platí pro všechny, kdo tenhle Home Assistant spravují.",
    sidebar_old: "Tvoje verze Home Assistantu to pro všechny neumí. Sám sobě HA-Brew schováš v úpravě bočního panelu v Home Assistantu.",
    sidebar_hidden: "HA-Brew teď v bočním panelu není. Otevřeš ho takhle:",
    sidebar_way_device: "Nastavení → Zařízení a služby → HA-Brew → tvoje televize → Navštívit",
    sidebar_way_card: "ozubené kolo na kartě HA-Brew: aplikace v TV na dashboardu",
    refresh: "Zkontrolovat",
    not_loaded: "Nenačteno",
    source: "Zdroj",
    install: "Nainstalovat",
    update: "Aktualizovat",
    reinstall: "Přeinstalovat",
    remove: "Odebrat",
    add_github: "Přidat z GitHubu",
    name: "Název",
    repo: "Repozitář (vlastník/název)",
    pattern: "Soubor z release (regex)",
    prereleases: "Předběžné verze",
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
    requires: "{os} ≥ {v}",
    partner: "Partner certifikát",
    flag_root: "vyžaduje root",
    "flag_closed-source": "uzavřený kód",
    "flag_self-updating": "aktualizuje se sama",
    catalog_error: "Katalog se nepodařilo načíst.",
    expires: "Platnost do",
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
    no_apps: "Zatím žádné aplikace. Nějakou přidej, nebo převezmi aplikaci, která už v televizi je.",
    needs_tv_on: "Nejdřív zapni televizi. Developer Mode musí zůstat zapnutý.",
    launch: "Spustit",
    launched: "{app} spuštěno v televizi.",
    sideloaded_apps: "Nahrané mimo HA-Brew",
    store_apps: "Z obchodu televize a systémové",
    store_hint: "Aktualizuje je výrobce televize.",
    take_over: "Převzít do správy",
    takeover_hint: "Vyber variantu, která je v televizi, a certifikát, kterým byla nainstalována – jinak televize aktualizace odmítne.",
    variant: "Varianta",
    managed_on: "{tv}: spravováno ({v})",
    installed_unmanaged: "{tv}: nainstalováno {v}, mimo HA-Brew",
    show: "Zobrazit",
    origin_store: "Z obchodu",
    origin_system: "Systémová",
    devmode: "Developer Mode",
    devmode_left: "zbývá {h} h",
    devmode_until: "do {d}",
    devmode_unknown: "zatím neověřeno",
    devmode_extend: "Prodloužit",
    devmode_extended: "Developer Mode prodloužen.",
    devmode_hint: "Po vypršení relace LG smaže všechny aplikace z Developer Mode. HA-Brew ji prodlužuje jednou denně.",
    takeover_hint_webos: "HA-Brew bude aplikaci aktualizovat z vybraného zdroje.",
    platform_tizen: "Samsung",
    root_any: "Root: všechny aplikace",
    root_no: "Bez rootu",
    root_only: "Jen s rootem",
    platform_webos: "LG",
    stop_managing: "Přestat spravovat",
    uninstall_tv: "Odinstalovat z televize",
    done_uninstall: "{app} byla z televize odinstalována.",
    reinstall_hint: "Aplikace v TV byla nainstalována jiným certifikátem. Pomůže ji odinstalovat a nainstalovat znovu, aplikace ale přijde o svá data (přihlášení, nastavení).",
    reinstall_clean: "Odinstalovat a nainstalovat znovu",
    update_all: "Aktualizovat vše",
    restore_missing: "Nainstalovat znovu",
    restore_hint: "Byly v televizi a zmizely (vypršel Developer Mode, nebo se televize resetovala): {apps}.",
    bulk_done: "Nainstalováno: {n}.",
    bulk_failed: "Nepodařilo se: {apps}",
    missing: "V televizi chybí",
    save_changes: "Uložit",
    saved: "Uloženo.",
    cert_change_hint: "Televize odmítne aktualizaci podepsanou jiným autorem. HA-Brew pak nabídne odinstalaci a novou instalaci (aplikace přijde o data).",
    version: "Verze",
    version_latest: "Vždy nejnovější",
    version_previous: "Zpět na {v} (uložená v Home Assistantu)",
    version_loading: "Načítám verze…",
    prerelease: "předběžná",
    install_version: "Nainstalovat {v}",
    settings: "Nastavení aplikace",
    settings_hint: "Hodnoty se zapíšou do balíčku před instalací. Zůstávají v Home Assistantu a použijí se při každé aktualizaci.",
    settings_missing: "Nejdřív vyplň nastavení aplikace",
    settings_stored: "uloženo, prázdné = beze změny",
    settings_help: "Nápověda",
    optional: "nepovinné",
    partner_warning: "Autor požaduje certifikát Partner, tvůj je Public. Aplikace se nemusí nainstalovat nebo může fungovat jen částečně.",
    too_old: "{tv} má {os} {v}, aplikace potřebuje {r} nebo novější.",
    whats_new: "Co je nového ve verzi {v}",
    no_notes: "Autor k verzi nic nenapsal.",
    open_page: "Otevřít stránku projektu",
    sort: "Řazení",
    sort_name: "Podle názvu",
    sort_added: "Nejnovější",
    sort_downloads: "Nejstahovanější",
    sort_updated: "Naposledy aktualizované",
    updated: "aktualizováno {d}",
    switch_to: "Přejít na tuto verzi",
    switch_hint: "V televizi může být jen jedna z nich, proto se {app} nejdřív odinstaluje a tahle se nainstaluje načisto. V aplikaci se budeš muset znovu přihlásit a nastavit si ji. Entity, hlášení přehrávání a další nastavení v Home Assistantu zůstanou.",
    switch_hint_on: "Televize musí být zapnutá.",
    done_switch: "{app} se teď bere z {repo}",
    "about_webosbrew/youtube-webos": "Původní verze: bez reklam, se SponsorBlockem. Zabere místo YouTube od LG, to nejdřív v televizi odinstaluj.",
    "about_NicholasBly/youtube-webos": "Vychází z verze od webosbrew a umí víc: vždy nejvyšší kvalita, DeArrow, počty „nelíbí se“, zhasnutí obrazovky u OLED červeným tlačítkem. V televizi může být jen jedna YouTube AdFree a YouTube od LG musí být taky nejdřív odinstalované.",
    "about_foxi69/youtube-webos": "Vychází z verze od NicholasBly a umí toho nejvíc, třeba filtrovat, co YouTube nabízí, a má motivy. Je to samostatná aplikace, může být vedle YouTube AdFree. Odinstalování jedné může odhlásit i druhou.",
    new: "nové",
    downloads: "{n} stažení",
    screenshots: "Snímky obrazovky",
    nothing_found: "Filtru neodpovídá žádná aplikace.",
    other_variant: "{tv}: spravuje se jiná varianta ({app})",
    repos_hint: "Další repozitáře pro LG se přidávají v nastavení televize v Home Assistantu (Konfigurovat).",
    no_release_yet: "{app} je přidaná, ale balíček se zatím nepodařilo načíst. Nainstaluj ji později v záložce Televize.",
    variants_one: "{n} varianta",
    variants_few: "{n} varianty",
    variants_other: "{n} variant",
    count_one: "{n} aplikace",
    count_few: "{n} aplikace",
    count_other: "{n} aplikací",
    flag_paid: "placené",
    flag_freemium: "částečně placené",
    messages_add: "Zprávy na obrazovce",
    messages_hint: "Nainstaluje HA-Brew Messages, malou aplikaci, která ukazuje zprávy z Home Assistantu přes cokoliv, co je zrovna na obrazovce. Pro automatizace dostaneš akci a notify entitu. Potřebuje certifikát Samsung úrovně Partner.",
    messages_src: "Součást HA-Brew",
    power_on: "Po zapnutí televize otevřít",
    power_on_none: "Nic",
    power_on_hint: "Televize to udělá sama, bez Home Assistantu.",
    return_to_app: "Vracet se do ní po zavření jiné aplikace",
    return_hint: "Třeba když opustíš YouTube tlačítkem Zpět. Tlačítko Domů dál ukáže domovskou obrazovku televize.",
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
    stremio_need_messages: "{tv}: potřebuje Zprávy na obrazovce.",
    stremio_need_webostv: "{tv}: potřebuje integraci LG webOS TV v Home Assistantu.",
    about_tv: "O televizi",
    add_app: "Přidat aplikaci",
    add_catalog: "Z katalogu",
    add_device: "Přidat televizi nebo AV receiver",
    address: "Adresa",
    all_current: "Všechno je aktuální",
    app_gone: "Tuhle aplikaci už HA-Brew nespravuje.",
    applies_after: "Změna se projeví po nové instalaci.",
    at_start: "otevře se po zapnutí televize",
    back: "Zpět",
    cert_ending: "{tv}: certifikát brzy skončí",
    cert_unused: "Nepoužívá ho žádná aplikace",
    cert_used: "Používá: {apps}",
    change_in_ha: "Změnit v Home Assistantu",
    checking: "Kontroluji…",
    chosen_version: "Vybraná je {latest}, v televizi je {v}",
    control: "Ovládání",
    devices: "Televize a receivery",
    devices_hint: "Přidávají a odebírají se v Home Assistantu v Zařízeních a službách.",
    devmode_ending: "{tv}: Developer Mode brzy skončí",
    devmode_rest: "Zbývá",
    in_catalog: "v katalogu {v}",
    installing_now: "Instaluji…",
    keeps_login: "Přihlášení v aplikaci zůstane.",
    launch_app: "Spustit {app}",
    link: "Propojení s Home Assistantem",
    link_nuvio: "Přehrávání a hledání",
    link_nuvio_hint: "Přehrávač ukáže film, obrázek a čas. Z Home Assistantu jde film pozastavit, posunout a otevřít hledání.",
    link_playback: "Přehrávání",
    link_playback_hint: "Přehrávač ukáže film, obrázek a čas. Z Home Assistantu jde film pozastavit a posunout.",
    link_youtube: "Přehrávání",
    link_youtube_hint: "Přehrávač ukáže video, obrázek a čas a pozná konec. Z Home Assistantu jde video pozastavit a posunout.",
    link_search: "Hledání",
    link_search_hint: "Home Assistant otevře hledání v aplikaci s napsaným textem. Potřebuje místní ovládání televize.",
    local_control: "Místní ovládání",
    local_connected: "Připojené",
    local_waiting: "Čeká na televizi",
    local_off: "Vypnuté",
    local_hint: "Zapínání a vypínání, hlasitost, klávesy a hledání přímo z Home Assistantu, bez cloudu Samsungu.",
    model: "Model",
    new_version: "Nová verze {latest}, v televizi je {v}",
    no_package: "Balíček se zatím nepodařilo načíst",
    not_installed: "Ještě není v televizi, připravená je verze {v}",
    not_loaded_title: "{tv} není načtená",
    not_loaded_hint: "Home Assistant tuhle televizi nenačetl. Důvod najdeš v Zařízení a služby → HA-Brew.",
    on: "Zapnutá",
    off: "Vypnutá",
    other_devices: "Další zařízení",
    others_none: "V televizi nejsou žádné další aplikace.",
    others_open: "Ostatní v televizi ({n})",
    prereleases_offer: "Nabízet i předběžné verze",
    refused: "Televize aktualizaci odmítla",
    restore_title: "V televizi {tv} chybí aplikace",
    save_install: "Uložit a nainstalovat",
    screen: "Obrazovka",
    source_cert: "Zdroj a certifikát",
    stays: "zůstává na ní",
    stop_hint: "Aplikace v televizi zůstane, HA-Brew ji jen přestane aktualizovat.",
    system: "Systém",
    turn_on: "Zapnout televizi",
    turn_off: "Vypnout televizi",
    tv_settings: "Nastavení televize {tv}",
    undo: "Vrátit",
    uninstall_sure: "Odinstalovat {app}? V televizi přijde o svá data.",
    update_needs_on: "{tv} je vypnutá, nejdřív ji zapni.",
    update_ready: "Nová verze {app}",
    update_wakes: "{tv} je vypnutá. HA-Brew ji zapne.",
    update_wakes_off: "{tv} je vypnutá. HA-Brew ji zapne a po instalaci zase vypne.",
    updates_one: "Čeká {n} aktualizace",
    updates_few: "Čekají {n} aktualizace",
    updates_other: "Čeká {n} aktualizací",
    version_install: "Instalovat",
    version_is: "Verze {v}",
    version_stay: "Zůstat na {v}",
    waking: "Zapínání před instalací",
    waking_none: "Televizi zapínáš ty",
    waking_on: "HA-Brew televizi zapne",
    waking_both: "HA-Brew televizi zapne a zase vypne",
    waking_hint: "HA-Brew umí televizi zapnout sám, aktualizace pak na tebe nečekají.",
  },
};

const esc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const NEW_DAYS = 30;
const PANEL = "ha-brew";
const TINTS = ["#4a3f8f", "#9a3324", "#1f6f5c", "#7a4a12", "#2a5d8f", "#7d2f5e", "#4b6322"]; // white letters are readable on them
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
    this._path = null; // part of the address after the panel
    this._view = null; // {kind: tv | app | others, entry, sub}; null = all TVs
    this._draft = null; // switches of the open app that are not saved yet
    this._versions = null; // of the open app; null = loading
    this._formError = null; // {part, text}
    this._changed = new Set(); // apps with a saved change that waits for an installation
    this._onPath = () => {
      const before = this._path;
      this._readPath();
      if (before !== this._path) this._render();
    };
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
      this._readPath();
      this._load();
      this._timer = setInterval(() => this._load(true), 60000);
      return;
    }
    for (const card of this._sound.values()) card.hass = hass;
    if (this._tab === "settings" && this._inSidebar() !== this._drawnInSidebar) this._render();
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

  connectedCallback() {
    for (const name of ["popstate", "location-changed"]) window.addEventListener(name, this._onPath);
    if (!this._hass) return;
    if (!this._timer) this._timer = setInterval(() => this._load(true), 60000); // shown again
    this._onPath();
  }

  disconnectedCallback() {
    for (const name of ["popstate", "location-changed"]) window.removeEventListener(name, this._onPath);
    clearInterval(this._timer);
    this._timer = null;
  }

  // ------------------------------------------------------------------ helpers
  _lang() {
    return (this._hass?.language || "en").startsWith("cs") ? "cs" : "en";
  }

  t(key, vars = {}) {
    const lang = this._lang();
    let s = STRINGS[lang][key] ?? STRINGS.en[key] ?? key;
    for (const [k, v] of Object.entries(vars)) s = s.replace(`{${k}}`, () => v);
    return s;
  }

  /** Text with a number in the right plural form. */
  tn(key, n) {
    const lang = this._lang();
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

  /** What is shown of the live states: [versions, which need a new overview; the rest, which is only drawn]. */
  _signatures() {
    const versions = [];
    const drawn = [];
    for (const tv of this._overview?.tvs || []) {
      drawn.push(this._isOn(tv), this._onScreen(tv));
      for (const { entity_id: id } of tv.apps) {
        const s = id && this._hass.states[id];
        if (!s) continue;
        const a = s.attributes;
        versions.push(`${s.state}|${a.installed_version}|${a.latest_version}|${a.tv_reachable}`);
        drawn.push(`${a.in_progress}|${a.update_percentage}`);
      }
    }
    return [versions.join(";"), drawn.join(";")];
  }

  _watchStates() {
    if (!this._overview) return;
    const [versions, drawn] = this._signatures();
    if (versions !== this._vSig) {
      this._vSig = versions;
      this._load();
    } else if (drawn !== this._pSig) this._render();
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
      this._vSig = this._signatures()[0];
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
      if (this._catalog.dates_pending) this._loadDates(platform);
      if (!this._sorts().includes(this._filter.sort)) this._filter.sort = "name";
    } catch (err) {
      if (platform !== this._catalogPlatform) return;
      this._catalog = null;
      this._catalogError = err.message || String(err);
    }
  }

  /** When the packages were published takes longer to find out than what is in the catalog. */
  async _loadDates(platform) {
    for (let i = 0; i < 5; i++) {
      await new Promise((resolve) => setTimeout(resolve, 2000));
      if (!this.isConnected) return;
      let fresh;
      try {
        fresh = await this._ws("catalog", { refresh: false, platform });
      } catch (_err) {
        return;
      }
      if (fresh.dates_pending) continue;
      this._catalogs[platform] = fresh;
      if (platform !== this._catalogPlatform) return;
      this._catalog = fresh;
      if (this._tab === "catalog" && !this._form) this._render();
      return;
    }
  }

  _sorts() {
    const entries = this._catalog?.entries || [];
    return ["name", ...(entries.some((e) => e.added) ? ["added"] : []), ...(entries.some((e) => e.updated) ? ["updated"] : []), ...(entries.some((e) => e.downloads) ? ["downloads"] : [])];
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
        this._go(tab === "tvs" ? "" : `/${tab}`);
        break;
      case "go":
        this._go(el.dataset.to);
        break;
      case "catalog-of":
        this._catalogPlatform = el.dataset.platform;
        this._catalog = this._catalogs[this._catalogPlatform] || null;
        this._go("/catalog");
        break;
      case "power":
        await this._power(entry);
        break;
      case "refresh-all":
        await Promise.all(this._overview.tvs.filter((tv) => tv.loaded).map((tv) => this._run(`refresh:${tv.entry_id}`, () => this._ws("refresh", { entry_id: tv.entry_id }))));
        break;
      case "draft": {
        const app = this._findApp(entry, sub);
        const on = el.getAttribute("aria-checked") !== "true";
        if (!app.installed_version) {
          await this._saveApp(entry, sub, { [key]: on });
          break;
        }
        this._draft = { ...this._draft, [key]: on };
        if (on === app[key]) delete this._draft[key];
        if (!Object.keys(this._draft).length) this._draft = null;
        this._render();
        break;
      }
      case "draft-undo":
        this._draft = null;
        this._render();
        break;
      case "draft-save":
        await this._saveDraft(entry, sub);
        break;
      case "part-save":
        await this._savePart(el.closest("form"));
        break;
      case "return-to-app":
        await this._saveApp(entry, sub, { return_to_app: el.getAttribute("aria-checked") !== "true" });
        break;
      case "form-add":
        this._form = { kind: "add", entry };
        this._render();
        break;
      case "remove-cancel":
        this._confirm = null;
        this._render();
        break;
      case "refresh":
        await this._run(`refresh:${entry}`, () => this._ws("refresh", { entry_id: entry }));
        break;
      case "sidebar":
        await this._showInSidebar(el.getAttribute("aria-checked") !== "true");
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
        if (await this._run(`remove:${sub}`, async () => (await this._ws("app/remove", { entry_id: entry, subentry_id: sub })) || true)) this._go("");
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
      case "install-all":
        await Promise.all(el.dataset.entries.split(",").map((id) => this._installAll(id, el.dataset.mode)));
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
    if (el.dataset.change) {
      const { change, entry, sub } = el.dataset;
      const value = el.type === "checkbox" ? el.checked : el.value || null;
      if (value !== "keep") this._saveApp(entry, sub, { [change]: value }).then(() => change === "include_prereleases" && this._loadVersions(entry, sub));
      return;
    }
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
    this._changed.delete(sub);
    await this._run(
      `install:${sub}`,
      () => this._ws("app/install", { entry_id: entry, subentry_id: sub }),
      this.t("done_install", { app: app?.title || "" }),
      (err) => {
        if (err.code === "install_author_mismatch") this._reinstall.add(sub);
        if (err.code === "settings_missing") this._go(`/tv/${entry}/app/${sub}`);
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
    const path = this._path;
    let versions = []; // GitHub not reachable: the rest of the page still works
    try {
      versions = (await this._ws("app/versions", { entry_id: entry, subentry_id: sub })).versions;
    } catch (_err) {}
    if (path !== this._path) return;
    this._versions = versions;
    this._render();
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
    if (kind === "catalog" && this._form.mode === "switch") {
      const changed = { entry_id: entry, subentry_id: fd.subentry_id, catalog_key: fd.catalog_key };
      if (!(await this._run("form", () => this._ws("app/update", changed), null, onError))) return;
      this._form = null;
      this._toast(this.t("done_switch", { app: fd.catalog_label, repo: fd.catalog_repo }));
      await this._load(true);
      this._render();
      if (fd.install_now === "on") await this._installWhenReady(entry, fd.subentry_id, fd.catalog_label);
      return;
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
    await this._installWhenReady(entry, result.subentry_id, label);
  }

  /** The TV entry reloads after its apps change (and first waits for a running install). */
  async _installWhenReady(entry, sub, label = "") {
    this._busy[`install:${sub}`] = true;
    try {
      for (let i = 0; i < 90; i++) {
        this._render();
        await new Promise((resolve) => setTimeout(resolve, 1000));
        if (!this.isConnected) return;
        await this._load(true);
        const app = this._findApp(entry, sub);
        if (this._tv(entry)?.loaded && app?.latest_version) {
          await this._install(entry, sub);
          return;
        }
        if (app?.error) break;
      }
    } finally {
      delete this._busy[`install:${sub}`];
      this._render();
    }
    this._toast(this.t("no_release_yet", { app: label || this._findApp(entry, sub)?.title || "" }));
  }

  // ------------------------------------------------------------------ where we are
  /** The address says what is open, so that Back of the browser and of the phone works. */
  _readPath() {
    const [root, ...rest] = location.pathname.split("/").filter(Boolean);
    if (root !== PANEL) return;
    const path = rest.join("/");
    if (path === this._path) return;
    this._path = path;
    const [what, entry, kind, sub] = rest;
    this._tab = ["catalog", "settings"].includes(what) ? what : "tvs";
    this._view = what === "tv" && entry ? { kind: kind || "tv", entry, sub } : null;
    this._form = this._draft = this._notes = this._confirm = this._versions = this._formError = null;
    if (this._view?.kind === "app") this._loadVersions(entry, sub);
    if (this._tab === "catalog" && !this._catalog && this._overview) this._loadCatalog().then(() => this._render());
  }

  _go(path) {
    history.pushState(null, "", `/${PANEL}${path}`);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
    this._readPath(); // Home Assistant may not pass the event on
    this._render();
    window.scrollTo(0, 0);
  }

  _tv(entry) {
    return this._overview?.tvs.find((tv) => tv.entry_id === entry);
  }

  // ------------------------------------------------------------------ state of a TV
  _live(entityId) {
    const state = entityId && this._hass.states[entityId];
    return state && !["unavailable", "unknown"].includes(state.state) ? state : null;
  }

  _isOn(tv) {
    const player = this._live(tv.player);
    return player ? player.state !== "off" : !!tv.on;
  }

  _onScreen(tv) {
    const name = tv.platform === "webos" ? this._live(tv.player)?.attributes.source : this._live(tv.screen)?.state;
    return name && !["off", "other"].includes(name) ? name : "";
  }

  _state(tv) {
    if (!tv.loaded) return `<span class="state err">${this.t("not_loaded")}</span>`;
    const on = this._isOn(tv);
    return `<span class="state"><span class="dot ${on ? "on" : ""}"></span>${[this.t(on ? "on" : "off"), on && esc(this._onScreen(tv))].filter(Boolean).join(" · ")}</span>`;
  }

  /** HA-Brew can install and start apps: the TV answers, or it can be woken up. */
  _canReach(tv) {
    return tv.loaded && (tv.reachable || tv.wake_method !== "none");
  }

  _messagesApp(tv) {
    return tv.apps.find((a) => a.source === "messages");
  }

  _isBusy(a) {
    return !!this._busy[`install:${a.subentry_id}`] || this._entityProgress(a) != null;
  }

  async _power(entry) {
    const tv = this._tv(entry);
    const on = this._isOn(tv);
    const service = tv.player && (on || tv.platform !== "webos");
    await this._run(`power:${entry}`, () =>
      service ? this._hass.callService("media_player", on ? "turn_off" : "turn_on", { entity_id: tv.player }) : this._ws("wake", { entry_id: entry }),
    );
  }

  // ------------------------------------------------------------------ main screen
  _mainView() {
    return `${this._attention()}<div class="tvs">${this._overview.tvs.map((tv) => this._tvCard(tv)).join("")}</div><div class="sound"></div>`;
  }

  _strip(cls, title, lines, button = "") {
    return `<section class="strip ${cls}"><div><div class="strip-title">${title}</div>${lines.filter(Boolean).map((l) => `<div class="strip-text">${l}</div>`).join("")}</div>${button}</section>`;
  }

  /** Everything that waits for the user, at one place. */
  _attention() {
    const tvs = this._overview.tvs.filter((tv) => tv.loaded);
    const list = (names) => new Intl.ListFormat(this._lang(), { type: "conjunction" }).format(names);
    const strips = this._overview.tvs
      .filter((tv) => !tv.loaded)
      .map((tv) => this._strip("warn", this.t("not_loaded_title", { tv: esc(tv.title) }), [this.t("not_loaded_hint")], `<button class="btn" data-action="open-config">${this.t("show")}</button>`));
    for (const tv of tvs) {
      const missing = tv.apps.filter((a) => a.missing);
      if (missing.length) {
        strips.push(this._strip("warn", this.t("restore_title", { tv: esc(tv.title) }), [this.t("restore_hint", { apps: esc(list(missing.map((a) => a.title))) })],
          this._bulk([tv], "missing", this.t("restore_missing"))));
      }
      const hours = tv.devmode?.remaining_hours;
      if (tv.devmode && (tv.devmode.error || (hours != null && hours < 168))) strips.push(this._devmodeStrip(tv, hours));
      const old = tv.certificates.filter((c) => c.expires && new Date(c.expires) - Date.now() < 30 * 86400000 && tv.apps.some((a) => a.certificate_id === c.id));
      if (old.length) {
        strips.push(this._strip("warn", this.t("cert_ending", { tv: esc(tv.title) }), [esc(list(old.map((c) => `${c.title} (${this._date(c.expires)})`)))],
          `<button class="btn" data-action="go" data-to="/tv/${tv.entry_id}">${this.t("show")}</button>`));
      }
    }
    const waiting = tvs.filter((tv) => tv.apps.some((a) => a.update_available));
    if (waiting.length) {
      const news = new Map();
      for (const tv of waiting) for (const a of tv.apps) if (a.update_available) news.set(`${a.title} ${a.latest_version}`, a);
      const names = [...news.keys()].map(esc);
      const off = waiting.filter((tv) => !tv.reachable);
      const asleep = off.filter((tv) => tv.wake_method !== "none");
      const count = waiting.reduce((n, tv) => n + tv.apps.filter((a) => a.update_available).length, 0);
      const lines = [names.length > 1 ? list(names) : "", tvs.length > 1 ? esc(list(waiting.map((tv) => tv.title))) : ""];
      for (const tv of asleep) lines.push(this.t(tv.turns_off ? "update_wakes_off" : "update_wakes", { tv: esc(tv.title) }));
      for (const tv of off) if (!asleep.includes(tv)) lines.push(this.t("update_needs_on", { tv: esc(tv.title) }));
      strips.push(this._strip("", names.length > 1 ? this.tn("updates", names.length) : this.t("update_ready", { app: names[0] }), lines,
        this._bulk(waiting.filter((tv) => this._canReach(tv)), "updates", this.t(count > 1 ? "update_all" : "update"))));
    }
    if (!strips.length && tvs.length) {
      const busy = tvs.some((tv) => this._busy[`refresh:${tv.entry_id}`]);
      strips.push(this._strip("calm", this.t("all_current"), [], `<button class="btn" data-action="refresh-all" ${busy ? "disabled" : ""}>${this.t(busy ? "checking" : "refresh")}</button>`));
    }
    return strips.join("");
  }

  _bulk(tvs, mode, label) {
    const busy = tvs.some((tv) => this._busy[`all:${tv.entry_id}`] || tv.apps.some((a) => this._isBusy(a)));
    return `<button class="btn primary" data-action="install-all" data-mode="${mode}" data-entries="${tvs.map((tv) => tv.entry_id).join(",")}" ${busy || !tvs.length ? "disabled" : ""}>${busy ? this.t("installing_now") : label}</button>`;
  }

  _devmodeStrip(tv, hours) {
    const busy = this._busy[`devmode:${tv.entry_id}`];
    return this._strip("warn", this.t("devmode_ending", { tv: esc(tv.title) }), [hours == null ? "" : this.t("devmode_left", { h: Math.floor(hours) }), esc(tv.devmode.error || ""), this.t("devmode_hint")],
      `<button class="btn primary" data-action="devmode-extend" data-entry="${tv.entry_id}" ${busy ? "disabled" : ""}>${this.t("devmode_extend")}</button>`);
  }

  _tvCard(tv) {
    const on = this._isOn(tv);
    const canPower = tv.loaded && (tv.player ? on || tv.platform !== "webos" || tv.wake_method !== "none" : !on && tv.wake_method !== "none");
    const messages = this._messagesApp(tv);
    // the app for messages is a part of the TV's settings; here only when something is to be done about it
    const apps = tv.apps.filter((a) => a !== messages || a.missing || a.error || a.update_available || !a.installed_version || this._isBusy(a) || this._reinstall.has(a.subentry_id));
    const others = tv.tv_apps.filter((a) => !a.managed_by).length;
    const adding = this._form?.entry === tv.entry_id && ["add", "github", "messages"].includes(this._form.kind);
    return `<section class="card tv" aria-label="${esc(tv.title)}">
      <div class="tv-head">
        <div class="grow"><h2>${esc(tv.title)}</h2>${this._state(tv)}</div>
        ${canPower ? `<button class="icon-btn power ${on ? "on" : ""}" title="${this.t(on ? "turn_off" : "turn_on")}" data-action="power" data-entry="${tv.entry_id}" ${this._busy[`power:${tv.entry_id}`] ? "disabled" : ""}><ha-icon icon="mdi:power"></ha-icon></button>` : ""}
        <button class="icon-btn" title="${this.t("tv_settings", { tv: esc(tv.title) })}" data-action="go" data-to="/tv/${tv.entry_id}"><ha-icon icon="mdi:cog-outline"></ha-icon></button>
      </div>
      ${apps.map((a) => this._appRow(tv, a)).join("")}
      ${apps.length || !tv.loaded ? "" : `<div class="line hint-line">${this.t("no_apps")}</div>`}
      ${tv.loaded ? `<div class="line foot">
        <button class="text-btn" data-action="${adding ? "form-cancel" : "form-add"}" data-entry="${tv.entry_id}" aria-expanded="${adding}"><ha-icon icon="mdi:plus"></ha-icon>${this.t("add_app")}</button>
        ${others ? `<button class="text-btn quiet" data-action="go" data-to="/tv/${tv.entry_id}/others">${this.t("others_open", { n: others })}</button>` : ""}
      </div>` : ""}
      ${adding ? `<div class="line form-line">${this._addForm(tv)}</div>` : ""}
    </section>`;
  }

  _icon(a, cls = "") {
    if (a.icon) return `<img class="app-icon ${cls}" src="${esc(a.icon)}" alt="">`;
    const name = a.title || a.app_id || "?";
    const tint = [...name].reduce((sum, c) => sum + c.codePointAt(0), 0) % TINTS.length;
    return `<span class="app-icon letter ${cls}" style="background:${TINTS[tint]}" aria-hidden="true">${esc([...name][0].toUpperCase())}</span>`;
  }

  /** One line about an app: [css class, text]. */
  _appStatus(tv, a) {
    if (a.missing) return ["warn-text", this.t("missing")];
    if (this._reinstall.has(a.subentry_id)) return ["err", this.t("refused")];
    if (a.settings_missing) return ["warn-text", this.t("settings_missing")];
    if (a.error) return ["err", esc(a.error)];
    if (!a.installed_version) return ["muted", a.latest_version ? this.t("not_installed", { v: esc(a.latest_version) }) : this.t("no_package")];
    const [v, latest] = [esc(a.installed_version), esc(a.latest_version)];
    if (a.update_available) return ["warn-text", this.t(a.pin ? "chosen_version" : "new_version", { v, latest })];
    const atStart = this._messagesApp(tv)?.power_on_app === a.subentry_id;
    return ["muted", [this.t("version_is", { v }), a.pin && this.t("stays"), atStart && this.t("at_start")].filter(Boolean).join(" · ")];
  }

  _progress(a) {
    const p = this._entityProgress(a) ?? 0;
    return `<span class="progress" role="progressbar" aria-valuenow="${p}" aria-valuemin="0" aria-valuemax="100"><span class="bar" style="width:${p}%"></span><span class="label">${this.t("installing", { p })}</span></span>`;
  }

  _appRow(tv, a) {
    const busy = this._isBusy(a);
    const [cls, text] = this._appStatus(tv, a);
    const ready = a.latest_version && !a.installed_version && !a.settings_missing && !a.missing;
    const button = busy
      ? ""
      : ready
        ? `<button class="btn primary" data-action="install" data-entry="${tv.entry_id}" data-sub="${a.subentry_id}" ${this._canReach(tv) ? "" : `disabled title="${this.t("needs_tv_on")}"`}>${this.t("install")}</button>`
        : a.installed_version && a.app_id && a.source !== "messages"
          ? this._launchBtn(tv, a)
          : "";
    return `<div class="line app-line">
      <button class="app-open" data-action="go" data-to="/tv/${tv.entry_id}/app/${a.subentry_id}">${this._icon(a)}
        <span class="app-text"><span class="app-name">${esc(a.title)}</span>${busy ? this._progress(a) : `<span class="app-status ${cls}">${text}</span>`}</span></button>
      ${button}
    </div>`;
  }

  _launchBtn(tv, a) {
    const off = this._canReach(tv) ? "" : `disabled`;
    return `<button class="icon-btn launch" title="${this.t("launch_app", { app: esc(a.title || a.app_id) })}" data-action="launch" data-entry="${tv.entry_id}" data-app="${esc(a.app_id)}" data-title="${esc(a.title)}" ${off} ${this._busy[`launch:${a.app_id}`] ? "disabled" : ""}><ha-icon icon="mdi:play"></ha-icon></button>`;
  }

  _addForm(tv) {
    if (this._form.kind === "github") return this._githubForm(tv);
    if (this._form.kind === "messages") return this._messagesForm(tv);
    return `<div class="choices">
      <button class="btn" data-action="catalog-of" data-platform="${tv.platform}"><ha-icon icon="mdi:storefront-outline"></ha-icon>${this.t("add_catalog")}</button>
      <button class="btn" data-action="form-github" data-entry="${tv.entry_id}"><ha-icon icon="mdi:github"></ha-icon>${this.t("add_github")}</button>
      ${tv.platform === "tizen" && !this._messagesApp(tv) ? `<button class="btn" data-action="form-messages" data-entry="${tv.entry_id}"><ha-icon icon="mdi:message-text-outline"></ha-icon>${this.t("messages_add")}</button>` : ""}
    </div>`;
  }

  // ------------------------------------------------------------------ apps HA-Brew does not manage
  _othersView(tv) {
    const unmanaged = tv.tv_apps.filter((a) => !a.managed_by);
    const sideloaded = unmanaged.filter((a) => a.origin === "sideload");
    const store = unmanaged.filter((a) => a.origin !== "sideload");
    const github = this._form?.kind === "github" && this._form.entry === tv.entry_id ? `<section class="card pad">${this._githubForm(tv)}</section>` : "";
    return `<div class="page">${github}
      ${sideloaded.length ? `<section class="card"><h2 class="head">${this.t("sideloaded_apps")}</h2>${sideloaded.map((a) => this._otherRow(tv, a)).join("")}</section>` : ""}
      ${store.length ? `<section class="card"><h2 class="head">${this.t("store_apps")}</h2><div class="sub">${this.t("store_hint")}</div>${store.map((a) => this._storeRow(tv, a)).join("")}</section>` : ""}
      ${unmanaged.length ? "" : `<div class="empty">${this.t("others_none")}</div>`}
    </div>`;
  }

  _otherRow(tv, a) {
    if (this._form?.kind === "manage" && this._form.entry === tv.entry_id && this._form.pkg === a.package_id) {
      return `<div class="line form-line">${this._manageForm(tv, a)}</div>`;
    }
    const take = a.catalog.length
      ? `<button class="btn" data-action="form-manage" data-entry="${tv.entry_id}" data-pkg="${esc(a.package_id)}">${this.t("take_over")}</button>`
      : a.preset
        ? `<button class="btn" data-action="form-github" data-entry="${tv.entry_id}" data-name="${esc(a.preset.name)}" data-repo="${esc(a.preset.repo)}" data-pattern="${esc(a.preset.asset_pattern)}">${this.t("take_over")}</button>`
        : `<button class="btn" data-action="form-github" data-entry="${tv.entry_id}" data-name="${esc(a.title)}"><ha-icon icon="mdi:github"></ha-icon>${this.t("add_github")}</button>`;
    const newest = a.catalog.map((c) => c.version).filter(Boolean).sort(compareVersions).pop();
    const ids = `data-entry="${tv.entry_id}" data-app="${esc(a.app_id)}" data-title="${esc(a.title || a.app_id)}"`;
    const remove = this._confirm === `app:${a.app_id}`
      ? `<button class="btn danger" data-action="uninstall" ${ids} ${this._canReach(tv) ? "" : "disabled"}>${this.t("uninstall_tv")}</button>`
      : `<button class="icon-btn" title="${this.t("uninstall_tv")}" data-action="remove" data-key="app:${esc(a.app_id)}" ${this._busy[`uninstall:${a.app_id}`] ? "disabled" : ""}><ha-icon icon="mdi:delete-outline"></ha-icon></button>`;
    return `<div class="line app-line wrap">
      <div class="app-open still">${this._icon(a)}<span class="app-text"><span class="app-name">${esc(a.title || a.app_id)}</span>
        <span class="app-status muted">${[a.version && this.t("version_is", { v: esc(a.version) }), newest ? this.t("in_catalog", { v: esc(newest) }) : ""].filter(Boolean).join(" · ") || esc(a.app_id)}</span></span></div>
      <div class="line-end">${take}${this._launchBtn(tv, a)}${remove}</div>
    </div>`;
  }

  _storeRow(tv, a) {
    return `<div class="line app-line">
      <div class="app-open still">${this._icon(a)}<span class="app-text"><span class="app-name">${esc(a.title || a.app_id)}</span>
        <span class="app-status muted">${[this.t(a.origin === "store" ? "origin_store" : "origin_system"), esc(a.version || "")].filter(Boolean).join(" · ")}</span></span></div>
      ${this._launchBtn(tv, a)}
    </div>`;
  }

  // ------------------------------------------------------------------ one app
  _appView(tv, a) {
    const busy = this._isBusy(a);
    const reach = this._canReach(tv);
    const off = reach ? "" : "disabled";
    const ids = `data-entry="${tv.entry_id}" data-sub="${a.subentry_id}" data-app="${esc(a.app_id || "")}" data-title="${esc(a.title)}"`;
    const [cls, text] = this._appStatus(tv, a);
    const messages = a.source === "messages";
    const main = busy || !a.latest_version || a.settings_missing || (a.installed_version && !a.update_available && !a.missing)
      ? ""
      : `<button class="btn primary big" data-action="install" ${ids} ${off}>${a.pin && a.installed_version ? this.t("install_version", { v: esc(a.latest_version) }) : this.t(a.installed_version && !a.missing ? "update" : "install")}</button>`;
    const second = busy || !a.installed_version || !a.app_id
      ? ""
      : messages
        ? `<button class="btn big" data-action="messages-test" data-entry="${tv.entry_id}" ${off} ${this._busy[`messages:${tv.entry_id}`] ? "disabled" : ""}>${this.t("messages_test")}</button>`
        : `<button class="btn big" data-action="launch" ${ids} ${off} ${this._busy[`launch:${a.app_id}`] ? "disabled" : ""}><ha-icon icon="mdi:play"></ha-icon>${this.t("launch")}</button>`;
    const notices = [
      !reach ? this.t("needs_tv_on") : "",
      a.partner_warning ? this.t("partner_warning") : "",
    ].filter(Boolean).map((n) => `<div class="hint warn">${n}</div>`).join("");
    const refused = this._reinstall.has(a.subentry_id) && !busy
      ? `<div class="bar-note warn"><span>${this.t("reinstall_hint")}</span><button class="btn danger" data-action="reinstall-clean" ${ids} ${off}>${this.t("reinstall_clean")}</button></div>`
      : "";
    const changed = this._changed.has(a.subentry_id) && a.installed_version && !busy
      ? `<div class="bar-note"><span>${this.t("applies_after")}</span><button class="btn primary" data-action="install" ${ids} ${off}>${this.t("reinstall")}</button></div>`
      : "";
    return `<div class="page">
      <div class="app-head">${this._icon(a, "big")}
        <div class="grow"><h1>${esc(a.title)}</h1>${busy ? this._progress(a) : `<div class="${cls}">${text}</div>`}</div>
        <div class="head-buttons">${second}${main}</div></div>
      ${notices}${refused}${changed}
      ${messages ? this._screenSection(tv) : this._linkSection(tv, a)}
      ${messages ? "" : this._versionSection(tv, a)}
      ${this._valuesSection(tv, a)}
      ${this._sourceSection(tv, a)}
      <div class="page-foot">${this._removal(tv, a, ids, off, busy)}</div>
    </div>`;
  }

  _switch(on, action, data, title, hint, disabled = false) {
    return `<button class="switch-row" role="switch" aria-checked="${!!on}" data-action="${action}" ${data} ${disabled ? "disabled" : ""}>
      <span><span>${title}</span>${hint ? `<span class="muted">${hint}</span>` : ""}</span><span class="switch" aria-hidden="true"></span></button>`;
  }

  _linkSection(tv, a) {
    const options = [
      a.playback_supported && ["playback", a.youtube ? "link_youtube" : tv.platform === "tizen" ? "link_nuvio" : "link_playback"],
      a.search_supported && ["search", "link_search"],
    ].filter(Boolean);
    if (!options.length) return "";
    const draft = this._draft || {};
    const reach = this._canReach(tv);
    return `<section class="card"><h2 class="head">${this.t("link")}</h2>
      ${options.map(([name, text]) => this._switch(draft[name] ?? a[name], "draft", `data-entry="${tv.entry_id}" data-sub="${a.subentry_id}" data-key="${name}"`, this.t(text), this.t(`${text}_hint`), !!this._busy.save)).join("")}
      ${this._draft ? `<div class="bar-note"><span>${this.t("applies_after")} ${this.t("keeps_login")}</span>
        <button class="text-btn" data-action="draft-undo">${this.t("undo")}</button>
        <button class="btn primary" data-action="draft-save" data-entry="${tv.entry_id}" data-sub="${a.subentry_id}" ${this._busy.save || this._isBusy(a) ? "disabled" : ""}>${this.t(reach ? "save_install" : "save_changes")}</button></div>` : ""}
    </section>`;
  }

  _versionSection(tv, a) {
    const versions = this._versions;
    const known = (versions || []).some((v) => v.pin === a.pin);
    const name = (v) =>
      v.pin.startsWith("local:")
        ? this.t("version_previous", { v: esc(v.version) })
        : [this.t("version_stay", { v: esc(v.version) }), v.published && this._date(v.published), v.prerelease && this.t("prerelease")].filter(Boolean).join(" · ");
    const ids = `data-entry="${tv.entry_id}" data-sub="${a.subentry_id}"`;
    return `<section class="card pad"><h2>${this.t("version")}</h2>
      <div class="fields">
        <label>${this.t("version_install")}${versions
          ? `<select data-change="pin" ${ids} ${this._busy.save ? "disabled" : ""}><option value="">${this.t("version_latest")}</option>
              ${a.pin && !known ? `<option value="keep" selected>${this.t("version_stay", { v: esc(a.latest_version || "?") })}</option>` : ""}
              ${versions.map((v) => `<option value="${esc(v.pin)}" ${v.pin === a.pin ? "selected" : ""}>${name(v)}</option>`).join("")}</select>`
          : `<select disabled><option>${this.t("version_loading")}</option></select>`}</label>
        ${a.source === "github" ? `<label class="check"><input type="checkbox" data-change="include_prereleases" ${ids} ${a.prereleases ? "checked" : ""} ${this._busy.save ? "disabled" : ""}> ${this.t("prereleases_offer")}</label>` : ""}
      </div>
      ${a.latest_version ? `<button class="text-btn" data-action="notes" ${ids} aria-expanded="${this._notes?.sub === a.subentry_id}">${this.t("whats_new", { v: esc(a.latest_version) })}</button>` : ""}
      ${this._notes?.sub === a.subentry_id ? this._notesBox() : ""}
    </section>`;
  }

  _notesBox() {
    const n = this._notes;
    const link = /^https:\/\//.test(n.url || "") ? `<a href="${esc(n.url)}" target="_blank" rel="noreferrer">${this.t("open_page")}</a>` : "";
    return `<div class="notes"><div class="notes-text">${esc((n.notes || "").trim() || this.t("no_notes"))}</div>${link}</div>`;
  }

  _partForm(part, tv, a, body) {
    const error = this._formError?.part === part ? `<div class="form-error err" role="alert">${esc(this._formError.text)}</div>` : "";
    return `<form class="inline-form bare" data-form="${part}:${a.subentry_id}" data-part="${part}" data-entry="${tv.entry_id}" data-sub="${a.subentry_id}">${body}${error}
      <div class="form-actions"><button type="button" class="btn primary" data-action="part-save" ${this._busy.save ? "disabled" : ""}>${this.t("save_changes")}</button></div></form>`;
  }

  _valuesSection(tv, a) {
    const fields = this._settingsFields(a.settings_spec, a.settings_set);
    if (!fields) return "";
    return `<section class="card pad"><h2>${this.t("settings")}</h2>${this._partForm("values", tv, a, fields)}</section>`;
  }

  _sourceSection(tv, a) {
    const from = a.source === "catalog" ? this.t("catalog_src") : a.source === "messages" ? this.t("messages_src") : "";
    const fields = `<label>${this.t("name")}<input name="name" value="${esc(a.title)}" required></label>
      ${a.source === "github"
        ? `<label>${this.t("repo")}<input name="repo" value="${esc(a.repo || "")}" required></label>
           <label>${this.t("pattern")}<input name="asset_pattern" value="${esc(a.asset_pattern || "")}" required></label>`
        : ""}
      ${this._certSelect(tv, a.certificate_id) || ""}
      ${tv.certificates.length > 1 ? `<div class="form-hint muted">${this.t("cert_change_hint")}</div>` : ""}`;
    return this._details(`source:${a.subentry_id}`, "card fold", this.t(tv.needs_certificate ? "source_cert" : "source"),
      `<div class="fold-body">${from ? `<div class="muted">${from}${a.source === "catalog" && a.repo ? ` · ${esc(a.repo)}` : ""}</div>` : ""}${this._partForm("source", tv, a, fields)}</div>`);
  }

  _removal(tv, a, ids, off, busy) {
    const wait = busy || this._busy[`uninstall:${a.app_id}`] ? "disabled" : "";
    const installed = a.installed_version && a.app_id;
    if (this._confirm === a.subentry_id) {
      return `<span class="muted">${this.t("uninstall_sure", { app: esc(a.title) })}</span>
        <button class="btn danger" data-action="uninstall" ${ids} ${off}>${this.t("uninstall_tv")}</button><button class="text-btn quiet" data-action="remove-cancel">${this.t("cancel")}</button>`;
    }
    return `${installed && !a.settings_missing ? `<button class="text-btn quiet" data-action="install" ${ids} ${wait || off}>${this.t("reinstall")}</button>` : ""}
      <button class="text-btn quiet" title="${this.t("stop_hint")}" data-action="remove-confirmed" ${ids} ${wait}>${this.t("stop_managing")}</button>
      ${installed ? `<button class="text-btn bad" data-action="remove" data-key="${a.subentry_id}" ${wait || off}>${this.t("uninstall_tv")}</button>` : ""}`;
  }

  /** Save some fields of an app. needsInstall: the change lives in the package. */
  async _saveApp(entry, sub, fields, needsInstall = false, part = null) {
    this._formError = null;
    const result = await this._run("save", () => this._ws("app/update", { entry_id: entry, subentry_id: sub, ...fields }), null, (err) => {
      if (part) this._formError = { part, text: err.message || String(err) };
    });
    if (!result) return false;
    if (needsInstall) this._changed.add(sub);
    this._toast(this.t("saved"));
    return true;
  }

  async _saveDraft(entry, sub) {
    const fields = this._draft;
    const reach = this._canReach(this._tv(entry));
    if (!(await this._saveApp(entry, sub, fields, true))) return;
    this._draft = null;
    this._render();
    if (reach) await this._installWhenReady(entry, sub);
  }

  async _savePart(form) {
    if (!form?.reportValidity()) return;
    const { part, entry, sub } = form.dataset;
    const app = this._findApp(entry, sub);
    const fd = Object.fromEntries(new FormData(form).entries());
    if (part === "values") {
      const settings = {};
      for (const [k, v] of Object.entries(fd)) if (k.startsWith("set:")) settings[k.slice(4)] = v;
      if (Object.values(settings).some((v) => v.trim())) await this._saveApp(entry, sub, { settings }, true, part);
      return;
    }
    const fields = {};
    if (fd.name.trim() && fd.name !== app.title) fields.name = fd.name;
    if ("repo" in fd && fd.repo !== app.repo) fields.repo = fd.repo;
    if ("asset_pattern" in fd && fd.asset_pattern !== app.asset_pattern) fields.asset_pattern = fd.asset_pattern;
    if (fd.certificate && fd.certificate !== app.certificate_id) fields.certificate = fd.certificate;
    if (Object.keys(fields).length) await this._saveApp(entry, sub, fields, "certificate" in fields, part);
  }

  // ------------------------------------------------------------------ settings of one TV
  _tvView(tv) {
    const facts = [[this.t("model"), tv.model], [this.t("system"), [tv.os_name, tv.platform_version].filter(Boolean).join(" ")], [this.t("address"), tv.host]].filter(([, v]) => v);
    return `<div class="page"><h1>${esc(tv.title)}</h1>
      ${tv.loaded ? "" : `<div class="hint warn">${this.t("not_loaded_hint")}</div>`}
      ${tv.platform === "webos" && tv.loaded ? this._devmodeSection(tv) : ""}
      <section class="card"><h2 class="head">${this.t("control")}</h2>
        ${tv.local_control ? this._fact(this.t("local_control"), this.t(tv.local_control.connected ? "local_connected" : tv.local_control.enabled ? "local_waiting" : "local_off"), tv.local_control.enabled ? "" : this.t("local_hint")) : ""}
        ${this._fact(this.t("waking"), this.t(tv.wake_method === "none" ? "waking_none" : tv.turns_off ? "waking_both" : "waking_on"), tv.wake_method === "none" ? this.t("waking_hint") : "")}
        <div class="line foot"><button class="text-btn" data-action="open-config">${this.t("change_in_ha")}<ha-icon icon="mdi:open-in-new"></ha-icon></button></div>
      </section>
      ${tv.platform === "tizen" && tv.loaded ? this._screenSection(tv, true) : ""}
      ${tv.needs_certificate ? this._certSection(tv) : ""}
      <section class="card"><h2 class="head">${this.t("about_tv")}</h2>${facts.map(([name, value]) => this._fact(name, esc(value))).join("")}
        <div class="line foot"><button class="text-btn" data-action="refresh" data-entry="${tv.entry_id}" ${this._busy[`refresh:${tv.entry_id}`] ? "disabled" : ""}>${this.t("refresh")}</button></div></section>
    </div>`;
  }

  _fact(name, value, hint = "") {
    return `<div class="line fact ${hint ? "" : "plain"}"><span>${name}${hint ? `<span class="muted">${hint}</span>` : ""}</span><span class="value">${value}</span></div>`;
  }

  _devmodeSection(tv) {
    const dm = tv.devmode || {};
    const left = dm.remaining_hours == null ? this.t("devmode_unknown") : this.t("devmode_left", { h: Math.floor(dm.remaining_hours) });
    return `<section class="card"><h2 class="head">${this.t("devmode")}</h2><div class="sub">${this.t("devmode_hint")}</div>
      ${this._fact(this.t("devmode_rest"), left, dm.expires_at ? this.t("devmode_until", { d: this._date(dm.expires_at) }) : "")}
      ${dm.error ? `<div class="line hint-line err">${esc(dm.error)}</div>` : ""}
      <div class="line foot"><button class="text-btn" data-action="devmode-extend" data-entry="${tv.entry_id}" ${this._busy[`devmode:${tv.entry_id}`] ? "disabled" : ""}>${this.t("devmode_extend")}</button></div></section>`;
  }

  /** Messages over the picture and the app at power-on: both are done by HA-Brew Messages on the TV. */
  _screenSection(tv, link = false) {
    const a = this._messagesApp(tv);
    if (!a) {
      const open = this._form?.kind === "messages" && this._form.entry === tv.entry_id;
      return `<section class="card"><h2 class="head">${this.t("screen")}</h2><div class="sub">${this.t("messages_hint")}</div>
        ${open ? `<div class="line form-line">${this._messagesForm(tv)}</div>` : `<div class="line foot"><button class="text-btn" data-action="form-messages" data-entry="${tv.entry_id}"><ha-icon icon="mdi:plus"></ha-icon>${this.t("messages_add")}</button></div>`}</section>`;
    }
    const ids = `data-entry="${tv.entry_id}" data-sub="${a.subentry_id}"`;
    const options = tv.apps
      .filter((o) => o !== a)
      .map((o) => `<option value="${esc(o.subentry_id)}" ${o.subentry_id === a.power_on_app ? "selected" : ""}>${esc(o.title)}</option>`)
      .join("");
    return `<section class="card"><h2 class="head">${this.t("screen")}</h2>
      <label class="line fact"><span>${this.t("power_on")}<span class="muted">${this.t("power_on_hint")}</span></span>
        <select data-change="power_on_app" ${ids} ${this._busy.save ? "disabled" : ""}><option value="">${this.t("power_on_none")}</option>${options}</select></label>
      <div class="line">${this._switch(a.return_to_app, "return-to-app", ids, this.t("return_to_app"), this.t("return_hint"), !!this._busy.save)}</div>
      ${link ? `${this._appRow(tv, { ...a, title: this.t("messages_add") })}` : ""}
    </section>`;
  }

  _certSection(tv) {
    const row = (c) => {
      const days = c.expires ? Math.floor((new Date(c.expires) - Date.now()) / 86400000) : null;
      const cls = days == null ? "" : days < 30 ? "err" : days < 90 ? "warn-text" : "";
      const used = tv.apps.filter((a) => a.certificate_id === c.id).map((a) => esc(a.title)).join(", ");
      const until = days == null ? "?" : days < 0 ? this.t("expired") : `${this._date(c.expires)}`;
      return `<div class="line fact"><span>${esc(c.title)}<span class="muted">${[c.privilege, this.t(`cert_type_${c.cert_type}`), c.author_cn && `${this.t("author")}: ${esc(c.author_cn)}`].filter(Boolean).join(" · ")}</span>
        <span class="muted">${used ? this.t("cert_used", { apps: used }) : this.t("cert_unused")}</span></span><span class="value ${cls}">${this.t("expires")} ${until}</span></div>`;
    };
    return `<section class="card"><h2 class="head">${this.t("certificates")}</h2>
      ${tv.certificates.length ? tv.certificates.map(row).join("") : `<div class="sub">${this.t("no_certs")}</div>`}
      <div class="line foot"><button class="text-btn" data-action="open-config"><ha-icon icon="mdi:plus"></ha-icon>${this.t("add_cert")}</button></div></section>`;
  }

  // ------------------------------------------------------------------ rendering
  /** What the user typed into the open forms, to keep it across redraws of the same form. */
  _formState() {
    const active = this.shadowRoot.activeElement;
    return [...this.shadowRoot.querySelectorAll("form[data-form]")].map((form) => {
      const state = { id: form.dataset.form, values: {}, focus: null, pos: null };
      for (const el of form.querySelectorAll("[name]")) {
        if (el.type === "hidden") continue;
        // what was not touched may change with the overview
        const same = el.type === "checkbox" ? el.checked === el.defaultChecked : el.tagName === "SELECT" ? el.selectedOptions[0]?.defaultSelected : el.value === el.defaultValue;
        if (!same) state.values[el.name] = el.type === "checkbox" ? el.checked : el.value;
        if (el === active) {
          state.focus = el.name;
          if (["text", "password", "url"].includes(el.type)) state.pos = el.selectionStart;
        }
      }
      return state;
    });
  }

  _restoreForm(states) {
    for (const state of states) {
      const form = [...this.shadowRoot.querySelectorAll("form[data-form]")].find((f) => f.dataset.form === state.id);
      if (!form) continue;
      for (const el of form.querySelectorAll("[name]")) {
        if (el.name in state.values) {
          const value = state.values[el.name];
          if (el.type === "checkbox") el.checked = value;
          else if (el.tagName !== "SELECT" || [...el.options].some((o) => o.value === value)) el.value = value;
        }
        if (el.name === state.focus) {
          el.focus();
          if (state.pos != null) el.setSelectionRange(state.pos, state.pos);
        }
      }
    }
  }

  /** Name of a focused button or select, to focus it again after a redraw. */
  _focusKey(el) {
    return el?.dataset && (el.dataset.action || el.dataset.change) ? JSON.stringify({ ...el.dataset }) : null;
  }

  _render() {
    if (!this._hass) return;
    this._pSig = this._signatures()[1];
    const focused = this.shadowRoot.activeElement;
    const keep = focused && focused.dataset?.filter ? { f: focused.dataset.filter, pos: focused.selectionStart } : null;
    const focusKey = this._focusKey(focused);
    const typed = this._formState();
    this._keepOpen();
    this.shadowRoot.innerHTML = `<style>${STYLE}</style>
      ${this._header()}
      <div class="content">${this._content()}</div>`;
    for (const el of this.shadowRoot.querySelectorAll(".icon-btn[title]")) el.setAttribute("aria-label", el.title);
    this._soundCards();
    this._restoreForm(typed);
    if (focusKey) [...this.shadowRoot.querySelectorAll("[data-action], [data-change]")].find((el) => this._focusKey(el) === focusKey)?.focus();
    if (keep) {
      const el = this.shadowRoot.querySelector(`[data-filter="${keep.f}"]`);
      if (el) {
        el.focus();
        if (keep.pos != null && el.setSelectionRange) el.setSelectionRange(keep.pos, keep.pos);
      }
    }
  }

  _header() {
    const view = this._view;
    const tv = view && this._tv(view.entry);
    if (tv || this._tab === "settings") {
      const title = this._tab === "settings" ? "HA-Brew" : view.kind === "tv" ? this.t("tvs") : tv.title;
      return `<header class="toolbar"><button class="icon-btn" title="${this.t("back")}" data-action="go" data-to=""><ha-icon icon="mdi:arrow-left"></ha-icon></button><div class="title">${esc(title)}</div></header>`;
    }
    return `<header class="toolbar">
        ${this._narrow ? `<button class="icon-btn" title="Menu" data-action="menu"><ha-icon icon="mdi:menu"></ha-icon></button>` : ""}
        <div class="title">HA-Brew</div>
        <nav class="tabs">${["tvs", "catalog"]
          .map((t) => `<button class="tab ${this._tab === t ? "active" : ""}" ${this._tab === t ? `aria-current="page"` : ""} data-action="tab" data-tab="${t}">${this.t(t)}</button>`)
          .join("")}</nav>
        <button class="icon-btn" title="${this.t("panel_settings")}" data-action="go" data-to="/settings"><ha-icon icon="mdi:cog-outline"></ha-icon></button>
      </header>`;
  }

  _details(id, cls, summary, body) {
    return `<details class="${cls}" data-open="${esc(id)}" ${this._open.has(id) ? "open" : ""}><summary>${summary}</summary>${body}</details>`;
  }

  _content() {
    if (this._tab === "settings") return this._settingsView();
    if (!this._overview) return `<div class="empty">${this.t("loading")}</div>`;
    if (!this._overview.tvs.length) {
      return `<div class="card empty">${this.t("no_tvs")}<br><br><button class="btn primary" data-action="add-tv">${this.t("add_tv")}</button></div><div class="sound"></div>`;
    }
    if (this._tab === "catalog") return this._catalogView();
    const view = this._view;
    const tv = view && this._tv(view.entry);
    if (!tv) return this._mainView();
    if (view.kind === "others") return this._othersView(tv);
    if (view.kind !== "app") return this._tvView(tv);
    const app = this._findApp(view.entry, view.sub);
    return app ? this._appView(tv, app) : `<div class="empty">${this.t(tv.loaded ? "app_gone" : "loading")}</div>`;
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
      if (!place.firstChild) place.insertAdjacentHTML("beforeend", `<h2>${this.t("other_devices")}</h2>`);
      place.append(card);
    }
  }

  _stremioCard() {
    const connected = this._overview.stremio?.connected;
    const link = this._stremio;
    const needs = this._overview.tvs
      .filter((tv) => tv.stremio_missing)
      .map((tv) => `<div class="warn-text">${this.t(`stremio_need_${tv.stremio_missing}`, { tv: esc(tv.title) })}</div>`)
      .join("");
    const button = connected
      ? `<button class="btn" data-action="stremio-disconnect" ${this._busy.stremio ? "disabled" : ""}>${this.t("stremio_disconnect")}</button>`
      : link
        ? `<button class="btn" data-action="stremio-cancel">${this.t("cancel")}</button>`
        : `<button class="btn" data-action="stremio-connect" ${this._busy.stremio ? "disabled" : ""}><ha-icon icon="mdi:link-variant"></ha-icon>${this.t("stremio_connect")}</button>`;
    return `<section class="card pad">
      <div class="card-head"><h2>Stremio ${connected ? `<span class="chip ok">${this.t("stremio_connected")}</span>` : ""}</h2><div class="actions">${button}</div></div>
      <div class="muted">${this.t("stremio_hint")}</div>
      ${link && !connected ? `<div class="hint warn"><div>${this.t("stremio_step")} <b>${esc(link.code)}</b></div>
        <p><a class="btn primary" href="${esc(link.link)}" target="_blank" rel="noreferrer noopener">${this.t("stremio_open")}</a></p>
        <div class="small">${this.t("stremio_waiting")}</div></div>` : ""}
      ${needs}
    </section>`;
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

  _certSelect(tv, selected = null) {
    if (!tv.needs_certificate) return "";
    if (!tv.certificates.length) return null;
    // a new app gets the one the other apps use
    const used = (c) => tv.apps.filter((a) => a.certificate_id === c.id).length;
    selected ??= tv.certificates.reduce((best, c) => (used(c) > used(best) ? c : best)).id;
    return `<label>${this.t("certificate")}<select name="certificate">${tv.certificates
      .map((c) => `<option value="${c.id}" ${c.id === selected ? "selected" : ""}>${esc(c.title)}${c.author_cn ? ` (${esc([c.author_cn, c.privilege].filter(Boolean).join(", "))})` : ""}</option>`)
      .join("")}</select></label>`;
  }

  _noCert(tv) {
    return `<div class="hint warn">${this.t("no_certs")} <button class="btn small" data-action="open-config">${this.t("add_cert")}</button></div>`;
  }

  _formButtons(withInstall = true, label = null, installNow = false) {
    const busy = this._busy.form;
    return `${this._form?.error ? `<div class="form-error err">${esc(this._form.error)}</div>` : ""}<div class="form-actions">
      ${withInstall ? `<label class="check"><input type="checkbox" name="install_now" ${installNow ? "checked" : ""}> ${this.t("install_now")}</label>` : ""}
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

  // ------------------------------------------------------------------ settings of HA-Brew
  /** Whether everybody sees the panel in the sidebar; null = this Home Assistant cannot hide it. */
  _inSidebar() {
    const panel = this._hass.panels?.[PANEL];
    return panel && "show_in_sidebar" in panel ? panel.show_in_sidebar !== false : null;
  }

  /** Home Assistant remembers it; null = as the integration registered it, which is shown. */
  async _showInSidebar(show) {
    try {
      await this._hass.callWS({ type: "frontend/update_panel", url_path: PANEL, show_in_sidebar: show ? null : false });
    } catch (err) {
      this._toast(`${this.t("error")}: ${err.message || err}`);
    }
  }

  _settingsView() {
    const shown = (this._drawnInSidebar = this._inSidebar());
    const tvs = this._overview?.tvs || [];
    return `<div class="page"><h1>${this.t("panel_settings")}</h1>
      <section class="card"><h2 class="head">${this.t("sidebar")}</h2>
      ${shown === null
        ? `<div class="sub">${this.t("sidebar_old")}</div>`
        : `${this._switch(shown, "sidebar", "", this.t("sidebar_show"), this.t("sidebar_hint"))}
          ${shown ? "" : `<div class="bar-note"><span>${this.t("sidebar_hidden")}<br>${this.t("sidebar_way_device")}<br>${this.t("sidebar_way_card")}</span></div>`}`}
      </section>
      ${tvs.length ? this._stremioCard() : ""}
      <section class="card"><h2 class="head">${this.t("devices")}</h2><div class="sub">${this.t("devices_hint")}${tvs.some((tv) => tv.platform === "webos") ? ` ${this.t("repos_hint")}` : ""}</div>
        <div class="line foot"><button class="text-btn" data-action="add-tv"><ha-icon icon="mdi:plus"></ha-icon>${this.t("add_device")}</button>
          <button class="text-btn quiet" data-action="open-config">${this.t("change_in_ha")}<ha-icon icon="mdi:open-in-new"></ha-icon></button></div></section>
      <div class="page-foot muted"><span>HA-Brew ${esc(this._overview?.version || "")}</span><a href="https://github.com/Michailjovic/HA-Brew" target="_blank" rel="noreferrer">GitHub</a></div>
    </div>`;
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
        ${this._catalog.platform === "webos" ? `<br><span class="muted">${this.t("repos_hint")}</span>` : ""}</div>`;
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
      g.updated = g.entries.map((e) => e.updated || "").sort().pop();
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
    if (other) {
      // it can be replaced in place, unless values have to be filled in first
      const into = other.source === "messages" ? null : g.entries.find((e) => e.package_id === other.package_id && !e.user_settings);
      return { state: "other", app: other.title, sub: other.subentry_id, into: into?.key };
    }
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
        return (by === "added" || by === "updated" ? b[by].localeCompare(a[by]) : by === "downloads" ? b.downloads - a.downloads : 0) || a.name.localeCompare(b.name);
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
        } else if (statuses.some((st) => st.into) && statuses.every((st) => st.state !== "none")) {
          button = `<button class="btn primary small" data-action="form-catalog" data-mode="switch" data-key="${esc(g.id)}">${this.t("switch_to")}</button>`;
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
          ${STRINGS.en[`about_${e.repo}`] ? `<div class="desc about">${this.t(`about_${e.repo}`)}</div>` : `<div class="desc">${esc(e.description)}</div>`}
          <div class="meta"><span class="ver">${esc(versions.join(" / ") || "?")}</span>
            ${minReq ? `<span class="chip">${this.t("requires", { os: osName, v: esc(this._osVersion(this._catalog.platform, minReq)) })}</span>` : ""}
            ${g.updated ? `<span class="chip">${this.t("updated", { d: this._date(g.updated) })}</span>` : ""}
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

  /** LG sells webOS 7 and newer under the number of a year: 7 is webOS 22, 11 is webOS 26. */
  _osVersion(platform, version) {
    const major = Number(String(version).split(".")[0]);
    return platform === "webos" && major >= 7 && major < 20 ? String(major + 15) : version;
  }

  /** The same app on the TV from another source, in place of the one that is there. */
  _switchForm(g, statuses) {
    const candidates = statuses.filter((st) => st.into);
    if (!candidates.length) return "";
    const current = candidates.find((st) => st.tv.entry_id === this._form.entry) || candidates[0];
    const { tv } = current;
    const e = g.entries.find((x) => x.key === current.into);
    const tooNew = e.required_version && tv.platform_version && compareVersions(tv.platform_version, e.required_version) < 0;
    const os = (v) => esc(this._osVersion(tv.platform, v));
    return `<form class="inline-form" data-form="switch:${esc(g.id)}">
      <input type="hidden" name="subentry_id" value="${esc(current.sub)}">
      <input type="hidden" name="catalog_key" value="${esc(e.key)}">
      <input type="hidden" name="catalog_label" value="${esc(current.app)}">
      <input type="hidden" name="catalog_repo" value="${esc(e.repo || g.name)}">
      <div class="hint form-hint">${this.t("switch_hint", { app: esc(current.app) })}${tv.reachable ? "" : ` ${this.t("switch_hint_on")}`}</div>
      <label>${this.t("tv")}<select name="entry_id">${candidates
        .map((st) => `<option value="${st.tv.entry_id}" ${st.tv.entry_id === tv.entry_id ? "selected" : ""}>${esc(st.tv.title)}</option>`)
        .join("")}</select></label>
      ${tooNew ? `<div class="hint warn form-hint">${this.t("too_old", { tv: esc(tv.title), os: esc(tv.os_name), v: os(tv.platform_version), r: os(e.required_version) })}</div>` : ""}
      ${this._formButtons(true, this.t("switch_to"), true)}
    </form>`;
  }

  _catalogForm(g, statuses) {
    if (this._form.mode === "switch") return this._switchForm(g, statuses);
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
    const label = (e) => `${esc(e.variant && e.variant !== e.name ? e.variant : e.name)} (${esc(e.version)}${e.required_version ? `, ${esc(tv.os_name)} ≥ ${esc(this._osVersion(tv.platform, e.required_version))}` : ""})`;
    const warnings = [
      tooNew(chosen) ? this.t("too_old", { tv: esc(tv.title), os: esc(tv.os_name), v: esc(this._osVersion(tv.platform, tv.platform_version)), r: esc(this._osVersion(tv.platform, chosen.required_version)) }) : "",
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
}

const STYLE = `
:host { display:block; min-height:100vh; background: var(--primary-background-color); color: var(--primary-text-color);
  font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif); font-size:15px; line-height:1.45;
  --line: var(--divider-color); --quiet: var(--secondary-text-color); --accent: var(--primary-color);
  --tint: color-mix(in srgb, var(--primary-color) 14%, var(--ha-card-background, var(--card-background-color)));
  --warn-tint: color-mix(in srgb, var(--warning-color, #ffa600) 14%, var(--ha-card-background, var(--card-background-color)));
  --warn: color-mix(in srgb, var(--warning-color, #ffa600) 72%, var(--primary-text-color)); }
h1 { margin:0; font-size:26px; font-weight:500; line-height:1.2; overflow-wrap:anywhere; }
h2 { margin:0; font-size:17px; font-weight:500; display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
button, input, select { font:inherit; }
button:focus-visible, summary:focus-visible, a:focus-visible, select:focus-visible { outline:2px solid var(--accent); outline-offset:2px; }
.app-open:focus-visible, .switch-row:focus-visible { outline-offset:-3px; }
a { color: var(--accent); }
.grow { flex:1 1 200px; min-width:0; }
.muted { color: var(--quiet); font-size:14px; }
.small { font-size:13px; }
.err { color: var(--error-color); }
.warn-text { color: var(--warn); }

.toolbar { display:flex; align-items:center; gap:4px; min-height:56px; padding:0 12px 0 16px; background: var(--app-header-background-color, var(--primary-color));
  color: var(--app-header-text-color, var(--text-primary-color)); border-bottom:1px solid var(--line); position:sticky; top:0; z-index:2; }
.toolbar > .icon-btn:first-child { margin-left:-8px; }
.title { font-size:20px; margin-right:16px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.toolbar > .title:last-child { flex:1; }
.tabs { display:flex; flex:1; align-self:stretch; }
.tab { background:none; border:none; border-bottom:2px solid transparent; color:inherit; opacity:.72; padding:0 14px; font-weight:500; cursor:pointer; }
.tab.active { opacity:1; border-bottom-color: currentColor; }
.content { max-width:1120px; margin:0 auto; padding:20px 16px 40px; box-sizing:border-box; }
.page { max-width:720px; margin:0 auto; display:flex; flex-direction:column; gap:16px; }

.card { background: var(--ha-card-background, var(--card-background-color)); border-radius: var(--ha-card-border-radius, 12px);
  box-shadow: var(--ha-card-box-shadow, none); border:1px solid var(--line); overflow:hidden; }
.card.pad, .card.empty { padding:16px 20px 20px; }
.card.pad { display:flex; flex-direction:column; gap:14px; align-items:stretch; }
.head { padding:16px 20px 8px; }
.sub { padding:0 20px 12px; color: var(--quiet); font-size:14px; }
.tvs { display:grid; grid-template-columns: repeat(auto-fit, minmax(min(440px, 100%), 1fr)); gap:16px; align-items:start; }
.tv-head { display:flex; align-items:center; gap:8px; padding:14px 12px 12px 20px; }
.tv-head h2 { font-size:20px; }
.state { display:flex; align-items:center; gap:8px; color: var(--quiet); font-size:14px; }
.state.err { color: var(--error-color); }
.dot { width:8px; height:8px; box-sizing:border-box; border-radius:50%; border:1.5px solid currentColor; flex:none; }
.dot.on { border:none; background: var(--success-color, #43a047); }

.line { border-top:1px solid var(--line); }
.head + .line, .head + .switch-row, .sub + .line { border-top:none; }
.sub + .line.fact, .sub + .line.foot, .sub + .line.app-line { border-top:1px solid var(--line); }
.hint-line { padding:16px 20px; color: var(--quiet); }
.form-line { padding:16px 20px; }
.foot { display:flex; flex-wrap:wrap; gap:0 12px; padding:6px 12px; }
.app-line { display:flex; align-items:center; gap:8px; padding-right:12px; }
.app-open { flex:1; min-width:0; display:flex; align-items:center; gap:14px; min-height:72px; padding:8px 0 8px 20px; background:none; border:none; color:inherit; text-align:left; cursor:pointer; }
.app-open.still { cursor:default; }
button.app-open:hover .app-name { text-decoration:underline; text-underline-offset:3px; }
.app-text { flex:1; min-width:0; display:flex; flex-direction:column; gap:1px; }
.app-name { font-size:16px; font-weight:500; overflow-wrap:anywhere; }
.app-status { font-size:14px; overflow-wrap:anywhere; }
.app-icon { width:44px; height:44px; border-radius:10px; object-fit:cover; flex:none; background: var(--secondary-background-color); }
.app-icon.big { width:72px; height:72px; border-radius:16px; }
.app-icon.letter { display:flex; align-items:center; justify-content:center; color:#fff; font-size:18px; font-weight:500; }
.app-icon.letter.big { font-size:30px; }
.app-icon.ph { display:flex; align-items:center; justify-content:center; color: var(--quiet); }
.line-end { display:flex; align-items:center; justify-content:flex-end; gap:4px; flex-wrap:wrap; }
.fact { display:flex; align-items:center; justify-content:space-between; gap:8px 20px; padding:12px 20px; flex-wrap:wrap; }
.fact > span:first-child { flex:1 1 220px; display:flex; flex-direction:column; gap:2px; }
.fact.plain > span:first-child { flex-basis:auto; }
.fact .value { color: var(--quiet); text-align:right; }
.fact .value.err { color: var(--error-color); } .fact .value.warn-text { color: var(--warn); }

.app-head { display:flex; flex-wrap:wrap; align-items:center; gap:16px 20px; }
.head-buttons { display:flex; flex-wrap:wrap; gap:10px; }
.page-foot { display:flex; flex-wrap:wrap; align-items:center; gap:4px 20px; padding:0 4px; }
.fields { display:grid; grid-template-columns: repeat(auto-fit, minmax(min(260px, 100%), 1fr)); gap:14px 20px; align-items:end; }
.card.pad > .text-btn { align-self:flex-start; }
.fold > summary { padding:16px 20px; font-size:17px; font-weight:500; cursor:pointer; }
.fold-body { padding:0 20px 20px; display:flex; flex-direction:column; gap:14px; }

.strip { display:flex; flex-wrap:wrap; align-items:center; gap:12px 20px; padding:16px 20px; margin-bottom:16px; border-radius:12px; background: var(--tint); }
.strip > div { flex:1 1 260px; min-width:0; }
.strip.warn { background: var(--warn-tint); }
.strip.calm { background:none; border:1px solid var(--line); padding:10px 12px 10px 20px; }
.strip-title { font-size:17px; font-weight:500; }
.strip.calm .strip-title { font-size:16px; }
.strip-text { font-size:14px; color: color-mix(in srgb, var(--primary-text-color) 78%, transparent); }
.bar-note { display:flex; flex-wrap:wrap; align-items:center; gap:8px 12px; padding:12px 20px; background: var(--tint); }
.page > .bar-note { border-radius:12px; }
.bar-note.warn { background: var(--warn-tint); }
.bar-note > span { flex:1 1 240px; }

.switch-row { display:flex; align-items:center; gap:20px; width:100%; min-height:56px; padding:10px 20px 14px; border:none; background:none; color:inherit; text-align:left; cursor:pointer; }
.switch-row + .switch-row { border-top:1px solid var(--line); padding-top:14px; }
.switch-row[disabled] { opacity:.6; cursor:default; }
.switch-row > span:first-child { flex:1; min-width:0; display:flex; flex-direction:column; gap:2px; }
.switch { flex:none; width:48px; height:28px; box-sizing:border-box; padding:3px; border-radius:14px; display:flex; background: color-mix(in srgb, var(--primary-text-color) 38%, transparent); }
.switch::before { content:""; width:22px; height:22px; border-radius:50%; background:#fff; }
[aria-checked="true"] > .switch { background: var(--accent); justify-content:flex-end; }

.btn { display:inline-flex; align-items:center; justify-content:center; gap:6px; min-height:40px; box-sizing:border-box; border-radius:22px; padding:0 18px; font-weight:500; cursor:pointer;
  border:1px solid var(--line); background:transparent; color: var(--accent); text-decoration:none; text-align:center; }
.btn.big { min-height:44px; padding:0 22px; }
.btn ha-icon, .text-btn ha-icon { --mdc-icon-size:20px; }
.btn.primary { background: var(--accent); border-color: var(--accent); color: var(--text-primary-color, #fff); }
.btn.danger { background: var(--error-color); border-color: var(--error-color); color:#fff; }
.text-btn { display:inline-flex; align-items:center; gap:8px; min-height:44px; padding:0 8px; border:none; background:none; color: var(--accent); font-weight:500; cursor:pointer; text-align:left; }
.card.pad > .text-btn, .page-foot .text-btn { padding:0; }
.text-btn.quiet { color: var(--quiet); font-weight:400; }
.text-btn.bad { color: var(--error-color); font-weight:400; }
.text-btn:hover { text-decoration:underline; text-underline-offset:3px; }
.icon-btn { flex:none; width:44px; height:44px; display:inline-flex; align-items:center; justify-content:center; background:none; border:none; border-radius:50%; color:inherit; cursor:pointer; }
.icon-btn:hover { background: var(--secondary-background-color); }
.icon-btn.launch { color: var(--accent); }
.icon-btn.power { background: var(--secondary-background-color); }
.icon-btn.power.on { background: color-mix(in srgb, var(--success-color, #43a047) 20%, transparent); color: var(--success-color, #43a047); }
[disabled] { opacity:.5; cursor:default !important; }
.choices { display:flex; flex-wrap:wrap; gap:8px; }

.progress { position:relative; display:block; max-width:260px; height:20px; margin-top:2px; border-radius:10px; background: var(--secondary-background-color); overflow:hidden; font-size:12px; }
.progress .bar { position:absolute; inset:0 auto 0 0; background: var(--accent); opacity:.4; transition: width .4s; }
.progress .label { position:relative; display:block; text-align:center; line-height:20px; }

.inline-form { display:grid; grid-template-columns: repeat(auto-fit, minmax(min(240px, 100%), 1fr)); gap:14px 20px; align-items:end; }
.item .inline-form { padding:14px; border-radius:10px; background: var(--secondary-background-color); }
.form-title { grid-column:1/-1; font-weight:500; display:flex; align-items:center; gap:6px; }
label { display:flex; flex-direction:column; gap:6px; font-size:14px; color: var(--quiet); }
label.check { flex-direction:row; align-items:center; gap:12px; min-height:44px; font-size:15px; color: var(--primary-text-color); cursor:pointer; }
label.line { color:inherit; font-size:inherit; flex-direction:row; }
input[type="checkbox"] { width:20px; height:20px; margin:0; accent-color: var(--accent); flex:none; }
input:not([type="checkbox"]), select { min-height:44px; box-sizing:border-box; min-width:0; max-width:100%; padding:0 12px; border-radius:8px; border:1px solid color-mix(in srgb, var(--primary-text-color) 28%, transparent);
  background: var(--primary-background-color); color: var(--primary-text-color); font-size:15px; }
.fact select { flex:0 1 220px; }
.form-actions { grid-column:1/-1; display:flex; justify-content:flex-end; align-items:center; gap:8px; flex-wrap:wrap; }
.form-actions .check { margin-right:auto; }
.form-error, .form-hint, .inline-form label.wide { grid-column:1/-1; }
.form-hint { margin:0; }

.hint { padding:12px 16px; border-radius:8px; background: var(--secondary-background-color); color: var(--quiet); font-size:14px; }
.hint.warn { background: var(--warn-tint); color: var(--primary-text-color); }
.notes { padding:12px 16px; border-radius:8px; background: var(--secondary-background-color); font-size:14px; }
.notes-text { white-space:pre-wrap; overflow-wrap:anywhere; max-height:320px; overflow-y:auto; margin-bottom:6px; }
.card-head { display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; }
.actions { display:flex; align-items:center; gap:6px; flex-wrap:wrap; }
.empty { text-align:center; padding:40px 16px; color: var(--quiet); }
.sound { margin-top:24px; display:flex; flex-direction:column; gap:12px; }
.sound h2 { padding:0 4px; }

.chip { display:inline-block; padding:2px 8px; border-radius:10px; font-size:12px; font-weight:400; background: var(--secondary-background-color); color: var(--quiet); }
.chip.ok { background: color-mix(in srgb, var(--success-color, #43a047) 18%, transparent); color: color-mix(in srgb, var(--success-color, #43a047) 75%, var(--primary-text-color)); }
.chip.warn { background: var(--warn-tint); color: var(--warn); }
.ver { font-family: var(--code-font-family, monospace); font-size:13px; }
.filters { display:flex; gap:10px; align-items:center; flex-wrap:wrap; margin-bottom:16px; }
.search { flex:1; min-width:200px !important; }
.grid { display:grid; grid-template-columns: repeat(auto-fill, minmax(min(300px, 100%), 1fr)); gap:16px; }
.item { padding:16px; display:flex; flex-direction:column; gap:8px; }
.item .app-icon.big { width:48px; height:48px; border-radius:10px; }
.item-head { display:flex; gap:12px; align-items:center; }
.desc { font-size:14px; color: var(--quiet); display:-webkit-box; -webkit-line-clamp:3; -webkit-box-orient:vertical; overflow:hidden; }
.meta { display:flex; gap:6px; flex-wrap:wrap; align-items:center; }
.desc.about { -webkit-line-clamp:unset; display:block; }
.item-foot { display:flex; justify-content:space-between; align-items:center; margin-top:auto; gap:8px; }
.item-foot a { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.credit { text-align:center; margin:18px 0; font-size:13px; }
.empty.wide { grid-column:1/-1; }
details.shots { font-size:13px; color: var(--quiet); }
details.shots summary { cursor:pointer; }
details.shots img { width:100%; border-radius:8px; margin-top:8px; display:block; }
.seg { display:inline-flex; border:1px solid var(--line); border-radius:22px; overflow:hidden; }
.seg-btn { background:none; border:none; min-height:44px; padding:0 16px; cursor:pointer; color:inherit; }
.seg-btn.active { background: var(--accent); color: var(--text-primary-color, #fff); }
@media (max-width: 600px) {
  .content { padding:12px 12px 32px; }
  .title { margin-right:4px; }
  .tab { padding:0 10px; }
  .app-line.wrap { flex-wrap:wrap; padding-bottom:8px; }
  .app-line.wrap > .line-end { flex:1 1 100%; }
  .head-buttons { flex:1 1 100%; }
  .head-buttons .btn { flex:1; }
  .strip > .btn { flex:1; }
}
`;

if (!customElements.get("ha-brew-panel")) {
  customElements.define("ha-brew-panel", HaBrewPanel);
}
