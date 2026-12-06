import { createApiClient } from "@spoons-up/api-client";

import {
  getAccessToken,
  getAuthStatus,
  setAuthenticated,
  setUnauthenticated,
  setUnreachable,
} from "../features/auth/session";

const LOCAL_API_URL = "http://localhost:8000";

export function resolveApiBaseUrl(
  configuredUrl: string | undefined,
  isDevelopment: boolean,
) {
  const configuredBaseUrl = configuredUrl?.trim();
  if (configuredBaseUrl) {
    return configuredBaseUrl;
  }

  return isDevelopment ? LOCAL_API_URL : "";
}

const baseUrl = resolveApiBaseUrl(import.meta.env.VITE_API_URL, import.meta.env.DEV);

const browserFetch = (request: Request) => globalThis.fetch(request);

export const authApiClient = createApiClient({
  baseUrl,
  credentials: "include",
  fetch: browserFetch,
});

let refreshPromise: Promise<string | null> | null = null;

function requestWithToken(request: Request, token: string) {
  const headers = new Headers(request.headers);
  headers.set("Authorization", `Bearer ${token}`);
  return new Request(request, { headers });
}

// Pauses between refresh attempts while the API cannot be reached.
const REFRESH_RETRY_DELAYS_MS = [1_000, 2_000, 4_000];

type RefreshAttempt =
  | { kind: "refreshed"; accessToken: string }
  | { kind: "rejected" }
  | { kind: "unreachable" };

// Only a client error means the server refused the cookie. A network failure, a
// timeout or a 5xx response says nothing about the session.
function isRetryableStatus(status: number) {
  return status >= 500 || status === 408 || status === 429;
}

async function attemptRefresh(): Promise<RefreshAttempt> {
  try {
    const { data, response } = await authApiClient.POST("/api/v1/auth/refresh");
    if (data) {
      return { kind: "refreshed", accessToken: data.access_token };
    }
    return isRetryableStatus(response.status)
      ? { kind: "unreachable" }
      : { kind: "rejected" };
  } catch {
    return { kind: "unreachable" };
  }
}

function wait(milliseconds: number) {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

async function performRefresh() {
  let attempt = await attemptRefresh();
  for (const delay of REFRESH_RETRY_DELAYS_MS) {
    if (attempt.kind !== "unreachable") {
      break;
    }
    await wait(delay);
    attempt = await attemptRefresh();
  }

  if (attempt.kind === "refreshed") {
    setAuthenticated(attempt.accessToken);
    return attempt.accessToken;
  }

  if (attempt.kind === "rejected") {
    setUnauthenticated();
    return null;
  }

  // The cookie may still be valid. An active session keeps its state, and
  // startup offers a retry instead of the login form.
  if (getAuthStatus() === "checking") {
    setUnreachable();
  }
  return null;
}

export function refreshSession() {
  if (!refreshPromise) {
    refreshPromise = performRefresh().finally(() => {
      refreshPromise = null;
    });
  }

  return refreshPromise;
}

export async function authenticatedFetch(input: Request) {
  const tokenUsed = getAccessToken();
  const request = tokenUsed ? requestWithToken(input, tokenUsed) : input;
  const retryRequest = request.clone();
  const response = await globalThis.fetch(request);

  if (response.status !== 401) {
    return response;
  }

  const currentToken = getAccessToken();
  const nextToken =
    currentToken && currentToken !== tokenUsed ? currentToken : await refreshSession();

  if (!nextToken) {
    return response;
  }

  return globalThis.fetch(requestWithToken(retryRequest, nextToken));
}

export const apiClient = createApiClient({
  baseUrl,
  credentials: "include",
  fetch: authenticatedFetch,
});
