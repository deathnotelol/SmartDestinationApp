import React, { useEffect, useState } from "react";
import { ArrowLeft, Bookmark, LoaderCircle, RotateCcw } from "lucide-react";
import DestinationCard from "../components/DestinationCard";
import { request } from "../lib/api";

// Saved Destinations page (spec §2): lists only the signed-in account's own
// saves and lets the user reset their personalization preferences (§6).
export default function SavedPage({
  token,
  username,
  userId,
  onClose,
  onOpenPlace,
  onAction,
  interactionUI,
  canInteract,
}) {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  async function loadSaved() {
    setLoading(true);
    setError("");
    try {
      const d = await request("/api/personalization/saved", null, token);
      setItems(d.results || []);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadSaved();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function resetPreferences() {
    setMessage("");
    setError("");
    try {
      const d = await request(
        "/api/personalization/reset",
        { limit: 1 },
        token,
      );
      setItems([]);
      setMessage(
        `Personalization cleared (${d.deleted || 0} interactions removed).`,
      );
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <main className="saved-page">
      <header className="itinerary-top">
        <button onClick={onClose}>
          <ArrowLeft size={17} /> Back to discovery
        </button>
        <div>
          <Bookmark />
          <b>Saved Destinations</b>
        </div>
        <span>{username ? username + "'s list" : "Your list"}</span>
      </header>
      <section className="itinerary-hero">
        <small>YOUR PERSONAL COLLECTION</small>
        <h1>Places you saved for later.</h1>
        <p>
          သင်သိမ်းထားသော နေရာများကို ဤနေရာတွင် ပြန်ကြည့်နိုင်ပါသည်။
          ၎င်းတို့ကို အကြံပြုချက်အသစ်များတွင် ထပ်မပြပါ။
        </p>
      </section>
      <div className="saved-toolbar">
        <span>{items.length} saved destinations</span>
        <button
          type="button"
          className="reset-button"
          onClick={resetPreferences}
          disabled={!items.length && !interactionUI}
        >
          <RotateCcw size={14} /> Reset personalization
        </button>
      </div>
      {message && <div className="notice notice-ok">{message}</div>}
      {error && <div className="notice">{error}</div>}
      {loading ? (
        <div className="loading-state">
          <LoaderCircle className="spin" /> Loading your saved places…
        </div>
      ) : items.length ? (
        <div className="destination-grid">
          {items.map((p, i) => (
            <DestinationCard
              key={p.id || p.source_destination_id || i}
              place={p}
              onOpen={onOpenPlace}
              userId={userId}
              onAction={onAction}
              interactionUI={interactionUI}
              canInteract={canInteract}
            />
          ))}
        </div>
      ) : (
        <p className="empty-note">
          You haven't saved any destinations yet. Tap <b>Save</b> on a card to
          build your list.
        </p>
      )}
    </main>
  );
}
