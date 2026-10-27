/**
 * Helpers shared by the Stremio cards and their editors.
 */

/**
 * True if entityId is a media_player of the Apple TV integration.
 *
 * Only Apple TV integration entities can launch VLC; the entity registry knows
 * the platform, so e.g. a Music Assistant speaker named after the Apple TV is
 * skipped. Without registry info (older HA) the entity is kept, so a custom
 * choice still works, unless `guess` is set: then it must look like an Apple TV
 * by entity ID or name (used for the editor's quick picks).
 *
 * @param {object} hass
 * @param {string} entityId
 * @param {{guess?: boolean}} [options]
 * @returns {boolean}
 */
export function isAppleTvEntity(hass, entityId, { guess = false } = {}) {
  if (!entityId?.startsWith('media_player.')) return false;
  const platform = hass?.entities?.[entityId]?.platform;
  if (platform) return platform === 'apple_tv';
  if (!guess) return true;
  const attrs = hass?.states?.[entityId]?.attributes || {};
  const id = entityId.toLowerCase();
  const name = (attrs.friendly_name || '').toLowerCase();
  const app = (attrs.app_name || '').toLowerCase();
  const manufacturer = (attrs.manufacturer || '').toLowerCase();
  const model = (attrs.model || '').toLowerCase();
  return id.includes('apple_tv') || id.includes('appletv')
    || name.includes('apple tv') || name.includes('appletv')
    || app.includes('apple tv') || manufacturer.includes('apple')
    || model.includes('apple tv');
}

/**
 * Run the card's open_in_stremio_script, if set, instead of the stremio:// link
 * (e.g. a script that turns on the TV and opens the Stremio app on it).
 *
 * @param {object} hass
 * @param {object} config Card config
 * @returns {boolean} True if a script was started
 */
export function runOpenInStremioScript(hass, config) {
  const script = config?.open_in_stremio_script;
  if (!script || !hass) return false;
  hass.callService('script', 'turn_on', { entity_id: script }).catch((err) => {
    console.warn('[Stremio] open_in_stremio_script failed:', err);
  });
  return true;
}
