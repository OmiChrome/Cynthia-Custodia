/**
 * Cynthia's Gauntlet — Single-Page App Core
 */
(function () {
  function parseHashParams() {
    const rawHash = window.location.hash || "";
    const qIndex = rawHash.indexOf("?");
    if (qIndex === -1) return null;
    const queryString = rawHash.slice(qIndex + 1);
    return new URLSearchParams(queryString);
  }

  function applyHashParams() {
    const params = parseHashParams();
    if (!params) return;

    const teamParam = params.get("team");
    const seedParam = params.get("seed");

    if (teamParam && window.TeamView) {
      try {
        const parsedTeam = JSON.parse(decodeURIComponent(teamParam));
        if (Array.isArray(parsedTeam) && parsedTeam.length === 6) {
          window.TeamView.setCurrentTeam(parsedTeam);
        }
      } catch (e) {
        console.warn("Failed to parse shared team from URL:", e);
      }
    }

    if (seedParam && window.ArenaView && window.ArenaView.restoreState) {
      window.ArenaView.restoreState({
        seed: seedParam
      });
    }
  }

  function init() {
    // Initialize Lenis smooth momentum scrolling
    if (typeof Lenis !== "undefined") {
      const lenis = new Lenis({
        duration: 1.2,
        easing: (t) => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
        orientation: 'vertical',
        gestureOrientation: 'vertical',
        smoothWheel: true,
        smoothTouch: false,
        wheelMultiplier: 1.0
      });
      window.lenis = lenis;

      function raf(time) {
        lenis.raf(time);
        requestAnimationFrame(raf);
      }
      requestAnimationFrame(raf);

      // Handle smooth scroll for anchor links
      document.querySelectorAll('a[href^="#"]').forEach(anchor => {
        anchor.addEventListener('click', function (e) {
          const targetId = this.getAttribute('href');
          if (targetId && targetId !== '#') {
            const targetEl = document.querySelector(targetId);
            if (targetEl) {
              e.preventDefault();
              lenis.scrollTo(targetEl);
            }
          }
        });
      });
    }

    // Initialize all views in order
    if (window.RulesView) window.RulesView.init();
    if (window.TeamView) window.TeamView.init();
    if (window.ArenaView) window.ArenaView.init();
    if (window.EvaluateView) window.EvaluateView.init();
    if (window.LogView) window.LogView.init();

    // Apply seed/team params on load without scrolling
    applyHashParams();

    // Listen to hashchange if params update
    window.addEventListener("hashchange", () => {
      applyHashParams();
    });
  }

  document.addEventListener("DOMContentLoaded", init);
})();
