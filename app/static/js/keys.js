/*
  The keyboard layer, shared by dsmorgan.com and maths.dsmorgan.com (mirrored:
  keep the two copies identical). The same idea as nerdypros.com: press a letter
  and a Neovim-style status line appears.

  Markup:
    <div id="keybar" class="keybar" hidden>
      <span class="keybar-mode">NORMAL</span><span class="keybar-file">index</span>
      <span data-keybar-pos></span><span class="keybar-hints">j k move · ↵ open · / search · esc</span>
    </div>
    [data-key-item]     things j and k move between (the first link inside is what ↵ opens)
    [data-key-search]   the field / focuses

  Keys: j k move · ↵ open · o open or close the item's <details> · / search
        · esc hide.
  Tab, Enter on focused controls, Space, arrows and anything typed into a
  field behave exactly as they normally would.
*/
(function () {
  "use strict";
  var bar = document.getElementById("keybar");
  if (!bar) return;
  var root = document.documentElement;
  var pos = bar.querySelector("[data-keybar-pos]");
  var motion = window.matchMedia("(prefers-reduced-motion: reduce)");
  var current = -1;

  function items() {
    return Array.prototype.filter.call(document.querySelectorAll("[data-key-item]"), function (el) {
      return el.offsetParent !== null || el.getClientRects().length > 0;
    });
  }
  function update(list) {
    if (pos) pos.textContent = list.length ? (current + 1 > 0 ? current + 1 : "–") + "/" + list.length : "";
  }
  function select(index) {
    var list = items();
    list.forEach(function (el) { el.classList.remove("is-current"); });
    current = list.length ? clamp(index, 0, list.length - 1) : -1;
    if (current >= 0) {
      list[current].classList.add("is-current");
      list[current].scrollIntoView({ block: "nearest", behavior: motion.matches ? "auto" : "smooth" });
    }
    update(list);
  }
  function clamp(x, a, b) {
    return Math.max(a, Math.min(b, x));
  }
  function show(on) {
    root.classList.toggle("keys-on", on);
    bar.hidden = !on;
    if (!on) {
      items().forEach(function (el) { el.classList.remove("is-current"); });
      current = -1;
    }
    update(items());
  }
  function typing(target) {
    return target && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName));
  }

  document.addEventListener("keydown", function (event) {
    if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) return;
    if (typing(event.target)) {
      if (event.key === "Escape") event.target.blur();
      return;
    }
    var on = root.classList.contains("keys-on");
    if (event.key === "/") {
      var search = document.querySelector("[data-key-search]");
      if (search) {
        event.preventDefault();
        show(true);
        search.focus();
      }
      return;
    }
    if (event.key === "Escape") {
      if (on) show(false);
      return;
    }
    if (event.key === "Enter") {
      if (on && current >= 0 && event.target === document.body) {
        var link = items()[current].querySelector("a[href]");
        if (link) {
          event.preventDefault();
          link.click();
        }
      }
      return;
    }
    if (event.key.length !== 1 || !/[a-z]/i.test(event.key)) return;
    if (!on) show(true);
    switch (event.key) {
      case "j":
        select(current + 1);
        break;
      case "k":
        select(current < 0 ? 0 : current - 1);
        break;
      case "o":
        if (current >= 0) {
          var details = items()[current].querySelector("details");
          if (details) details.open = !details.open;
        }
        break;
    }
  });
})();
