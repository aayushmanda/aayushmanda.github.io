(function () {
  var p1 = [39, 40, 36, 33, 58, 60, 48, 40, 40];
  var p2 = [27, 28, 91, 22, 20, 91, 24, 1, 28, 28, 91, 28, 20, 6, 17];

  function unpack(bytes, mask) {
    var out = "";
    for (var i = bytes.length - 1; i >= 0; i -= 1) {
      out += String.fromCharCode(bytes[i] ^ mask);
    }
    return out;
  }

  document.addEventListener("DOMContentLoaded", function () {
    var buttons = document.querySelectorAll("[data-reveal-email]");
    for (var i = 0; i < buttons.length; i += 1) {
      buttons[i].addEventListener("click", function (event) {
        if (event && event.isTrusted === false) return;
        var addr = unpack(p1, 73) + String.fromCharCode(64) + unpack(p2, 117);
        var link = document.createElement("a");
        link.className = "email-link";
        link.href = ["mai", "lto", ":"].join("") + addr;
        link.textContent = addr;
        this.replaceWith(link);
        link.focus();
      });
    }
  });
})();
