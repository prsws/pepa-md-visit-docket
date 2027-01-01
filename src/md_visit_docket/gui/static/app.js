"use strict";
// Only what htmx does not do. The words are in the page, not here.

// Browsers may leave the origin out of a request when the page's policy is "no-referrer",
// and the GUI refuses a change without it. This tells it to the GUI only.
document.addEventListener("htmx:config:request", function (event) {
  event.detail.ctx.request.referrerPolicy = "same-origin";
  if (event.detail.ctx.request.method !== "GET") {
    document.getElementById("problem").replaceChildren();
    forgetRefused();
  }
});

// The page asks for its state by itself. While nothing answers, it says so and keeps trying.
document.addEventListener("htmx:error", function (event) {
  if (event.detail.ctx) document.getElementById("not-answering").hidden = false;
});
document.addEventListener("htmx:after:request", function () {
  document.getElementById("not-answering").hidden = true;
});

// A press that changes the screen takes its own button away. The focus then goes to the
// new heading. What the page asks for by itself does not move it.
document.addEventListener("htmx:after:swap", function (event) {
  const button = event.detail.ctx.pressed; // htmx forgets a button that is gone
  if (!button) return;
  if (!button.isConnected || button.closest("#ask")) closeQuestion();
  const back = document.querySelector("#ask [data-close]");
  if (back) { back.focus(); return; }
  const now = document.activeElement;
  const part = now.disabled && now.closest("section[aria-labelledby]");
  if (part) { // "Next" at the last item: to the heading of its part of the page
    document.getElementById(part.getAttribute("aria-labelledby")).focus();
  } else if (now === document.body && button.isConnected && !button.disabled) {
    button.focus({ preventScroll: true }); // Safari does not do it on a click, and the page would jump
  } else if (now === document.body) {
    const place = document.querySelector("#screen [data-return]") || document.querySelector("#screen h2");
    if (place) place.focus();
  }
});

// The question before something that cannot be undone.
let asker = null;
document.addEventListener("htmx:before:request", function (event) {
  const button = event.detail.ctx.sourceElement;
  if (button.tagName !== "BUTTON") return;
  event.detail.ctx.pressed = button;
  document.getElementById("news").replaceChildren();
  if (button.closest("#ask")) return;
  asker = button;
  closeQuestion(); // an earlier one
});
function closeQuestion() {
  document.getElementById("ask").replaceChildren();
}
document.addEventListener("click", function (event) {
  if (!event.target.matches("[data-close]")) return;
  closeQuestion();
  if (asker && asker.isConnected) asker.focus();
});

// A page of a source that could not be drawn. Such an event does not go up the page.
document.addEventListener("error", function (event) {
  if (event.target.matches?.(".frame img")) document.getElementById("not-drawn").hidden = false;
}, true);

// "Save docket" was pressed: the answer to this address is a file, so the page stays.
document.addEventListener("docket-ready", function () {
  location.href = "/docket";
});

// ---- Sources: dropped or picked, and sent one by one. The first one makes the run.

const toSend = [];
let sending = false;

function line(kind, file) {
  const made = document.getElementById("line-" + kind).content.firstElementChild.cloneNode(true);
  const name = made.querySelector("strong");
  if (name) name.textContent = file.name;
  return made;
}

// Undefined when it was taken, or the line that says why not.
async function send(file) {
  const ask = { method: "POST", headers: { Accept: "text/plain" }, referrerPolicy: "same-origin" };
  const about = new FormData();
  about.append("name", file.name);
  about.append("size", file.size);
  const whole = new FormData();
  whole.append("name", file.name);
  whole.append("file", file, "file");
  try {
    for (const [address, body] of [["/files/check", about], ["/files", whole]]) {
      const answer = await fetch(address, { ...ask, body });
      if (answer.status === 404) { location.reload(); return; } // the run was deleted
      if (answer.ok) continue;
      if (!answer.headers.has("Content-Security-Policy")) throw new Error(); // not the GUI's own words
      const refused = line("refused", file);
      refused.querySelector("span").textContent = await answer.text();
      return refused;
    }
  } catch {
    const again = line("not-received", file);
    again.querySelector("button").addEventListener("click", function () {
      again.remove();
      add([file]);
    });
    return again;
  }
}

// The ones that can be sent again stay.
function forgetRefused() {
  if (!sending) document.querySelectorAll("#sending > p:not(:has(button))").forEach((old) => old.remove());
}

async function add(files) {
  toSend.push(...files);
  if (sending) return;
  forgetRefused();
  sending = true;
  const place = document.getElementById("sending");
  try {
    while (toSend.length) {
      const file = toSend.shift();
      const now = line("sending", file);
      place.append(now);
      const wrong = await send(file);
      if (wrong) now.replaceWith(wrong);
      else {
        now.remove();
        document.getElementById("lost")?.remove(); // there is a run again
      }
      if (!wrong && document.getElementById("files")) {
        await htmx.ajax("GET", "/files", { target: "#files", swap: "innerMorph" });
      }
    }
  } finally {
    sending = false;
  }
}

document.addEventListener("click", function (event) {
  if (event.target.id === "pick") document.getElementById("picked").click();
});
document.addEventListener("change", function (event) {
  if (event.target.id !== "picked") return;
  add([...event.target.files]);
  event.target.value = "";
});
// Anywhere on the page: a file dropped beside the place would open in the browser.
document.addEventListener("dragover", (event) => event.preventDefault());
document.addEventListener("drop", function (event) {
  event.preventDefault();
  if (document.getElementById("drop")) add([...event.dataTransfer.files]);
});
