/* Browser navigation only. Tracking, Registry and artifact APIs remain available. */
(() => {
  "use strict";

  const modelsHash = "#/models";
  const sidebarSelector = '#root aside:has(nav a[href="#/experiments"])';
  const disabledLinks = new WeakMap();

  function isModelsHash(hash) {
    const path = hash.split("?")[0];
    return path === modelsHash || path.startsWith(`${modelsHash}/`) || path === "#/compare-model-versions";
  }

  function enforceModelsRoute() {
    if (!isModelsHash(window.location.hash)) {
      window.location.replace(`${window.location.pathname}${window.location.search}${modelsHash}`);
    }
  }

  function isOtherScreen(link) {
    const url = new URL(link.href, window.location.href);
    return url.origin === window.location.origin &&
      url.pathname === window.location.pathname &&
      url.hash.startsWith("#/") && !isModelsHash(url.hash);
  }

  function makeNavigation() {
    const navigation = document.createElement("nav");
    navigation.setAttribute("data-models-only-navigation", "");
    navigation.setAttribute("aria-label", "Model Registry");

    const brand = document.createElement("a");
    brand.className = "models-only-brand";
    brand.href = modelsHash;
    brand.textContent = "MLflow";
    brand.setAttribute("aria-label", "MLflow Model Registry");
    navigation.appendChild(brand);

    const caption = document.createElement("span");
    caption.className = "models-only-caption";
    caption.textContent = "Model Registry";
    navigation.appendChild(caption);

    const models = document.createElement("a");
    models.className = "models-only-link";
    models.href = modelsHash;
    models.textContent = "Models";
    models.setAttribute("aria-current", "page");
    navigation.appendChild(models);
    return navigation;
  }

  function updateNavigation() {
    enforceModelsRoute();
    const sidebar = document.querySelector(sidebarSelector);
    if (sidebar && !sidebar.querySelector(":scope > [data-models-only-navigation]")) {
      sidebar.appendChild(makeNavigation());
    }

    // Preserve source Run IDs as readable metadata without opening other screens.
    for (const link of document.querySelectorAll('a[href*="#/"]')) {
      if (isOtherScreen(link)) {
        if (!disabledLinks.has(link)) {
          disabledLinks.set(link, {
            tabIndex: link.getAttribute("tabindex"),
            ariaDisabled: link.getAttribute("aria-disabled"),
          });
          link.setAttribute("data-models-only-disabled", "");
          link.setAttribute("tabindex", "-1");
          link.setAttribute("aria-disabled", "true");
        }
      } else if (disabledLinks.has(link)) {
        const original = disabledLinks.get(link);
        for (const [name, value] of [["tabindex", original.tabIndex], ["aria-disabled", original.ariaDisabled]]) {
          if (value === null) link.removeAttribute(name);
          else link.setAttribute(name, value);
        }
        link.removeAttribute("data-models-only-disabled");
        disabledLinks.delete(link);
      }
    }
  }

  enforceModelsRoute();
  window.addEventListener("hashchange", enforceModelsRoute, true);
  window.addEventListener("popstate", enforceModelsRoute, true);
  document.addEventListener("click", (event) => {
    const link = event.target instanceof Element ? event.target.closest("a[href]") : null;
    if (link && isOtherScreen(link)) {
      event.preventDefault();
      event.stopImmediatePropagation();
    }
  }, true);

  // React mounts and replaces navigation asynchronously; do not change its nodes.
  const observer = new MutationObserver(updateNavigation);
  observer.observe(document.documentElement, {
    childList: true, subtree: true, attributes: true, attributeFilter: ["href"],
  });
  document.addEventListener("DOMContentLoaded", updateNavigation, { once: true });
})();
