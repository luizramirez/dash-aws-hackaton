// Google sign-in through the Cognito hosted pages, using the authorization code flow
// with PKCE. PKCE means a one-time secret proves the same browser started and finished
// the sign-in, so no client secret is needed in a website.
import { config } from "./config";

const TOKEN_KEY = "photos.tokens";
const VERIFIER_KEY = "photos.pkce";
const REFRESH_MARGIN_MS = 60_000;

function base64url(bytes) {
  let text = "";
  for (const b of bytes) text += String.fromCharCode(b);
  return btoa(text).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function randomVerifier() {
  const bytes = new Uint8Array(48);
  crypto.getRandomValues(bytes);
  return base64url(bytes);
}

async function challengeFor(verifier) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier));
  return base64url(new Uint8Array(digest));
}

export function redirectUri() {
  return `${window.location.origin}/auth/callback`;
}

export async function startSignIn() {
  const verifier = randomVerifier();
  sessionStorage.setItem(VERIFIER_KEY, verifier);
  const params = new URLSearchParams({
    client_id: config.clientId,
    response_type: "code",
    scope: "openid email profile",
    redirect_uri: redirectUri(),
    code_challenge_method: "S256",
    code_challenge: await challengeFor(verifier),
    identity_provider: "Google",
  });
  window.location.assign(`https://${config.cognitoDomain}/oauth2/authorize?${params}`);
}

async function requestTokens(fields) {
  const res = await fetch(`https://${config.cognitoDomain}/oauth2/token`, {
    method: "POST",
    headers: { "content-type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ client_id: config.clientId, ...fields }),
  });
  if (!res.ok) throw new Error("Sign-in failed. Please try again.");
  return res.json();
}

function saveTokens(tokens, previousRefresh) {
  const stored = {
    idToken: tokens.id_token,
    // Refresh responses don't repeat the refresh token, so keep the one we had.
    refreshToken: tokens.refresh_token || previousRefresh,
    expiresAt: Date.now() + tokens.expires_in * 1000,
  };
  sessionStorage.setItem(TOKEN_KEY, JSON.stringify(stored));
}

function readTokens() {
  try {
    return JSON.parse(sessionStorage.getItem(TOKEN_KEY) || "null");
  } catch {
    return null;
  }
}

export async function finishSignIn(code) {
  const verifier = sessionStorage.getItem(VERIFIER_KEY);
  if (!verifier) throw new Error("Sign-in expired. Please start again.");
  const tokens = await requestTokens({
    grant_type: "authorization_code",
    code,
    redirect_uri: redirectUri(),
    code_verifier: verifier,
  });
  sessionStorage.removeItem(VERIFIER_KEY);
  saveTokens(tokens, null);
}

// Returns a sign-in token the API accepts, refreshing it first if it is about to expire.
// Returns null when the family member needs to sign in again.
export async function getIdToken() {
  const stored = readTokens();
  if (!stored) return null;
  if (stored.expiresAt - Date.now() > REFRESH_MARGIN_MS) return stored.idToken;
  if (!stored.refreshToken) return null;
  try {
    const tokens = await requestTokens({ grant_type: "refresh_token", refresh_token: stored.refreshToken });
    saveTokens(tokens, stored.refreshToken);
    return tokens.id_token;
  } catch {
    signOut();
    return null;
  }
}

export function signOut() {
  sessionStorage.removeItem(TOKEN_KEY);
  window.location.assign(
    `https://${config.cognitoDomain}/logout?${new URLSearchParams({
      client_id: config.clientId,
      logout_uri: `${window.location.origin}/`,
    })}`,
  );
}
