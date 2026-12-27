/*
 * HA-Brew playback reporting. Added to the package when it is installed; the app itself is not changed.
 *
 * Reads what the app announces through navigator.mediaSession (playing / paused / title / poster) and notices
 * remote control keys, and sends both to Home Assistant. Only the time of a key press is sent, never
 * which key it was. ES5, no dependencies; every error is swallowed so it can never break the app.
 */
(function (window, document) {
  "use strict";

  var URL = "__HABREW_URL__";
  var TICK = 1000; // how often the state is read
  var HEARTBEAT = 25000; // repeat an unchanged state, so Home Assistant notices when the app is gone
  var KEY_EVERY = 20000; // report key presses at most this often
  var RETRY = 10000; // wait after a failed report
  var TIMEOUT = 8000;

  var nav = window.navigator;
  var sent = null; // last report Home Assistant confirmed
  var sentAt = 0;
  var keyAt = 0; // last key press not confirmed yet (0 = none)
  var keySentAt = 0;
  var failedAt = 0;
  var busy = null; // report on its way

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

  function read() {
    var session = nav.mediaSession || {};
    var state = session.playbackState;
    var active = state === "playing" || state === "paused";
    var meta = (active && session.metadata) || {};
    return {
      state: active ? state : "idle",
      title: String(meta.title || "").slice(0, 200),
      detail: String(meta.artist || "").slice(0, 200),
      poster: poster(meta.artwork)
    };
  }

  function same(a, b) {
    return a && b && a.state === b.state && a.title === b.title && a.detail === b.detail && a.poster === b.poster;
  }

  function keyAge() {
    return Math.max(0, Math.round((now() - keyAt) / 1000));
  }

  function send(report) {
    var key = keyAt;
    var body = { state: report.state, title: report.title, detail: report.detail, poster: report.poster };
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

  function tick() {
    try {
      if (busy || document.hidden) return;
      var time = now();
      if (failedAt && time - failedAt < RETRY) return;
      var report = read();
      if (!same(report, sent) || time - sentAt >= HEARTBEAT || (keyAt && time - keySentAt >= KEY_EVERY)) {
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
