# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [0.12.0b15] - 2027-01-02

### Changed
- **Switch to this one** no longer installs the new app over the old one. The old one is uninstalled from the TV first, as soon as the new package is ready, and the new one is installed clean. You sign in and set the app up again; entities, playback reports and other settings in Home Assistant stay.
- The descriptions of both *YouTube AdFree* say that LG's own YouTube has to be uninstalled first.

## [0.12.0b14] - 2027-01-02

### Added
- **Three YouTube apps in the LG catalog**, each with a description of what it can do and how it differs: *YouTube AdFree* by webosbrew, the one by NicholasBly (TVs from 2022 on) and *YouTube Foxtended*. They are there for everybody, no additional repository has to be set up.
- **Switch to this one:** an app the TV can hold only once, such as *YouTube AdFree*, moves to another source from the catalog with one click, and back. Entities, playback reports and other settings in Home Assistant stay. Before, the app had to be removed from HA-Brew and added again.
- **When an app was last updated** in the LG catalog (and for Jellyfin, TizenTube and a few more on Samsung), and sorting by it.

### Changed
- The catalog and its warnings call LG systems the way LG sells them: *webOS 22* instead of *webOS 7.0*.

## [0.12.0b13] - 2027-01-02

### Added
- **What YouTube plays on LG TVs**, too: turn on **Playback** in the settings of the app and install it again. For *YouTube AdFree*, both the one by webosbrew and the one by NicholasBly, and *YouTube Foxtended*. Same as on Samsung: playing, paused, ended, title, picture, position, pausing and moving to another time. Tried with the three real apps in a browser on a computer, **not on a TV yet**.
- Pictures of YouTube videos are wide (16:9) and large, without black bars.

### Changed
- YouTube on a Samsung M70 (Tizen 9): playback reports, the end of a video and leaving the app confirmed on the TV.

## [0.12.0b12] - 2027-01-02

### Changed
- **New panel.** What waits for you is at one place on top, for all TVs at once: updates, apps that are gone from a TV, a Developer Mode or a certificate that ends soon. TVs are next to each other and say whether they are on and what is on the screen. An app is one line; everything else about it is on its own page after a click.
- Turning on *Playback* or *Search* of an app offers **Save and install**, so that the new installation is not forgotten.
- HA-Brew Messages is not among the apps any more, unless it needs something. Messages and the app that opens at power-on are in the settings of the TV, together with local control, wake-up, certificates and Developer Mode. The tab *Certificates* is gone.
- The Stremio account is in the settings of HA-Brew (cog at the top).
- A TV that is off is no longer a warning.
- A new app is offered with the certificate the other apps of the TV use.

### Added
- A power button for every TV that HA-Brew or Home Assistant can turn on and off.
- Pages of the panel have addresses, so Back in the browser and on the phone works.

## [0.12.0b11] - 2027-01-02

### Added
- **What YouTube plays (Samsung, *YouTube for Tizen*):** turn on **Report playback to Home Assistant** in the settings of the app and install it again. You get the same as for Nuvio: whether it plays, is paused or has ended (within about a second), the title and the channel, the picture, the last use of the remote, and in the player of the TV the position, with pausing and moving to another time. A video that stops loading counts as paused after 20 seconds, previews in the menus do not count. Tried with the real app in a browser on a computer, not on a TV yet.
- **HA-Brew can be hidden in the sidebar**, for everybody: the cog at the top of the panel. Home Assistant remembers it. Needs a version of Home Assistant that can do this; older ones say so.
- Ways to the panel without the sidebar: **Visit** on the page of the TV, a cog on the dashboard card *HA-Brew: TV apps* (administrators only), and **Learn more** on the repairs about certificates and Developer Mode.

### Changed
- Confirmed on a Samsung M70 (Tizen 9): searching in YouTube for Tizen, Nuvio and the browser of the TV.

### Removed
- Stremio from the search. It only opened and nothing was searched; going through its menu with keys would break with any change of the app. Starting it and reporting what it plays stay.

### Fixed
- The option *Search from Home Assistant* of YouTube for Tizen was called *Search apps…* in the panel.

## [0.12.0b10] - 2026-12-30

### Added
- **Searching on a Samsung TV with local control:** type a text in Home Assistant, choose an app, and it opens with the results, from whatever is on the screen. New dashboard card **HA-Brew: search on the TV** (`custom:ha-brew-search-card`), and for automations `media_player.play_media` with the type `search` and `extra: {source: Nuvio TV}`.
  - *YouTube for Tizen*: turn on **Search from Home Assistant** in the settings of the app (new, off by default) and install it again. Text typed with `send_text` while YouTube is on the screen is then searched as well.
  - *Nuvio* with playback reporting: install it again.
  - The browser of the TV. **Not tried on a real TV yet.**
  - *Stremio* comes from the TV's store and cannot be told what to search: it opens, and the text is typed as soon as its search field is opened with the remote.
- Tried with the real packages of YouTube and Nuvio in a browser on a computer, not on a TV yet.

### Changed
- Nuvio with playback reporting keeps a request to Home Assistant open the whole time it is on the screen, not only while a film plays.

## [0.12.0b9] - 2026-12-30

### Fixed
- Local control: **typing on a card was very slow.** The card sends the whole text after every letter and a Samsung M70 needs over a second for each, so they queued up. Of the texts that come while the TV is busy only the newest is sent now, and the TV is not asked before each of them whether its keyboard is open, which took half of that time.
- `KEY_ENTER` right after the text could overtake it.
- Typing while the keyboard of the TV is closed gives one error, not one for each letter.

## [0.12.0b8] - 2026-12-30

### Added
- Local control: **typing text**: `media_player.play_media` with the type `send_text` replaces what is in the text field whose keyboard is open on the TV, with diacritics. `KEY_ENTER` within a minute after it closes the keyboard. That is what the keyboard of [Universal Remote Card](https://github.com/Nerwyn/universal-remote-card) sends for the platform *Samsung TV*. How the TV takes the text was found out on a Samsung M70 (Tizen 9). Apps with a keyboard of their own, such as YouTube, do not take it.

### Removed
- The WebSocket command `habrew/local/try` from 0.12.0b7.

## [0.12.0b7] - 2026-12-30

### Added
- Local control: a key can be held: `media_player.play_media` with the type `send_key` and `extra: {hold: 1}` (seconds, 10 at most). Not tried on a real TV by HA-Brew yet.
- Only for the beta: the WebSocket command `habrew/local/try` (administrators only) reads and writes the resources of the TV, to find out how it takes typed text. It will be removed before 1.0.0.

### Changed
- Confirmed on a Samsung M70 (Tizen 9): keys work, and apps open over local control in 0.2 to 3 seconds instead of 5 to 6.

## [0.12.0b6] - 2026-12-30

### Fixed
- Local control: **keys and opening apps did nothing on a Samsung M70**, although the TV answered as if they had worked. They now go where and how [LocalThings](https://github.com/mbillow/localthings) sends them. Not tried on a real TV by HA-Brew yet.
- An app the TV refuses to open is started over Developer Mode at once, not after 5 seconds. A refused key is an error of the action instead of silence.
- A changed picture mode, sound mode or sound output shows within a second or two. The TV does not report it, so it took up to 20 seconds.

### Changed
- `KEY_ENTER` is sent as `KEY_OK`, because some TVs ignore the former.
- Turning off waits up to 75 seconds for a TV that lost its connection, for example right after a restart of Home Assistant.
- Turning on and off from the media player is confirmed on a Samsung M70 (Tizen 9): both go over local control and take 2 to 3 seconds. Turning on after a whole night is not tried yet.

## [0.12.0b5] - 2026-12-30

### Added
- Local control: **the media player of the TV now controls the TV itself**: turning it on and off, volume, mute, and opening apps (*source*: the managed apps, Stremio and the inputs the TV names). It keeps showing what Nuvio or Stremio plays. Not tried on a real TV by HA-Brew yet, above all turning on and the keys.
  - Turning on goes over the connection the TV keeps in standby; when that is not enough, by Wake-on-LAN.
  - An app the TV does not show within 5 seconds is started over Developer Mode instead.
  - Keys of the remote: action `media_player.play_media` with the type `send_key`, for example `KEY_HOME` or `KEY_DOWN+KEY_ENTER`.
  - The attribute `journal` of *Local control* says which way turned the TV on or off.
- Local control: `sensor.<tv>_active_app` knows every managed app on screen, not only those that report playback.

## [0.12.0b4] - 2026-12-30

### Fixed
- Local control: a TV unplugged from the mains while it was on stayed *on* in Home Assistant, because it cannot say goodbye. After two checks without any answer (up to 30 seconds) it now counts as off.
- *Power* and *On screen* show *off* instead of *unavailable* while a TV that is off is not connected.
- A TV with its REST API turned off was never asked for its state over local control.
- When the library could not be installed (no internet right after an update of Home Assistant), reloading HA-Brew did not help, only a restart did.

### Changed
- *Input*, *Picture mode*, *Sound mode* and *Sound output* appear once the TV names its choices. A Smart Monitor M70 names no inputs, so its *Input* can be deleted.
- The fix from 0.12.0b3 is confirmed on a Samsung M70 (Tizen 9): the connection holds, also through standby.

## [0.12.0b3] - 2026-12-30

### Fixed
- Local control: a Samsung TV whose own SmartThings service is turned off hung up 13 seconds after pairing and then forgot Home Assistant. When the TV reports that state, HA-Brew now turns the service on. The state and the command come from [LocalThings issue 1186](https://github.com/mbillow/localthings/issues/1186). Not tried on a real TV by HA-Brew yet.
- A TV that dropped its owner is recognised by *Connect the TV again* and can be paired again at once. Before, it had to be given back first.
- After pairing a TV again, its entities use the new connection.

## [0.12.0b2] - 2026-12-30

### Added
- Local control of a Samsung TV: **Connect the TV again** (*Configure* → *Local control*), without a PIN, for a paired TV that hung up and stays away. A Samsung M70 (Tizen 9) did that 13 seconds after pairing. Whether this keeps it connected is not known yet. It also helps after the IP address of Home Assistant changes.
- The attribute `journal` of *Local control* then also holds what the TV says about its cloud (no tokens, addresses or ids).

### Fixed
- Pairing reported success as soon as the TV connected, even if it hung up right after. It now waits whether the connection lasts and says so if it does not.
- The browser log showed an error when the HA-Brew panel was loaded twice.

## [0.12.0b1] - 2026-12-30

### Added
- **Local control of a Samsung TV, experimental and off by default:** *Settings → Devices & services → HA-Brew → Configure* (Samsung TV) → *Local control*. Home Assistant takes the place of SmartThings: the TV itself keeps a connection to Home Assistant and reports changes at once, without the cloud.
  - *Check the TV* only asks whether the TV offers it and whether it has an owner. It changes nothing.
  - *Pair the TV* asks for a PIN from its screen. **The TV then disappears from the SmartThings app** until you give it back in the same place.
  - New entities: *On screen* (the app or input the TV really shows), *Power*, *Local control* (the connection, with a journal), and lists for *Input*, *Picture mode*, *Sound mode* and *Sound output*. The entities there were so far do not change.
  - In standby Home Assistant asks the TV nothing.
  - The TV connects to port 5684 (TCP) of Home Assistant. The library [aiosamstream](https://github.com/Mrslimon/samstream) (Apache-2.0) by Islam Ahmady is installed only when you open local control. Not tried on a real TV by HA-Brew yet.

### Changed
- *Configure* of a Samsung TV first asks what you want to set: *Wake-up and turn-off* or *Local control*.

## [0.11.0] - 2026-12-30

The same code as 0.11.0b17, only the measuring address `/debug` of *HA-Brew Messages* is gone. Tried on a Samsung M70 (Tizen 9), an LG G5 and a Marantz CINEMA 60. Details of every step are in the beta versions below.

**After updating from 0.10:** install Nuvio again on every TV where it reports playback (the round arrow next to the app). If you had a beta: update *HA-Brew Messages* on the TV (1.2.7).

### Added
- **Messages on the TV screen** (Samsung): warnings, tariff changes or reminders from Home Assistant over whatever is on. Needs the app *HA-Brew Messages*, which comes with HA-Brew, and a certificate with the Partner privilege level.
- **Open an app when the TV turns on, and return to it when another app closes** (Samsung, with HA-Brew Messages), for example a launcher or a Home Assistant dashboard instead of Samsung's home screen.
- **A media player for every TV**: what Nuvio or Stremio plays, with a wide picture, position and length. In Nuvio also pause, play and going to another time from Home Assistant.
- **Nuvio on LG** reports playback like on Samsung.
- **Stremio** on both TVs: what plays, taken from your Stremio account (*Connect Stremio* in the panel).
- **A wide picture for a projector or another player** that announces only a tall poster.
- **AV receiver Denon or Marantz**: which sound really arrives, how many speakers play, and choosing the sound mode, with explanations in the panel and as a dashboard card.

### Fixed
- Samsung: opening an app that was already running in the background showed an error, although it opened.
- `sensor.<tv>_active_app` showed *Other app* instead of *Off* on newer TVs in standby.
- The dashboard card *HA-Brew: TV apps* without a chosen TV listed an AV receiver and a projector as TVs without apps.
- A rejected signature: the message now also mentions a certificate created only recently.

Not tried yet: Stremio with one account on two TVs at the same time.

## [0.11.0b17] - 2026-12-30

Samsung: after updating HA-Brew, update the app *HA-Brew Messages* on the TV as well (1.2.6).

### Fixed
- *Return to it when another app closes* did nothing after Nuvio that was opened and left within a few seconds after the TV was turned on. HA-Brew Messages was still opening the chosen app then and did not notice Nuvio; now Nuvio's own report is used.
- Samsung: opening an app that was already running in the background showed the error *The TV could not start the app: ... resumed*, although the TV brought it back on screen.
- *Return to it when another app closes* works also after an app opened from Home Assistant that was still running in the background.
- The dashboard card *HA-Brew: TV apps* without a chosen TV listed an AV receiver and a projector as TVs without apps.

## [0.11.0b16] - 2026-12-27

Samsung: after updating HA-Brew, update the app *HA-Brew Messages* on the TV as well (1.2.5).

### Fixed
- *Return to it when another app closes* did nothing after an app that was opened again from the background, for example Nuvio that stayed open while the TV was off. The TV does not say that such an app came back on screen, so Home Assistant passes it on: at once for apps that report playback (Nuvio), for Stremio as soon as a film plays.

## [0.11.0b15] - 2026-12-27

### Added
- **Sound modes with explanations**: the HA-Brew panel shows every mode the AV receiver offers for the sound that plays now, says what it does and marks the one recommended for films. Tap a mode to choose it. Below are the other modes, explained as well.
- The same as a **dashboard card**, *HA-Brew: sound mode* (`custom:ha-brew-sound-card`).

### Fixed
- With Dolby Atmos the sound mode could not be chosen and the list showed none as selected: the Marantz CINEMA 60 calls the same mode *Dolby Atmos* and *Dolby Atmos/DSurr*.

## [0.11.0b14] - 2026-12-27

### Added
- **Choose the sound mode of the AV receiver** in Home Assistant: `select.<receiver>_sound_mode`. It offers the modes the receiver has for the signal that plays now, for example *Dolby Audio - DD + DSurr* or *DTS Neural:X*. HA-Brew goes to the chosen mode step by step, so with a longer list you may hear the modes in between for a moment. It still does not touch the power, the volume or the input.

### Fixed
- *Input signal* of the AV receiver showed `PCM ZERO` for silence; now it says *No signal*. After a change it no longer shows the format without channels for a second.

## [0.11.0b13] - 2026-12-27

### Added
- **Which sound really arrives in an AV receiver** (Denon, Marantz): *Settings → Devices & services → Add integration → HA-Brew → AV receiver Denon or Marantz* and enter its IP address. Three diagnostic sensors:
  - *Input signal*, for example `PCM 2.0` or `DTS-HD MA 7.1`, with the channels, the sampling rate and the digital input as attributes,
  - *Sound mode*, for example `DTS Neural:X`,
  - *Active speakers*. More speakers than channels in the signal means that the receiver adds the rest.

  The receiver reports changes by itself. HA-Brew only reads and never changes the volume, the input or the sound mode. Receivers that do not report their channels show only the format.

## [0.11.0b12] - 2026-12-27

### Added
- **A wide picture for a projector or another player**: *Settings → Devices & services → Add integration → HA-Brew → Projector or another player* and choose its media player, for example the one from Google Cast. Nuvio for Android TV announces only a tall poster; HA-Brew finds the wide picture (16:9) of the same film and shows it in `image.<name>_picture`. Pictures that are not tall (YouTube, Stremio) are passed on unchanged. While nothing plays, the entity is *unknown*.
  - Films of the same name are told apart by the year in the name of the file, otherwise by their length. When nothing fits, the poster stays. Not tried on a real projector yet.

### Changed
- Adding HA-Brew asks first whether you add a TV or a projector. For a TV the next step is the same as before.

## [0.11.0b11] - 2026-12-27

Install Nuvio again on every TV where it reports playback (the round arrow next to the app), so that it gets the new script. Without it there is no position and no control.

### Added
- **A media player for every TV** with playback reporting or Stremio, for example `media_player.samsung_tv`: title, episode, wide picture, **position and length**. Home Assistant's media cards show the progress bar by themselves.
- **Go to another time from Home Assistant, pause and play** in Nuvio (Samsung and LG): click the progress bar or use `media_player.media_seek`, `media_pause` and `media_play`. While something plays, the script in Nuvio keeps a request to Home Assistant open and gets the command at once. Not tried on a real TV yet.
- Stremio shows its position too. It comes from your account: Stremio writes it after the start, at a pause and every 3 minutes, Home Assistant counts in between. After a jump with the remote it can be wrong until the next writing. Stremio does not take commands.

The sensors and pictures stay as they are.

## [0.11.0b10] - 2026-12-27

### Fixed
- **Stremio on two TVs with one account:** when a film was left on one TV, the other one, still playing, showed that film for up to 3 minutes. A TV now keeps its film from the start of playing until it ends; pausing does not end it. A phone or computer with the same account does not change it either.
- After leaving a film for Stremio's menu the sensor changes to *idle* after 8 seconds instead of 20.

Tried on a Samsung M70 (Tizen 9) and an LG G5: playing and what plays are recognized on both. On the LG, Nuvio reports playback as well.

## [0.11.0b9] - 2026-12-27

Samsung: after updating HA-Brew, update the app *HA-Brew Messages* on the TV as well (1.2.4).

### Added
- **What Stremio plays, with its picture** (Samsung and LG), also for the official app from the TV's store. In the panel, below your TVs, press *Connect Stremio* and confirm the code on Stremio's page. HA-Brew never sees your password. You get `sensor.<tv>_stremio_playback` (off / idle / playing / paused, with title, year or episode) and `image.<tv>_stremio_picture`.
  - The state comes from the TV: Samsung needs HA-Brew Messages, LG needs Home Assistant's *LG webOS TV* integration. Not tried on a real LG TV yet.
  - The film comes from the library of your account on Stremio's servers, read only while Stremio is open on a TV. It usually appears a few seconds after the start; right after another film it can take up to 3 minutes, because Stremio does not write more often.
  - Two TVs may play different films with one account: each takes the film that was written after playing started there. A phone or computer with the same account can still confuse it for a while.

### Fixed
- *Return to it when another app closes* did nothing after leaving an app that was opened within seconds after the chosen one, for example Stremio right after Haven.

## [0.11.0b8] - 2026-12-27

Install Nuvio again on TVs where it reports playback (the round arrow next to the app), so that it gets the new script.

### Added
- **Nuvio on LG reports playback** like on Samsung: pencil icon next to Nuvio → *Report playback to Home Assistant*, save, install Nuvio again. You get `sensor.<tv>_nuvio_tv_playback` and `sensor.<tv>_nuvio_tv_last_remote_use`. Not tried on a real LG TV yet.
- **Picture of what is playing**, 16:9 (1920 × 1080 for most films), for both TVs: the new entity `image.<tv>_nuvio_tv_picture`, and the attributes `backdrop`, `poster` and `imdb_id` of the playback sensor. The film is recognized by the poster Nuvio shows, otherwise by its title and year in Cinemeta, the public database of Stremio. No account or key is needed. Without a wide picture the poster is used.

## [0.11.0b7] - 2026-12-26

Samsung: after updating HA-Brew, update the app *HA-Brew Messages* on the TV as well (1.2.3).

### Fixed
- *Return to it when another app closes* after leaving YouTube, third try. The TV refuses to tell its own apps whether YouTube is open (error 401), but it tells other devices. Home Assistant now asks every 2 seconds while the TV is on and passes the answer on. For other apps the TV still does it alone.

## [0.11.0b6] - 2026-12-26

Samsung: after updating HA-Brew, update the app *HA-Brew Messages* on the TV as well (1.2.2).

### Fixed
- *Return to it when another app closes* still did nothing after leaving YouTube. On the M70 the TV's YouTube service does not answer HA-Brew Messages on the TV's internal address; it is now asked on the TV's network address too.
- An update of *HA-Brew Messages* did not say what changed. Its release notes are now shown in the update and in the panel (click the available version).

## [0.11.0b5] - 2026-12-26

Samsung: after updating HA-Brew, update the app *HA-Brew Messages* on the TV as well (1.2.1).

### Fixed
- *Return to it when another app closes* did nothing after leaving YouTube (seen on an M70, Tizen 9). Samsung's YouTube player stays in the TV's list of running apps after it is closed; HA-Brew Messages now asks the TV's own YouTube service (DIAL). Leaving Nuvio and Stremio already worked.
- Parts of the TV's system could be taken for an app.
- The activity of the video decoder was read wrongly, so *nothing opens while something plays* did not work either. `http://<TV address>:8195/health` now says playing, paused or none for TVs where the decoder is known. The names and rates of the decoders come from [Samstream](https://github.com/Mrslimon/samstream) (Apache-2.0), found by Blacksuite.

## [0.11.0b4] - 2026-12-26

Samsung: after updating HA-Brew, update the app *HA-Brew Messages* on the TV as well (1.2.0).

### Added
- **Return to the app chosen for power-on when another app closes** (Samsung, off by default): checkbox under *Open when the TV turns on* or the new entity `switch.<tv>_return_to_power_on_app`. After leaving YouTube or Stremio with the Back button the TV shows, for example, your launcher instead of Samsung's home screen. The Home button still leads to the home screen. The TV does not say which app is on screen, only which ones run; HA-Brew Messages takes the one that started last. Not tried on a real TV yet.
- Beta only: `http://<TV address>:8195/debug` shows the running apps and the activity of the video decoder. It will be used to find out whether playing and paused can be recognized in every app.

### Fixed
- The app chosen for power-on was forgotten when the TV restarted completely (power cut, power button held for a few seconds), so nothing opened until Home Assistant sent the choice again. In short standby it worked.

## [0.11.0b3] - 2026-12-26

Samsung: after updating HA-Brew, update the app *HA-Brew Messages* on the TV as well (1.1.0).

### Added
- **Open an app when the TV turns on** (Samsung, needs HA-Brew Messages). Choose it in the panel (pencil icon next to HA-Brew Messages → *Open when the TV turns on*) or with the new entity `select.<tv>_app_opened_at_power_on`. The TV opens the app by itself, without Home Assistant and the network, so it can be faster than an automation. It tries again when the TV is not ready yet, and it does nothing when it is not sure that the TV has just been turned on; the TV also restarts the service while somebody watches. The attributes of the entity and the diagnostics say what happened last time. Not tried on a real TV yet.

### Fixed
- Messages: the TV sometimes stops HA-Brew Messages to free memory and starts it again a little later. A message sent in between got lost; Home Assistant now keeps trying for about 20 seconds while the TV is on. A message is never shown twice.
- `sensor.<tv>_active_app` showed *Other app* instead of *Off* on newer TVs in standby, which still answer then.
- A rejected signature: the message now also mentions a certificate created only recently, which a TV with a wrong clock considers not valid yet.

## [0.11.0b2] - 2026-12-25

0.11.0b1 was not released: Home Assistant's check of the integration (hassfest) refused the way the action was registered.

### Added
- **Messages on the TV screen** (Samsung). Home Assistant can show a text on the TV, over whatever is on screen: a warning before the TV turns itself off, a change of the electricity tariff, a reminder to open a window. In the panel press *Messages on the TV screen* and install the app *HA-Brew Messages*, a small app that comes with HA-Brew and runs in the background. It needs a Samsung certificate with the Partner privilege level. You then get:
  - the action `notify.ha_brew_<tv>` with `title`, `message` and `data: {duration: 15}` (3 to 60 seconds, 10 by default), also for integrations that forward notifications and accept only such an action,
  - the entity `notify.<tv>_messages` for `notify.send_message`,
  - a button in the panel that sends a test message.

  Not tried on a real TV yet, that is what this beta is for. The banner is drawn by the TV itself; HA-Brew sets only the text and the duration.

## [0.10.1] - 2026-12-25

### Fixed
- Samsung: uninstalling failed on some TVs (seen on an M70, Tizen 9) with `uninstall failed[132]`, also as part of *Uninstall and install again*. The TV expects the package id there, others the app id; HA-Brew now tries both.
- Samsung: *The TV is not reachable* although it is on. The TV sometimes drops a new connection; HA-Brew now tries three times.

## [0.10.0] - 2026-12-25

The same code as 0.10.0b2, tested on a Samsung M70 (Tizen 9) with Nuvio 1.8.2. If you installed Nuvio with 0.10.0b1, install it again.

### Added
- **Playback reporting for Nuvio on Samsung** (off by default; pencil icon → *Report playback to Home Assistant*, then install Nuvio again). A Samsung TV does not tell whether an app is playing, so HA-Brew adds a small script to the package. It reports to Home Assistant over the local network:
  - `sensor.<tv>_nuvio_tv_playback`: off, idle, playing or paused, with the title and episode as attributes. The attribute `closed_by` says how the end was noticed.
  - `sensor.<tv>_nuvio_tv_last_remote_use`: when the remote was last used in Nuvio (not which key).
- GitHub Actions: workflow *Release* checks and tests the version on `main` and creates its tag and release.

### Fixed
- `sensor.<tv>_active_app` never showed the app on newer TVs (seen on Tizen 9), which report every app as not visible. An app that reports playback now counts as on screen; other apps still show as *Other app* there.
- Deprecation warning about `DeviceInfo` in Home Assistant 2026.12.

## [0.10.0b2] - 2026-12-25

Install Nuvio again after updating HA-Brew: the script inside the app has changed.

### Added
- Playback sensor: attribute `closed_by` says how the end was noticed (`exit`, `hidden`, `pagehide`, `not_running`, `timeout`).

### Fixed
- Closing Nuvio was noticed only after 75 seconds. The app ends itself right after announcing it, so a report sent in the background got lost. The script now reacts to Nuvio's own exit event and waits for Home Assistant to confirm. If that does not get through either, HA-Brew notices within about 15 seconds that the TV no longer runs the app. The 75 seconds remain as the last resort.
- The key press that closes the app now counts as the last remote use.
- `sensor.<tv>_active_app` never showed the app on newer TVs (seen on Tizen 9), which report every app as not visible. An app that reports playback now counts as on screen.
- Deprecation warning about `DeviceInfo` in Home Assistant 2026.12.

## [0.10.0b1] - 2026-12-25

### Added
- **Playback reporting for Nuvio on Samsung** (off by default; pencil icon → *Report playback to Home Assistant*, then install Nuvio again). A Samsung TV does not tell whether an app is playing, so HA-Brew adds a small script to the package. It reports to Home Assistant over the local network:
  - `sensor.<tv>_nuvio_tv_playback`: off, idle, playing or paused, with the title and episode as attributes,
  - `sensor.<tv>_nuvio_tv_last_remote_use`: when the remote was last used in Nuvio (not which key).

  After a restart of Home Assistant the playback sensor is *unknown* until Nuvio reports again (at most 75 seconds).
- GitHub Actions: workflow *Release* checks and tests the version on `main` and creates its tag and release.

## [0.9.1] - 2026-12-24

No changes in the integration itself.

### Fixed
- GitHub Actions: all tests failed during setup because a newer `habluetooth` was installed than the tested Home Assistant version works with. The test libraries now have fixed versions.

## [0.9.0] - 2026-12-24

### Added
- **App settings**: catalog apps that need a server address, API key or token (Haven, Immich TV, UniFi Cameras, Settle …) show a form. HA-Brew writes the values into the package before signing it, for every update again. They are stored in Home Assistant only and removed from diagnostics.
- **Edit a managed app** (pencil icon): name, certificate, GitHub repository, file pattern, pre-releases, app settings, version.
- **Stay on or go back to a version**: any of the last GitHub releases, or the previously installed package, which HA-Brew now keeps.
- **Restore missing apps**: when apps that were on the TV are gone (LG Developer Mode expired, TV reset), one button installs them again. **Update all** installs all updates of a TV.
- **Dashboard card** `custom:ha-brew-card`: launch apps, see and install updates. Loaded by the integration, no dashboard resource needed; works for users who are not administrators.
- LG: **additional repositories** (Homebrew Channel format) under *Configure*.
- Repair notice 30 days before a certificate in use expires.
- Catalog: sort by newest or most downloaded, screenshots, *new* label, categories and minimum webOS version for LG apps, warning when an app asks for a Partner certificate and yours is Public.
- Release notes in the panel (click the available version).
- GitHub downloads are checked against the SHA-256 GitHub publishes.

### Changed
- An update of an app whose required settings are not filled in is refused, so it cannot wipe values another tool wrote into the installed copy.
- Adding, editing or removing an app while another one is being installed waits for that install to finish.

### Fixed
- An install the TV accepted without changing the version was shown as up to date (and the TV turned off). HA-Brew now compares the version inside the package with what the TV reports and shows an error.
- The TV was not turned off again after uninstalling a managed app.
- 19 Samsung catalog files were hidden because they shared a key with another variant (e.g. Jellyfin 10.11 and 12, YouTube for Tizen 5.0 and 5.5). Apps you already manage keep their variant.
- Jellyfin builds never offered an update: they all report version 0.1.0. The version of the web client is used now.
- A GitHub timeout made all entities of the TV unavailable.
- A failing catalog no longer blocks the panel; the last copy is used.
- A stable release hidden behind many pre-releases was not found.
- Panel: empty LG catalog after choosing a Samsung category; the first click after typing in the search was lost; a form took over values from the form opened before; the certificate was lost when choosing another TV; stuck progress after a failed install; sections closing by themselves; 1.9.0 shown as newer than 1.10.0; missing labels.

## [0.6.1] - 2026-12-12

### Changed
- Turning the TV off after an update now waits until the TV reports the new version (installed = latest). A failed or unconfirmed update leaves the TV on. Delay after the last install shortened to 30 s.

### Fixed
- The wake-up options refuse a media player that cannot turn off (e.g. a YouTube or Cast session player); it was accepted before and turning off silently failed.

## [0.6.0] - 2026-12-10

### Added
- Option *Turn the TV off after an update*: when HA-Brew had to wake the TV for an install or uninstall, it turns it off again through a chosen entity (e.g. the LG webOS TV or SamsungTV Smart media player) 60 seconds after the last job. Never after launching an app, never if the TV was already on.
- Option *TV is ready when this entity is on*: after waking, wait until e.g. the LG webOS TV media player is on (and the TV answers) before installing. Defaults to the media player used for turning off / waking.
- Wake-up options: hints where to enable Wake-on-LAN on Samsung and LG.

## [0.5.0] - 2026-11-20

### Added
- Launch button per app (`button.<tv>_launch_<app>`), usable in automations; wakes the TV first if configured.
- Samsung: `sensor.<tv>_active_app` shows which HA-Brew app is on screen (or *Other app* / *Off*), with the running apps as an attribute. Polled every 15 s through the TV's local REST API (port 8001/8002), no pairing needed.

## [0.4.2] - 2026-11-20

### Fixed
- hassfest: no URL inside translation strings (Samsung account link moved to a placeholder).

## [0.4.1] - 2026-11-20

### Added
- Catalog filter by root: all apps, only apps that work without root, or only root apps (Samsung and LG).

### Fixed
- hassfest: translation keys of the certificate privilege selector must be lowercase (`public`, `partner`); Samsung still receives `Public` / `Partner`.

## [0.4.0] - 2026-11-20

### Added
- **Create Samsung certificates in Home Assistant** (*Add certificate → Create a new certificate (Samsung account)*), without Tizen Studio, Apps2Samsung or TizenBrew:
  - Home Assistant creates the keys and CSRs, has Samsung issue an author and a distributor certificate (Public or Partner) for every Samsung TV in HA-Brew plus optional extra DUIDs, and stores them like an uploaded `.p12` pair.
  - Samsung only returns the sign-in to `http://localhost:4794` on the computer with the browser. The dialog shows a one-line command (Windows PowerShell, or `curl | python3` on macOS/Linux) that downloads a small helper from Home Assistant, opens the Samsung sign-in, catches the result once and forwards it. One-time link, valid 15 minutes. Nothing is installed.
  - Later certificates reuse the same author key.
  - Clear messages for an account without e-mail, rate limiting and a rejected sign-in.
- Samsung's public VD CA certificates are bundled (`drivers/tizen/ca/`, from tizen-cert-cli, MIT).
- Installation guide: section on creating a certificate, new troubleshooting rows.

### Changed
- The certificate name is optional (defaults to the certificate type or the account e-mail).
- Diagnostics also redact DUID lists of certificates.

## [0.3.1] - 2026-11-19

### Added
- **Uninstall from the TV**: removing an app in the panel now offers *Only stop managing* or *Uninstall from TV*; unmanaged sideloaded apps get an uninstall button too. HA-Brew checks afterwards that the app is really gone (some Samsung TVs from 2021 on ignore the command; the message then says to remove it on the TV).
- After *Author certificate not match* the panel offers **Uninstall and install again** (the app loses its data).
- **Diagnostics** (*Download diagnostics*): TV model, system version, apps, releases, last errors and a live read-out from the TV; IP/MAC, DUID, serial number, keys, passphrase and certificate details are redacted.
- Step-by-step installation guide in English and Czech (`docs/installation.md`, `docs/installation.cs.md`).
- WebSocket command `habrew/app/uninstall` (with `reinstall`).

### Fixed
- Packages that need a newer Tizen than the TV runs are refused before uploading, with a clear message.
- An app no longer shows an endless update when the catalog describes a release with another version string than the one the TV reports after installing it.

## [0.3.0] - 2026-11-19

### Added
- **LG webOS TVs** (Developer Mode, no root needed).
  - Setup: choose *LG*, then type the passphrase the Developer Mode app shows while **Key Server** is on. Home Assistant downloads the SSH key once and keeps it.
  - Packages (`.ipk`) are streamed to the TV over SSH (port 9922) and installed with the TV's app installer. No signing and no certificates.
  - **Developer Mode session**: HA-Brew restarts the 1000-hour session at LG once a day (also while the TV is off). Sensor *Developer Mode remaining* (hours), button *Extend Developer Mode*, and a repair issue when the session cannot be extended or less than 7 days are left.
  - When Developer Mode was switched off and on (new key), Home Assistant asks for the new passphrase.
  - Catalog: the [webOS Homebrew repository](https://repo.webosbrew.org), checked against its SHA-256.
  - Presets: Nuvio TV (`NuvioTV-webOS-*.ipk`) and YouTube AdFree.
- Panel:
  - LG TVs show the Developer Mode session with an **Extend** button.
  - The catalog tab switches between Samsung and LG when both are set up.
  - Apps that match a preset (Nuvio TV, YouTube AdFree) can be taken over from GitHub in one click.
- WebSocket command `habrew/devmode/extend`; `habrew/catalog` takes `platform`.

### Changed
- The TV name is optional when adding a TV (defaults to the model).
- App and package ids are checked before they are used in commands on the TV.
- Pending state is saved when the integration reloads.

### Dependencies
- `asyncssh` (pure Python, installed automatically; only used for LG TVs).

## [0.2.3] - 2026-11-16

### Added
- Waking up the TV. **Configure** on the integration page offers Wake-on-LAN (MAC address, optional broadcast address) or turning on an entity, for example the `media_player` of SamsungTV Smart. Installing, updating and launching wake the TV first and wait until it answers.
- Launching apps: ▶ next to every installed app in the panel (managed, sideloaded and store apps).
- Panel: **Turn TV on** button when the TV is offline and a wake-up method is set, plus a shortcut to the wake-up settings.
- WebSocket commands `habrew/app/launch` and `habrew/wake`.

### Changed
- Install, Update and Reinstall stay enabled while the TV is off if a wake-up method is set.

## [0.2.2] - 2026-11-16

### Fixed
- The TV device and the app entities belong to the config entry again, not to app subentries. This removes the Home Assistant warning *"assigns an existing device to a different config subentry"*, which would stop working in HA 2027.8. Existing installs are migrated on startup.
- Entities of removed apps are deleted from the entity registry.

### Changed
- Panel: Install, Update and Reinstall are disabled while the TV is off or unreachable, with a hint to turn it on and press *Check now*.

## [0.2.1] - 2026-11-16

### Changed
- Panel, TVs tab: apps that are not managed are split into:
  - **sideloaded apps**: take over from the catalog, or add from GitHub when the catalog doesn't have them
  - **Samsung store / system apps**: collapsed, read-only, because Samsung updates them
- Panel, Catalog tab:
  - Variants of the same app are grouped into one card.
  - Each card shows its state per TV: *managed*, *installed but not managed* (button **Take over**), or not installed (**Add to TV**).
  - Apps managed from GitHub are recognised too.
- Take-over forms only offer the variants that match the installed package, and remind you to pick the original certificate.

### Fixed
- Repository links for catalog providers without their own metadata (e.g. TizenTube).

## [0.2.0] - 2026-11-16

### Added
- **HA-Brew sidebar panel** (admins only), with three tabs:
  - **TVs**: managed apps with installed and available version, install/update/reinstall/remove with live progress. Other apps on the TV can be taken over with **Manage** when the catalog has them. Apps can be added from GitHub.
  - **Catalog**: the Apps2Samsung community catalog (web apps), with search, categories, an optional 18+ filter, and flag and certificate-level warnings. **Add to TV** can install right away.
  - **Certificates**: expiry and usage per certificate.
- Catalog app source. Catalog apps do not need GitHub API calls. Downloads are verified against the catalog's SHA-256.
- WebSocket API (`habrew/overview`, `habrew/catalog`, `habrew/app/add`, `habrew/app/remove`, `habrew/app/install`, `habrew/refresh`).
- App icons from the catalog are used as the entity picture.
- Brand icon.

### Changed
- Install progress is tracked by the coordinator, so the panel and the update entity show the same state.
- The cached package is re-downloaded when the release URL changes.

### Fixed
- hassfest: translation strings no longer contain `<...>`.

## [0.1.0] - 2026-11-16

### Added
- Samsung Tizen TVs, set up through the UI. The TV is identified by its DUID.
- Signing certificate subentries, in two formats:
  - TizenBrew Installer `tizenbrewInstallerConfig.json`
  - `author.p12` + `distributor.p12` (Apps2Samsung, Tizen Studio)
- Certificate checks:
  - Validation of the password and the key.
  - A check that the distributor certificate was issued for this TV's DUID.
- App subentries: a Nuvio TV preset, or any GitHub repository with a release asset pattern. Pre-releases are optional.
- One `update` entity per app:
  - installed version read from the TV, latest version read from the package's `config.xml`
  - release notes
  - install with progress
- Installation on the TV: re-signing (SHA-512 / RSA-SHA512, byte-identical to tizen-js), `sdb` push and `vd_appinstall`.
- Clear errors when the author certificate does not match, the signature is rejected or the platform is incompatible.
- The last known installed versions are kept while the TV is off. Downloaded packages are cached.
- English and Czech translations.
