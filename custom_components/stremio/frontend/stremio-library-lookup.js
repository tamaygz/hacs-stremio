/**
 * Library progress lookup shared by the browse and recommendations cards.
 *
 * Reads the Stremio library sensor's `items` attribute and merges progress and
 * watched info into catalog items. Lookup state is cached on the card instance
 * so cards bound to different accounts don't share it.
 */

function findLibrarySensor(card) {
  const states = card._hass?.states;
  if (!states) return null;
  if (card._librarySensorEntityId && states[card._librarySensorEntityId]) {
    return states[card._librarySensorEntityId];
  }

  const candidates = [];
  if (card.config?.entity?.startsWith('media_player.')) {
    const base = card.config.entity.replace('media_player.', 'sensor.').replace('_stremio', '');
    candidates.push(`${base}_library_count`);
  }
  const ids = Object.keys(states);
  candidates.push(
    ...ids.filter((id) => id.startsWith('sensor.stremio') && id.endsWith('_library_count')),
    ...ids.filter((id) => id.includes('stremio') && id.includes('library_count')),
  );

  card._librarySensorEntityId = candidates.find((id) => states[id]) || null;
  return card._librarySensorEntityId ? states[card._librarySensorEntityId] : null;
}

function libraryItemsByMediaId(card) {
  const items = findLibrarySensor(card)?.attributes?.items;
  if (!Array.isArray(items)) return null;
  if (card._libraryItemsRef === items) return card._libraryItemsByMediaId;

  const byId = new Map();
  for (const libraryItem of items) {
    if (!libraryItem || typeof libraryItem !== 'object') continue;
    if (libraryItem.imdb_id) byId.set(libraryItem.imdb_id, libraryItem);
    if (libraryItem.id) byId.set(libraryItem.id, libraryItem);
  }
  card._libraryItemsRef = items;
  card._libraryItemsByMediaId = byId;
  return byId;
}

export function enrichWithLibraryData(card, item, mediaId) {
  const libraryItem = mediaId ? libraryItemsByMediaId(card)?.get(mediaId) : null;
  if (!libraryItem) return item;

  return {
    ...item,
    progress_percent: libraryItem.progress_percent || 0,
    progress: libraryItem.progress || 0,
    duration: libraryItem.duration || 0,
    season: libraryItem.season || libraryItem.last_season,
    episode: libraryItem.episode || libraryItem.last_episode,
    last_season: libraryItem.last_season || libraryItem.season,
    last_episode: libraryItem.last_episode || libraryItem.episode,
    flagged_watched: libraryItem.flagged_watched || 0,
    in_library: true,
  };
}
