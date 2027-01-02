
/*
 * HA-Brew: what YouTube plays. Goes before habrew-playback.js, which reports it to Home Assistant.
 *
 * YouTube announces "playing" also while nothing moves (a video that never loads), so the player itself is asked and
 * a picture that stands still for a while counts as paused.
 */
(function (window, document) {
  "use strict";
  if (window.habrewSource) return;
  // Previews play in the menus, too. YouTube writes on the page which one it is, older ones have only the address.
  var PAGE = /\bWEB_PAGE_TYPE_(\w+)/;
  var MENU_PAGES = /BROWSE|SEARCH|SETTINGS|ACCOUNT|WELCOME|UNKNOWN/;
  var MENUS = /^#?\/?($|\?|(browse|search|settings|account|welcome)\b)/;
  var STILL = 20000;
  var ENDED = 0;
  var PAUSED = 2;
  var ADVERT = 2;
  var time = -1;
  var movedAt = 0;

  function ask(player, name) {
    try {
      return typeof player[name] === "function" ? player[name]() : null;
    } catch (error) {
      return null;
    }
  }

  function player() {
    return document.querySelector("#movie_player, .html5-video-player");
  }

  function inMenus() {
    var page = PAGE.exec((document.body && document.body.className) || "");
    return page ? MENU_PAGES.test(page[1]) : MENUS.test(window.location.hash);
  }

  function state(current, video, now) {
    if (!current || !video || inMenus()) return "idle";
    var says = ask(current, "getPlayerState");
    if (video.ended || says === ENDED || !(says > 0) || says > 3) return "idle";
    if (video.currentTime !== time || !movedAt) {
      time = video.currentTime;
      movedAt = now;
    }
    return says === PAUSED || video.paused || now - movedAt > STILL ? "paused" : "playing";
  }

  window.habrewSource = {
    read: function () {
      var now = new Date().getTime();
      var current = player();
      var report = { state: state(current, document.querySelector("video"), now), title: "", detail: "", poster: "", position: null, duration: null, at: now };
      if (report.state === "idle") {
        movedAt = 0;
        return report;
      }
      var data = ask(current, "getVideoData") || {};
      var session = window.navigator.mediaSession;
      var meta = (session && session.metadata) || {};
      var id = String(data.video_id || "");
      report.title = String(meta.title || data.title || (session ? "" : "YouTube")).slice(0, 200);
      report.detail = String(meta.artist || data.author || "").slice(0, 200);
      if (/^[\w-]{11}$/.test(id)) report.poster = "https://i.ytimg.com/vi/" + id + "/hqdefault.jpg";
      var position = ask(current, "getCurrentTime");
      var duration = ask(current, "getDuration");
      if (!data.isLive && position >= 0 && duration > 0 && isFinite(duration) && ask(current, "getPresentingPlayerType") !== ADVERT) {
        report.position = Math.round(Math.min(position, duration) * 10) / 10;
        report.duration = Math.round(duration);
      }
      return report;
    },
    perform: function (command) {
      var current = player();
      if (!current) return;
      if (command.command === "play") current.playVideo();
      else if (command.command === "pause") current.pauseVideo();
      else if (command.command === "seek" && command.position >= 0) current.seekTo(Number(command.position), true);
    }
  };
})(window, document);
