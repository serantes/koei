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

  // Only the requests that ask for the albums of the songs have it.
  const albumReleased = (item) =>
    item.relationships?.albums?.data?.[0]?.attributes?.releaseDate || '';

  // The current song also has the fields that only its details show.
  const describeSong = (item) => {
    const a = item.attributes || {};
    return {
      ...compact(item),
      albumArtist: a.albumArtistName || '',
      composer: a.composerName || '',
      genres: a.genreNames || [],
      isrc: a.isrc || ''
    };
  };

  // Song of the previous session and its time, until something is played.
  let prepared = null;

  const preparedItem = () => {
    const item = music.queue.items[music.queue.position];
    return prepared && !music.nowPlayingItem && item &&
      item.id === prepared.id ? item : null;
  };

  const pushState = () => {
    if (!music) { return; }
    const waiting = preparedItem();
    const current = music.nowPlayingItem || waiting;
    const item = current ? describeSong(current) : null;
    send('state', {
      authorized: !!music.isAuthorized,
      previewOnly: !!music.previewOnly,
      playback: music.playbackState || 0,
      position: waiting ? prepared.time : finite(music.currentPlaybackTime),
      duration: (!waiting && finite(music.currentPlaybackDuration)) ||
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

  // Whether the user wants music. MusicKit also stops by itself, for example
  // when the next song fails to load, and then the playback is resumed.
  let wantsMusic = false;

  // Milliseconds without progress after which the playback is resumed: when
  // the player is stopped, and when it says that it is playing or loading.
  // Each failed attempt adds "delay", and after "attempts" it gives up.
  const limits = {halted: 6000, stalled: 20000, delay: 5000, attempts: 10};
  // Seconds of music after which the previous failures are forgotten.
  const HEALTHY_SECONDS = 10;
  // Seconds left when a song is considered to be finished.
  const END_MARGIN = 3;

  const progress = {
    id: '', time: 0, duration: 0, seconds: 0, moved: 0, checked: 0,
    failures: 0};
  let lastError = '';

  const newRequest = () => {
    prepared = null;
    wantsMusic = true;
    progress.moved = Date.now();
    starting = {halt: ''};
    return starting;
  };

  const halt = (name) => {
    wantsMusic = false;
    if (name === 'stop') { prepared = null; }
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

  // Play a song from a point other than its start.
  const beginAt = async (index, time) => {
    const request = newRequest();
    const item = music.queue.items[index];
    const options = music._mediaItemPlayback &&
      music._mediaItemPlayback.playOptions;
    if (time && item && options && options.set) {
      // Internal to MusicKit. It avoids hearing the start of the song.
      options.set(item.id, {startTime: time});
    }
    await begin(request, index);
    if (time && wantsMusic && !request.halt && !starting &&
        Math.abs(finite(music.currentPlaybackTime) - time) > 3) {
      await music.seekToTime(time);
    }
  };

  // Position of the queue from which to resume, or -1 if it has ended.
  const resumeIndex = (finished) => {
    const queue = music.queue;
    if (finished && music.repeatMode === 1) { return queue.position; }
    // A song is tried again before going on to the next one.
    if (finished || progress.failures % 2 === 0) {
      return queue.nextPlayableItemIndex;
    }
    return Math.max(queue.position, 0);
  };

  const resume = async (state) => {
    const item = music.queue.items[music.queue.position];
    const same = !!item && item.id === progress.id;
    const finished = same && progress.duration > 0 &&
      progress.duration - progress.time < END_MARGIN;
    progress.failures += 1;
    if (progress.failures > limits.attempts) {
      wantsMusic = false;
      send('stuck', lastError || 'state ' + state);
      return;
    }
    const index = resumeIndex(finished);
    send('resumed', {state, finished, index, failures: progress.failures,
      position: music.queue.position, error: lastError});
    if (index < 0) {
      wantsMusic = false;
      return;
    }
    const time = !finished && same && index === music.queue.position ?
      progress.time : 0;
    try { await beginAt(index, time); }
    catch (error) { lastError = describe(error); }
  };

  // Resume the playback if it stops without the user asking for it.
  const watch = () => {
    const now = Date.now();
    const state = music.playbackState;
    const time = finite(music.currentPlaybackTime);
    // The computer was suspended, so the player needs some time too.
    if (now - progress.checked > 5000) { progress.moved = now; }
    progress.checked = now;
    // What is done in the page itself, when its window is open.
    if (navigator.userActivation && navigator.userActivation.isActive) {
      if (state === 2) { wantsMusic = true; }
      if ((state === 3 || state === 4) && !starting) { wantsMusic = false; }
    }
    if (state === 10 && !starting) { wantsMusic = false; }
    const item = music.nowPlayingItem;
    if (state === 2 && item &&
        (time !== progress.time || item.id !== progress.id)) {
      progress.seconds += item.id === progress.id ?
        Math.min(Math.max(time - progress.time, 0), 1) : 0;
      Object.assign(progress, {id: item.id, time, moved: now,
        duration: finite(music.currentPlaybackDuration)});
      if (progress.seconds >= HEALTHY_SECONDS) {
        progress.failures = 0;
        lastError = '';
      }
      return;
    }
    if (!wantsMusic || !music.queue.length || navigator.onLine === false) {
      progress.moved = now;
      return;
    }
    const halted = !starting && [0, 3, 4, 5].includes(state);
    const limit = (halted ? limits.halted : limits.stalled) +
      progress.failures * limits.delay;
    if (now - progress.moved >= limit) {
      progress.moved = now;
      progress.seconds = 0;
      resume(state);
    }
  };

  // Songs added in each request.
  const CHUNK = 100;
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
    // Between two songs the state is also 5, for a moment.
    const idle = !first || music.playbackState === 10 ||
      (music.playbackState === 5 && !wantsMusic);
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

  // Play other songs instead of those of the queue.
  const replace = async (ids, catalogIds) => {
    const queue = music.queue;
    if (queue.length) {
      await halt('stop');
      queue.splice(0, queue.items.length, []);
      queue.position = -1;
    }
    await enqueue(ids, catalogIds, false);
  };

  // Fill the queue with that of the previous session.
  const restore = async (ids, catalogIds, position, time, play) => {
    if (music.queue.length) { return; }
    const errors = [];
    await addGroups(
      'playLater', ids, catalogIds, CHUNK, errors, () => {});
    // Some songs may be missing now, so the current one is looked for.
    const items = music.queue.items;
    const wanted = [ids[position], catalogIds[position]];
    let index = -1;
    items.forEach((item, i) => {
      if (i <= position && wanted.includes(item.id)) { index = i; }
    });
    if (index < 0) {
      index = Math.min(Math.max(position, 0), items.length - 1);
      time = 0;
    }
    if (index >= 0 && !starting && !music.nowPlayingItem) {
      if (play) {
        await beginAt(index, time);
      } else {
        music.queue.position = index;
        prepared = {id: items[index].id, time};
      }
    }
    if (errors.length) { throw errors.pop(); }
  };

  const skip = (name) => {
    prepared = null;
    wantsMusic = true;
    progress.moved = Date.now();
    return music[name]();
  };

  // Additions wait for the previous ones, to keep their order.
  let adding = Promise.resolve();

  const commands = {
    play: () => {
      wantsMusic = true;
      progress.failures = 0;
      progress.moved = Date.now();
      if (preparedItem()) {
        return beginAt(music.queue.position, prepared.time);
      }
      if (starting) { starting.halt = ''; }
      return music.play();
    },
    pause: () => halt('pause'),
    stop: () => halt('stop'),
    next: () => skip('skipToNextItem'),
    previous: () => skip('skipToPreviousItem'),
    seek: (seconds) => {
      if (preparedItem()) {
        prepared.time = seconds;
        return null;
      }
      return music.seekToTime(seconds);
    },
    restore: (...session) => {
      adding = adding.then(() => restore(...session));
      const restored = adding;
      adding = adding.catch(() => {});
      return restored;
    },
    volume: (value) => { music.volume = value; },
    shuffle: (enabled) => { music.shuffleMode = enabled ? 1 : 0; },
    repeat: (mode) => { music.repeatMode = mode; },
    jump: (index) => begin(newRequest(), index),
    enqueue: (ids, catalogIds, next) => {
      const addition = adding.then(() => enqueue(ids, catalogIds, next));
      adding = addition.catch(() => {});
      return addition;
    },
    replace: (ids, catalogIds) => {
      const replaced = adding.then(() => replace(ids, catalogIds));
      adding = replaced.catch(() => {});
      return replaced;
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
    limits,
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
          id, next: body.next || '', items: (body.data || []).map(
            item => ({...compact(item), albumReleased: albumReleased(item)}))
        });
      } catch (error) {
        send('reply', {id, error: describe(error)});
      }
    },
    // Not in the documentation of the API, but the web player uses it.
    lyrics: async (id, songId) => {
      try {
        const storefront = music.storefrontId ||
          music.storefrontCountryCode || 'us';
        const reply = await music.api.music(
          `/v1/catalog/${storefront}/songs/${songId}/lyrics`);
        send('reply', {
          id, ttml: reply.data?.data?.[0]?.attributes?.ttml || ''});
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
    music.addEventListener('mediaPlaybackError', (error) => {
      lastError = describe(error);
    });
    // Otherwise MusicKit stops after each song if it doubts the session.
    music.continuous = true;
    send('ready', {authorized: !!music.isAuthorized});
    pushState();
    checkSupport();
    setInterval(() => { pushState(); watch(); }, 500);
  }, 300);
})();
