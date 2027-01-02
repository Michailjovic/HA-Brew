# Instalace HA-Brew krok po kroku

*[English version](installation.md)*

Návod vás provede od začátku až k aplikaci, která se aktualizuje z Home Assistantu. Projděte část 1 a pak část pro svou televizi: část 2 (Samsung) nebo část 3 (LG). Část 4 popisuje běžné používání, část 5 řešení problémů.

Potřebujete:

- Home Assistant 2025.8 nebo novější s nainstalovaným [HACS](https://hacs.xyz/docs/use/).
- Televizi a Home Assistant ve stejné domácí síti. Pevná IP adresa televize (rezervace DHCP v routeru) ušetří starosti.
- Jen Samsung: počítač ve stejné síti kvůli jednorázovému přihlášení k účtu Samsung (část 2.3). Nic se na něj neinstaluje.

---

## 1. Instalace integrace

1. V Home Assistantu otevřete **HACS**.
2. Otevřete menu (⋮ vpravo nahoře) → **Vlastní repozitáře** (Custom repositories).
3. Repozitář: `https://github.com/Michailjovic/HA-Brew`, typ: **Integrace** → **Přidat**.
4. V HACS vyhledejte **HA-Brew** → otevřete → **Stáhnout**.
5. Restartujte Home Assistant: **Nastavení → Systém → ⏻ (vpravo nahoře) → Restartovat Home Assistant**.

Po restartu přibude v postranní liště položka **HA-Brew** (jen pro administrátory). Dokud nepřidáte televizi, je prázdná.

---

## 2. Televize Samsung (Tizen)

### 2.1 Zapnutí Developer Mode s adresou Home Assistantu

1. Zjistěte IP adresu Home Assistantu: **Nastavení → Systém → Síť**.
2. Na televizi otevřete **Aplikace**.
3. Na ovladači zadejte `1` `2` `3` `4` `5`. U ovladače bez číslic použijte virtuální ovladač v aplikaci SmartThings.
4. V okně *Developer Mode* přepněte **Developer mode** na **On** a jako **Host PC IP** zadejte IP adresu Home Assistantu. Potvrďte.
5. Televizi úplně restartujte: držte tlačítko napájení na ovladači, dokud se neobjeví logo Samsung.

> Televize přijímá příkazy jen z adresy Host PC IP. Dokud ukazuje na Home Assistant, nástroje na počítači (Apps2Samsung, TizenBrew Installer, Tizen Studio) se k ní nepřipojí. Pokud je chcete použít, přepněte Host PC IP dočasně zpět.

### 2.2 Přidání televize do Home Assistantu

1. **Nastavení → Zařízení a služby → + Přidat integraci** → vyhledejte **HA-Brew**.
2. Typ televize: **Samsung (Tizen)**. Název: nepovinný. Adresa: IP adresa televize.
3. **Odeslat**. HA-Brew se připojí k televizi a přečte model a verzi Tizenu.

Když hlásí, že se nemůže připojit: televize je vypnutá, Developer Mode není zapnutý, nebo Host PC IP není adresa Home Assistantu (krok 2.1).

### 2.3 Přidání podpisového certifikátu

Televize Samsung přijímají jen podepsané aplikace a **nainstalovanou aplikaci lze aktualizovat jen stejným certifikátem, kterým byla poprvé nainstalována**. Jsou dvě možnosti:

#### A. Vytvořit nový certifikát (doporučeno pro nové aplikace)

Potřebujete bezplatný [účet Samsung](https://account.samsung.com) s e-mailovou adresou a počítač (Windows, macOS nebo Linux) ve stejné síti jako Home Assistant. Na počítač se nic neinstaluje.

**Jak to probíhá:** začnete v Home Assistantu, ten vám vytvoří příkaz, příkaz spustíte na počítači a v prohlížeči se přihlásíte k Samsungu. Zbytek dokončí Home Assistant sám.

> ⚠️ **Příkaz v tomto návodu není.** Home Assistant ho vytvoří v kroku 4. Obsahuje adresu vašeho Home Assistantu a jednorázový kód platný 15 minut.

**V Home Assistantu:**

1. **Nastavení → Zařízení a služby → HA-Brew** → vaše televize → **Přidat certifikát**.
2. Vyberte **Vytvořit nový certifikát (účet Samsung)** → **Odeslat**.
3. Jméno autora: cokoli (třeba vaše jméno). Úroveň oprávnění: nechte **Public**. *Další televize* nechte prázdné. → **Odeslat**.
4. Otevře se okno se **dvěma příkazy**: pro Windows a pro macOS/Linux. Zkopírujte ten pro svůj počítač (označit, **Ctrl + C**). **Okno nechte otevřené.**

**Na počítači** (ve stejné síti jako Home Assistant):

5. Spusťte zkopírovaný příkaz:
   - **Windows**: stiskněte **Win + R**, vložte (**Ctrl + V**), **Enter**. Otevře se modré okno PowerShellu. Vložit ho do už otevřeného PowerShellu jde taky.
   - **macOS / Linux**: otevřete **Terminál**, vložte, **Enter**.
6. V prohlížeči se otevře přihlášení Samsungu. Přihlaste se. Stránka pak napíše *Přihlášeno*; zavřete ji. Okno PowerShellu/Terminálu se zavře samo.

**Zpět v Home Assistantu:**

7. Okno z kroku 4 pokračuje samo a za pár sekund skončí hlášením o úspěchu. Certifikát pak uvidíte u televize na stránce integrace a v panelu v nastavení televize (ozubené kolo).

Když to trvá déle než 15 minut, okno vyprší. Začněte znovu od kroku 1, dostanete nový příkaz.

Příkaz má tento tvar (váš obsahuje skutečnou adresu a kód):

```
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm 'http://<adresa-vašeho-HA>/api/habrew/samsung_login/<jednorázový-kód>/helper.ps1' | iex"
```

Certifikát platí pro všechny vaše televize Samsung v HA-Brew a je uložený jen v Home Assistantu. Další certifikáty používají stejný autorský klíč. Když je port 4794 obsazený, zavřete Tizen Studio nebo jiný nástroj na certifikáty a spusťte příkaz znovu.

> Aplikace, které už v televizi jsou, podepsal certifikát nástroje, kterým jste je instalovali (např. TizenBrew Installer). Aby šly aktualizovat novým certifikátem, je nutné je jednou odinstalovat a nainstalovat znovu, čímž přijdou o svá data (přihlášení, nastavení). Panel nabídne **Odinstalovat a nainstalovat znovu**, když televize aktualizaci odmítne. Chcete-li data zachovat, nahrajte místo toho původní certifikát (B).

#### B. Nahrát certifikát, který už máte

| Aplikaci jste instalovali přes | Soubor(y) k nahrání | Kde je najdete na počítači |
|---|---|---|
| TizenBrew Installer (např. Nuvio) | `tizenbrewInstallerConfig.json` | `%USERPROFILE%\share\` |
| Apps2Samsung | `author.p12` + `distributor.p12`, heslo v `password.txt` | `%APPDATA%\Apps2Samsung\Certificate\<profil>\` |
| Tizen Studio | `author.p12` + `distributor.p12` a jejich heslo | složka vašeho certifikačního profilu |

Cestu z tabulky zkopírujte do adresního řádku Průzkumníka Windows a složka se otevře.

1. **Nastavení → Zařízení a služby → HA-Brew** → vaše televize → **Přidat certifikát**.
2. Vyberte formát, nahrajte soubor(y), u `.p12` vyplňte heslo → **Odeslat**.

HA-Brew ukáže, komu certifikát patří a kdy vyprší. Certifikáty Samsung platí zhruba rok.

### 2.4 Přidání aplikací

Buď v **panelu HA-Brew** (postranní lišta):

- **Televize** → **Ostatní v televizi** pod aplikacemi: aplikace, které už v televizi jsou. **Převzít do správy** je přidá, pokud jsou v katalogu nebo jde o známou aplikaci (Nuvio TV).
- **Katalog**: asi 200 komunitních aplikací. **Přidat do TV** → vyberte televizi a certifikát → případně *Rovnou nainstalovat*.
- Některé aplikace (Haven, Immich TV, UniFi Cameras …) potřebují **nastavení**: adresu serveru, API klíč nebo token. Formulář si o ně řekne a HA-Brew je zapíše do balíčku před každou instalací. Hodnoty zůstávají v Home Assistantu.
- **Přidat z GitHubu** na kartě televize: libovolný repozitář, který má v release soubory `.wgt`.

Nebo na stránce integrace: **Přidat aplikaci** → předvolba (Nuvio TV) nebo GitHub repozitář → certifikát.

Pokračujte [částí 4](#4-běžné-používání).

---

## 3. Televize LG (webOS)

Root není potřeba. HA-Brew používá oficiální Developer Mode od LG, stejně jako Homebrew Channel.

### 3.1 Vývojářský účet LG

1. Na počítači nebo telefonu otevřete [webostv.developer.lge.com](https://webostv.developer.lge.com/) → **Sign in** → založte účet. Je zdarma.

### 3.2 Instalace a zapnutí Developer Mode v televizi

1. Na televizi otevřete **LG Content Store** (Aplikace) a nainstalujte aplikaci **Developer Mode**.
2. Otevřete **Developer Mode** a přihlaste se vývojářským účtem.
3. Zapněte **Dev Mode Status**. Televize se restartuje.
4. Otevřete **Developer Mode** znovu. Ukazuje zbývající čas relace (1000 hodin).

Pokud už používáte Homebrew Channel, máte tohle hotové; HA-Brew funguje vedle něj.

### 3.3 Přidání televize do Home Assistantu

1. V televizi v aplikaci **Developer Mode** zapněte **Key Server**. Na obrazovce se objeví **passphrase** (6 znaků). Aplikaci nechte otevřenou.
2. V Home Assistantu: **Nastavení → Zařízení a služby → + Přidat integraci** → **HA-Brew**.
3. Typ televize: **LG (webOS)**. Název: nepovinný. Adresa: IP adresa televize → **Odeslat**.
4. Opište **passphrase** z obrazovky televize → **Odeslat**.

HA-Brew si jednou stáhne klíč Developer Mode a ověří ho. **Key Server** pak můžete vypnout.

| Hláška | Co udělat |
|---|---|
| Key Server na televizi není dostupný | Key Server je vypnutý nebo se aplikace Developer Mode zavřela. Zapněte ho a nechte aplikaci otevřenou. |
| Špatná passphrase | Opište ji znovu přesně podle obrazovky (velká písmena a číslice). |
| Televize nepřijímá SSH spojení na portu 9922 | Dev Mode Status je vypnutý nebo relace vypršela. Zapněte ho v aplikaci Developer Mode. |

### 3.4 Přidání aplikací

- **Panel HA-Brew → Televize**: aplikace nainstalované přes Homebrew Channel jsou pod *Ostatní v televizi*. **Převzít do správy** je přidá. Nuvio TV a YouTube AdFree jsou předvyplněné, stačí jedno kliknutí. Aktualizace se nainstaluje přes stávající aplikaci a data zůstanou.
- Záložka **Katalog** → **LG**: [repozitář webOS Homebrew](https://repo.webosbrew.org). Aplikace označené *vyžaduje root* na televizi bez rootu nefungují.
- **Další repozitáře**: na stránce integrace dejte u LG televize **Konfigurovat** a přidejte adresu `apps.json` ve formátu Homebrew Channel. Přidávejte jen repozitáře, kterým věříte.
- **Přidat z GitHubu**: libovolný repozitář, který má v release soubory `.ipk`.
- Na stránce integrace: **Přidat aplikaci** → Nuvio TV, YouTube AdFree nebo GitHub.

### 3.5 Relace Developer Mode

LG ukončí relaci Developer Mode po 1000 hodinách a televize pak **smaže všechny aplikace nainstalované přes Developer Mode** (včetně Homebrew Channel). HA-Brew relaci jednou denně obnoví, i když je televize vypnutá.

- Senzor **Zbývá Developer Mode** ukazuje zbývající hodiny. Panel je ukazuje taky, s tlačítkem **Prodloužit**.
- Když se relaci nepodaří prodloužit nebo zbývá méně než 7 dní, objeví se upozornění v **Nastavení → Opravy**.
- Když Dev Mode vypnete a znovu zapnete, televize vytvoří nový klíč. Home Assistant pak u HA-Brew ukáže *Je vyžadováno opětovné ověření*: otevřete ho, zapněte Key Server a opište novou passphrase.

---

## 4. Běžné používání

- Každá aplikace má entitu `update.<televize>_<aplikace>`. Nové verze se objeví v **Nastavení → Aktualizace** spolu s ostatními aktualizacemi Home Assistantu. **Instalovat** aplikaci aktualizuje.
- Panel HA-Brew ukazuje vaše aplikace a co čeká na aktualizaci, umí je instalovat, spouštět (▶) a odebírat.
- **Klepnutím na aplikaci** změníte certifikát, repozitář, nastavení aplikace nebo **verzi**: aplikaci lze nechat na vybraném vydání z GitHubu nebo vrátit na předchozí nainstalovaný balíček. Změna certifikátu a nastavení se projeví po nové instalaci.
- **Aktualizovat vše** a **Obnovit chybějící aplikace** (třeba po vypršení Developer Mode na LG) nainstalují víc aplikací po sobě.
- Kliknutím na dostupnou verzi zobrazíte, co je nového.
- Při odebrání aplikace (🗑) si vyberete **Jen přestat spravovat** (aplikace v televizi zůstane) nebo **Odinstalovat z TV**.
- Každá aplikace má tlačítko `button.<televize>_launch_<aplikace>` (v češtině „Spustit …“), které ji v televizi spustí. Hodí se do automatizací, třeba „po zapnutí televize spustit launcher“. Když je nastavené probouzení, televizi nejdřív zapne.
- Televize Samsung mají senzor `sensor.<televize>_active_app` („Aktivní aplikace“): název aplikace z HA-Brew, která je na obrazovce, **Jiná aplikace** (Samsung Home, Netflix, HDMI …) nebo **Vypnuto**, když televize neodpovídá. Na novějších televizích (vyzkoušeno na Tizenu 9) pozná jen aplikace, které hlásí přehrávání. Atribut `running` vypisuje aplikace z HA-Brew, které běží na pozadí. U LG ukazuje aktuální aplikaci už vestavěná integrace LG webOS (zdroj přehrávače).
- `media_player.<televize>` ukazuje, co hraje v Nuviu nebo Stremiu, i s pozicí. Nuvio umí z HA také pozastavit, pustit a přejít na jiný čas (kliknutím na lištu v kartě médií).
- Stremio: pod televizemi klikni na **Připojit Stremio** a potvrď kód na stránce Stremia. Každé televizi přibude `sensor.<televize>_stremio_playback` a `image.<televize>_stremio_picture`. Samsung potřebuje HA-Brew Messages, LG integraci LG webOS TV v Home Assistantu.
- Nuvio umí hlásit přehrávání (Samsung i LG): v panelu klepněte na Nuvio → **Přehrávání** → **Uložit a nainstalovat**. Přibudou senzory `sensor.<televize>_nuvio_tv_playback` (vypnuto, nečinné, přehrává, pozastaveno), `sensor.<televize>_nuvio_tv_last_remote_use` (poslední použití ovladače) a `image.<televize>_nuvio_tv_picture` (široký obrázek filmu).

### Zprávy na obrazovce TV (Samsung)

Home Assistant umí ukázat text na televizi přes cokoliv, co je zrovna na obrazovce. Stará se o to aplikace *HA-Brew Messages*, která je součástí HA-Brew.

1. Potřebujete certifikát Samsung úrovně **Partner** (část 2.3). Potřebuje ho jen tato aplikace, ostatní si můžou nechat svůj.
2. Panel → vaše televize → **Přidat aplikaci** → **Zprávy na obrazovce** → vyberte certifikát, zaškrtněte **Rovnou nainstalovat** → **Přidat**. Aplikace se na chvíli otevře a zase zavře, tím se spustí služba na pozadí.
3. Ikonou zprávy u aplikace pošlete zkušební zprávu.

V automatizacích použijte akci `notify.ha_brew_<televize>`:

```yaml
action: notify.ha_brew_samsung_tv
data:
  title: Obývák
  message: Vysoké CO₂, otevři okno
  data:
    duration: 15   # sekundy, 3 až 60, výchozí 10
```

nebo entitu `notify.<televize>_messages` s akcí `notify.send_message`. Když je televize vypnutá, akce skončí chybou, proto nejdřív ověřte, že je zapnutá. Když je televize zapnutá, ale aplikace neodpovídá (televize ji občas restartuje), zkouší to Home Assistant asi 20 sekund znovu.

### Otevřít aplikaci po zapnutí TV (Samsung)

*HA-Brew Messages* umí po zapnutí televize také otevřít aplikaci, třeba launcher nebo dashboard Home Assistantu. Televize to udělá sama, bez Home Assistantu.

1. Nainstalujte nebo aktualizujte *HA-Brew Messages* na verzi 1.1.0 nebo novější.
2. Panel → ozubené kolo u televize → **Po zapnutí televize otevřít** → vyberte aplikaci. Nebo použijte entitu `select.<televize>_app_opened_at_power_on` („Aplikace po zapnutí TV“). Když je televize vypnutá, dozví se o volbě při nejbližším zapnutí a použije ji až při dalším.
3. Televizi vypněte, počkejte aspoň 20 sekund a zapněte ji.
4. Pokud stejnou aplikaci spouští automatizace, vypněte ji, až tohle bude fungovat.

**Vracet se do ní po zavření jiné aplikace** (na stejném místě, nebo `switch.<televize>_return_to_power_on_app`, HA-Brew Messages 1.2.0 nebo novější) otevře aplikaci pár sekund po zavření jiné, třeba když opustíte YouTube tlačítkem Zpět. Tlačítko Domů dál ukáže domovskou obrazovku televize, protože aplikace pak běží na pozadí. Dokud něco hraje, neotevře se nic.

Po úplném restartu televize (výpadek proudu, podržené tlačítko napájení) spouští televize služby na pozadí až asi po minutě, proto se aplikace otevře později než z pohotovostního režimu.

Televize restartuje službu na pozadí i během sledování. HA-Brew Messages proto aplikaci otevře, jen když má jistotu, že se televize právě zapnula; při pochybnostech neudělá nic. Co se stalo, ukazují atributy entity: `last_attempt`, `last_opened`, `last_reason` (`boot`, `sleep`, `standby` nebo `closed`) a `last_detail`. Atribut `on_tv` říká, jestli televize vaši volbu už zná. Podrobnosti jsou v diagnostice a na adrese `http://<adresa televize>:8195/health`.

### Karta na dashboard

Na dashboardu přidejte kartu **HA-Brew: aplikace v TV** (`custom:ha-brew-card`). Ukazuje aplikace jedné nebo všech televizí, klepnutím je spustí a nainstaluje aktualizace. Žádný zdroj (resource) se nepřidává a karta funguje i uživatelům, kteří nejsou administrátoři.

### Zapnutí televize kvůli aktualizaci

Televize v pohotovostním režimu neodpovídá. Na stránce integrace dejte **Konfigurovat** (u Samsungu pak **Probuzení a vypnutí**) a vyberte, jak ji má HA-Brew před instalací probudit:

- **Wake-on-LAN**: zadejte MAC adresu televize (router nebo menu televize *O televizi*). Samsung: zapněte i *Nastavení → Obecné → Síť → Nastavení pro odborníky → Zapnutí pomocí mobilu*.
- **Zapnout entitu**: `media_player` televize z jiné integrace (Samsung Smart TV, SamsungTV Smart, LG webOS TV). HA-Brew na ní zavolá *zapnout*.

LG: pro Wake-on-LAN zapněte *Nastavení → Obecné → Zařízení → Externí zařízení → Zapnutí TV mobilním zařízením → Zapnout přes Wi-Fi* (názvy se podle modelu liší, funguje to i přes kabel). Integrace LG webOS TV sama televizi zapnout neumí, proto u LG použijte Wake-on-LAN.

HA-Brew pak na televizi čeká až 60 sekund.

**Televize je připravená, když je zapnutá entita** (nepovinné): některé televize odpovídají HA-Brew o chvíli dřív, než jsou opravdu použitelné. LG je připravená až ve chvíli, kdy naběhne její přehrávač z integrace LG webOS TV (asi 30 s). Vyberte ho a HA-Brew na něj po probuzení počká. Prázdné = přehrávač zvolený pro vypnutí nebo probuzení.

**Po aktualizaci televizi vypnout**: zaškrtněte a vyberte entitu, která umí televizi vypnout, typicky `media_player` z integrace LG webOS TV nebo SamsungTV Smart (prázdné = entita pro probuzení). HA-Brew televizi vypne jen tehdy, když ji musel sám zapnout, televize pak hlásí novou verzi (nainstalovaná = poslední; když se aktualizace nepovede, zůstane zapnutá) a do 30 sekund nenásleduje další instalace. Po spuštění aplikace přes HA-Brew ji nevypne nikdy. U LG vyberte přehrávač z integrace **LG webOS TV**, ne přehrávač YouTube nebo Cast. Přehrávač, který vypínat neumí, HA-Brew nepřijme.

---

## 5. Řešení problémů

| Hláška | Příčina a řešení |
|---|---|
| Author certificate not match (Samsung) | Aplikace byla nainstalována jiným certifikátem. Přidejte ten certifikát (část 2.3). Pokud ho nemáte, panel nabídne **Odinstalovat a nainstalovat znovu**; aplikace přijde o svá data (přihlášení, nastavení). |
| Certifikát / podpis odmítnut (Samsung) | Špatný nebo prošlý certifikát. Zkontrolujte platnost v panelu v nastavení televize (ozubené kolo). |
| Vytvoření certifikátu: účet Samsung nemá e-mail | Doplňte ho v [profilu účtu Samsung](https://account.samsung.com/membership/getProfileInfo.do) a začněte znovu. |
| Vytvoření certifikátu: příliš mnoho požadavků | Samsung omezuje, jak často lze certifikáty vydávat. Zkuste to za hodinu. |
| Vytvoření certifikátu: dialog pořád čeká | Příkaz musí běžet na počítači ve stejné síti jako Home Assistant a přihlášení v otevřeném prohlížeči je potřeba dokončit. Windows: když se okno hned zavřelo, je obsazený port 4794 (Tizen Studio). |
| Tento balíček vyžaduje Tizen X nebo novější | Aplikace vaši verzi Tizenu nepodporuje. |
| Aplikace nejdřív potřebuje vyplnit nastavení | Klepněte v panelu na aplikaci a vyplňte nastavení (adresa serveru, klíč …). |
| Televize nehlásí novou verzi | Televize balíček přijala, ale nechala starou verzi. Zkuste to znovu; pokud se to opakuje, aplikaci odinstalujte a nainstalujte znovu. |
| Televize není dostupná | Televize je vypnutá a není nastavené probuzení, Developer Mode je vypnutý nebo (Samsung) se změnila Host PC IP. |
| Televize aplikaci neodinstalovala | Některé televize Samsung od roku 2021 příkaz k odinstalaci ignorují. Odstraňte aplikaci přímo v televizi: *Aplikace* → vyberte ji → *Odstranit*. |
| HA-Brew Messages neodpovídá (Samsung) | Je televize zapnutá? Po výpadku proudu může služba potřebovat minutu nebo dvě. Když neodpovídá ani potom, spusťte aplikaci z panelu (▶) nebo ji nainstalujte znovu. |
| Vybraná aplikace se po zapnutí TV neotevře (Samsung) | Podívejte se na atributy entity `select.<televize>_app_opened_at_power_on`. `on_tv: false` → televizi zapněte, počkejte minutu, vypněte ji a znovu zapněte. Když se `last_attempt` nemění, otevřete `http://<adresa televize>:8195/health` a text přiložte k hlášení na GitHubu. Když se aplikace otevře, ale překryje ji domovská obrazovka televize, vypněte v televizi *Start with Smart Hub Home*. |
| Upozornění na Developer Mode v Opravách (LG) | Zapněte televizi, otevřete Developer Mode a dejte *Extend*, nebo v Home Assistantu stiskněte **Prodloužit Developer Mode**. Pokud je Dev Mode vypnutý, přihlaste se znovu a zapněte ho. |

### Nahlášení problému

1. **Nastavení → Zařízení a služby → HA-Brew** → ⋮ u vaší televize → **Stáhnout diagnostiku**. Mějte televizi zapnutou, aby soubor obsahoval i to, co hlásí televize.
2. Založte [issue na GitHubu](https://github.com/Michailjovic/HA-Brew/issues), popište, co jste dělali, a přiložte soubor.

Soubor s diagnostikou obsahuje model televize a verzi systému, aplikace a jejich verze a poslední chybová hlášení. IP a MAC adresy, DUID, sériové číslo, klíče, passphrase a údaje certifikátů jsou z něj odstraněné.
