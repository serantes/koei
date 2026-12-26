// Prints the address, without parameters, and status of each data request.
(() => {
  const log = console.log.bind(console);
  new PerformanceObserver(list => {
    for (const entry of list.getEntries()) {
      if (!['fetch', 'xmlhttprequest'].includes(entry.initiatorType)) {
        continue;
      }
      const url = new URL(entry.name);
      log(`[request] ${entry.responseStatus || '?'} ` +
        `${Math.round(entry.duration)}ms ${url.host}${url.pathname}`);
    }
  }).observe({type: 'resource', buffered: true});
})();
