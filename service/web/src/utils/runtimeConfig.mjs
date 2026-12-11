// Public settings are loaded before the application bundle from runtime-config.js.
// Keep credentials and client secrets in the WAS environment, never in this file.
export function runtimeSetting(name, fallback = '') {
  const config = typeof window !== 'undefined' ? window.__CB_PORTAL_CONFIG__ : null
  const value = config && Object.prototype.hasOwnProperty.call(config, name) ? config[name] : undefined
  return typeof value === 'string' ? value : fallback
}
