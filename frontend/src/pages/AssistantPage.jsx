import React, { useEffect, useMemo, useState } from "react";
import {
  ArrowLeft,
  Send,
  Sparkles,
  Plus,
  CalendarDays,
  MapPin,
  Star,
  LoaderCircle,
  Heart,
  ChevronDown,
} from "lucide-react";
import { MapContainer, TileLayer, Marker, Popup, useMap } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import "../lib/leafletIcon";
import { request, title, area, description, photo, uniqueResults } from "../lib/api";
function MapAutoResize() {
  const map = useMap();
  useEffect(() => {
    const container = map.getContainer();
    const invalidate = () => map.invalidateSize();
    invalidate();
    const timer = window.setTimeout(invalidate, 250);
    let observer;
    if (typeof ResizeObserver !== "undefined") {
      observer = new ResizeObserver(invalidate);
      observer.observe(container);
    }
    window.addEventListener("resize", invalidate);
    return () => {
      window.clearTimeout(timer);
      if (observer) observer.disconnect();
      window.removeEventListener("resize", invalidate);
    };
  }, [map]);
  return null;
}
export default function AssistantPage({ onClose, onOpenPlace }) {
  const [query, setQuery] = useState(""),
    [messages, setMessages] = useState([
      {
        role: "assistant",
        text: "မင်္ဂလာပါ။ ဘယ်မြို့ကို သွားချင်လဲ၊ ဘယ်နှရက်နေမလဲ၊ ဘယ်လိုခရီးသွားပုံစံကို နှစ်သက်လဲ ပြောပြပါ။",
      },
    ]),
    [places, setPlaces] = useState([]),
    [days, setDays] = useState("2"),
    [month, setMonth] = useState("ဒီဇင်ဘာ–ဖေဖော်ဝါရီ"),
    [style, setStyle] = useState("မိသားစု"),
    [busy, setBusy] = useState(false);
  const [chatWidth, setChatWidth] = useState(320);
  const [mapWidth, setMapWidth] = useState(350);
  const [resizeDrag, setResizeDrag] = useState(null);
  function beginResize(side, event) {
    if (window.innerWidth <= 1100) return;
    event.preventDefault();
    event.currentTarget.setPointerCapture?.(event.pointerId);
    setResizeDrag({
      side,
      startX: event.clientX,
      startWidth: side === "chat" ? chatWidth : mapWidth,
    });
  }
  function moveResize(event) {
    if (!resizeDrag) return;
    const delta = event.clientX - resizeDrag.startX;
    if (resizeDrag.side === "chat") {
      setChatWidth(Math.min(Math.min(520, window.innerWidth - mapWidth - 376), Math.max(260, resizeDrag.startWidth + delta)));
    } else {
      setMapWidth(Math.min(Math.min(520, window.innerWidth - chatWidth - 376), Math.max(250, resizeDrag.startWidth - delta)));
    }
  }
  function keyboardResize(side, event) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    const step = event.shiftKey ? 32 : 12;
    const delta = event.key === "ArrowRight" ? step : -step;
    if (side === "chat") setChatWidth((w) => Math.min(520, Math.max(260, w + delta)));
    else setMapWidth((w) => Math.min(520, Math.max(250, w - delta)));
  }
  const center = useMemo(() => {
    const p = places.find((x) => Number(x.latitude) && Number(x.longitude));
    return p ? [Number(p.latitude), Number(p.longitude)] : [21.17, 94.86];
  }, [places]);
  async function send(text = query) {
    if (!text.trim() || busy) return;
    setBusy(true);
    setMessages((m) => [...m, { role: "user", text }]);
    setQuery("");
    try {
      const [chat, rec] = await Promise.all([
        request("/api/chat", { question: text }),
        request("/api/recommendations", { query: text, limit: 12 }),
      ]);
      setPlaces(uniqueResults(rec.results));
      setMessages((m) => [
        ...m,
        {
          role: "assistant",
          text: chat.answer || "အကြံပြုချက်တွေကို ပြင်ဆင်ပေးထားပါတယ်။",
        },
      ]);
    } catch (e) {
      setMessages((m) => [...m, { role: "assistant", text: e.message }]);
    } finally {
      setBusy(false);
    }
  }
  async function plan() {
    if (busy) return;
    setBusy(true);
    try {
      const last =
        [...messages].reverse().find((m) => m.role === "user")?.text || query;
      const p = await request("/api/itinerary", {
        query: last,
        origin: "Yangon",
        days: Number(days),
        places_per_day: 2,
        season:
          month === "ဒီဇင်ဘာ–ဖေဖော်ဝါရီ"
            ? "winter"
            : month === "မတ်–မေ"
              ? "summer"
              : month === "ဇွန်–အောက်တိုဘာ"
                ? "rainy"
                : "All",
        interests: [
          style === "မိသားစု"
            ? "family-friendly"
            : style === "စုံတွဲ"
              ? "couples romantic"
              : style === "လူငယ်အဖွဲ့"
                ? "adventure group"
                : "solo travel",
        ],
        max_total_budget_mmk: 0,
      });
      const list = Object.values(p.days || {})
        .flat()
        .map((x) => x.destination || x.name || x.destination_name)
        .filter(Boolean);
      setMessages((m) => [
        ...m,
        {
          role: "assistant",
          text: list.length
            ? "ခရီးစဉ် အကြမ်းဖျင်း စီစဉ်ပြီးပါပြီ။ " + list.join("၊ ")
            : p.message || "ခရီးစဉ် မရရှိသေးပါ။",
        },
      ]);
    } catch (e) {
      setMessages((m) => [...m, { role: "assistant", text: e.message }]);
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="assistant-workspace">
      <header className="assistant-workspace-top">
        <button onClick={onClose}>
          <ArrowLeft /> Back to discovery
        </button>
        <b>
          <Sparkles /> AI Travel Assistant
        </b>
        <span>Myanmar destination planner</span>
      </header>
      <div
        className="assistant-columns"
        style={{
          "--assistant-chat-width": `${chatWidth}px`,
          "--assistant-map-width": `${mapWidth}px`,
        }}
      >
        <aside className="assistant-chat-column">
          <div className="assistant-date">
            <CalendarDays /> Dates & travellers <ChevronDown />
          </div>
          <p className="assistant-disclaimer">
            AI အကြံပြုချက်များသည် အမှားပါနိုင်ပါသည်။ ခရီးမထွက်မီ
            လက်ရှိအခြေအနေကို ထပ်မံစစ်ဆေးပါ။
          </p>
          <div className="assistant-chat-history">
            {messages.map((m, i) => (
              <div key={i} className={"chat-message " + m.role}>
                <div className="bubble">{m.text}</div>
              </div>
            ))}
            {busy && (
              <div className="chat-message assistant">
                <div className="bubble">
                  <LoaderCircle className="spin" /> ရှာဖွေနေပါသည်…
                </div>
              </div>
            )}
          </div>
          <div className="assistant-trip-options">
            <b>ခရီးကြာချိန်</b>
            <div>
              {["1", "2", "3", "4"].map((x) => (
                <button
                  className={days === x ? "selected" : ""}
                  onClick={() => setDays(x)}
                  key={x}
                >
                  + {x} ရက်
                </button>
              ))}
            </div>
            <b>သွားမယ့်ကာလ</b>
            <select value={month} onChange={(e) => setMonth(e.target.value)}>
              <option>ဒီဇင်ဘာ–ဖေဖော်ဝါရီ</option>
              <option>မတ်–မေ</option>
              <option>ဇွန်–အောက်တိုဘာ</option>
              <option>မသေချာသေး</option>
            </select>
            <b>ခရီးသွားပုံစံ</b>
            <div>
              {["လူငယ်အဖွဲ့", "စုံတွဲ", "မိသားစု", "တစ်ယောက်တည်း"].map((x) => (
                <button
                  className={style === x ? "selected" : ""}
                  onClick={() => setStyle(x)}
                  key={x}
                >
                  {x}
                </button>
              ))}
            </div>
            <button
              className="assistant-plan-button"
              onClick={plan}
              disabled={busy}
            >
              <CalendarDays size={16} /> Build my itinerary
            </button>
          </div>
          <form
            className="assistant-composer"
            onSubmit={(e) => {
              e.preventDefault();
              send(query);
            }}
          >
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="မြို့နာမည်၊ ခရီးအစီအစဉ်ကို မေးမြန်းပါ..."
            />
            <button disabled={busy}>
              <Send />
            </button>
          </form>
          <small className="assistant-tip">
            Tip: မြို့နာမည်၊ ခရီးကြာချိန်နဲ့ စိတ်ဝင်စားမှုကို ထည့်မေးပါ။
          </small>
        </aside>
        <button
          type="button"
          className="assistant-resize-handle"
          aria-label="Resize chat panel"
          aria-orientation="vertical"
          role="separator"
          title="Drag to resize chat panel"
          onPointerDown={(event) => beginResize("chat", event)}
          onPointerMove={moveResize}
          onPointerUp={() => setResizeDrag(null)}
          onPointerCancel={() => setResizeDrag(null)}
          onKeyDown={(event) => keyboardResize("chat", event)}
        />
        <section className="assistant-results-column">
          <div className="assistant-results-head">
            <div>
              <small>AI-POWERED DESTINATION MATCHES</small>
              <h1>Recommended for your trip</h1>
              <p>{places.length} places · Select a card to view details</p>
            </div>
            <button
              onClick={() =>
                send(
                  [...messages].reverse().find((m) => m.role === "user")
                    ?.text || query,
                )
              }
              disabled={busy}
            >
              <Sparkles size={15} /> Regenerate
            </button>
          </div>
          {places.length ? (
            <div className="assistant-results-scroll">
              {places.map((p, i) => (
                <article
                  className="assistant-place-card"
                  key={p.id || i}
                  onClick={() => onOpenPlace(p)}
                >
                  <div className="assistant-place-image">
                    {photo(p) ? (
                      <img src={photo(p)} alt={title(p)} />
                    ) : (
                      <div className="photo-placeholder">Myanmar discovery</div>
                    )}
                    <span>{String(i + 1).padStart(2, "0")}</span>
                  </div>
                  <div className="assistant-place-info">
                    <small>
                      <MapPin size={12} /> {area(p)}
                    </small>
                    <h2>{title(p)}</h2>
                    <p>{description(p)}</p>
                    <div>
                      {p.category || p.attraction_type || "Attraction"}{" "}
                      {p.user_rating && " · ★ " + p.user_rating}{" "}
                      {p.budget_level && " · " + p.budget_level}
                    </div>
                    <div className="assistant-card-actions">
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          onOpenPlace(p);
                        }}
                      >
                        Explore details →
                      </button>
                      <button
                        className="assistant-plan-place"
                        onClick={(e) => {
                          e.stopPropagation();
                          sessionStorage.setItem(
                            "sd_itinerary_destination",
                            title(p) + " (" + area(p) + ")",
                          );
                          window.location.href = "/itinerary";
                        }}
                      >
                        <CalendarDays size={14} /> Plan this trip
                      </button>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <div className="assistant-empty">
              <Sparkles size={30} />
              <h2>Where would you like to go?</h2>
              <p>
                မေးမြန်းလိုသည်များ မေးမြန်းနိုင်ပါသည်။
              </p>
            </div>
          )}
        </section>
        <button
          type="button"
          className="assistant-resize-handle"
          aria-label="Resize map panel"
          aria-orientation="vertical"
          role="separator"
          title="Drag to resize map panel"
          onPointerDown={(event) => beginResize("map", event)}
          onPointerMove={moveResize}
          onPointerUp={() => setResizeDrag(null)}
          onPointerCancel={() => setResizeDrag(null)}
          onKeyDown={(event) => keyboardResize("map", event)}
        />
        <aside className="assistant-map-column">
          <div className="assistant-map-head">
            <b>Map view</b>
            <small>Destination locations</small>
          </div>
          <div className="assistant-map">
            {places.length ? (
              <MapContainer
                key={center.join(",")}
                center={center}
                zoom={8}
                scrollWheelZoom
                style={{ height: "100%", width: "100%" }}
              >
                <TileLayer
                  attribution="&copy; OpenStreetMap"
                  url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
                />
                <MapAutoResize />
                {places
                  .filter((p) => Number(p.latitude) && Number(p.longitude))
                  .map((p, i) => (
                    <Marker
                      key={p.id || i}
                      position={[Number(p.latitude), Number(p.longitude)]}
                    >
                      <Popup>
                        <b>{title(p)}</b>
                        <br />
                        {area(p)}
                      </Popup>
                    </Marker>
                  ))}
              </MapContainer>
            ) : (
              <div className="map-empty">
                <MapPin size={26} />
                Map pins will appear with recommendations.
              </div>
            )}
          </div>
        </aside>
      </div>
    </main>
  );
}
