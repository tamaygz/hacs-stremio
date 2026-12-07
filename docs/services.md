# Services

## Available Services

Every service accepts an optional `config_entry_id` to target a specific Stremio account; without it, the first configured account is used.

### stremio.get_streams

Get available stream URLs for a specific content item.

**Parameters:**
- `content_id` (required): IMDb ID or content identifier
- `type` (optional): Content type ("movie" or "series")

**Example:**
```yaml
service: stremio.get_streams
data:
  content_id: "tt1234567"
  type: "movie"
```

### stremio.search_library

Search your Stremio library.

**Parameters:**
- `query` (required): Search query string

**Example:**
```yaml
service: stremio.search_library
data:
  query: "Inception"
```

### stremio.add_to_library

Add content to your Stremio library.

**Parameters:**
- `content_id` (required): Content identifier
- `type` (required): "movie" or "series"
- `name` (required): Content name

**Example:**
```yaml
service: stremio.add_to_library
data:
  content_id: "tt1234567"
  type: "movie"
  name: "Inception"
```

### stremio.remove_from_library

Remove content from your Stremio library.

**Parameters:**
- `content_id` (required): Content identifier

**Example:**
```yaml
service: stremio.remove_from_library
data:
  content_id: "tt1234567"
```

### stremio.refresh_library

Force an immediate library refresh to update continue watching, library items, and other data from the Stremio API.

**When to use:**
- To manually refresh data outside of the normal polling interval
- To immediately see library changes made in other Stremio clients

**Automatic Refresh Behavior:**
- The integration automatically refreshes data at the configured polling interval (default: 30 seconds)
- Automatic refresh is also triggered 10 seconds after handover to Apple TV completes
- Library add/remove operations trigger automatic refresh

**Example:**
```yaml
service: stremio.refresh_library
```

### stremio.handover_to_apple_tv

Stream content to Apple TV. When successful, the integration automatically triggers a data refresh after 10 seconds to update the continue watching list with any progress updates from Stremio's backend.

**Parameters:**
- `device_id` (optional): Apple TV media player entity. If omitted, the Apple TV from the integration options is used (entity, AirPlay device name, or discovery). An entity that doesn't exist is an error; it never falls back to another TV.
- `media_id` (optional): IMDb ID to play (defaults to current watching)
- `stream_url` (optional): Direct stream URL
- `media_type` (optional): "movie" (default) or "series"
- `season` / `episode` (optional): Required when `media_type` is "series"
- `method` (optional): "auto", "airplay", "direct", or "vlc". `auto` sends HLS and MP4 to the native player and MKV/WebM to VLC (see [VLC handover](configuration.md#vlc-handover)).
- `track_progress` (optional, default `true`): For VLC handovers, save VLC's playback position to Stremio while it plays (see [VLC progress sync](#vlc-progress-sync)).
- `title` / `poster` (optional): Shown as now playing until Stremio has the title. The cards send them.
- `wake_delay` (optional, VLC only, 0–60 s, default 3): If the Apple TV is off or in standby, the handover turns it on, waits until it reports awake (up to 30 s), then waits `wake_delay` seconds before launching VLC. If VLC doesn't come to the front within 8 s, the link is resent, up to 2 more times. The call returns only after this, so with a sleeping Apple TV it can take up to about a minute.

**Refresh Behavior:**
After a successful handover, the integration waits 10 seconds (to allow Stremio's backend to sync watch progress) and then automatically refreshes the continue watching list and other data from the API.

**Example:**
```yaml
service: stremio.handover_to_apple_tv
data:
  device_id: media_player.living_room_apple_tv
  media_id: "tt1234567"
  method: "auto"
```

#### VLC progress sync

VLC on tvOS can't report back to Stremio, so after a VLC handover the integration follows VLC through the Apple TV integration's now-playing info and saves the position to Stremio. It runs when the handover has a `media_id` (and `season`/`episode` for a series) and `track_progress` is on. The cards' stream dialog sends these.

- **What is saved:** the playback position and duration, through the same playback-state path as `stremio.update_watch_progress`, to the Stremio account the handover used (`config_entry_id`).
- **When:** when you pause, every 60 seconds while playing (if the position moved at least 15 s), and when VLC stops or moves to another file.
- **Finished:** at 92% of the duration the title is marked watched (like `stremio.mark_watched`), which clears its resume point, so it leaves Continue Watching.
- **Resume grace:** VLC always starts at 0:00. For 5 minutes Stremio's saved position is kept while you skip ahead to it; staying before it longer counts as starting over.
- **Not in your library:** the title is recorded the way Stremio's own players do it (removed + temp), so it shows in Continue Watching but not in your library.
- **Limits:** tracking lives in memory. It stops if Home Assistant restarts, or the Stremio entry is reloaded (the current position is saved first). A new handover to the same Apple TV replaces the previous tracker.

### stremio.set_currently_watching

Set a media item as currently watching in Stremio, optionally updating progress.

**Parameters:**
- `media_id` (required): IMDb ID of the media item
- `media_type` (required): "movie" or "series"
- `season` / `episode` (required for series): Episode details
- `progress` (optional): Current progress in seconds
- `duration` (optional): Total duration in seconds
- `fallback_to_watched` (optional): Mark watched if setting currently watching fails (default: false)
- `config_entry_id` (optional): Target a specific Stremio config entry in multi-entry setups

**Note:** A title that isn't in your Stremio library is recorded the way Stremio's own players do it (removed + temp): it shows in Continue Watching but isn't added to the library. If Stremio and Cinemeta don't know the ID, the update fails.

**Example:**
```yaml
service: stremio.set_currently_watching
data:
  media_id: "tt0903747"
  media_type: "series"
  season: 1
  episode: 1
  progress: 120
  duration: 3600
  fallback_to_watched: true
```

### stremio.update_watch_progress

Update watch progress for a media item or episode.

**Parameters:**
- `media_id` (required): IMDb ID of the media item
- `media_type` (required): "movie" or "series"
- `season` / `episode` (required for series): Episode details
- `progress` (required): Current progress in seconds
- `duration` (optional): Total duration in seconds
- `config_entry_id` (optional): Target a specific Stremio config entry in multi-entry setups

**Note:** A title that isn't in your Stremio library is recorded the way Stremio's own players do it (removed + temp): it shows in Continue Watching but isn't added to the library. If Stremio and Cinemeta don't know the ID, the update fails.

**Example:**
```yaml
service: stremio.update_watch_progress
data:
  media_id: "tt0903747"
  media_type: "series"
  season: 1
  episode: 1
  progress: 900
  duration: 3600
```

### stremio.mark_watched

Mark a media item or episode as watched.

**Parameters:**
- `media_id` (required): IMDb ID of the media item
- `media_type` (required): "movie" or "series"
- `season` / `episode` (required for series): Episode details
- `progress` (optional): Current progress in seconds
- `duration` (optional): Total duration in seconds
- `config_entry_id` (optional): Target a specific Stremio config entry in multi-entry setups

**Note:** A title that isn't in your Stremio library is recorded the way Stremio's own players do it (removed + temp): it shows in Continue Watching but isn't added to the library. If Stremio and Cinemeta don't know the ID, the update fails.

**Example:**
```yaml
service: stremio.mark_watched
data:
  media_id: "tt0903747"
  media_type: "series"
  season: 1
  episode: 1
  duration: 3600
```

### stremio.browse_catalog

Browse the Stremio catalog for popular or new movies/series with optional genre filtering.

**Parameters:**
- `media_type` (optional): "movie" or "series" (default: "movie")
- `catalog_type` (optional): "popular", "new", or "genre" (default: "popular")
- `genre` (optional): Genre filter (Action, Drama, Comedy, etc.)
- `skip` (optional): Number of items to skip for pagination (default: 0)
- `limit` (optional): Maximum items to return, 1-100 (default: 50)

**Returns:**
- `items`: List of catalog items with metadata
- `count`: Number of items returned
- `media_type`: The media type that was browsed
- `catalog_type`: The catalog type that was browsed
- `genre`: The genre filter applied (if any)

**Examples:**

Browse popular movies:
```yaml
service: stremio.browse_catalog
data:
  media_type: "movie"
  catalog_type: "popular"
  limit: 20
```

Browse action movies:
```yaml
service: stremio.browse_catalog
data:
  media_type: "movie"
  genre: "Action"
  limit: 50
```

Browse popular TV series:
```yaml
service: stremio.browse_catalog
data:
  media_type: "series"
  catalog_type: "popular"
```

Browse drama series with pagination:
```yaml
service: stremio.browse_catalog
data:
  media_type: "series"
  genre: "Drama"
  skip: 20
  limit: 20
```

### stremio.get_upcoming_episodes

Get air dates for upcoming episodes of TV series in your library. Useful for tracking when new episodes are releasing.

**Parameters:**
- `days_ahead` (optional): Number of days to look ahead, 1-30 (default: 7)

**Returns:**
- `episodes`: List of upcoming episodes with air date info
- `count`: Number of upcoming episodes found
- `days_ahead`: The days_ahead parameter used

**Each episode includes:**
- `series_id`: IMDb ID of the series
- `series_title`: Name of the series
- `poster`: Poster image URL
- `season`: Season number
- `episode`: Episode number
- `episode_title`: Title of the episode
- `air_date`: ISO format air date
- `air_date_formatted`: Human-readable date (YYYY-MM-DD)
- `days_until`: Number of days until the episode airs

**Examples:**

Get episodes airing in the next week:
```yaml
service: stremio.get_upcoming_episodes
data:
  days_ahead: 7
```

Get episodes airing in the next 2 weeks:
```yaml
service: stremio.get_upcoming_episodes
data:
  days_ahead: 14
```

**Automation example - Notify about upcoming episodes:**
```yaml
automation:
  - alias: "Notify upcoming Stremio episodes"
    trigger:
      - platform: time
        at: "09:00:00"
    action:
      - service: stremio.get_upcoming_episodes
        data:
          days_ahead: 1
        response_variable: upcoming
      - condition: template
        value_template: "{{ upcoming.count > 0 }}"
      - service: notify.mobile_app
        data:
          title: "New Episodes Today!"
          message: >
            {% for ep in upcoming.episodes %}
            {{ ep.series_title }} S{{ ep.season }}E{{ ep.episode }}
            {% endfor %}
```

### stremio.get_recommendations

Get personalized content recommendations based on your library preferences. Analyzes genres and content in your library to suggest new content you might enjoy.

**Parameters:**
- `media_type` (optional): Filter by "movie" or "series", omit for both
- `limit` (optional): Maximum recommendations, 1-50 (default: 20)

**Returns:**
- `recommendations`: List of recommended content items
- `count`: Number of recommendations
- `media_type`: The type filter applied (if any)

**Each recommendation includes:**
- `id` / `imdb_id`: Content identifier
- `title` / `name`: Content title
- `type`: "movie" or "series"
- `poster`: Poster image URL
- `year`: Release year
- `genres`: List of genres
- `recommendation_reason`: Why this was recommended (e.g., "Based on your interest in Action")

**Examples:**

Get all recommendations:
```yaml
service: stremio.get_recommendations
data:
  limit: 20
```

Get movie recommendations only:
```yaml
service: stremio.get_recommendations
data:
  media_type: "movie"
  limit: 15
```

Get TV series recommendations:
```yaml
service: stremio.get_recommendations
data:
  media_type: "series"
  limit: 10
```

### stremio.get_similar_content

Find similar movies or shows based on a specific content item. Uses genre matching and metadata to find related content.

**Parameters:**
- `media_id` (required): IMDb ID of the source content (e.g., "tt0903747")
- `limit` (optional): Maximum similar items, 1-30 (default: 10)

**Returns:**
- `similar`: List of similar content items
- `count`: Number of similar items found
- `source_media_id`: The media_id that was used as the source

**Each similar item includes:**
- `id` / `imdb_id`: Content identifier
- `title` / `name`: Content title
- `type`: "movie" or "series"
- `poster`: Poster image URL
- `year`: Release year
- `genres`: List of genres
- `similarity_score`: How similar this item is (higher is more similar)
- `similarity_reason`: Why this item is similar

**Examples:**

Find content similar to Breaking Bad:
```yaml
service: stremio.get_similar_content
data:
  media_id: "tt0903747"
  limit: 10
```

Find content similar to The Dark Knight:
```yaml
service: stremio.get_similar_content
data:
  media_id: "tt0468569"
  limit: 5
```

## Service Automation Examples

See [automations.md](guides/automations.md) for complete automation examples.
