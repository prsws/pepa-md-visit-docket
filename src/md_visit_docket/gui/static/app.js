"use strict";
// Only what htmx does not do. The words are in the page, not here.

// Browsers may leave the origin out of a request when the page's policy is "no-referrer",
// and the GUI refuses a change without it. This tells it to the GUI only.
document.addEventListener("htmx:config:request", function (event) {
  event.detail.ctx.request.referrerPolicy = "same-origin";
});

// The page asks for its state by itself. While nothing answers, it says so and keeps trying.
document.addEventListener("htmx:error", function (event) {
  if (event.detail.ctx) document.getElementById("not-answering").hidden = false;
});
document.addEventListener("htmx:after:request", function () {
  document.getElementById("not-answering").hidden = true;
});
