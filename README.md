# HA-Brew

**Keep homebrew apps on your Samsung and LG TVs up to date from Home Assistant.**

Updating a homebrew TV app (Nuvio, TizenTube, YouTube AdFree …) usually means a PC, a special tool, a saved manual and fifteen minutes, every time. On LG TVs Developer Mode expires and wipes everything you installed. HA-Brew does it from Home Assistant instead:

- every app gets a normal **update entity**, so new versions show up in *Settings → Updates* and install with one click (or by automation),
- a **sidebar panel** with a catalog of community apps that you can install with one click,
- **Samsung**: HA-Brew creates your signing certificate through your Samsung account and re-signs every update itself,
- **LG**: HA-Brew keeps the Developer Mode session alive, so your apps are not wiped.

You set it up once. After that no PC is needed.

![HA-Brew panel](docs/panel.png)

> **Status: early preview (0.11.x).** Samsung Tizen and LG webOS (without root).
> 🇨🇿 [Návod v češtině](docs/installation.cs.md)

---

## Contents

1. [What you need](#1-what-you-need)
2. [Install HA-Brew](#2-install-ha-brew)
3. [Samsung TV: step by step](#3-samsung-tv-step-by-step)
4. [LG TV: step by step](#4-lg-tv-step-by-step)
5. [Everyday use](#5-everyday-use)
6. [Problems](#6-problems)
7. [How it works](#7-how-it-works)

---

## 1. What you need

- Home Assistant 2025.8 or newer with [HACS](https://hacs.xyz).
- The TV and Home Assistant in the same network.
- **Samsung**: a Tizen TV or Smart Monitor and a free [Samsung account](https://account.samsung.com). For the one-time sign-in you also need a computer (Windows, macOS or Linux) in the same network.
- **LG**: a webOS TV and a free [LG developer account](https://webostv.developer.lge.com/).

No Tizen Studio, no webOS CLI and no add-on. Everything runs inside Home Assistant.

## 2. Install HA-Brew

1. Open **HACS** → **⋮** (top right) → **Custom repositories**.
2. Repository: `https://github.com/Michailjovic/HA-Brew`, type **Integration** → **Add**.
3. Search for **HA-Brew** in HACS → **Download**.
4. **Restart Home Assistant** (Settings → System → ⋮ → Restart).
5. Refresh the browser page (**Ctrl + F5**) so the new sidebar panel loads.

Then continue with [Samsung](#3-samsung-tv-step-by-step) or [LG](#4-lg-tv-step-by-step).

---

## 3. Samsung TV: step by step

### 3.1 Turn on Developer Mode on the TV

1. On the TV open **Apps**.
2. Type **`12345`** with the remote (or the virtual remote in the SmartThings app). A Developer Mode window opens.
3. Switch **Developer Mode** to **On**.
4. In **Host PC IP** enter the IP address of your Home Assistant (for example `192.168.1.2`).
5. Restart the TV: hold the power button on the remote until the Samsung logo appears.

> While Host PC IP points to Home Assistant, PC tools such as Apps2Samsung or TizenBrew Installer cannot reach the TV.

### 3.2 Add the TV to Home Assistant

1. **Settings → Devices & services → Add integration → HA-Brew → TV**.
2. Choose **Samsung (Tizen)** and enter the TV's IP address → **Submit**.

If it cannot connect: the TV is off, Developer Mode is off, or Host PC IP is not your Home Assistant's address.

### 3.3 Create a signing certificate

Samsung TVs only run signed apps. HA-Brew creates the certificate for you through your Samsung account. You do this **once**, it takes about two minutes.

**Overview:** you start in Home Assistant, Home Assistant gives you a command, you run it on your computer and sign in to Samsung in the browser, and Home Assistant finishes the rest.

> ⚠️ **The command is not in this guide.** Home Assistant creates it for you in step 4. It contains your Home Assistant's address and a one-time code, valid for 15 minutes.

**In Home Assistant:**

1. **Settings → Devices & services → HA-Brew** → your TV → **Add certificate**.
2. Choose **Create a new certificate (Samsung account)** → **Submit**.
3. **Author name**: anything, e.g. your name. **Privilege level**: leave **Public**. Leave *Other TVs* empty. → **Submit**.
4. A window with **two commands** opens: one for Windows, one for macOS/Linux. Copy the one for your computer (select it, **Ctrl + C**). **Leave this window open.**

**On your computer** (in the same network as Home Assistant):

5. Run the copied command:
   - **Windows**: press **Win + R**, paste (**Ctrl + V**), press **Enter**. A blue PowerShell window opens. Pasting it into an open PowerShell window works too.
   - **macOS / Linux**: open **Terminal**, paste, press **Enter**.
6. Your browser opens the **Samsung sign-in page**. Sign in. When the page says *Signed in*, close it. The PowerShell/Terminal window closes by itself.

**Back in Home Assistant:**

7. The window from step 4 continues on its own and after a few seconds closes with a success message. The certificate now appears under the TV on the integration page and in the panel under the settings of the TV (cog).

If you take longer than 15 minutes, the window times out. Start again at step 1 and you get a new command.

The certificate works for all your Samsung TVs in HA-Brew and is valid for about a year. It is stored only in your Home Assistant.

<details>
<summary>What does the command do? Is it safe?</summary>

Samsung sends the sign-in result only to `localhost:4794` on the computer where you signed in. The command downloads a small script **from your own Home Assistant** (the link works only once and only for 15 minutes). The script opens the sign-in page, waits for the result on port 4794 and passes it to Home Assistant. Nothing is installed and nothing is sent anywhere else. Home Assistant then creates the keys and asks Samsung for the certificate.

If it reports that port 4794 is busy, close Tizen Studio or any other certificate tool and run the command again. If nothing happens in Home Assistant, check that the computer can open your Home Assistant at the address shown in the command.

The command has this shape (yours contains a real address and code):

```
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm 'http://<your-home-assistant>/api/habrew/samsung_login/<one-time-code>/helper.ps1' | iex"
```
</details>

<details>
<summary>I already have a certificate from TizenBrew Installer or Apps2Samsung</summary>

An app that is already on the TV can only be updated with **the same certificate it was installed with**. With a new certificate it has to be uninstalled and installed once, which deletes its data (logins, settings). The panel offers **Uninstall and install again** when that happens.

To keep the data, upload the old certificate instead: in step 2 choose the other format.

| You installed the app with | Upload | Where it is on the PC |
|---|---|---|
| TizenBrew Installer (e.g. Nuvio) | `tizenbrewInstallerConfig.json` | `%USERPROFILE%\share\` |
| Apps2Samsung | `author.p12` + `distributor.p12`, password from `password.txt` | `%APPDATA%\Apps2Samsung\Certificate\<profile>\` |
| Tizen Studio | `author.p12` + `distributor.p12` and their password | your certificate profile folder |

Paste the path into the address bar of Windows Explorer to open the folder.
</details>

### 3.4 Add and install apps

**From the catalog (easiest):**

1. Open **HA-Brew** in the sidebar → **Catalog** (or **Add an app** under your TV).
2. Find the app (search, category, *Root* filter), press **Add to TV** and choose your TV (and on Samsung the certificate).
3. Press **Install**. The app appears on the TV.

**From any GitHub repository:** in the panel under your TV **Add an app → Add from GitHub**, enter the repository (e.g. `NuvioMedia/NuvioTVSmart`) and the release file pattern (`\.wgt$`).

**Apps with settings:** some apps (Haven, Immich TV, UniFi Cameras …) need a server address, API key or token. The form asks for them, and HA-Brew writes them into the package before every install. The values stay in your Home Assistant.

Each app now has:

- `update.<tv>_<app>`: when a new version is released, it shows up under **Settings → Updates**,
- `button.<tv>_launch_<app>`: starts the app on the TV (wakes the TV first if you set that up, see [Waking up the TV](#waking-up-the-tv)).

Samsung TVs also get `sensor.<tv>_active_app`: the name of the HA-Brew app that is on screen, **Other app** when something else is (Samsung Home, Netflix, HDMI …), or **Off** when the TV does not answer. The attribute `running` lists HA-Brew apps running in the background. Newer TVs (seen on Tizen 9) do not say which app is on screen; there the sensor recognizes only apps that report playback (see below), everything else is **Other app**. Use it in automations, e.g. *when Nuvio is on screen, dim the lights*. (LG: the built-in LG webOS integration already shows the current app as the media player's source.)

**What is Nuvio playing?** TVs do not report it. For Nuvio (Samsung and LG), HA-Brew can add a small script to the package: click Nuvio in the panel, turn on **Playback** and press **Save and install**. You get `sensor.<tv>_nuvio_tv_playback` (off / idle / playing / paused, attributes `title` and `detail`), `sensor.<tv>_nuvio_tv_last_remote_use` and `image.<tv>_nuvio_tv_picture`, a wide picture (16:9) of the film or series for your dashboard. The script sends the state, the title, the position and the time of the last key press to your Home Assistant in the local network, never which key it was. To find the picture, Home Assistant asks Cinemeta and metahub, the public servers of Stremio, for the film; nothing else is sent there. The TV must reach Home Assistant at its local address (*Settings → System → Network*).

**What is YouTube playing?** *YouTube for Tizen* (Samsung) and *YouTube AdFree* or *YouTube Foxtended* (LG) have the same switch. `sensor.<tv>_<app>_playback` is *playing*, *paused*, *idle* (menus, or the video has ended) or *off*. Shorts count as playing, previews in the menus do not. An advert has no position.

**Which YouTube on LG?** The catalog has three. *YouTube AdFree* by [webosbrew](https://github.com/webosbrew/youtube-webos) is the original. The one by [NicholasBly](https://github.com/NicholasBly/youtube-webos) (TVs from 2022 on) can do more and is developed more actively; a TV can hold only one of these two, **Switch to this one** in the catalog uninstalls the one on the TV and installs the other one clean (sign in again; your entities and settings in Home Assistant stay). Both need LG's own YouTube uninstalled first. [*YouTube Foxtended*](https://github.com/foxi69/youtube-webos) is an app of its own and can be next to them.

**What is Stremio playing?** Stremio comes from the TV's store, so no script can be added to it. Instead HA-Brew reads the library of your Stremio account, where Stremio notes what you are watching. In the settings of HA-Brew (cog at the top of the panel) press **Connect Stremio** and confirm the code on Stremio's page; HA-Brew never sees your password. Every TV then gets `sensor.<tv>_stremio_playback` and `image.<tv>_stremio_picture`. Whether it plays comes from the TV itself: a Samsung needs HA-Brew Messages (see 3.5), an LG needs Home Assistant's *LG webOS TV* integration. The title appears a few seconds after the start, right after another film up to 3 minutes later. Several TVs with one account may play different films: each keeps its own from the start until the end.

**Position, pause, another time.** A TV with playback reporting or Stremio also gets `media_player.<tv>` with the title, the picture, the position and the length, so Home Assistant's media cards show a progress bar. In Nuvio and YouTube you can click it to go to another time, and pause or play. Stremio only shows its position, counted from what it writes to your account about every 3 minutes, and takes no commands. The entity does not turn the TV on or off.

### 3.5 Messages on the TV screen

Home Assistant can show a text on the TV, over whatever is on screen. HA-Brew brings its own small app for it, *HA-Brew Messages*, which runs in the background and shows messages in the TV's own notification banner.

1. You need a Samsung certificate with the **Partner** privilege level ([3.3](#33-create-a-signing-certificate)). Only this app needs it, the others can keep theirs.
2. In the panel under your TV: **Add an app → Messages on the screen**, choose the certificate, tick **Install right away**. The app opens for a moment and closes again; that starts the service.
3. Press the message icon next to the app to send a test message.

In automations:

```yaml
action: notify.ha_brew_samsung_tv   # notify.ha_brew_<tv>
data:
  title: Living room
  message: CO₂ is high, open a window
  data:
    duration: 15                    # seconds, 3 to 60, default 10
```

There is also the entity `notify.<tv>_messages` for `notify.send_message`. The action fails when the TV is off, so check first that the TV is on. While the TV is on but the app does not answer (the TV restarts it now and then), Home Assistant keeps trying for about 20 seconds. The app listens on port 8195 and accepts messages only with a token that HA-Brew writes into the package.

**Open an app when the TV turns on**: settings of the TV (cog next to it in the panel) → **Open when the TV turns on**, or the entity `select.<tv>_app_opened_at_power_on`. Turn on **Return to it when another app closes** (`switch.<tv>_return_to_power_on_app`) to see it also after leaving another app with the Back button. Handy for a launcher or a Home Assistant dashboard. The TV does it by itself; only for YouTube and for apps opened again from the background it needs Home Assistant running. If you have an automation for the same thing, turn it off once this works. The attributes `last_opened` and `last_detail` of the entity say how it went.

---

## 4. LG TV: step by step

### 4.1 Turn on Developer Mode on the TV

1. Create a free account at [webostv.developer.lge.com](https://webostv.developer.lge.com/).
2. On the TV install the **Developer Mode** app from the LG Content Store and open it.
3. Sign in with the LG developer account.
4. Switch **Dev Mode Status** on. The TV restarts.
5. Open the Developer Mode app again and switch **Key Server** on. Note the **passphrase** shown on screen (6 characters).

Root is not needed. Apps installed with Homebrew Channel keep working, and HA-Brew can take them over.

### 4.2 Add the TV to Home Assistant

1. **Settings → Devices & services → Add integration → HA-Brew → TV**.
2. Choose **LG (webOS)**, enter the TV's IP address → **Submit**.
3. Enter the **passphrase** from the TV → **Submit**.
4. You can switch **Key Server** off again.

### 4.3 Add and install apps

Same as Samsung, but without certificates: **HA-Brew → Catalog** (webOS Homebrew repository), or **Add from GitHub** with the pattern `\.ipk$`. Apps marked *needs root* do not work without root; the **Root** filter in the catalog hides them.

### 4.4 Developer Mode stays alive

Without renewal, LG Developer Mode expires and the TV deletes all apps you installed. HA-Brew renews the session once a day (even with the TV off) and shows:

- `sensor.<tv>_developer_mode_remaining`: hours left,
- `button.<tv>_extend_developer_mode`: renew now (also in the panel).

If renewal fails or less than 7 days are left, a repair appears in Settings. If you switch Developer Mode off and on, the TV gets a new key; Home Assistant asks for the new passphrase (step 4.1, point 5).

---

## 5. Everyday use

### The panel

**HA-Brew** in the sidebar (admins only):

- **On top** is what waits for you: updates for all TVs with one button, apps that are gone from a TV (**Install again**), a Developer Mode or a certificate that ends soon. Otherwise it says that everything is up to date.
- **TVs** next to each other: whether they are on, what is on the screen, a power button and your apps with a button to start them (▶). The power button needs local control on Samsung, and the LG webOS TV integration or a configured wake-up on LG.
- **Click an app** for the rest: **Playback** and **Search** from Home Assistant, a fixed **version** (a GitHub release or the package installed before), what is new, settings of the app, its source and certificate, installing again, and at the bottom **Stop managing** and **Uninstall from the TV**.
- **Add an app** and **Others on the TV** below the apps. An app installed some other way can be taken over with **Take over**.
- **The cog next to a TV**: local control and wake-up, messages on the screen and the app that opens at power-on, certificates (expiry, which apps use them), Developer Mode on LG.
- **Catalog**: Samsung: ~200 apps from the [Apps2Samsung catalog](https://github.com/Apps2Samsung/tizen-community-packages); LG: the [webOS Homebrew repository](https://repo.webosbrew.org). Search, categories, root filter, warnings (closed source, Partner certificate …). Downloads are checked against the catalog's SHA-256.
- **The cog at the top**: the Stremio account, adding a TV or an AV receiver, and hiding HA-Brew in the sidebar for everybody (needs a recent Home Assistant). You then open it with **Visit** on the page of your TV (**Settings → Devices & services → HA-Brew**) or with the cog on the dashboard card. To hide it only for yourself, edit the sidebar in Home Assistant.

### Dashboard card

Add a card to any dashboard and choose **HA-Brew: TV apps**. It shows the apps of one or all TVs, starts them with a tap and installs updates. No resource has to be added. In YAML:

```yaml
type: custom:ha-brew-card
title: TV            # optional
show_versions: true
show_updates: true
```

To show only one TV, choose it in the card's visual editor. The card also works for users who are not administrators.

### Searching on the TV

Type what you want to watch in Home Assistant, tap an app, and the TV opens it with the results, whatever is on its screen. It needs a Samsung TV with [local control](#local-control-of-a-samsung-tv-experimental).

```yaml
type: custom:ha-brew-search-card
title: What to watch      # optional
entity: media_player.tv   # optional
focus: true               # optional: opens the keyboard with the card, for pop-ups
icons:                    # optional
  Nuvio TV: mdi:filmstrip
```

| App | What it needs |
|---|---|
| YouTube for Tizen | click the app in the panel → **Search** → **Save and install** |
| Nuvio | **Playback and search** turned on and installed by HA-Brew 0.12.0b10 or newer |
| Internet (the browser of the TV) | nothing |

Stremio cannot be searched this way: it comes from the TV's store, so nothing can be added to it.

In automations:

```yaml
action: media_player.play_media
target:
  entity_id: media_player.tv
data:
  media_content_type: search
  media_content_id: Kolja
  extra:
    source: YouTube       # without it the app on the screen is searched
```

### A wide picture for a projector or another player

Some apps, for example Nuvio on a projector with Android TV, announce only a tall poster of the film. HA-Brew can find a wide one (16:9) for your dashboard; it does not manage apps on such a device.

1. **Settings → Devices & services → Add integration → HA-Brew → Projector or another player**.
2. Choose the media player that shows the title and picture of the film (usually the one from Google Cast) → **Submit**.
3. Use the new `image.<name>_picture` on your dashboard.

Pictures that are not tall (YouTube, Stremio) are passed on unchanged. The film is found in Cinemeta, the public database of Stremio, by its title and the year in the name of the file, or by its length. If nothing fits, the poster stays.

### Which sound arrives in an AV receiver

TVs and projectors often turn surround sound of their own apps into stereo, and the receiver hides it by adding the missing channels. HA-Brew shows what really arrives in a Denon or Marantz receiver.

1. **Settings → Devices & services → Add integration → HA-Brew → AV receiver Denon or Marantz**.
2. Enter the IP address of the receiver (it must be on) → **Submit**.

You get the sensors **Input signal** (`PCM 2.0`, `DTS-HD MA 7.1`, ...), **Sound mode** and **Active speakers**. **Sound mode** is also a list to choose from, with the modes the receiver offers for the signal that plays now. HA-Brew controls nothing else on the receiver.

The panel **HA-Brew** and the dashboard card **HA-Brew: sound mode** explain each mode and mark the one recommended for films:

```yaml
type: custom:ha-brew-sound-card
entity: select.my_receiver_sound_mode   # optional
show_others: true                       # explain the modes that are not offered now as well
```

### More LG repositories

*Settings → Devices & services → HA-Brew → Configure* (LG TV) → **Additional repositories**: the address of an `apps.json` in Homebrew Channel format, e.g. `https://raw.githubusercontent.com/NuvioMedia/NuvioTVWebOS/main/webosbrew/apps.json`. Its apps then appear in the catalog. Add only repositories you trust.

### Local control of a Samsung TV (experimental)

A Samsung TV tells what is on its screen, which input it shows and how picture and sound are set only to the cloud it belongs to. Home Assistant can take that place: the TV then reports changes to it at once, over your own network. Off by default.

**What it costs:** a TV can have only one owner, so it **disappears from the SmartThings app** (and from Home Assistant's SmartThings integration) until you give it back. Do not use it together with local control of Samstream on the same Home Assistant.

1. Turn the TV on. **Settings → Devices & services → HA-Brew → Configure** (Samsung TV) → **Local control** → **Check the TV**. This only asks the TV and changes nothing.
2. If the TV has an owner, remove it in the SmartThings app, or choose **Take the TV over** and confirm with **OK** on the remote.
3. **Pair the TV** → **Submit** → enter the PIN from the TV's screen. It connects within two minutes.

The media player of the TV then also turns the TV on and off, sets the volume and opens apps; keys of the remote go through `media_player.play_media` with the type `send_key` (for example `KEY_HOME`; `extra: {hold: 1}` holds it for a second) and text for the open keyboard with the type `send_text`. [Searching](#searching-on-the-tv) opens an app with the results. You also get *On screen*, *Power*, *Local control* (the connection) and lists for *Input*, *Picture mode*, *Sound mode* and *Sound output*. The TV must reach port 5684 (TCP) of Home Assistant; with Docker use host networking. If the IP address of Home Assistant changes, choose **Connect the TV again** in the same place.

**The TV is on, but *Local control* shows *Disconnected*:** the same place → **Connect the TV again**. No PIN is needed. The attribute `journal` of *Local control* then says what the TV knows about its cloud and how the connection ended.

To return to SmartThings: the same place → **Give the TV back** (with the TV on), then add it in the SmartThings app. Do this before you uninstall HA-Brew.

### Waking up the TV (and turning it off again)

A TV in standby does not answer, so by default an update only works while the TV is on. Under **Settings → Devices & services → HA-Brew → Configure** (Samsung: → **Wake-up and turn-off**) choose how HA-Brew wakes it before installing:

- **Wake-on-LAN**: enter the TV's MAC address.
  - Samsung: enable *Settings → General → Network → Expert Settings → Power On with Mobile*.
  - LG: enable *Settings → General → Devices → External Devices → TV On With Mobile → Turn on via Wi-Fi* (names vary by model; it also works over Ethernet).
- **Turn on an entity**: e.g. the TV's `media_player` from [SamsungTV Smart](https://github.com/ollo69/ha-samsungtv-smart), or a script that sends Wake-on-LAN.

**TV is ready when this entity is on** (optional): some TVs answer HA-Brew a moment before they are really usable. LG in particular is ready only once its LG webOS TV media player turns on (about 30 s). Pick that media player and HA-Brew waits for it after waking the TV. Empty = the media player chosen for turning off or waking.

**Turn the TV off after an update**: switch it on and pick an entity that can turn the TV off, e.g. the `media_player` of the LG webOS TV or SamsungTV Smart integration (empty = the wake-up entity). HA-Brew turns the TV off only if:

1. it had to turn the TV on itself (a TV you switched on stays on),
2. the TV then reports the new version, i.e. installed version = latest version (if an update fails, the TV stays on so you notice),
3. no other install follows within 30 seconds (several updates in a row run in one go).

It never turns the TV off after you launch an app with HA-Brew. Use the TV's real power entity: for LG the `media_player` of the **LG webOS TV** integration (e.g. `media_player.lg_webos_tv_…`), not a YouTube or Cast player; HA-Brew refuses players that cannot turn off.

### Automatic updates

Install updates when the TV is on but idle:

```yaml
alias: HA-Brew – auto update TV apps
triggers:
  - trigger: state
    entity_id: update.samsung_tv_nuvio_tv
    to: "on"
  - trigger: state
    entity_id: media_player.samsung_tv
    to: "idle"
conditions:
  - condition: state
    entity_id: update.samsung_tv_nuvio_tv
    state: "on"
  - condition: state
    entity_id: media_player.samsung_tv
    state: ["on", "idle"]
actions:
  - action: update.install
    target:
      entity_id: update.samsung_tv_nuvio_tv
mode: single
```

---

## 6. Problems

| Problem | What to do |
|---|---|
| The panel or a new option is missing after an update | Restart Home Assistant, then **Ctrl + F5** in the browser. In the mobile app: *Settings → Companion app → Debugging → Reset frontend cache*. |
| Samsung: *cannot connect* | TV on? Developer Mode on? Host PC IP = Home Assistant's IP? Restart the TV after changing it. |
| Samsung: the TV refuses an update (*author certificate*) | The app was installed with a different certificate. Upload that one, or use **Uninstall and install again** (deletes the app's data). |
| *does not report the new version* | The TV accepted the package but kept the old version. Try again; if it repeats, uninstall the app and install it again. |
| *needs its settings first* | Click the app in the panel and fill in its settings. |
| Samsung: nothing happens after the sign-in | The computer must reach Home Assistant at the address in the command. Port 4794 must be free (close Tizen Studio). |
| *HA-Brew Messages does not answer* | TV on? After a power cut the service may need a minute or two. If it still does not answer, launch the app from the panel (▶) or install it again. |
| LG: *authentication failed* | Developer Mode was reset. Switch Key Server on and enter the new passphrase when Home Assistant asks. |

**Reporting a problem:** *Settings → Devices & services → HA-Brew → ⋮ → Download diagnostics* (with the TV on). Addresses, keys, serial numbers and certificate details are removed. Attach the file to a [GitHub issue](https://github.com/Michailjovic/HA-Brew/issues).

---

## 7. How it works

**Samsung (Tizen):** HA-Brew checks GitHub or the catalog for new releases, re-signs the `.wgt` package with your certificate, pushes it to the TV over `sdb` (TCP 26101) and installs it in place, so app data and logins are kept. Certificates are stored in Home Assistant's private `.storage` folder. Samsung's public CA certificates are bundled in `drivers/tizen/ca/`.

**LG (webOS):** the Developer Mode SSH key is downloaded once from the TV's Key Server and decrypted with the passphrase. Packages (`.ipk`) are streamed over SSH (port 9922) and installed with the TV's own installer, the same way Homebrew Channel does it. No signing. The Developer Mode session is renewed at LG once a day.

### Roadmap

- [x] Samsung Tizen: sdb, package signing, update entities
- [x] App catalog and sidebar panel
- [x] Samsung certificates from Home Assistant (Samsung account)
- [x] LG webOS: SSH install, Developer Mode renewal, webOS Homebrew catalog
- [x] Playback reporting for YouTube (Samsung and LG), and for Nuvio with a picture of the film (Samsung and LG), the same for Stremio through your Stremio account, messages on the TV screen, an app at power-on (Samsung)
- [ ] Local control of Samsung TVs without the cloud (experimental since 0.12.0b1)
- [ ] Native `.tpk` packages
- [x] App settings, version choice, restoring lost apps, dashboard card
- [ ] Certificate renewal helper

### Credits

The signing logic follows Samsung's webIDE-common-tizentv (Apache-2.0), as used by
[TizenBrew Installer](https://github.com/reisxd/TizenBrewInstaller) and
[NuvioTVSmart-Installer](https://github.com/NuvioMedia/NuvioTVSmart-Installer).
Certificate creation builds on [tizen-cert-cli](https://github.com/gifflet/tizen-cert-cli) (MIT).
The app catalog format comes from [Apps2Samsung](https://github.com/Apps2Samsung/tizen-community-packages).
Reading playing or paused from the video decoder of a Samsung TV was found by Blacksuite for
[Samstream](https://github.com/Mrslimon/samstream) (Apache-2.0).
Local control of a Samsung TV uses its library aiosamstream by Islam Ahmady, installed separately.
How to turn the SmartThings service of a TV back on was found by Bzounourz for [LocalThings](https://github.com/mbillow/localthings).
LG support builds on the [webOS Homebrew Project](https://www.webosbrew.org) and
[Webos-renew-dev](https://github.com/SR-Lut3t1um/Webos-renew-dev).

### License

GPL-3.0-only. See [LICENSE](LICENSE).
