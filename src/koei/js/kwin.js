// Script for KWin that tells Koei when one of its windows is minimized.
// Wayland does not report it to the programs. See kwin.py.
"use strict";

function watch(window) {
    if (window.resourceClass !== "koei" || !window.normalWindow) {
        return;
    }
    window.minimizedChanged.connect(() => {
        if (window.minimized) {
            callDBus("org.mpris.MediaPlayer2.koei", "/io/github/serantes/koei",
                     "io.github.serantes.koei", "Minimized", window.caption);
        }
    });
}

workspace.windowList().forEach(watch);
workspace.windowAdded.connect(watch);
