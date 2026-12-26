// QtWebEngine leaves passkey requests waiting forever when the program has no
// window for them, which blocks the Apple sign-in after the user name. Without
// passkeys the site asks for the password. Runs in every frame.
(() => {
  delete window.PublicKeyCredential;
  const container = window.CredentialsContainer;
  if (!container) { return; }
  for (const name of ['get', 'create']) {
    const original = container.prototype[name];
    container.prototype[name] = function (options) {
      if (options && options.publicKey) {
        return Promise.reject(
          new DOMException('Passkeys are not available', 'NotAllowedError'));
      }
      return original.apply(this, arguments);
    };
  }
})();
