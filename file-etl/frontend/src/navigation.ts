export const ROUTE_CHANGE_EVENT = "app-route-change";

export function navigateTo(route: string) {
  const path = route.replace(/^#?\/?/, "") || "datasets";
  const hash = `#/${path}`;
  if (window.location.hash !== hash) window.location.hash = hash;
  // Embedded browsers may intercept fragment navigation without a hashchange event.
  window.dispatchEvent(new Event(ROUTE_CHANGE_EVENT));
}
