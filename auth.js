(() => {
  const get = id => document.getElementById(id);
  const form = get('loginForm');
  const email = get('loginEmail');
  const password = get('loginPassword');
  const submit = get('loginSubmit');
  const reset = get('resetPassword');
  const signOutButton = get('signOut');
  const status = get('loginStatus');
  const config = window.credoraFirebaseConfig;
  let auth;
  let firebase;
  let workspaceOpen = false;

  function clearConversation() {
    try {
      sessionStorage.removeItem('credora_conversation_id');
    } catch {
      // Storage may be disabled by the browser.
    }
  }

  function setBusy(busy) {
    submit.disabled = busy;
    reset.disabled = busy;
  }

  function openWorkspace(user) {
    workspaceOpen = true;
    get('authScreen').hidden = true;
    get('workspace').hidden = false;
    get('workspaceMode').textContent = user ? 'Customer account' : 'Demo workspace';
    get('accountLabel').textContent = user?.email || 'Demo customer';
    signOutButton.textContent = user ? 'Sign out' : 'Exit demo';
    password.value = '';
    get('title').tabIndex = -1;
    get('title').focus();
  }

  // The server must verify this token and enforce authorization on every protected endpoint.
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
      case 'auth/network-request-failed': return 'Could not reach Firebase. Check your connection and try again.';
      case 'auth/too-many-requests': return 'Too many attempts. Try again later.';
      case 'auth/operation-not-allowed': return 'Email and password sign-in is disabled in Firebase.';
      default: return 'Sign-in failed. Check your email and password and try again.';
    }
  }

  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (!auth || submit.disabled) return;
    setBusy(true);
    status.textContent = 'Signing in…';
    try {
      await firebase.signInWithEmailAndPassword(auth, email.value.trim(), password.value);
      status.textContent = '';
    } catch (error) {
      status.textContent = errorMessage(error);
    } finally {
      setBusy(false);
    }
  });

  reset.onclick = async () => {
    if (!auth || !email.reportValidity()) return;
    setBusy(true);
    const confirmation = 'If an account exists for that address, you’ll receive a password reset email.';
    try {
      await firebase.sendPasswordResetEmail(auth, email.value.trim());
      status.textContent = confirmation;
    } catch (error) {
      status.textContent = error?.code === 'auth/user-not-found'
        ? confirmation : 'Could not request a reset. Try again later.';
    } finally {
      setBusy(false);
    }
  };

  signOutButton.onclick = async () => {
    if (!auth) {
      location.reload();
      return;
    }
    signOutButton.disabled = true;
    try {
      await firebase.signOut(auth);
    } catch {
      const message = get('sessionStatus');
      message.hidden = false;
      message.textContent = 'Could not sign out. Try again.';
      signOutButton.disabled = false;
    }
  };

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
      status.textContent = 'Open Credora through a local web server to sign in.';
      return;
    }
    try {
      const [appModule, authModule] = await Promise.all([
        import('https://www.gstatic.com/firebasejs/13.4.0/firebase-app.js'),
        import('https://www.gstatic.com/firebasejs/13.4.0/firebase-auth.js'),
      ]);
      firebase = authModule;
      auth = firebase.getAuth(appModule.initializeApp(config));
      await firebase.setPersistence(auth, firebase.browserSessionPersistence);
      firebase.onAuthStateChanged(auth, user => {
        if (user) {
          openWorkspace(user);
        } else if (workspaceOpen) {
          get('workspace').hidden = true;
          clearConversation();
          location.reload();
        } else {
          status.textContent = '';
          setBusy(false);
        }
      });
    } catch {
      status.textContent = 'Could not initialize Firebase sign-in. Check the configuration and connection.';
    }
  }

  initialize();
})();
