export async function api(path, body) {
  const options =
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        };
  const response = await fetch("/api/" + path, {
    ...options,
    cache: "no-store",
  });
  const payload = await response.json();
  if (!response.ok)
    throw new Error(payload.error || `Request failed (${response.status})`);
  return payload;
}
