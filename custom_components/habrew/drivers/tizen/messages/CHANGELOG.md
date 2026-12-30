## 1.2.7

- Removed the address `/debug` that the beta versions had for measuring. Nothing else changed.

## 1.2.6

- Returns to the chosen app also after an app that was open only for a few seconds right after the TV was turned on. This works for apps that report playback (Nuvio).

## 1.2.5

- Returns to the chosen app also after an app that was opened again from the background, for example Nuvio that stayed open while the TV was off. The TV does not say that such an app came back on screen, so Home Assistant passes it on: at once for Nuvio, for Stremio as soon as a film plays.

## 1.2.4

- An app opened within seconds after the chosen one (for example Stremio right after Haven) was not recognized as the one on screen. Leaving it did not return to the chosen app.

## 1.2.3

- Returns to the chosen app after leaving YouTube too. The TV does not tell its own apps whether YouTube is open, so Home Assistant asks the TV and passes the answer on. For YouTube, Home Assistant has to be running; other apps work without it.

## 1.2.2

- A try to recognize that YouTube was closed; it did not work.

## 1.2.1

- Recognizes that YouTube was closed. (On some TVs, e.g. the M70, this works only from 1.2.2.)
- Reads the activity of the video decoder correctly: playing, paused or no video.
- Parts of the TV's system no longer count as apps.

## 1.2.0

- New: returns to the app chosen for power-on when another app closes. Turn it on in HA-Brew (pencil icon).
- The chosen app is remembered after a complete restart of the TV.

## 1.1.0

- New: opens an app you choose when the TV turns on, without Home Assistant.
- A message sent twice is shown only once.

## 1.0.0

- Shows messages from Home Assistant on the TV screen, over whatever is on.
