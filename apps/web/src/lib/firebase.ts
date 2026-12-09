import { getApps, initializeApp, FirebaseApp } from "firebase/app";
import {
  getAuth,
  GoogleAuthProvider,
  signInWithPopup,
  signOut,
  onAuthStateChanged,
  User,
  Auth,
} from "firebase/auth";

export const IS_AUTH_ENABLED =
  process.env.NEXT_PUBLIC_AUTH_ENABLED === "true" &&
  Boolean(process.env.NEXT_PUBLIC_FIREBASE_API_KEY);

let appInstance: FirebaseApp | null = null;
let authInstance: Auth | null = null;

function ensureAuth(): Auth | null {
  if (!IS_AUTH_ENABLED) return null;
  if (authInstance) return authInstance;

  const config = {
    apiKey: process.env.NEXT_PUBLIC_FIREBASE_API_KEY,
    authDomain: process.env.NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN,
    projectId: process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID || "metas-jospin",
    appId: process.env.NEXT_PUBLIC_FIREBASE_APP_ID,
  };

  appInstance = getApps().length ? getApps()[0] : initializeApp(config);
  authInstance = getAuth(appInstance);
  return authInstance;
}

export async function signInWithGoogle(): Promise<User | null> {
  const auth = ensureAuth();
  if (!auth) return null;
  const provider = new GoogleAuthProvider();
  provider.setCustomParameters({ prompt: "select_account" });
  const result = await signInWithPopup(auth, provider);
  return result.user;
}

export async function signOutUser(): Promise<void> {
  const auth = ensureAuth();
  if (!auth) return;
  await signOut(auth);
}

export function subscribeAuth(callback: (user: User | null) => void): () => void {
  const auth = ensureAuth();
  if (!auth) {
    callback(null);
    return () => {};
  }
  return onAuthStateChanged(auth, callback);
}

export async function getAuthToken(): Promise<string | null> {
  const auth = ensureAuth();
  if (!auth || !auth.currentUser) return null;
  return auth.currentUser.getIdToken();
}
