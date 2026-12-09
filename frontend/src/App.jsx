import { useEffect, useState } from "react";
import { Compass, MapPin, Search, Sparkles, Send, CalendarDays, LoaderCircle, Map } from "lucide-react";
import { MapContainer, TileLayer, CircleMarker, Popup } from "react-leaflet";
import "leaflet/dist/leaflet.css";

const API = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
async function request(path, body) {
  const response = await fetch(API + path, {
    method: body ? "POST" : "GET",
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || "API request failed");
  return data;
}
function DestinationCard({ place, index }) {
  const name = place.name || place.destination_name || "Destination";
  const area = place.town_or_area || place.region || place.state_region || "Myanmar";
  const description = place.description || place.experience_profile || "Explore this destination in Myanmar.";
  const score = place.match_score ?? place.similarity_score;
  return <article className="place-card"><div className="place-number">{String(index + 1).padStart(2, "0")}</div><div className="place-content">
    <div className="place-location"><MapPin size={14}/>{area}</div><h3>{name}</h3><p>{description}</p>
    <div className="place-meta"><span>{place.category || "Attraction"}</span>{place.popularity_level && <span>{place.popularity_level} popularity</span>}{score !== undefined && <span>AI score {Number(score).toFixed(3)}</span>}</div>
  </div></article>;
}
export default function App() {
  const [health,setHealth]=useState(null), [modelInfo,setModelInfo]=useState(null), [query,setQuery]=useState("မန္တလေးက နာမည်ကြီးတဲ့နေရာတွေ ပြပေးပါ");
  const [results,setResults]=useState([]), [method,setMethod]=useState(""), [chatQuestion,setChatQuestion]=useState("");
  const [answer,setAnswer]=useState(""), [origin,setOrigin]=useState("Mandalay"), [tripArea,setTripArea]=useState("Mandalay"), [days,setDays]=useState(3);
  const [budget,setBudget]=useState(0), [itinerary,setItinerary]=useState(null), [loading,setLoading]=useState(false), [error,setError]=useState("");
  useEffect(()=>{request("/api/health").then(setHealth).catch(e=>setError(e.message)); request("/api/model-info").then(setModelInfo).catch(e=>setError(e.message));},[]);
  async function search(event) {
    event?.preventDefault(); if(!query.trim()) return; setLoading(true); setError(""); setItinerary(null);
    try { const data=await request("/api/recommendations",{query,limit:5}); setResults(data.results||[]); setMethod(data.recommendation_method||"Hybrid recommender"); if(!data.results?.length) setError("သတ်မှတ်ထားသော မြို့/ဒေသအတွင်း ရလဒ်မတွေ့ပါ။ အနီးအနားဒေသကို အလိုအလျောက် မချဲ့ထွင်ထားပါ။"); }
    catch(e){setError(e.message);} finally{setLoading(false);}
  }
  async function ask(event) {
    event.preventDefault(); if(!chatQuestion.trim()) return; setLoading(true); setError("");
    try { const data=await request("/api/chat",{question:chatQuestion}); setAnswer(data.answer||""); }
    catch(e){setError(e.message);} finally{setLoading(false);}
  }
  async function planTrip() {
    setLoading(true); setError("");
    try { const data=await request("/api/itinerary",{query:tripArea,origin,days:Number(days),places_per_day:2,max_total_budget_mmk:Number(budget)}); setItinerary(data); if(!data.total_places) setError("သတ်မှတ်ချက်နဲ့ ကိုက်ညီတဲ့ ခရီးစဉ် မတည်ဆောက်နိုင်သေးပါ။"); }
    catch(e){setError(e.message);} finally{setLoading(false);}
  }
  return <main className="app-shell">
    <header className="topbar"><a className="brand" href="#"><span className="brand-mark"><Compass size={21}/></span><span>SMART<span className="brand-accent">DESTINATION</span></span></a><div className="api-status"><span className={health?.status==="ok"?"status-dot online":"status-dot"}/>{health?health.destination_count+" destinations connected":"Connecting to API"}</div></header>
    <section className="hero"><div className="hero-copy"><div className="eyebrow"><Sparkles size={14}/> AI-POWERED MYANMAR TRAVEL</div><h1>Find your next<br/><em>meaningful journey.</em></h1><p>Explore destinations across Myanmar with hybrid AI recommendations and practical itinerary planning.</p></div><div className="hero-art"><div className="orbit orbit-one"/><div className="orbit orbit-two"/><Map size={88} strokeWidth={1}/><span className="map-pin pin-one"/><span className="map-pin pin-two"/><span className="map-pin pin-three"/></div></section>
    <section className="search-panel"><div className="section-kicker">01 / DISCOVER</div><h2>Where would you like to go?</h2><form className="search-row" onSubmit={search}><Search size={19}/><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Ask in Myanmar or English..."/><button className="primary-button" disabled={loading}>{loading?<LoaderCircle className="spin" size={17}/>:"Find places"}</button></form><div className="quick-prompts">{["ရန်ကုန်က နာမည်ကြီးတဲ့နေရာတွေ","ပုဂံက ဘုရားတွေ","တောင်ကြီးက သဘာဝနေရာတွေ"].map(item=><button key={item} onClick={()=>setQuery(item)}>{item}</button>)}</div></section>
    {error&&<div className="notice">{error}</div>}
    <section className="model-panel"><div><div className="section-kicker">AI / ML TECHNOLOGY</div><h2>How the recommender works</h2><p>Hybrid retrieval and neural representation learning work together to rank destinations.</p></div><div className="model-chips"><span>TF-IDF + Cosine Similarity</span><span>PyTorch Autoencoder · 128D</span><span>Multilingual Sentence Transformers · {modelInfo?.multilingual_semantic_search_enabled ? "ON" : "Optional / fallback"}</span><span>Autoencoder artifacts · {modelInfo?.autoencoder_artifacts_available ? "Available" : "Not detected"}</span></div><small>AI ranking scores are relative ranking signals, not probabilities.</small></section>\n    <section className="results-section"><div className="section-heading"><div><div className="section-kicker">02 / AI RECOMMENDATIONS</div><h2>Recommended destinations</h2></div><span className="result-count">{results.length} RESULTS</span></div>{method&&<p className="method-note">Ranking method: {method} · Geographic policy: Strict City Match</p>}<div className="place-grid">{results.map((place,index)=><DestinationCard key={place.source_destination_id||place.destination_id||place.id||index} place={place} index={index}/>)}</div></section>
    <section className="map-panel"><div className="section-kicker">03 / DESTINATION MAP</div><h2>Explore on the map</h2><div className="map-frame"><MapContainer center={results.length && results[0].latitude && results[0].longitude ? [Number(results[0].latitude),Number(results[0].longitude)] : [19.7633,96.0785]} zoom={results.length ? 10 : 6} scrollWheelZoom={false} style={{height:"360px",width:"100%"}}><TileLayer attribution="&copy; OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"/>{results.filter(p=>Number.isFinite(Number(p.latitude))&&Number.isFinite(Number(p.longitude))).map((p,i)=><CircleMarker key={p.source_destination_id||p.destination_id||i} center={[Number(p.latitude),Number(p.longitude)]} radius={8}><Popup><strong>{p.name||p.destination_name}</strong><br/>{p.town_or_area||p.region||p.state_region}</Popup></CircleMarker>)}</MapContainer></div></section>
    <section className="tools-grid"><div className="tool-panel"><div className="section-kicker">03 / AI ASSISTANT</div><h2>Ask your travel assistant</h2><form className="chat-form" onSubmit={ask}><input value={chatQuestion} onChange={e=>setChatQuestion(e.target.value)} placeholder="မေးခွန်းတစ်ခု ရိုက်ထည့်ပါ..."/><button aria-label="Send"><Send size={17}/></button></form>{answer&&<div className="answer-box">{answer}</div>}</div>
    <div className="tool-panel"><div className="section-kicker">04 / ITINERARY PLANNER</div><h2>Build a practical trip</h2><div className="planner-fields"><label>Trip destination city / area<input value={tripArea} onChange={e=>setTripArea(e.target.value)} placeholder="e.g. Mandalay, Bagan, Yangon"/></label><label>Starting city<select value={origin} onChange={e=>setOrigin(e.target.value)}>{["Yangon","Mandalay","Bagan","Naypyidaw","Taunggyi","Mawlamyine"].map(x=><option key={x}>{x}</option>)}</select></label><label>Trip days<input type="number" min="1" max="14" value={days} onChange={e=>setDays(e.target.value)}/></label><label>Maximum budget (MMK)<input type="number" min="0" value={budget} onChange={e=>setBudget(e.target.value)}/></label></div><button className="primary-button full-button" onClick={planTrip}><CalendarDays size={16}/> Generate itinerary</button>{itinerary&&<div className="answer-box">Places: {itinerary.total_places||0} · Estimated total: {itinerary.estimated_total_mmk?.toLocaleString()||"N/A"} MMK<br/>{itinerary.estimate_note}</div>}</div></section>
    <footer>SMART DESTINATION & ITINERARY RECOMMENDER <span>AI Engineering Level 1 Project</span></footer>
  </main>;
}
