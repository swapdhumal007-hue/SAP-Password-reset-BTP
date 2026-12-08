export type PortalMode = "dev" | "prd";

/**
 * Two portal URLs:
 *   /dev  development: client can be chosen (100, 200, 400)
 *   /prd  production:  client fixed to 100
 *
 * Any other path (including "/") is normalised to /dev.
 */
export function resolvePortalMode(): PortalMode {
  const raw = window.location.pathname;
  const path = raw.replace(/\/+$/, "").toLowerCase() || "/";

  if (path === "/prd") {
    if (raw !== "/prd") {
      window.history.replaceState(null, "", "/prd");
    }
    return "prd";
  }

  if (path !== "/dev") {
    window.history.replaceState(null, "", "/dev");
  }
  return "dev";
}

export const DEV_CLIENTS = ["100", "200", "400"] as const;
export const PRD_CLIENT = "100";
