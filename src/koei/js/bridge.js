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

  // The artists of the library only have a picture in their version of the
  // catalog, which is in the requests that ask for it.
  const artworkOf = (item) => {
    const catalog = item.relationships?.catalog?.data?.[0];
    return item.attributes?.artwork?.url || item.artworkURL ||
      catalog?.attributes?.artwork?.url || '';
  };

  const compact = (item) => {
    const a = item.attributes || {};
    const play = a.playParams || {};
    const catalog = item.relationships?.catalog?.data?.[0];
    return {
      id: item.id || '',
      type: item.type || '',
      href: item.href || '',
      title: a.name || item.title || '',
      artist: a.artistName || a.curatorName || item.artistName || '',
      album: a.albumName || item.albumName || '',
      duration: finite(a.durationInMillis || item.playbackDuration) / 1000,
      artwork: artworkOf(item),
      released: a.releaseDate || '',
      disc: a.discNumber || 0,
      track: a.trackNumber || 0,
      playable: !!a.playParams,
      explicit: a.contentRating === 'explicit',
      catalogId: play.catalogId || catalog?.id || ''
    };
  };

  // Only the requests that ask for the albums of the songs have it.
  const albumReleased = (item) =>
    item.relationships?.albums?.data?.[0]?.attributes?.releaseDate || '';

  // The searches look at them too.
  const credits = (item) => ({
    albumArtist: item.attributes?.albumArtistName || '',
    composer: item.attributes?.composerName || ''
  });

  // The songs of an album are in the requests that ask for them too. If some
  // are missing, they are asked for apart.
  const tracksOf = (item) => {
    const tracks = item.relationships?.tracks;
    return tracks?.data && !tracks.next ?
      {tracks: tracks.data.map(compact)} : {};
  };

  // What an item is for the user. It is only known if it has been asked for.
  const status = (item) => ({
    added: item.attributes?.dateAdded || '',
    canEdit: !!item.attributes?.canEdit,
    inLibrary: !!item.attributes?.inLibrary,
    favorite: item.attributes?.personalRating === 1
  });

  // The current song also has the fields that only its details show.
  const describeSong = (item) => {
    const a = item.attributes || {};
    return {
      ...compact(item),
      ...credits(item),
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
      // A song that waits for the network is already paused for the user.
      playback: pausesLater && !wantsMusic ? 3 : music.playbackState || 0,
      position: waiting ? prepared.time : finite(music.currentPlaybackTime),
      duration: (!waiting && finite(music.currentPlaybackDuration)) ||
        (item ? item.duration : 0),
      volume: music.volume,
      shuffle: music.shuffleMode === 1,
      repeat: music.repeatMode || 0,
      canUndo: undoable.length > 0,
      canRedo: redoable.length > 0,
      stopsAfterSong,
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

  // Code of the lists without anything, which Apple gives as an error.
  const EMPTY_LIST = '40403';

  // Why Apple has not done what it was asked for.
  const refusalOf = ({title, detail, status}) =>
    Object.assign(new Error(title || detail), {status});

  // Call the API. MusicKit does not fail when Apple refuses to answer: it
  // gives the reasons as if they were the answer.
  const ask = async (path, params) => {
    if (!music) { throw new Error('MusicKit is not ready'); }
    const storefront = music.storefrontId ||
      music.storefrontCountryCode || 'us';
    const reply = await music.api.music(
      path.replace('{storefront}', storefront), params);
    const body = reply.data || {};
    const [problem] = body.errors || [];
    if (problem && !body.data && !body.results &&
        problem.code !== EMPTY_LIST) {
      throw refusalOf(problem);
    }
    return body;
  };

  // Change something in the account of the user. When it goes well Apple may
  // answer nothing, which the usual way of calling the API takes as an error.
  const write = async (method, path, params, content) => {
    if (!music) { throw new Error('MusicKit is not ready'); }
    const reply = await music.api.client.createRequest(
      path, {method, params, body: content || undefined}).send();
    const text = await reply.text();
    let body = {};
    try { body = JSON.parse(text || '{}'); } catch (error) { /* A page. */ }
    if (!reply.ok) {
      throw refusalOf(body.errors?.[0] || {title: `HTTP ${reply.status}`});
    }
    return body;
  };

  // The items of an answer of the API. The searches and the charts have a
  // group of them for each type, and Apple may tell which ones go first.
  const contentsOf = (body) => {
    let groups = [['', body]];
    if (body.results) {
      const order = body.meta?.results?.order || [];
      const names = new Set([...order, ...Object.keys(body.results)]);
      groups = [...names].map(name => [name, [body.results[name]].flat()[0]])
        .filter(([_name, group]) => group);
    }
    return {
      next: groups.length === 1 ? groups[0][1].next || '' : '',
      sorts: (body.meta?.sorts || []).map(
        sort => ({name: sort.name, title: sort.displayName})),
      sort: body.meta?.currentSort || '',
      items: groups.flatMap(([name, group]) => (group.data || []).map(
        item => ({
          ...compact(item), ...credits(item), ...status(item), group: name,
          albumReleased: albumReleased(item), ...tracksOf(item)})))
    };
  };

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
  // "retries" are the waits before asking again for the songs of the previous
  // session that Apple does not give. "group" is how many songs are added in
  // each request, and "changes" how many changes of the queue can be undone.
  const limits = {
    halted: 6000, stalled: 20000, delay: 5000, attempts: 10,
    retries: [2000, 5000, 10000, 20000, 30000], group: 100, changes: 50};
  // Seconds of music after which the previous failures are forgotten.
  const HEALTHY_SECONDS = 10;
  // Seconds left when a song is considered to be finished.
  const END_MARGIN = 3;

  const progress = {
    id: '', time: 0, duration: 0, seconds: 0, moved: 0, checked: 0,
    failures: 0};
  let lastError = '';

  const newRequest = () => {
    starting = {halt: ''};
    return starting;
  };

  // States in which the song will sound when what it needs arrives.
  const WAITING_STATES = [1, 6, 8, 9];
  // Whether it has to be paused then. MusicKit does not remember it, because
  // it only pauses what is sounding.
  let pausesLater = false;

  const halt = (name) => {
    wantsMusic = false;
    pausesLater = name === 'pause' &&
      WAITING_STATES.includes(music.playbackState);
    if (name === 'stop') { prepared = null; }
    if (starting) { starting.halt = name; }
    return music[name]();
  };

  // Pause the song that was not sounding yet when the user paused it.
  const pauseLate = () => {
    if (!pausesLater || WAITING_STATES.includes(music.playbackState)) {
      return;
    }
    pausesLater = false;
    if (music.playbackState === 2 && !wantsMusic) { halt('pause'); }
  };

  const begin = async (request, index) => {
    const wanted = () => starting === request && !request.halt;
    if (wanted()) {
      prepared = null;
      wantsMusic = true;
      progress.moved = Date.now();
    }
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

  // Whether the music has to stop when the song ends. Since then, the last
  // song that has been seen and the seconds that it had left.
  let stopsAfterSong = false;
  let lastSeen = null;
  // Seconds before the end in which it stops. There is no silence before the
  // next song, which would be heard otherwise. MusicKit tells the time every
  // quarter of a second.
  const STOP_MARGIN = 0.3;

  // Seconds that are left of the song. MusicKit rounds its times, but the
  // player that it has inside does not.
  const secondsLeft = () => {
    const duration = finite(music.currentPlaybackDuration);
    // It is not known until the song is loaded.
    if (!duration) { return Infinity; }
    const exact = (value, rounded) =>
      (Math.abs(value - rounded) < 1.5 ? value : rounded);
    // That of the previews has another name for the time.
    const player = music._mediaItemPlayback?._currentPlayer;
    return exact(music.nowPlayingItem.playbackDuration / 1000, duration) -
      exact(player?._currentTime ?? player?.currentTime,
        finite(music.currentPlaybackTime));
  };

  // Stop the music at the end of the song, if the user wants it.
  const watchEnd = () => {
    const item = music.nowPlayingItem;
    if (!stopsAfterSong || !item || music.playbackState !== 2) { return; }
    const previous = lastSeen;
    lastSeen = {id: item.id, left: secondsLeft()};
    // The next song may have started, if the page was too busy.
    const isLate = previous && previous.id !== item.id &&
      previous.left < END_MARGIN;
    if (isLate || lastSeen.left <= STOP_MARGIN) {
      stopsAfterSong = false;
      halt('pause');
      pushState();
    }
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

  // Ask Apple which songs exist, of those that MusicKit does not find. It also
  // says so when Apple refuses to answer, and then this fails. Those that the
  // user has uploaded cannot be seen without their account, so they may exist.
  const findSongs = async (ids) => {
    const found = new Set();
    const look = async (path, some) => {
      const body = some.length ? await ask(path, {ids: some.join()}) : {};
      (body.data || []).forEach(item => found.add(item.id));
    };
    const inLibrary = (id) => id.startsWith('i.');
    const own = ids.filter(inLibrary);
    await look('/v1/catalog/{storefront}/songs',
      ids.filter(id => !inLibrary(id)));
    try {
      await look('/v1/me/library/songs', own);
    } catch (error) {
      if (error.status !== '403') { throw error; }
      own.forEach(id => found.add(id));
    }
    return found;
  };

  // Add songs with a function that receives their ids. It fails if Apple does
  // not answer. A single song that is not found makes the whole request fail,
  // so it is repeated without those songs. They are passed to "reject", with
  // the error and whether they exist.
  const addSongs = async (insert, songs, reject) => {
    const known = new Set();
    while (songs.length) {
      try {
        await insert(songs.map(song => song.id));
        return;
      } catch (error) {
        const message = describe(error);
        if (!message.includes('NOT_FOUND')) { throw error; }
        const names = new Set(message.split(/[\s,:;]+/));
        const named = songs.filter(song => names.has(song.id));
        const lost = named.length ? named : songs;
        const found = await findSongs(lost.map(song => song.id).filter(
          (id, i) => id === lost[i].catalogId && !known.has(id)));
        songs = songs.flatMap((song) => {
          // The songs that exist are tried once more.
          if (!lost.includes(song) || found.has(song.id)) { return [song]; }
          // Some library items only resolve through their catalog version.
          if (song.id !== song.catalogId) {
            return [{...song, id: song.catalogId}];
          }
          reject(song, error, known.has(song.id));
          return [];
        });
        found.forEach(id => known.add(id));
      }
    }
  };

  // Songs that are added in each request. MusicKit only adds once those that
  // are repeated in it, so the next time that a song appears starts another.
  const inGroups = (ids, catalogIds) => {
    const groups = [];
    const known = new Set();
    ids.forEach((id, index) => {
      const catalogId = catalogIds[index];
      if (!groups.length || groups.at(-1).length === limits.group ||
          known.has(id) || known.has(catalogId)) {
        groups.push([]);
        known.clear();
      }
      known.add(id).add(catalogId);
      groups.at(-1).push({id, catalogId, index});
    });
    return groups;
  };

  // Put in their place some songs that MusicKit has just added where it was
  // told. The user may have changed the queue while Apple answered, and the
  // position does not move when the songs go before the current one.
  const settle = (added, findPlace) => {
    const queue = music.queue;
    const items = queue.items.filter(item => !added.includes(item));
    const current = items[queue.position];
    items.splice(findPlace(items) || queue.position + 1, 0, ...added);
    if (queue.items.some((item, index) => item !== items[index])) {
      queue.splice(0, items.length, items);
    }
    const position = items.indexOf(current);
    if (position !== queue.position) { queue.position = position; }
  };

  // Add songs at the "end" of the queue, or "following" the current one. They
  // are played if there is no music, or if they have to sound "now".
  const enqueue = async (ids, catalogIds, place) => {
    const queue = music.queue;
    // Between two songs the state is also 5, for a moment.
    const idle = !queue.length || music.playbackState === 10 ||
      (music.playbackState === 5 && !wantsMusic);
    const method = idle || place === 'end' ? 'playLater' : 'playNext';
    let request = idle || place === 'now' ? newRequest() : null;
    const errors = [];
    const added = new Set();
    // Place after the songs of the previous groups, wherever they are now.
    const following = (items) =>
      items.findLastIndex(item => added.has(item)) + 1;
    const insert = (songs) => {
      const index = following(queue.items);
      return method === 'playNext' && index ?
        music.playAt(index, {songs}) : music[method]({songs});
    };
    for (const group of inGroups(ids, catalogIds)) {
      const previous = new Set(queue.items);
      try {
        await addSongs(
          insert, group, (_song, error) => { errors.push(error); });
        const items = queue.items.filter(item => !previous.has(item));
        if (!items.length) { continue; }
        if (method === 'playNext' && added.size) {
          settle(items, following);
        }
        items.forEach(item => added.add(item));
        if (request) {
          const current = request;
          request = null;
          await begin(current, queue.items.indexOf(items[0]));
        }
      } catch (error) { errors.push(error); }
    }
    if (request && starting === request) { starting = null; }
    if (errors.length) { throw errors.pop(); }
  };

  const empty = async () => {
    const queue = music.queue;
    if (!queue.length) { return; }
    await halt('stop');
    queue.splice(0, queue.items.length, []);
    queue.position = -1;
    pushState();
  };

  // Play other songs instead of those of the queue.
  const replace = async (ids, catalogIds) => {
    await empty();
    await enqueue(ids, catalogIds, 'end');
  };

  // Restoration of the previous session, while it is in progress.
  let restoring = null;

  // Wait before asking Apple again, and until there is network.
  const pause = (task) => new Promise((resolve) => {
    const timer = setInterval(() => {
      if (navigator.onLine !== false) { task.wake(); }
    }, task.waits.shift());
    task.wake = () => {
      clearInterval(timer);
      resolve();
    };
  });

  // Do not wait any longer for the songs that Apple does not give.
  const hurry = () => {
    if (!restoring) { return; }
    restoring.waits = [];
    restoring.wake();
  };

  // The user does not want the previous queue.
  const cancelRestoration = () => {
    if (restoring) { restoring.cancelled = true; }
    hurry();
  };

  // Fill the queue with that of the previous session. At the end it tells
  // which songs are missing because Apple has not given them.
  const restore = async (ids, catalogIds, position, time, play) => {
    const task = {
      waits: [...limits.retries], wake: () => {}, cancelled: false};
    const missing = [];
    const errors = [];
    let refusal = null;
    let placed = false;

    // Go to the song of the previous session.
    const place = async () => {
      if (placed) { return; }
      placed = true;
      // Some songs may be missing now, so it is looked for.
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
      if (index < 0 || starting || music.nowPlayingItem) { return; }
      // Another song does not start if that one may come back.
      if (!play || missing.includes(position)) {
        music.queue.position = index;
        prepared = {id: items[index].id, time};
        return;
      }
      try { await beginAt(index, time); }
      catch (error) { errors.push(error); }
    };

    // Add a group of songs, asking for them again if Apple does not answer.
    const add = async (group) => {
      while (!task.cancelled) {
        const rejected = [];
        try {
          await addSongs(
            (songs) => music.playLater({songs}), group,
            (song, error, exists) => rejected.push({song, error, exists}));
          for (const {song, error, exists} of rejected) {
            if (exists) {
              refusal = error;
              missing.push(song.index);
            } else {
              errors.push(error);
            }
          }
          return;
        } catch (error) {
          refusal = error;
          if (!task.waits.length) {
            missing.push(...group.map(song => song.index));
            return;
          }
          // The music does not wait if its song is already there.
          if (position < group[0].index) { place(); }
          await pause(task);
        }
      }
    };

    if (!music.queue.length) {
      restoring = task;
      for (const group of inGroups(ids, catalogIds)) { await add(group); }
      restoring = null;
      if (task.cancelled) {
        missing.length = 0;
        await empty().catch(error => errors.push(error));
      } else {
        await place();
      }
    }
    pushState();
    if (errors.length) { send('error', describe(errors.pop())); }
    send('restored', {
      missing, error: missing.length ? describe(refusal) : ''});
  };

  const skip = (name) => {
    prepared = null;
    wantsMusic = true;
    progress.moved = Date.now();
    return music[name]();
  };

  // Additions wait for the previous ones, to keep their order.
  let adding = Promise.resolve();
  const inTurn = (add) => {
    const added = adding.then(add);
    adding = added.catch(() => {});
    return added;
  };

  // Changes of the queue, as it was before and after each one. They have the
  // songs as MusicKit has them, so Apple is not asked for them again.
  const undoable = [];
  const redoable = [];
  // Whether a change that takes several steps is being made.
  let changing = false;

  // Whether there is music, or it is about to start.
  const isBusy = () => (starting ? !starting.halt : !!music.isPlaying);

  // What is needed to have the queue again as it is now.
  const snapshot = () => {
    const items = [...music.queue.items];
    let time = null;
    if (preparedItem()) {
      time = prepared.time;
    } else if (music.nowPlayingItem) {
      time = finite(music.currentPlaybackTime);
    }
    return {
      items, current: items[music.queue.position], time, playing: isBusy(),
      shuffle: music.shuffleMode};
  };

  // Remember a change that has been made, unless it is part of another one.
  const record = (before) => {
    const after = snapshot();
    const isSame = before.items.length === after.items.length &&
      before.items.every((item, index) => item === after.items[index]);
    if (changing || isSame) { return; }
    undoable.push({before, after});
    if (undoable.length > limits.changes) { undoable.shift(); }
    redoable.length = 0;
  };

  // Make a change in its turn. What the user arranges meanwhile is undone with
  // it, because the queue that it had may not have all the songs.
  const change = (make) => inTurn(async () => {
    const before = snapshot();
    changing = true;
    try {
      await make();
    } finally {
      changing = false;
      record(before);
    }
  });

  // Songs of a queue that is recovered. Those that neither side of the change
  // had, such as the ones that Apple adds, stay after the ones they follow.
  const recoveredItems = (to, from) => {
    const items = [...to.items];
    const removed = new Set(from.items);
    let place = 0;
    for (const item of music.queue.items) {
      const index = items.indexOf(item);
      if (index >= 0) {
        place = index + 1;
      } else if (!removed.has(item)) {
        items.splice(place, 0, item);
        place += 1;
      }
    }
    return items;
  };

  // Go from one side of a change to the other. The music goes on if its song
  // is still there, unless it was the change what made it sound.
  const recover = async (to, from) => {
    const queue = music.queue;
    const current = queue.items[queue.position];
    const isRemoved = from.items.includes(current) &&
      !to.items.includes(current);
    const goesOn = !!current && !isRemoved &&
      (current !== from.current || current === to.current);
    // What the user has done since then with the music is respected.
    const playing = isBusy() === from.playing ? to.playing : isBusy();
    if (!goesOn) { await halt('stop'); }
    const items = recoveredItems(to, from);
    if (to.shuffle !== from.shuffle) { music.shuffleMode = to.shuffle; }
    queue.splice(0, queue.length, items);
    const index = items.indexOf(goesOn ? current : to.current);
    queue.position = index;
    if (goesOn || index < 0) { return; }
    if (playing) {
      await beginAt(index, to.time || 0);
    } else if (to.time !== null) {
      prepared = {id: to.current.id, time: to.time};
    }
  };

  const undo = async () => {
    const step = undoable.pop();
    if (!step) { return; }
    redoable.push(step);
    await recover(step.before, step.after);
  };

  const redo = async () => {
    const step = redoable.pop();
    if (!step) { return; }
    undoable.push(step);
    await recover(step.after, step.before);
  };

  const commands = {
    play: () => {
      wantsMusic = true;
      progress.failures = 0;
      progress.moved = Date.now();
      if (starting) { starting.halt = ''; }
      if (preparedItem()) {
        // Another song that is being added will play instead.
        return starting ? null : beginAt(music.queue.position, prepared.time);
      }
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
    restore: (...session) => inTurn(() => restore(...session)),
    volume: (value) => { music.volume = value; },
    shuffle: (enabled) => {
      const before = snapshot();
      music.shuffleMode = enabled ? 1 : 0;
      record(before);
    },
    repeat: (mode) => { music.repeatMode = mode; },
    stopAfterSong: (enabled) => {
      stopsAfterSong = enabled;
      lastSeen = null;
    },
    jump: (index) => begin(newRequest(), index),
    enqueue: (...songs) => {
      hurry();
      return change(() => enqueue(...songs));
    },
    replace: (...songs) => {
      cancelRestoration();
      return change(() => replace(...songs));
    },
    undo: () => {
      hurry();
      return inTurn(undo);
    },
    redo: () => {
      hurry();
      return inTurn(redo);
    },
    // Keep only the given positions of the queue, in that order. "expected"
    // has the songs that the user was seeing, in case they have changed.
    arrange: async (expected, order) => {
      if (!order.length) { cancelRestoration(); }
      const queue = music.queue;
      const items = queue.items;
      if (items.map(i => i.id).join() !== expected.join()) { return; }
      const before = snapshot();
      const position = queue.position;
      const put = (current) => {
        queue.splice(0, items.length, order.map(i => items[i]));
        queue.position = current;
        record(before);
      };
      const kept = order.indexOf(position);
      if (kept >= 0 || position < 0) {
        put(kept);
        return;
      }
      // The current song is removed, so the following one takes its place.
      const following = order.findIndex(i => i > position);
      if (following >= 0 && isBusy()) {
        const request = newRequest();
        put(following);
        await begin(request, following);
        return;
      }
      await halt('stop');
      put(following >= 0 ? following : order.length - 1);
    }
  };

  // Send what a function returns, or why it has failed.
  const answer = async (id, find) => {
    try {
      send('reply', {id, ...await find()});
    } catch (error) {
      send('reply', {
        id, error: describe(error), status: error?.status || ''});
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
    request: (id, path, params) => answer(
      id, async () => contentsOf(await ask(path, params))),
    write: (id, ...change) => answer(
      id, async () => contentsOf(await write(...change))),
    suggestions: (id, params) => answer(id, async () => {
      const body = await ask(
        '/v1/catalog/{storefront}/search/suggestions', params);
      return {terms: (body.results?.suggestions || []).map(
        suggestion => suggestion.searchTerm).filter(Boolean)};
    }),
    // Not in the documentation of the API, but the web player uses it.
    lyrics: (id, songId) => answer(id, async () => {
      const body = await ask(
        `/v1/catalog/{storefront}/songs/${songId}/lyrics`);
      return {ttml: body.data?.[0]?.attributes?.ttml || ''};
    })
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
    music.addEventListener('playbackStateDidChange', pauseLate);
    // Its timers would be late, since the page is not seen.
    music.addEventListener('playbackTimeDidChange', watchEnd);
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
