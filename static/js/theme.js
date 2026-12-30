(function () {
  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) {
      meta.setAttribute("content", theme === "light" ? "#f4f0e6" : "#0e0e11");
    }
  }

  try {
    var stored = window.localStorage.getItem("nife-theme");
    applyTheme(stored === "light" || stored === "dark" ? stored : "light");
  } catch (error) {
    applyTheme("light");
  }
})();
