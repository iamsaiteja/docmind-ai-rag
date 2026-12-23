import { initializeApp } from "firebase/app";
import {
  browserPopupRedirectResolver, indexedDBLocalPersistence, browserLocalPersistence,
  initializeAuth, inMemoryPersistence, setPersistence, signOut, signInWithPopup, GoogleAuthProvider,
} from "firebase/auth";

// Only the SDK manages long-lived Google credentials. This marker contains no token.
export const REMEMBERED = "docmind.google.remember";
export const GOOGLE_TAB = "docmind.google.tab";
let auth, persistent;

function instance(remember = true) {
  if (!auth) {
    const app = initializeApp({
      apiKey: process.env.REACT_APP_FIREBASE_API_KEY,
      authDomain: process.env.REACT_APP_FIREBASE_AUTH_DOMAIN,
      projectId: process.env.REACT_APP_FIREBASE_PROJECT_ID,
      appId: process.env.REACT_APP_FIREBASE_APP_ID,
    });
    auth = initializeAuth(app, {
      persistence: remember ? [indexedDBLocalPersistence, browserLocalPersistence, inMemoryPersistence] : inMemoryPersistence,
      popupRedirectResolver: browserPopupRedirectResolver,
    });
    persistent = remember;
  }
  return auth;
}

export async function googleLogin(remember, exchange) {
  const sdk = instance(remember);
  if (persistent !== remember) {
    await setPersistence(sdk, remember ? browserLocalPersistence : inMemoryPersistence);
    persistent = remember;
  }
  const { user } = await signInWithPopup(sdk, new GoogleAuthProvider());
  let keep = false;
  try {
    const token = await user.getIdToken();
    if (remember) {
      const marker = String(Date.now());
      localStorage.setItem(REMEMBERED, marker);
      sessionStorage.setItem(GOOGLE_TAB, marker);
    }
    await exchange(token);
    keep = remember;
  } finally {
    if (!keep) await forgetGoogle();
  }
}

export async function forgetGoogle() {
  localStorage.removeItem(REMEMBERED);
  sessionStorage.removeItem(GOOGLE_TAB);
  await signOut(instance());
}

export async function restoredToken() {
  const sdk = instance();
  await sdk.authStateReady();
  const user = sdk.currentUser;
  if (!user || !user.providerData.some(p => p.providerId === "google.com")) return null;
  return user.getIdToken(true);
}
