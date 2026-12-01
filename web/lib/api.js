import { config } from "./config";
import { getIdToken } from "./auth";

// Calls the backend with the signed-in token. Errors come back as readable messages.
export async function api(path, body) {
  const token = await getIdToken();
  if (!token) throw new Error("Please sign in again.");
  const res = await fetch(`${config.apiUrl}${path}`, {
    method: "POST",
    headers: { "content-type": "application/json", authorization: token },
    body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status}).`);
  return data;
}

// Uploads one photo straight to S3 with a short-lived presigned link. Returns its key.
export async function uploadPhoto(file) {
  const { key, url } = await api("/api/uploads", { contentType: file.type });
  const put = await fetch(url, {
    method: "PUT",
    headers: { "content-type": file.type },
    body: file,
  });
  if (!put.ok) throw new Error("The photo upload failed. Please try again.");
  return key;
}
