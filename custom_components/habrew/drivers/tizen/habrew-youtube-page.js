
/*
 * HA-Brew: search from Home Assistant. Added at the end of the script "YouTube for Tizen" puts into the YouTube page.
 * Waits for a text from the service of the app (habrew-youtube-service.js) and opens YouTube's own search with it.
 */
(function (window) {
  "use strict";
  if (window.habrewSearch) return;
  window.habrewSearch = true;
  var URL = "/__habrew/__HABREW_KEY__/next";
  var TIMEOUT = 30000; // the service answers after 20 s at the latest
  var AGAIN = 200; // texts typed letter by letter
  var RETRY = 5000;
  var START = 60; // seconds YouTube may take to start

  // what YouTube itself uses to open a page
  function resolver() {
    var all = window._yttv || {};
    for (var key in all) {
      var instance = all[key] && all[key].instance;
      if (instance && typeof instance.resolveCommand === "function") return instance;
    }
    return null;
  }

  function search(text, tries) {
    var target = resolver();
    if (target) target.resolveCommand({ searchEndpoint: { query: text } });
    else if (tries > 0) return void window.setTimeout(function () { safely(text, tries - 1); }, 1000);
    window.setTimeout(ask, AGAIN);
  }

  function safely(text, tries) {
    try {
      search(text, tries);
    } catch (error) {
      window.setTimeout(ask, RETRY);
    }
  }

  function ask() {
    var xhr = new window.XMLHttpRequest();
    xhr.open("GET", URL, true);
    xhr.timeout = TIMEOUT;
    xhr.onload = function () {
      var text = null;
      try {
        text = xhr.status === 200 ? JSON.parse(xhr.responseText).q : null;
      } catch (error) {}
      if (typeof text === "string" && text) safely(text, START);
      else window.setTimeout(ask, xhr.status === 200 ? AGAIN : RETRY);
    };
    xhr.onerror = xhr.ontimeout = xhr.onabort = function () {
      window.setTimeout(ask, RETRY);
    };
    xhr.send();
  }

  window.setTimeout(ask, 1000);
})(window);
