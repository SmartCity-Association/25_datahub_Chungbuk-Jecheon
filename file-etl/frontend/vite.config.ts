import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
export default defineConfig(({ mode }) => {
  const configuredBase =
    process.env.VITE_BASE_PATH ||
    loadEnv(mode, process.cwd(), "VITE_").VITE_BASE_PATH ||
    "/";
  if (!configuredBase.startsWith("/") || /[?#\\]/.test(configuredBase)) {
    throw new Error(
      "VITE_BASE_PATH must be an absolute URL path, such as / or /file-etl/.",
    );
  }
  const prefix = configuredBase.replace(/\/+$/, "");
  const base = `${prefix}/`;
  return {
    base,
    plugins: [react()],
    server: {
      port: 5173,
      proxy: Object.fromEntries(
        ["/api", "/ngsi-ld", "/contexts", "/health"].map((path) => [
          `${prefix}${path}`,
          {
            target: "http://127.0.0.1:8000",
            rewrite: (requestPath: string) =>
              prefix ? requestPath.slice(prefix.length) : requestPath,
          },
        ]),
      ),
    },
  };
});
