/*
 * HA-Brew playback reporting. Added to the package when it is installed; the app itself is not changed.
 *
 * Reads what the app announces through navigator.mediaSession (playing / paused / title) and notices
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
  var busy = false;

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

  function read() {
    var session = nav.mediaSession || {};
    var state = session.playbackState;
    var active = state === "playing" || state === "paused";
    var meta = (active && session.metadata) || {};
    return {
      state: active ? state : "idle",
      title: String(meta.title || "").slice(0, 200),
      detail: String(meta.artist || "").slice(0, 200)
    };
  }

  function same(a, b) {
    return a && b && a.state === b.state && a.title === b.title && a.detail === b.detail;
  }

  function send(report) {
    var key = keyAt;
    var body = { state: report.state, title: report.title, detail: report.detail };
    if (key) body.key_age = Math.max(0, Math.round((now() - key) / 1000));
    var xhr = new window.XMLHttpRequest();
    busy = true;
    xhr.open("POST", URL, true);
    xhr.timeout = TIMEOUT;
    xhr.setRequestHeader("Content-Type", "text/plain"); // no CORS preflight
    xhr.onload = function () {
      busy = false;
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
      busy = false;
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
      busy = false;
      failedAt = now();
    }
  }

  function closed() {
    try {
      if (!sent) return;
      sent = null;
      var body = JSON.stringify({ state: "off" });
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
    window.addEventListener("pagehide", closed, false);
    document.addEventListener(
      "visibilitychange",
      function () {
        if (document.hidden) closed();
        else pressed();
      },
      false
    );
    pressed(); // the app was just opened with the remote
    window.setInterval(tick, TICK);
  } catch (error) {}
})(window, document);
