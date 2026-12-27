// Runs inside the web player. It reports to Python with prefixed console
// messages, keeping a reference to the native console in case the page
// replaces it.
(() => {
  if (window.__player) { return; }
  const log = console.log.bind(console);
  const send = (kind, data) => log('%PREFIX%' + JSON.stringify({kind, data}));
  let music = null;
  let queueKey = '';

  // While a song loads its duration may be infinite, which JSON cannot hold.
  const finite = (value) => (Number.isFinite(value) ? value : 0);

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
      duration: finite(a.durationInMillis || item.playbackDuration) / 1000,
      artwork: (a.artwork && a.artwork.url) || item.artworkURL || '',
      released: a.releaseDate || '',
      disc: a.discNumber || 0,
      track: a.trackNumber || 0,
      playable: !!a.playParams,
      catalogId: play.catalogId || ''
    };
  };

  const pushState = () => {
    if (!music) { return; }
    const item = music.nowPlayingItem ? compact(music.nowPlayingItem) : null;
    send('state', {
      authorized: !!music.isAuthorized,
      previewOnly: !!music.previewOnly,
      playback: music.playbackState || 0,
      position: finite(music.currentPlaybackTime),
      duration: finite(music.currentPlaybackDuration) ||
        (item ? item.duration : 0),
      volume: music.volume,
      shuffle: music.shuffleMode === 1,
      repeat: music.repeatMode || 0,
      item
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

  // Request to start a song, while it is being prepared. That takes several
  // steps, and without this a stop or pause between two of them would be
  // undone by the next one.
  let starting = null;

  const newRequest = () => {
    starting = {halt: ''};
    return starting;
  };

  const halt = (name) => {
    if (starting) { starting.halt = name; }
    return music[name]();
  };

  const begin = async (request, index) => {
    const wanted = () => starting === request && !request.halt;
    try {
      if (wanted()) { await music.changeToMediaAtIndex(index); }
      if (wanted() && !music.isPlaying) { await music.play(); }
    } catch (error) {
      // Interrupting the start is not a failure.
      if (wanted()) { throw error; }
    } finally {
      if (starting === request) {
        starting = null;
        if (request.halt) { await music[request.halt](); }
      }
    }
  };

  // Songs added in each request.
  const CHUNK = 100;
  // Playback states in which the whole queue has been played.
  const FINISHED = [5, 10];

  // Add songs with playNext or playLater. A single unknown song makes the
  // whole request fail, so the others are then added in smaller groups.
  const addSongs = async (method, ids, catalogIds, errors) => {
    try {
      await music[method]({songs: ids});
      return;
    } catch (error) {
      const unknown = describe(error).includes('NOT_FOUND');
      const sameIds = ids.join() === catalogIds.join();
      if (!unknown || (sameIds && ids.length === 1)) {
        errors.push(error);
        return;
      }
      if (!sameIds) {
        // Some library items only resolve through their catalog version.
        await addSongs(method, catalogIds, catalogIds, errors);
        return;
      }
    }
    await addGroups(method, ids, catalogIds, Math.ceil(ids.length / 2),
      errors, () => {});
  };

  const addGroups = async (method, ids, catalogIds, size, errors, added) => {
    const starts = [];
    for (let i = 0; i < ids.length; i += size) { starts.push(i); }
    // Each group goes right after the current song, before the previous one.
    if (method === 'playNext') { starts.reverse(); }
    for (const i of starts) {
      await addSongs(
        method, ids.slice(i, i + size), catalogIds.slice(i, i + size),
        errors);
      await added();
    }
  };

  const enqueue = async (ids, catalogIds, next) => {
    const first = music.queue.length;
    const idle = !first || FINISHED.includes(music.playbackState);
    const errors = [];
    let request = idle ? newRequest() : null;
    await addGroups(
      next && !idle ? 'playNext' : 'playLater', ids, catalogIds, CHUNK,
      errors, async () => {
        if (!request || music.queue.length === first) { return; }
        const current = request;
        request = null;
        try { await begin(current, first); }
        catch (error) { errors.push(error); }
      });
    if (request && starting === request) { starting = null; }
    if (errors.length) { throw errors.pop(); }
  };

  // Additions wait for the previous ones, to keep their order.
  let adding = Promise.resolve();

  const commands = {
    play: () => {
      if (starting) { starting.halt = ''; }
      return music.play();
    },
    pause: () => halt('pause'),
    stop: () => halt('stop'),
    next: () => music.skipToNextItem(),
    previous: () => music.skipToPreviousItem(),
    seek: (seconds) => music.seekToTime(seconds),
    volume: (value) => { music.volume = value; },
    shuffle: (enabled) => { music.shuffleMode = enabled ? 1 : 0; },
    repeat: (mode) => { music.repeatMode = mode; },
    jump: (index) => begin(newRequest(), index),
    enqueue: (ids, catalogIds, next) => {
      const addition = adding.then(() => enqueue(ids, catalogIds, next));
      adding = addition.catch(() => {});
      return addition;
    },
    // Keep only the given positions of the queue, in that order. "expected"
    // has the songs that the user was seeing, in case they have changed.
    arrange: async (expected, order) => {
      const queue = music.queue;
      const items = queue.items;
      if (items.map(i => i.id).join() !== expected.join()) { return; }
      const position = queue.position;
      const write = (current) => {
        queue.splice(0, items.length, order.map(i => items[i]));
        queue.position = current;
      };
      const kept = order.indexOf(position);
      if (kept >= 0 || position < 0) {
        write(kept);
        return;
      }
      // The current song is removed, so the following one takes its place.
      const following = order.findIndex(i => i > position);
      if (following >= 0 && (starting || music.isPlaying)) {
        write(following);
        await begin(newRequest(), following);
        return;
      }
      await halt('stop');
      write(following >= 0 ? following : order.length - 1);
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
