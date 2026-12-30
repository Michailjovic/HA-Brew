
/*
 * HA-Brew: search from Home Assistant. Added at the end of the service of "YouTube for Tizen" when it is installed.
 * Home Assistant leaves a text here, the YouTube page picks it up. The addresses hold a key only the two know.
 */
(function () {
  "use strict";
  try {
    var http = require("http");
    var PATH = "/__habrew/__HABREW_KEY__/";
    var KEEP = 60000; // how long a text waits for the page
    var WAIT = 20000; // how long a request of the page is kept open
    var text = null;
    var textAt = 0;
    var page = null; // open request of the page
    var timer = null;

    var pending = function () {
      return text !== null && new Date().getTime() - textAt < KEEP;
    };

    var answer = function (res, status, body) {
      res.writeHead(status, { "Content-Type": "application/json", "Cache-Control": "no-store", Connection: "close" });
      res.end(JSON.stringify(body));
    };

    var hand = function () {
      var res = page;
      var body = pending() ? { q: text } : {};
      page = text = null;
      clearTimeout(timer);
      answer(res, 200, body);
    };

    var take = function (req, res) {
      var raw = "";
      req.setEncoding("utf8");
      req.on("data", function (part) {
        raw += part;
        if (raw.length > 4096) req.destroy();
      });
      req.on("end", function () {
        var query = null;
        try {
          query = JSON.parse(raw).q;
        } catch (error) {}
        if (typeof query !== "string") return answer(res, 400, {});
        text = query;
        textAt = new Date().getTime();
        if (page) hand();
        return answer(res, 200, { taken: text === null });
      });
    };

    var next = function (req, res) {
      if (page) hand(); // a request the page forgot
      page = res;
      res.on("close", function () {
        if (page === res) {
          page = null;
          clearTimeout(timer);
        }
      });
      if (pending()) return hand();
      timer = setTimeout(hand, WAIT);
      return undefined;
    };

    var emit = http.Server.prototype.emit;
    http.Server.prototype.emit = function (name, req, res) {
      if (name !== "request" || String(req.url).indexOf("/__habrew/") !== 0) return emit.apply(this, arguments);
      try {
        var action = req.url.indexOf(PATH) === 0 ? req.url.slice(PATH.length).split("?")[0] : "";
        if (action === "search" && req.method === "POST") take(req, res);
        else if (action === "next" && req.method === "GET") next(req, res);
        else if (action === "state" && req.method === "GET") answer(res, 200, { taken: !pending() });
        else answer(res, 404, {});
      } catch (error) {
        res.destroy();
      }
      return true;
    };
  } catch (error) {}
})();
