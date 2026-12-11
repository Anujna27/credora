(() => {
  const get = id => document.getElementById(id);
  const form = get('loginForm');
  const email = get('loginEmail');
  const password = get('loginPassword');
  const signInButton = get('loginSubmit');
  const createButton = get('createAccount');
  const googleButton = get('googleSignIn');
  const signOutButton = get('signOut');
  const status = get('loginStatus');
  const config = window.credoraFirebaseConfig;
  let auth;
  let firebase;
  let googleProvider;
  let authReady = false;

  function setBusy(busy) {
    for (const button of [signInButton, createButton, googleButton]) {
      button.disabled = busy || !authReady;
    }
  }

  function showWorkspace(user) {
    get('authScreen').hidden = true;
    get('workspace').hidden = false;
    get('accountLabel').textContent = user?.email || 'Signed in';
    password.value = '';
    get('workspaceTitle').focus({ preventScroll: true });
  }

  window.credoraApiFetch = async (path, options) => {
    const base = window.credoraApiBaseUrl || location.origin;
    const url = new URL(path, base);
    if (!url.pathname.startsWith('/api/') ||
        !['http:', 'https:'].includes(url.protocol) || !auth?.currentUser) {
      throw new Error('A signed-in session is required.');
    }
    const headers = new Headers(options?.headers);
    headers.set('Authorization', 'Bearer ' + await auth.currentUser.getIdToken());
    return fetch(url, { ...options, headers, redirect: 'error' });
  };

  function errorMessage(error) {
    switch (error?.code) {
      case 'auth/invalid-api-key': return 'Firebase rejected the web API key. Check firebase-config.js.';
      case 'auth/unauthorized-domain': return 'Add localhost to Firebase Authentication → Settings → Authorized domains.';
      case 'auth/operation-not-allowed': return 'Enable this sign-in method in Firebase Authentication → Sign-in method.';
      case 'auth/network-request-failed': return 'Could not reach Firebase. Check your connection and try again.';
      case 'auth/popup-blocked': return 'Allow pop-ups for this local site, then try Google sign-in again.';
      case 'auth/popup-closed-by-user': return 'Google sign-in was cancelled.';
      case 'auth/email-already-in-use': return 'This email already has an account. Choose Sign in.';
      case 'auth/weak-password': return 'Choose a password with at least 6 characters.';
      case 'auth/invalid-credential':
      case 'auth/user-not-found':
      case 'auth/wrong-password': return 'Email or password is incorrect. Choose Create account if you are new.';
      default: return 'Could not sign in. Check your details and Firebase settings, then try again.';
    }
  }

  async function runAuth(action, loadingText) {
    if (!auth || !authReady) return;
    setBusy(true);
    status.textContent = loadingText;
    try {
      await action();
      status.textContent = '';
    } catch (error) {
      status.textContent = errorMessage(error);
    } finally {
      setBusy(false);
    }
  }

  form.addEventListener('submit', event => {
    event.preventDefault();
    if (!form.reportValidity()) return;
    runAuth(() => firebase.signInWithEmailAndPassword(auth, email.value.trim(), password.value), 'Signing in…');
  });

  createButton.addEventListener('click', () => {
    if (!form.reportValidity()) return;
    runAuth(() => firebase.createUserWithEmailAndPassword(auth, email.value.trim(), password.value), 'Creating account…');
  });

  googleButton.addEventListener('click', () => {
    runAuth(() => firebase.signInWithPopup(auth, googleProvider), 'Opening Google sign-in…');
  });

  signOutButton.addEventListener('click', async () => {
    signOutButton.disabled = true;
    try {
      await firebase.signOut(auth);
    } catch {
      const message = get('sessionStatus');
      message.hidden = false;
      message.textContent = 'Could not sign out. Try again.';
      signOutButton.disabled = false;
    }
  });

  async function initialize() {
    if (config === null) {
      status.textContent = 'Firebase configuration is required before signing in. Configure firebase-config.js with the Firebase Web app settings.';
      const demo = get('openDemo');
      demo.hidden = true;
      submit.disabled = true;
      reset.disabled = true;
      return;
    }
    if (!config?.apiKey || !config.authDomain || !config.projectId || !config.appId) {
      status.textContent = 'The Firebase web configuration is incomplete. Required fields: apiKey, authDomain, projectId, and appId.';
      get('openDemo').hidden = true;
      submit.disabled = true;
      reset.disabled = true;
      return;
    }
    if (location.protocol === 'file:') {
      status.textContent = 'Open this page with Live Server to sign in.';
      return;
    }
    try {
      const [appModule, authModule] = await Promise.all([
        import('https://www.gstatic.com/firebasejs/13.4.0/firebase-app.js'),
        import('https://www.gstatic.com/firebasejs/13.4.0/firebase-auth.js'),
      ]);
      firebase = authModule;
      auth = firebase.getAuth(appModule.initializeApp(config));
      googleProvider = new firebase.GoogleAuthProvider();
      await firebase.setPersistence(auth, firebase.browserSessionPersistence);
      firebase.onAuthStateChanged(auth, user => {
        authReady = true;
        setBusy(false);
        status.textContent = '';
        signOutButton.disabled = false;
        if (user) showWorkspace(user);
        else {
          get('workspace').hidden = true;
          get('authScreen').hidden = false;
        }
      });
    } catch (error) {
      status.textContent = error?.code === 'auth/invalid-api-key'
        ? 'Firebase rejected the web API key. Copy Web app config from Project settings → General.'
        : errorMessage(error);
    }
  }

  initialize();
})();
