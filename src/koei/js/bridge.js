// Runs inside the web player. It reports to Python with prefixed console
// messages, keeping a reference to the native console in case the page
// replaces it.
(() => {
  if (window.__player) { return; }
  const log = console.log.bind(console);
  const send = (kind, data) => log('%PREFIX%' + JSON.stringify({kind, data}));
  let music = null;
  let queueKey = '';

  const compact = (item) => {
    const a = item.attributes || {};
    const play = a.playParams || {};
    return {
      id: item.id || '',
      type: item.type || '',
      href: item.href || '',
      title: a.name || item.title || '',
      artist: a.artistName || a.curatorName || item.artistName || '',
      album: a.albumName || item.albumName || '',
      duration: (a.durationInMillis || item.playbackDuration || 0) / 1000,
      artwork: (a.artwork && a.artwork.url) || item.artworkURL || '',
      playable: !!a.playParams,
      catalogId: play.catalogId || ''
    };
  };

  const pushState = () => {
    if (!music) { return; }
    const item = music.nowPlayingItem;
    send('state', {
      authorized: !!music.isAuthorized,
      previewOnly: !!music.previewOnly,
      playback: music.playbackState || 0,
      position: music.currentPlaybackTime || 0,
      duration: music.currentPlaybackDuration || 0,
      volume: music.volume,
      shuffle: music.shuffleMode === 1,
      repeat: music.repeatMode || 0,
      item: item ? compact(item) : null
    });
    const queue = music.queue || {};
    const items = queue.items || [];
    const key = queue.position + '|' + items.map(i => i.id).join();
    if (key !== queueKey) {
      queueKey = key;
      send('queue', {position: queue.position, items: items.map(compact)});
    }
  };

  const describe = (error) => String(
    (error && (error.message || error.description || error.name)) || error);

  const commands = {
    play: () => music.play(),
    pause: () => music.pause(),
    stop: () => music.stop(),
    next: () => music.skipToNextItem(),
    previous: () => music.skipToPreviousItem(),
    seek: (seconds) => music.seekToTime(seconds),
    volume: (value) => { music.volume = value; },
    shuffle: (enabled) => { music.shuffleMode = enabled ? 1 : 0; },
    repeat: (mode) => { music.repeatMode = mode; },
    jump: (index) => music.changeToMediaAtIndex(index),
    playSongs: async (ids, catalogIds, start) => {
      const options = {startWith: start, startPlaying: true};
      try {
        await music.setQueue({...options, songs: ids});
      } catch (error) {
        // Some library items only resolve through their catalog version.
        if (ids.join() === catalogIds.join()) { throw error; }
        await music.setQueue({...options, songs: catalogIds});
      }
      if (!music.isPlaying) { await music.play(); }
    }
  };

  window.__player = {
    command: async (name, args) => {
      try {
        if (!music) { throw new Error('MusicKit is not ready'); }
        await commands[name](...args);
      } catch (error) {
        send('error', describe(error));
      }
      pushState();
    },
    request: async (id, path, params) => {
      try {
        const storefront = music.storefrontId ||
          music.storefrontCountryCode || 'us';
        const reply = await music.api.music(
          path.replace('{storefront}', storefront), params);
        let body = reply.data || {};
        // Search replies hold one group for each requested type.
        if (body.results) { body = Object.values(body.results)[0] || {}; }
        send('reply', {
          id, items: (body.data || []).map(compact), next: body.next || ''});
      } catch (error) {
        send('reply', {id, error: describe(error)});
      }
    }
  };

  const checkSupport = async () => {
    const mime = 'audio/mp4; codecs="mp4a.40.2"';
    const aac = !!window.MediaSource && MediaSource.isTypeSupported(mime);
    let widevine = false;
    try {
      const access = await navigator.requestMediaKeySystemAccess(
        'com.widevine.alpha',
        [{initDataTypes: ['cenc'], audioCapabilities: [{contentType: mime}]}]);
      await access.createMediaKeys();
      widevine = true;
    } catch (error) { /* Not available. */ }
    send('support', {aac, widevine});
  };

  const events = ['playbackStateDidChange', 'nowPlayingItemDidChange',
    'queueItemsDidChange', 'queuePositionDidChange',
    'authorizationStatusDidChange', 'shuffleModeDidChange',
    'repeatModeDidChange', 'playbackVolumeDidChange'];

  const timer = setInterval(() => {
    try { music = window.MusicKit.getInstance() || null; } catch (e) { }
    if (!music) { return; }
    clearInterval(timer);
    events.forEach(name => music.addEventListener(name, pushState));
    send('ready', {authorized: !!music.isAuthorized});
    pushState();
    checkSupport();
    setInterval(pushState, 500);
  }, 300);
})();
