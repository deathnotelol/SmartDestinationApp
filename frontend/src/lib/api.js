// Empty API base uses the Vite dev-server proxy, which works in GitHub Codespaces
// where browser-side localhost is not the remote Codespace container.
const configuredApiBase = import.meta.env.VITE_API_BASE_URL || "";
const pointsToLocalhost =
  configuredApiBase.startsWith("http://localhost:") ||
  configuredApiBase.startsWith("https://localhost:") ||
  configuredApiBase.startsWith("http://127.0.0.1:") ||
  configuredApiBase.startsWith("https://127.0.0.1:");
export const API = import.meta.env.DEV && pointsToLocalhost
  ? ""
  : configuredApiBase.replace(/\/$/, "");

// Defensive client-side guard against duplicate cards. The API already
// deduplicates by destination id/name; this keeps older cached responses and
// future endpoints from rendering the same place twice.
export function uniqueResults(rows) {
  const seen = new Set();
  return (Array.isArray(rows) ? rows : []).filter((row) => {
    const key = String(
      row?.id ??
        row?.source_destination_id ??
        row?.destination_id ??
        row?.destination_name ??
        row?.name ??
        "",
    );
    if (!key) return true;
    const normalized = key.trim().toLowerCase();
    if (seen.has(normalized)) return false;
    seen.add(normalized);
    return true;
  });
}

export async function request(path, body, token) {
  const isForm = body instanceof FormData;
  const response = await fetch(API + path, {
    method: body ? (isForm ? "POST" : (body.method || "POST")) : "GET",
    headers: { ...(body && !isForm ? {"Content-Type":"application/json"} : {}), ...(token ? {"X-Admin-Token":token} : {}) },
    body: body ? (isForm ? body : JSON.stringify(body.payload ?? body)) : undefined
  });
  const data = await response.json().catch(()=>({}));
  if(!response.ok){
    const error = new Error(data.detail || "API request failed");
    error.status = response.status;
    throw error;
  }
  return data;
}

const resolveImage = value => {
  if(value.startsWith("data/images/")) {
    const relativePath=value.slice("data/images/".length).split("/").map(encodeURIComponent).join("/");
    return API + "/media/images/" + relativePath;
  }
  return value.startsWith("/") ? API + value : value;
};

export const rawImageList = p => {
  const candidates=[p?.images,p?.image_path,p?.image_url];
  const raw=candidates.find(value=>Array.isArray(value)?value.length>0:(typeof value==="string"&&value.trim()))||"";
  if(Array.isArray(raw)) return raw.map(x=>String(x).trim()).filter(Boolean);
  if(typeof raw!=="string"||!raw.trim()) return [];
  try {const parsed=JSON.parse(raw);if(Array.isArray(parsed))return parsed.map(x=>String(x).trim()).filter(Boolean);}catch{}
  return raw.split(",").map(x=>x.trim()).filter(Boolean);
};

// Some manifests list an unreachable thumb.wikimedia.org URL before a working
// local or raw.githubusercontent.com copy. Prefer displayable sources so a
// single blocked host does not hide an image that is already available.
const imagePriority = value => {
  if(value.startsWith("data/images/") || value.startsWith("/media/images/")) return 0;
  if(value.includes("raw.githubusercontent.com")) return 1;
  if(value.includes("thumb.wikimedia.org")) return 3;
  if(value.includes("commons.wikimedia.org")) return 3;
  return 2;
};

export const imageList = p => rawImageList(p)
  .map((value,index)=>({value,index}))
  .sort((a,b)=>imagePriority(a.value)-imagePriority(b.value)||a.index-b.index)
  .map(({value})=>resolveImage(value));
export const photo = p => imageList(p)[0] || "";
export const title = p => p?.name||p?.destination_name||"Myanmar destination";
export const area = p => p?.town_or_area||p?.region||p?.state_region||"Myanmar";
export const description = p => p?.description||p?.experience_profile||p?.recommendation_text||"Discover this destination in Myanmar.";
