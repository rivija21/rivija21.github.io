// Small touches: a title bar with a copy button on code blocks, maths, and the 404 path.
(function () {
  document.querySelectorAll(".prose .hl").forEach(function (block) {
    var code = block.querySelector("code");
    var bar = document.createElement("div");
    bar.className = "code-bar";
    bar.innerHTML = '<span class="dots" aria-hidden="true"></span><span class="label"></span>';
    bar.querySelector(".label").textContent = block.dataset.title || block.dataset.lang || "text";
    if (navigator.clipboard && code) {
      var button = document.createElement("button");
      button.type = "button";
      button.className = "copy-btn";
      button.textContent = "copy";
      button.addEventListener("click", function () {
        navigator.clipboard.writeText(code.innerText).then(function () {
          button.textContent = "copied";
          setTimeout(function () { button.textContent = "copy"; }, 1500);
        });
      });
      bar.appendChild(button);
    }
    block.insertBefore(bar, block.firstChild);
  });

  if (window.katex) {
    document.querySelectorAll(".math").forEach(function (el) {
      var tex = el.textContent;
      var display = el.classList.contains("display");
      var cut = tex[0] === "$" && !display ? 1 : 2;  // $x$ vs $$x$$ and \(x\)
      tex = tex.slice(cut, -cut);
      katex.render(tex, el, { displayMode: display, throwOnError: false });
    });
  }

  var missing = document.getElementById("missing-path");
  if (missing) missing.textContent = decodeURIComponent(location.pathname);
})();
