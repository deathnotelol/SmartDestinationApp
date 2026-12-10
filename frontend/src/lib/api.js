// Empty API base uses the Vite dev-server proxy, which works in GitHub Codespaces
// where browser-side localhost is not the remote Codespace container.
const configuredApiBase = import.meta.env.VITE_API_BASE_URL || "";\nexport const API = import.meta.env.DEV && /^https?:\\/\\/(localhost|127\\.0\\.0\\.1)(:\\d+)?$/i.test(configuredApiBase)\n  ? ""\n  : configuredApiBase.replace(/\\/$/, "");
export async function request(path, body, token) {
  const isForm = body instanceof FormData;
  const response = await fetch(API + path, {
    method: body ? (isForm ? "POST" : (body.method || "POST")) : "GET",
    headers: { ...(body && !isForm ? {"Content-Type":"application/json"} : {}), ...(token ? {"X-Admin-Token":token} : {}) },
    body: body ? (isForm ? body : JSON.stringify(body.payload ?? body)) : undefined
  });
  const data = await response.json().catch(()=>({}));
  if(!response.ok) throw new Error(data.detail || "API request failed");
  return data;
}
const resolveImage = value => {
  if(value.startsWith("data/images/")) {
    const relativePath=value.slice("data/images/".length).split("/").map(encodeURIComponent).join("/");
    return API + "/media/images/" + relativePath;
  }
  return value.startsWith("/") ? API + value : value;
};
export const imageList = p => {
  const raw=p?.images||p?.image_path||p?.image_url||"";
  if(Array.isArray(raw)) return raw.map(x=>resolveImage(String(x)));
  if(typeof raw!=="string"||!raw.trim()) return [];
  try {const parsed=JSON.parse(raw);if(Array.isArray(parsed))return parsed.map(x=>resolveImage(String(x)));}catch{}
  return raw.split(",").map(x=>x.trim()).filter(Boolean).map(resolveImage);
};
export const photo = p => imageList(p).map(x=>x.startsWith("/")?API+x:x).find(x=>/^https?:\/\//i.test(x)) || "";
export const title = p => p?.name||p?.destination_name||"Myanmar destination";
export const area = p => p?.town_or_area||p?.region||p?.state_region||"Myanmar";
export const description = p => p?.description||p?.experience_profile||p?.recommendation_text||"Discover this destination in Myanmar.";
