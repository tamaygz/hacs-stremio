/**
 * Stremio Stream Dialog
 * 
 * Modal dialog to display available streams for a media item
 * with clipboard copy functionality.
 * 
 * @customElement stremio-stream-dialog
 * @extends LitElement
 */

// Safe LitElement access - wait for HA frontend to be ready
const loadCardHelpers = async () => {
  if (customElements.get("ha-panel-lovelace")) {
    return {
      LitElement: Object.getPrototypeOf(customElements.get("ha-panel-lovelace")),
      html: Object.getPrototypeOf(customElements.get("ha-panel-lovelace")).prototype.html,
      css: Object.getPrototypeOf(customElements.get("ha-panel-lovelace")).prototype.css,
    };
  }
  
  await customElements.whenDefined("ha-panel-lovelace");
  const Lit = Object.getPrototypeOf(customElements.get("ha-panel-lovelace"));
  return { LitElement: Lit, html: Lit.prototype.html, css: Lit.prototype.css };
};

const { LitElement, html, css } = await loadCardHelpers();

class StremioStreamDialog extends LitElement {
  static get properties() {
    return {
      hass: { type: Object },
      open: { type: Boolean },
      mediaItem: { type: Object },
      streams: { type: Array },
      appleTvEntity: { type: String },
      showCopy: { type: Boolean },
      resumePosition: { type: Number },
      _loading: { type: Boolean },
      _copiedIndex: { type: Number },
      _handingOver: { type: Boolean },
    };
  }

  static get styles() {
    return css`
      :host {
        display: block;
      }

      .overlay {
        position: fixed;
        top: 0;
        left: 0;
        right: 0;
        bottom: 0;
        background: rgba(0, 0, 0, 0.7);
        display: flex;
        align-items: center;
        justify-content: center;
        z-index: 1000;
        opacity: 0;
        visibility: hidden;
        transition: opacity 0.3s ease, visibility 0.3s ease;
      }

      .overlay.open {
        opacity: 1;
        visibility: visible;
      }

      .dialog {
        background: var(--card-background-color);
        border-radius: 12px;
        max-width: 500px;
        width: 95%;
        max-height: 80vh;
        overflow: hidden;
        display: flex;
        flex-direction: column;
        transform: scale(0.9);
        transition: transform 0.3s ease;
      }

      .overlay.open .dialog {
        transform: scale(1);
      }

      .dialog-header {
        padding: 16px 20px;
        border-bottom: 1px solid var(--divider-color);
        display: flex;
        align-items: center;
        justify-content: space-between;
      }

      .handover-status,
      .resume-hint {
        display: flex;
        align-items: center;
        gap: 10px;
        margin: 12px 20px 0;
        padding: 10px 12px;
        border-radius: 12px;
        background: rgba(var(--rgb-primary-color, 3, 169, 244), 0.12);
        color: var(--primary-text-color);
        font-size: 0.9em;
      }

      .handover-status ha-circular-progress {
        --md-circular-progress-size: 20px;
        flex: none;
      }

      .action-btn[disabled] {
        opacity: 0.5;
        cursor: progress;
      }

      .resume-hint ha-icon {
        --mdc-icon-size: 20px;
        color: var(--primary-color);
        flex: none;
      }

      .dialog-header h3 {
        margin: 0;
        font-size: 1.1em;
        color: var(--primary-text-color);
      }

      .close-btn {
        background: none;
        border: none;
        cursor: pointer;
        padding: 4px;
        border-radius: 50%;
        display: flex;
        align-items: center;
        justify-content: center;
      }

      .close-btn:hover {
        background: var(--secondary-background-color);
      }

      .close-btn ha-icon {
        color: var(--secondary-text-color);
      }

      .dialog-content {
        padding: 16px 20px;
        overflow-y: auto;
        flex: 1;
      }

      .stream-list {
        display: flex;
        flex-direction: column;
        gap: 8px;
      }

      .stream-item {
        background: var(--secondary-background-color);
        border-radius: 8px;
        padding: 12px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 12px;
      }

      .stream-info {
        flex: 1;
        min-width: 0;
      }

      .stream-name {
        font-weight: 500;
        color: var(--primary-text-color);
        margin-bottom: 6px;
        display: -webkit-box;
        -webkit-line-clamp: 2;
        -webkit-box-orient: vertical;
        overflow: hidden;
        word-break: break-word;
        line-height: 1.3;
      }

      .stream-meta {
        font-size: 0.8em;
        color: var(--secondary-text-color);
        display: flex;
        gap: 6px;
        flex-wrap: wrap;
        align-items: center;
      }

      .stream-meta-item {
        display: inline-flex;
        align-items: center;
        gap: 3px;
        background: var(--card-background-color);
        padding: 2px 6px;
        border-radius: 4px;
        font-size: 0.85em;
        white-space: nowrap;
      }

      .stream-meta-item ha-icon {
        --mdc-icon-size: 12px;
      }

      .stream-actions {
        display: flex;
        gap: 8px;
      }

      .action-btn {
        background: var(--primary-color);
        color: var(--text-primary-color);
        border: none;
        border-radius: 6px;
        padding: 8px 12px;
        cursor: pointer;
        font-size: 0.85em;
        display: flex;
        align-items: center;
        gap: 4px;
        transition: all 0.2s ease;
      }

      .action-btn:hover {
        filter: brightness(1.1);
      }

      .action-btn.secondary {
        background: var(--card-background-color);
        color: var(--primary-text-color);
        border: 1px solid var(--divider-color);
      }

      .action-btn.success {
        background: var(--success-color, #4caf50);
      }

      .action-btn ha-icon {
        --mdc-icon-size: 16px;
      }

      .loading {
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        padding: 40px;
        color: var(--secondary-text-color);
      }

      .loading ha-circular-progress {
        margin-bottom: 16px;
      }

      .empty {
        text-align: center;
        padding: 40px;
        color: var(--secondary-text-color);
      }

      .empty ha-icon {
        --mdc-icon-size: 48px;
        margin-bottom: 12px;
        opacity: 0.5;
      }

      .quality-badge {
        background: var(--primary-color);
        color: var(--text-primary-color);
        padding: 2px 6px;
        border-radius: 4px;
        font-size: 0.75em;
        font-weight: 500;
      }

      .quality-badge.hd {
        background: #2196f3;
      }

      .quality-badge.fhd {
        background: #4caf50;
      }

      .quality-badge.uhd {
        background: #9c27b0;
      }
    `;
  }

  constructor() {
    super();
    this.open = false;
    this.streams = [];
    this.showCopy = true;
    this.resumePosition = 0;
    this._loading = false;
    this._copiedIndex = -1;
    this._handingOver = false;
    // Bind keyboard handler for cleanup
    this._handleKeyDown = this._handleKeyDown.bind(this);
  }

  connectedCallback() {
    super.connectedCallback();
    document.addEventListener('keydown', this._handleKeyDown);
  }

  // Lifecycle: cleanup timers and event listeners when element is removed
  disconnectedCallback() {
    super.disconnectedCallback();
    document.removeEventListener('keydown', this._handleKeyDown);
    if (this._copiedTimeout) {
      clearTimeout(this._copiedTimeout);
    }
  }

  _handleKeyDown(e) {
    if (this.open && e.key === 'Escape') {
      this._close();
    }
  }

  async _copyToClipboard(url, index) {
    try {
      // Method 1: Modern clipboard API
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(url);
        this._showCopied(index);
        return;
      }

      // Method 2: Fallback using execCommand
      const textArea = document.createElement('textarea');
      textArea.value = url;
      textArea.style.position = 'fixed';
      textArea.style.left = '-999999px';
      document.body.appendChild(textArea);
      textArea.focus();
      textArea.select();

      try {
        document.execCommand('copy');
        this._showCopied(index);
      } finally {
        document.body.removeChild(textArea);
      }
    } catch (err) {
      console.error('Failed to copy:', err);
      // Fallback: Fire event for HA to handle
      this._fireUrlEvent(url);
    }
  }

  _showCopied(index) {
    this._copiedIndex = index;
    // Store timeout ID for cleanup
    this._copiedTimeout = setTimeout(() => {
      this._copiedIndex = -1;
    }, 2000);
  }

  _fireUrlEvent(url) {
    // Fire event for HA to create notification or input_text
    const event = new CustomEvent('hass-notification', {
      bubbles: true,
      composed: true,
      detail: {
        message: `Stream URL: ${url}`,
        duration: 10000,
      },
    });
    this.dispatchEvent(event);

    // Also try to set input_text if available
    if (this.hass) {
      this.hass.callService('input_text', 'set_value', {
        entity_id: 'input_text.stremio_stream_url',
        value: url,
      }).catch(() => {
        // Input text might not exist, that's okay
      });
    }
  }

  _playOnAppleTv(stream) {
    if (!this.hass || this._handingOver) return;

    // Send device_id only when the card sets one; otherwise the service uses
    // the Apple TV entity configured in the integration options.
    const data = { stream_url: stream.url };
    if (this.appleTvEntity) {
      data.device_id = this.appleTvEntity;
    }
    // Lets the integration record the title in Stremio's Continue Watching
    // and save progress while VLC plays
    const media = this.mediaItem || {};
    const isSeries = media.type === 'series';
    const season = Number(media.season);
    const episode = Number(media.episode);
    const hasEpisode = Number.isInteger(season) && season >= 1
      && Number.isInteger(episode) && episode >= 1;
    // A series needs its episode: the service rejects a series media_id without one
    if (media.imdb_id && (!isSeries || hasEpisode)) {
      data.media_id = media.imdb_id;
      data.media_type = isSeries ? 'series' : 'movie';
      if (isSeries) {
        data.season = season;
        data.episode = episode;
      }
      // Shown as now playing straight away, before Stremio has the title
      if (media.title) data.title = String(media.title);
      if (typeof media.poster === 'string' && media.poster) data.poster = media.poster;
    }
    // Waking a sleeping Apple TV and waiting for VLC can take up to a minute
    this._handingOver = true;
    this.hass.callService('stremio', 'handover_to_apple_tv', data).then(() => {
      this._handingOver = false;
    }).catch((err) => {
      this._handingOver = false;
      console.warn('[Stremio] Apple TV handover failed:', err);
      // Show the reason (e.g. no Apple TV configured) instead of failing silently
      this.dispatchEvent(new CustomEvent('hass-notification', {
        bubbles: true,
        composed: true,
        detail: {
          message: `Apple TV handover failed: ${err?.message || 'unknown error'}`,
          duration: 8000,
        },
      }));
    });
  }

  _getQualityClass(quality) {
    if (!quality) return '';
    const q = quality.toLowerCase();
    if (q.includes('2160') || q.includes('4k') || q.includes('uhd')) return 'uhd';
    if (q.includes('1080') || q.includes('fhd')) return 'fhd';
    if (q.includes('720') || q.includes('hd')) return 'hd';
    return '';
  }

  _close() {
    this.open = false;
    this.dispatchEvent(new CustomEvent('close'));
  }

  _handleOverlayClick(e) {
    if (e.target === e.currentTarget) {
      this._close();
    }
  }

  render() {
    return html`
      <div 
        class="overlay ${this.open ? 'open' : ''}" 
        @click=${this._handleOverlayClick}
        role="dialog"
        aria-modal="true"
        aria-labelledby="stream-dialog-title"
        aria-hidden="${!this.open}"
      >
        <div class="dialog">
          <div class="dialog-header">
            <h3 id="stream-dialog-title">
              ${this.mediaItem?.title || 'Available Streams'}
            </h3>
            <button 
              class="close-btn" 
              @click=${this._close}
              aria-label="Close dialog"
            >
              <ha-icon icon="mdi:close"></ha-icon>
            </button>
          </div>

          ${this.resumePosition >= 30 ? html`
            <div class="resume-hint" role="note">
              <ha-icon icon="mdi:history"></ha-icon>
              <span>
                Last stopped at <b>${this._formatPosition(this.resumePosition)}</b>.
                VLC starts from the beginning, so skip ahead once it's playing.
              </span>
            </div>
          ` : ''}

          ${this._handingOver ? html`
            <div class="handover-status" role="status" aria-live="polite">
              <ha-circular-progress active size="small"></ha-circular-progress>
              <span>Sending to Apple TV… If it's asleep, waking it can take up to a minute.</span>
            </div>
          ` : ''}

          <div class="dialog-content">
            ${this._loading ? this._renderLoading() : 
              this.streams.length > 0 ? this._renderStreams() : this._renderEmpty()}
          </div>
        </div>
      </div>
    `;
  }

  _formatPosition(seconds) {
    const total = Math.floor(seconds);
    const h = Math.floor(total / 3600);
    const m = Math.floor((total % 3600) / 60);
    const s = String(total % 60).padStart(2, '0');
    return h > 0 ? `${h}:${String(m).padStart(2, '0')}:${s}` : `${m}:${s}`;
  }

  _renderLoading() {
    return html`
      <div class="loading">
        <ha-circular-progress active></ha-circular-progress>
        <div>Loading streams...</div>
      </div>
    `;
  }

  _renderEmpty() {
    return html`
      <div class="empty">
        <ha-icon icon="mdi:movie-off-outline"></ha-icon>
        <div>No streams available</div>
        <p>Try a different source or check your addons</p>
      </div>
    `;
  }

  _renderStreams() {
    return html`
      <div class="stream-list" role="list" aria-label="Available streams">
        ${this.streams.map((stream, index) => this._renderStreamItem(stream, index))}
      </div>
    `;
  }

  /**
   * Get stream metadata, using pre-parsed data from backend if available.
   * Falls back to client-side parsing for backward compatibility.
   */
  _getStreamMetadata(stream) {
    // Use pre-parsed metadata from stremio_client if available
    if (stream.parsed_metadata) {
      return stream.parsed_metadata;
    }
    
    // Fallback: parse client-side for backward compatibility
    return this._parseStreamMetadataFallback(stream);
  }

  /**
   * Fallback client-side parsing for streams without pre-parsed metadata.
   * This mirrors the logic in stremio_client.py parse_stream_metadata().
   */
  _parseStreamMetadataFallback(stream) {
    const metadata = {
      addon: null,
      size: null,
      seeders: null,
      codec: null,
      hdr: null,
      audio: null,
    };
    
    // Get addon name
    metadata.addon = stream.addon || stream.source || null;
    
    // Combine ALL relevant fields for parsing - addons use different conventions
    // name: "[RD ⚡] Comet 2160p"
    // title: "Comet | ElfHosted | RD" (addon info)
    // description: "📂 23.99 GB ⚙️ HEVC 👤 2025" (detailed metadata)
    // behaviorHints.filename: "Movie.2024.2160p.HEVC.DV.Atmos.mkv"
    const behaviorHints = stream.behaviorHints || {};
    const filename = behaviorHints.filename || '';
    
    const textParts = [
      stream.name || '',
      stream.title || '',
      stream.description || '',
      filename,
    ];
    const text = textParts.filter(p => p).join(' ');
    
    // Extract file size (e.g., "1.5 GB", "15.2GB", "800 MB")
    const sizeMatch = text.match(/(\d+(?:\.\d+)?)\s*(GB|MB|TB)/i);
    if (sizeMatch) {
      metadata.size = `${sizeMatch[1]} ${sizeMatch[2].toUpperCase()}`;
    }
    
    // Extract seeders (e.g., "👤 150", "S: 45", "seeders: 100")
    const seedersMatch = text.match(/(?:👤|⬆️|seeders?[:\s]*|S[:\s]*)(\d+)/i);
    if (seedersMatch) {
      metadata.seeders = seedersMatch[1];
    }
    
    // Extract video codec
    if (/\b(HEVC|H\.?265|x265)\b/i.test(text)) {
      metadata.codec = 'HEVC';
    } else if (/\b(AVC|H\.?264|x264)\b/i.test(text)) {
      metadata.codec = 'x264';
    } else if (/\bAV1\b/i.test(text)) {
      metadata.codec = 'AV1';
    }
    
    // Extract HDR type
    if (/\b(Dolby.?Vision|DV)\b/i.test(text)) {
      metadata.hdr = 'DV';
    } else if (/\bHDR10\+/i.test(text)) {
      metadata.hdr = 'HDR10+';
    } else if (/\bHDR10?\b/i.test(text)) {
      metadata.hdr = 'HDR';
    }
    
    // Extract audio format
    if (/\b(Atmos)\b/i.test(text)) {
      metadata.audio = 'Atmos';
    } else if (/\b(DTS[-:]?X)\b/i.test(text)) {
      metadata.audio = 'DTS-X';
    } else if (/\b(TrueHD)\b/i.test(text)) {
      metadata.audio = 'TrueHD';
    } else if (/\b(DTS[-:]?HD)\b/i.test(text)) {
      metadata.audio = 'DTS-HD';
    }
    
    return metadata;
  }

  /**
   * Get the best display name for a stream.
   * Prefers the actual filename (most informative) over generic addon names.
   * Checks multiple fields as addons use different conventions.
   */
  _getStreamDisplayName(stream, index) {
    // 1. Prefer behaviorHints.filename - this is the actual release name
    const behaviorHints = stream.behaviorHints || {};
    if (behaviorHints.filename) {
      let name = behaviorHints.filename;
      // Remove common video extensions
      name = name.replace(/\.(mkv|mp4|avi|webm|m4v)$/i, '');
      return name;
    }
    
    // 2. Check description - some addons put detailed release info here
    // Look for patterns like "Fallout.S01E02.2160p.WEB..." in description
    if (stream.description) {
      // Match common release name patterns (starts with title, has resolution)
      const releasePattern = /^[\w\.\-]+\.(S\d{2}E\d{2}\.)?(\d{3,4}p|4K|2160|1080|720)/i;
      if (releasePattern.test(stream.description)) {
        return stream.description.split('\n')[0].trim();
      }
      // Or if description is long and looks like a filename (has dots as separators)
      const descFirstLine = stream.description.split('\n')[0].trim();
      if (descFirstLine.length > 20 && (descFirstLine.match(/\./g) || []).length >= 3) {
        return descFirstLine;
      }
    }
    
    // 3. Fall back to name or title
    return stream.name || stream.title || `Stream ${index + 1}`;
  }

  _renderStreamItem(stream, index) {
    // Debug: log first stream's structure to see available fields
    if (index === 0) {
      console.log('[Stream Dialog] Stream object structure:', {
        name: stream.name,
        title: stream.title,
        description: stream.description,
        behaviorHints: stream.behaviorHints,
        parsed_metadata: stream.parsed_metadata,
        addon: stream.addon,
        allKeys: Object.keys(stream),
      });
    }
    
    const isCopied = this._copiedIndex === index;
    const streamName = this._getStreamDisplayName(stream, index);
    const meta = this._getStreamMetadata(stream);

    return html`
      <div class="stream-item" role="listitem">
        <div class="stream-info">
          <div class="stream-name">
            ${streamName}
            ${stream.quality ? html`
              <span class="quality-badge ${this._getQualityClass(stream.quality)}">
                ${stream.quality}
              </span>
            ` : ''}
          </div>
          <div class="stream-meta">
            ${meta.addon ? html`
              <span class="stream-meta-item">
                <ha-icon icon="mdi:puzzle"></ha-icon>
                ${meta.addon}
              </span>
            ` : ''}
            ${meta.size ? html`
              <span class="stream-meta-item">
                <ha-icon icon="mdi:file"></ha-icon>
                ${meta.size}
              </span>
            ` : ''}
            ${meta.seeders ? html`
              <span class="stream-meta-item">
                <ha-icon icon="mdi:account-group"></ha-icon>
                ${meta.seeders}
              </span>
            ` : ''}
            ${meta.codec ? html`
              <span class="stream-meta-item">${meta.codec}</span>
            ` : ''}
            ${meta.hdr ? html`
              <span class="stream-meta-item">${meta.hdr}</span>
            ` : ''}
            ${meta.audio ? html`
              <span class="stream-meta-item">${meta.audio}</span>
            ` : ''}
          </div>
        </div>

        <div class="stream-actions" role="group" aria-label="Stream actions">
          ${this.showCopy ? html`
            <button 
              class="action-btn secondary ${isCopied ? 'success' : ''}"
              @click=${() => this._copyToClipboard(stream.url, index)}
              aria-label="${isCopied ? 'Copied to clipboard' : `Copy ${streamName} URL to clipboard`}"
            >
              <ha-icon icon="${isCopied ? 'mdi:check' : 'mdi:content-copy'}"></ha-icon>
              ${isCopied ? 'Copied!' : 'Copy'}
            </button>
          ` : ''}
          <button 
            class="action-btn"
            ?disabled=${this._handingOver}
            @click=${() => this._playOnAppleTv(stream)}
            aria-label="Send ${streamName} to Apple TV"
          >
            <ha-icon icon="mdi:apple"></ha-icon>
          </button>
        </div>
      </div>
    `;
  }
}

// Guard against duplicate registration
if (!customElements.get('stremio-stream-dialog')) {
  customElements.define('stremio-stream-dialog', StremioStreamDialog);
}

// Global helper to open the dialog
window.StremioStreamDialog = {
  /**
   * @param {object} [options]
   * @param {boolean} [options.showCopy=true] Show the Copy URL button
   * @param {number} [options.resumePosition] Seconds where playback last stopped
   */
  show(hass, mediaItem, streams, appleTvEntity, options = {}) {
    let dialog = document.querySelector('stremio-stream-dialog');
    if (!dialog) {
      dialog = document.createElement('stremio-stream-dialog');
      document.body.appendChild(dialog);
    }
    dialog.hass = hass;
    dialog.mediaItem = mediaItem;
    dialog.streams = streams || [];
    dialog.appleTvEntity = appleTvEntity;
    dialog.showCopy = options.showCopy !== false;
    dialog.resumePosition = options.resumePosition || 0;
    dialog.open = true;
    return dialog;
  },

  hide() {
    const dialog = document.querySelector('stremio-stream-dialog');
    if (dialog) {
      dialog.open = false;
    }
  },
};
