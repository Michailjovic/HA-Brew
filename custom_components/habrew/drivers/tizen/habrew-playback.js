/*
 * HA-Brew playback reporting. Added to the package when it is installed; the app itself is not changed.
 *
 * Reads what the app announces through navigator.mediaSession (playing / paused / title / poster / position) and
 * notices remote control keys, and sends both to Home Assistant. Only the time of a key press is sent, never
 * which key it was. While the app is on screen it also waits for Home Assistant: play, pause and "go to this
 * time" are handed to the app the way media keys do it, a search is opened in the app's own search screen. ES5, no
 * dependencies; every error is swallowed so it can never break the app.
 */
(function (window, document) {
  "use strict";

  var URL = "__HABREW_URL__";
  var TICK = 1000; // how often the state is read
  var HEARTBEAT = 25000; // repeat an unchanged state, so Home Assistant notices when the app is gone
  var KEY_EVERY = 20000; // report key presses at most this often
  var RETRY = 10000; // wait after a failed report
  var TIMEOUT = 8000;
  var WAIT_TIMEOUT = 40000; // Home Assistant answers after 25 s at the latest
  var WAIT_EVERY = 1000;
  var NOBODY = 3000; // answered "nothing" sooner than this: nobody listens there now, ask less often
  var DRIFT = 3; // seconds the position may be off before it is reported at once
  var SEARCH_EVERY = 700; // between the steps to the search screen
  var SEARCH_FOR = 60000; // how long the app may take to start, choosing a profile included
  // screens before the app is ready for a search
  var NOT_READY = /^(auth|serverConnection|syncCode|profileSelection|experienceModeSelection|essentialAddonSetup)/;
  var HOLD = 10000; // after a jump the player still says the old position for a while

  var nav = window.navigator;
  var source = window.habrewSource || null; // an app that says itself what it plays and takes commands (YouTube)
  var sent = null; // last report Home Assistant confirmed
  var sentAt = 0;
  var keyAt = 0; // last key press not confirmed yet (0 = none)
  var keySentAt = 0;
  var failedAt = 0;
  var busy = null; // report on its way
  var handlers = {}; // what the app does on play, pause, seekto …
  var place = null; // {position, duration, at}: where the film is, in seconds
  var jump = null; // {position, until}: Home Assistant sent it there
  var waiting = null; // request that waits for a command
  var waitingControls = false; // it told Home Assistant that the app takes play, pause and seek
  var waitedAt = 0;
  var waitFailedAt = 0;
  var searchFor = 0; // number of the search under way

  function now() {
    return new Date().getTime();
  }

  // TVs without Media Session: a stand-in that just remembers what the app writes into it
  function ensureMediaSession() {
    if (nav.mediaSession) return;
    var noop = function () {};
    var session = { playbackState: "none", metadata: null, setActionHandler: noop, setPositionState: noop };
    Object.defineProperty(nav, "mediaSession", { configurable: true, value: session });
    if (typeof window.MediaMetadata !== "function") {
      window.MediaMetadata = function (data) {
        data = data || {};
        this.title = data.title || "";
        this.artist = data.artist || "";
        this.album = data.album || "";
        this.artwork = data.artwork || [];
      };
    }
  }

  function poster(artwork) {
    var src = String((artwork && artwork[0] && artwork[0].src) || "");
    return /^https:/i.test(src) && src.length <= 500 ? src : "";
  }

  function setPlace(position, duration) {
    position = Number(position);
    duration = Number(duration);
    if (!(duration > 0) || !isFinite(duration) || !(position >= 0)) return;
    if (jump) {
      if (now() < jump.until && Math.abs(position - jump.position) > 5) return;
      jump = null;
    }
    place = { position: position, duration: duration, at: now() };
  }

  // The app keeps working with the real session; this only listens.
  function listen(session) {
    var bind = session.setActionHandler;
    var move = session.setPositionState;
    session.setActionHandler = function (action, handler) {
      handlers[action] = handler;
      return bind.apply(session, arguments);
    };
    session.setPositionState = function (state) {
      if (state) setPlace(state.position, state.duration);
      return typeof move === "function" ? move.apply(session, arguments) : undefined;
    };
  }

  // Samsung's own player: the app asks it for the position every second, but does not announce it.
  function listenToAvplay() {
    var avplay = window.webapis && window.webapis.avplay;
    if (!avplay || avplay.habrew) return;
    var time = avplay.getCurrentTime;
    var length = avplay.getDuration;
    var duration = 0;
    if (typeof time !== "function" || typeof length !== "function") return;
    avplay.habrew = true;
    avplay.getDuration = function () {
      duration = length.apply(avplay, arguments);
      return duration;
    };
    avplay.getCurrentTime = function () {
      var value = time.apply(avplay, arguments);
      setPlace(value / 1000, duration / 1000);
      return value;
    };
  }

  function position(playing) {
    if (!place) return null;
    var since = playing ? Math.min(now() - place.at, 2000) / 1000 : 0; // it stands still while loading
    return Math.round(Math.min(place.position + since, place.duration) * 10) / 10;
  }

  function read() {
    if (source) return source.read();
    var session = nav.mediaSession || {};
    var state = session.playbackState;
    var active = state === "playing" || state === "paused";
    var meta = (active && session.metadata) || {};
    if (!active) place = jump = null;
    return {
      state: active ? state : "idle",
      title: String(meta.title || "").slice(0, 200),
      detail: String(meta.artist || "").slice(0, 200),
      poster: poster(meta.artwork),
      position: position(state === "playing"),
      duration: place ? Math.round(place.duration) : null,
      at: now()
    };
  }

  function same(a, b) {
    return a && b && a.state === b.state && a.title === b.title && a.detail === b.detail && a.poster === b.poster && a.duration === b.duration;
  }

  // The position went on by itself since the last report, unless somebody jumped or the film is loading.
  function moved(report) {
    if (!sent || report.position === null || sent.position === null) return false;
    var passed = report.state === "playing" ? (report.at - sent.at) / 1000 : 0;
    return Math.abs(report.position - sent.position - passed) > DRIFT;
  }

  function keyAge() {
    return Math.max(0, Math.round((now() - keyAt) / 1000));
  }

  function send(report) {
    var key = keyAt;
    var body = { state: report.state, title: report.title, detail: report.detail, poster: report.poster };
    if (report.position !== null) {
      body.position = report.position;
      body.duration = report.duration;
    }
    if (key) body.key_age = keyAge();
    var xhr = new window.XMLHttpRequest();
    busy = xhr;
    xhr.open("POST", URL, true);
    xhr.timeout = TIMEOUT;
    xhr.setRequestHeader("Content-Type", "text/plain"); // no CORS preflight
    xhr.onload = function () {
      busy = null;
      if (xhr.status < 200 || xhr.status > 299) {
        failedAt = now();
        return;
      }
      failedAt = 0;
      sent = report;
      sentAt = now();
      if (key) {
        keySentAt = sentAt;
        if (keyAt === key) keyAt = 0;
      }
    };
    xhr.onerror = xhr.ontimeout = xhr.onabort = function () {
      busy = null;
      failedAt = now();
    };
    xhr.send(JSON.stringify(body));
  }

  // Home Assistant answers this request as soon as it has a command, or with nothing after a while.
  function wait() {
    if (!sent || (source && !waiting && sent.state === "idle")) return; // YouTube needs the connection itself
    var controls = (source || typeof handlers.seekto === "function") && sent.state !== "idle";
    if (waiting) {
      if (waitingControls || !controls) return;
      waiting.abort(); // a film has started: say so at once
      waitedAt = waitFailedAt = 0;
    }
    if (now() - waitedAt < WAIT_EVERY || (waitFailedAt && now() - waitFailedAt < RETRY)) return;
    var xhr = new window.XMLHttpRequest();
    waiting = xhr;
    waitingControls = controls;
    waitedAt = now();
    xhr.open("POST", URL, true);
    xhr.timeout = WAIT_TIMEOUT;
    xhr.setRequestHeader("Content-Type", "text/plain");
    xhr.onload = function () {
      waiting = null;
      waitFailedAt = xhr.status === 200 ? 0 : now();
      try {
        var command = JSON.parse(xhr.responseText || "{}");
        if (xhr.status === 200 && command && command.command) {
          waitedAt = 0;
          perform(command);
        } else if (now() - waitedAt < NOBODY) waitFailedAt = now();
      } catch (error) {}
    };
    xhr.onerror = xhr.ontimeout = xhr.onabort = function () {
      waiting = null;
      waitFailedAt = now();
    };
    xhr.send(JSON.stringify({ wait: true, controls: !!controls, search: !source }));
  }

  // The search screen of Nuvio: opened by its menu item, else the way the browser's Back opens a screen.
  function search(text) {
    var number = ++searchFor;
    var until = now() + SEARCH_FOR;
    var step = function () {
      if (number !== searchFor || now() > until) return;
      try {
        var input = document.querySelector("#searchInput");
        if (input) {
          if (input.value === text) return;
          input.value = text;
          input.dispatchEvent(new window.Event("input", { bubbles: true }));
          return;
        }
        var route = String((window.history.state && window.history.state.route) || "");
        var item = document.querySelector('[data-action="gotoSearch"]');
        if (route && !NOT_READY.test(route)) {
          if (item) item.click();
          else window.dispatchEvent(new window.PopStateEvent("popstate", { state: { route: "search", params: { query: text } } }));
        }
      } catch (error) {}
      window.setTimeout(step, SEARCH_EVERY);
    };
    step();
  }

  function perform(command) {
    if (source) return void source.perform(command);
    if (command.command === "search") {
      if (typeof command.text === "string") search(command.text);
      return;
    }
    var action = { play: "play", pause: "pause", seek: "seekto" }[command.command];
    var handler = action && handlers[action];
    if (typeof handler !== "function") return;
    if (action === "seekto") {
      var target = Number(command.position);
      if (!(target >= 0)) return;
      if (place) {
        place = { position: target, duration: place.duration, at: now() };
        jump = { position: target, until: now() + HOLD };
      }
      handler({ action: action, seekTime: target });
    } else handler({ action: action });
  }

  function tick() {
    try {
      listenToAvplay();
    } catch (error) {}
    try {
      if (!document.hidden) wait();
    } catch (error) {
      waiting = null;
      waitFailedAt = now();
    }
    try {
      if (busy || document.hidden) return;
      var time = now();
      if (failedAt && time - failedAt < RETRY) return;
      var report = read();
      if (!same(report, sent) || moved(report) || time - sentAt >= HEARTBEAT || (keyAt && time - keySentAt >= KEY_EVERY)) {
        send(report);
      }
    } catch (error) {
      busy = null;
      failedAt = now();
    }
  }

  // Waits for the answer: the app is ended right after its exit event, which leaves no time for a report
  // sent in the background. There is no way to limit the wait, so it is used only while Home Assistant
  // answers. Browsers refuse it while a page is being unloaded; the caller then sends a beacon.
  function sendAndWait(body) {
    if (failedAt || now() - sentAt > HEARTBEAT + TIMEOUT) return false;
    try {
      var xhr = new window.XMLHttpRequest();
      xhr.open("POST", URL, false);
      xhr.setRequestHeader("Content-Type", "text/plain");
      xhr.send(body);
      return xhr.status >= 200 && xhr.status < 300;
    } catch (error) {
      return false;
    }
  }

  function closed(by) {
    try {
      if (!sent) return;
      var report = { state: "off", closed_by: by };
      if (keyAt) report.key_age = keyAge(); // the press that closed the app is the last use, too
      keyAt = 0;
      var body = JSON.stringify(report);
      if (busy) {
        busy.abort(); // it must not arrive after "off"
        failedAt = 0;
      }
      sent = null;
      if (waiting) waiting.abort();
      waitFailedAt = 0;
      if (sendAndWait(body)) return;
      if (nav.sendBeacon && nav.sendBeacon(URL, body)) return;
      var xhr = new window.XMLHttpRequest();
      xhr.open("POST", URL, true);
      xhr.setRequestHeader("Content-Type", "text/plain");
      xhr.send(body);
    } catch (error) {}
  }

  function pressed() {
    keyAt = now();
  }

  try {
    ensureMediaSession();
    try {
      listen(nav.mediaSession);
    } catch (error) {}
    window.addEventListener("keydown", pressed, true);
    window.addEventListener("mousedown", pressed, true);
    window.addEventListener("wheel", pressed, true);
    // Nuvio announces its exit and ends itself in the next step
    document.addEventListener("nuvio:beforeExitApp", function () { closed("exit"); }, false);
    window.addEventListener("pagehide", function () { closed("pagehide"); }, false);
    document.addEventListener(
      "visibilitychange",
      function () {
        if (document.hidden) closed("hidden");
        else pressed();
      },
      false
    );
    pressed(); // the app was just opened with the remote
    window.setInterval(tick, TICK);
  } catch (error) {}
})(window, document);
