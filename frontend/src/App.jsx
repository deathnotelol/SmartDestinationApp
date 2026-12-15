import React, { useEffect, useMemo, useState } from "react";
import {
  Compass,
  Search,
  Sparkles,
  ArrowRight,
  SlidersHorizontal,
  LoaderCircle,
  LogOut,
} from "lucide-react";
import DestinationCard from "./components/DestinationCard";
import DetailModal from "./components/DetailModal";
import AssistantPage from "./pages/AssistantPage";
import AdminPage from "./pages/AdminPage";
import AuthPage from "./pages/AuthPage";
import ItineraryPage from "./pages/ItineraryPage";
import SavedPage from "./pages/SavedPage";
import MobileAppPage from "./pages/MobileAppPage";
import { request, photo, uniqueResults } from "./lib/api";
import "./styles.css";
export default function App() {
  const [authToken, setAuthToken] = useState(
      () => localStorage.getItem("sd_auth_token") || "",
    ),
    [currentUser, setCurrentUser] = useState(null),
    [personalization, setPersonalization] = useState(null),
    [interactionUI, setInteractionUI] = useState({});
  const userId = currentUser ? "account_" + currentUser.id : "guest";
  const [welcomeSlide, setWelcomeSlide] = useState(0),
    [health, setHealth] = useState(null),
    [places, setPlaces] = useState([]),
    [query, setQuery] = useState(""),
    [results, setResults] = useState([]),
    [searched, setSearched] = useState(false),
    [loading, setLoading] = useState(false),
    [error, setError] = useState(""),
    [detail, setDetail] = useState(null),
    [assistant, setAssistant] = useState(false),
    [category, setCategory] = useState("All"),
    [page, setPage] = useState(1),
    [showAllPlaces, setShowAllPlaces] = useState(false);
  const pageSize = 28;
  const isAdmin =
    window.location.pathname === "/admin" ||
    window.location.pathname === "/admin/";
  const isItinerary =
    window.location.pathname === "/itinerary" ||
    window.location.pathname === "/itinerary/";
  const isSaved =
    window.location.pathname === "/saved" ||
    window.location.pathname === "/saved/";
  const isMobileApp = ["/mobile-app", "/mobile-app/"].includes(window.location.pathname);
  const isAuth = ["/login", "/register"].includes(
    window.location.pathname.replace(/\/+$/, ""),
  );
  useEffect(() => {
    const timer = window.setInterval(
      () => setWelcomeSlide((i) => (i + 1) % 4),
      5000,
    );
    return () => window.clearInterval(timer);
  }, []);
  useEffect(() => {
    request("/api/health")
      .then(setHealth)
      .catch((e) => setError(e.message));
    request("/api/destinations?limit=2000")
      .then((d) => setPlaces(uniqueResults(d.results)))
      .catch((e) => setError(e.message));
    if (authToken) {
      request("/api/auth/me", null, authToken)
        .then((r) => {
          setCurrentUser(r.user);
          if (r.user.role === "user")
            loadPersonalized("account_" + r.user.id, authToken);
        })
        .catch((e) => {
          if (e?.status === 401 || e?.status === 403) {
            localStorage.removeItem("sd_auth_token");
            localStorage.removeItem("sd_auth_user");
            sessionStorage.removeItem("sd_admin_token");
            setAuthToken("");
            setCurrentUser(null);
          }
        });
    }
  }, []);
  const categories = [
    {
      name: "Outdoors",
      icon: "🏞️",
      image:
        "/images/categories/outdoors.webp",
    },
    {
      name: "Food",
      icon: "🍜",
      image: "/images/categories/food.webp",
    },
    {
      name: "Culture",
      icon: "🏛️",
      image:
        "/images/categories/culture.webp",
    },
    {
      name: "Water",
      icon: "🌊",
      image:
        "/images/categories/water.webp",
    },
  ];
  const filtered = useMemo(
    () =>
      category === "All"
        ? places
        : places.filter((p) =>
            (p.category || p.attraction_type || "")
              .toLowerCase()
              .includes(category.toLowerCase()),
          ),
    [places, category],
  );
  const pageItems = useMemo(() => {
    const source = searched ? results : filtered;
    const visibleSource = !searched && !showAllPlaces ? source.slice(0, 12) : source;
    return visibleSource.slice((page - 1) * pageSize, page * pageSize);
  }, [results, filtered, page, searched, showAllPlaces]);
  const pageCount = Math.max(
    1,
    Math.ceil((searched ? results.length : (!showAllPlaces ? Math.min(filtered.length, 12) : filtered.length)) / pageSize),
  );
  function showCatalogue(nextCategory = "All") {
    setResults([]);
    setSearched(false);
    setError("");
    setPage(1);
    setCategory(nextCategory);
    setShowAllPlaces(true);
  }
  async function search(e) {
    e?.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError("");
    try {
      const d = await request("/api/recommendations", { query, limit: 20 });
      const nextResults = uniqueResults(d.results);
      setResults(nextResults);
      setSearched(true);
      setPersonalization(null);
      setPage(1);
      setCategory("All");
      if (currentUser?.role === "user")
        nextResults.slice(0, 5).forEach((place) => {
          const destinationId = String(
            place.destination_id ||
              place.source_destination_id ||
              place.id ||
              "",
          );
          if (destinationId)
            request(
              "/api/personalization/event",
              { destination_id: destinationId, event_type: "search" },
              authToken,
            ).catch(() => {});
        });
      if (!nextResults.length)
        setError("သတ်မှတ်ထားသော မြို့/ဒေသအတွင်း ရလဒ်မတွေ့ပါ။");
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    let active = true;
    const accountKey = currentUser ? "account_" + currentUser.id : "guest";
    request("/api/destinations/engagement", null, authToken)
      .then((response) => {
        if (!active) return;
        setInteractionUI((current) => {
          const next = { ...current };
          Object.entries(response.destinations || {}).forEach(
            ([destinationId, engagement]) => {
              const key = [accountKey, destinationId, "like"].join(":");
              next[key] = {
                ...(next[key] || {}),
                count: Number(engagement.like_count || 0),
                active: Boolean(engagement.liked_by_me),
              };
            },
          );
          return next;
        });
      })
      .catch(() => {});
    if (currentUser && authToken) {
      request("/api/personalization/summary", null, authToken)
        .then((summaryResponse) => {
          if (!active) return;
          setInteractionUI((current) => {
            const next = { ...current };
            Object.entries(summaryResponse.destinations || {}).forEach(([destinationId, summary]) => {
              ["like", "save", "visited"].forEach((type) => {
                const count = Number(summary[type] || 0);
                const key = [accountKey, destinationId, type].join(":");
                next[key] = {
                  ...(next[key] || {}),
                  active: count > 0,
                  count: type === "like" ? Number(next[key]?.count ?? count) : count,
                };
              });
              if (summary.rating_value != null) {
                next[[accountKey, destinationId, "rating"].join(":")] = {
                  count: Number(summary.rating || 0), active: true,
                  rating: Number(summary.rating_value),
                };
              }
            });
            return next;
          });
        })
        .catch(() => {});
    }
    return () => {
      active = false;
    };
  }, [authToken, currentUser?.id, currentUser?.role]);

  async function loadPersonalized(forUser = userId, token = authToken) {
    if (!token || !String(forUser).startsWith("account_")) return;
    const [d, s] = await Promise.all([
      request("/api/personalization/recommendations", { limit: 50 }, token),
      request("/api/personalization/summary", null, token),
    ]);
    setResults(d.results || []);
    setSearched(true);
    setPersonalization(d.personalization || null);
    setInteractionUI((current) => {
      const next = { ...current };
      Object.entries(s.destinations || {}).forEach(
        ([destinationId, summary]) => {
          ["like", "save", "visited"].forEach((type) => {
            const count = Number(summary[type] || 0);
            if (count) {
              const key = [forUser, destinationId, type].join(":");
              const previous = next[key] || {};
              next[key] = {
                ...previous,
                // Like count is the public distinct-account total from the
                // engagement endpoint; summary only determines my active state.
                count: type === "like" ? Number(previous.count ?? count) : count,
                active: true,
              };
            }
          });
          if (summary.rating_value != null)
            next[[forUser, destinationId, "rating"].join(":")] = {
              count: Number(summary.rating || 0),
              active: true,
              rating: Number(summary.rating_value),
            };
        },
      );
      return next;
    });
    setPage(1);
  }
  async function handleAction(place, eventType, rating) {
    if (!currentUser) {
      window.location.href = "/login";
      return;
    }
    const destinationId = String(
      place.destination_id || place.source_destination_id || place.id || "",
    );
    if (!destinationId) return;
    try {
      const response = await request(
        "/api/personalization/event",
        {
          destination_id: destinationId,
          event_type: eventType,
          ...(rating ? { rating } : {}),
        },
        authToken,
      );
      const key = [userId, destinationId, eventType].join(":");
      // Like/Unlike, Save/Unsave and Not-Interested are toggles: the backend
      // reports the new active state, so the button reflects on/off instead
      // of incrementing forever.
      const isToggle = ["like", "save", "visited", "dismiss"].includes(
        eventType,
      );
      const active = isToggle ? Boolean(response.active) : true;
      setInteractionUI((current) => ({
        ...current,
        [key]: {
          count:
            eventType === "like"
              ? Number(response.like_count || 0)
              : active
                ? 1
                : 0,
          active,
          rating: eventType === "rating" ? rating : current[key]?.rating,
        },
      }));
      if (currentUser?.role === "user") await loadPersonalized(userId, authToken);
    } catch (e) {
      setError(e.message);
    }
  }
  function logout() {
    localStorage.removeItem("sd_auth_token");
    localStorage.removeItem("sd_auth_user");
    sessionStorage.removeItem("sd_admin_token");
    setAuthToken("");
    setCurrentUser(null);
    setPersonalization(null);
    setInteractionUI({});
    setResults([]);
    setSearched(false);
  }
  async function openPlace(p) {
    const destinationId = String(
      p.destination_id || p.source_destination_id || p.id || "",
    );
    if (currentUser?.role === "user" && destinationId)
      request(
        "/api/personalization/event",
        { destination_id: destinationId, event_type: "click" },
        authToken,
      ).catch(() => {});
    try {
      setDetail(p.id ? await request("/api/destinations/" + p.id) : p);
    } catch {
      setDetail(p);
    }
  }
  if (isAdmin) return <AdminPage />;
  if (isMobileApp) return <MobileAppPage />;
  if (isAuth) return <AuthPage />;
  if (isSaved)
    return (
      <>
        <SavedPage
          token={authToken}
          username={currentUser?.username}
          userId={userId}
          canInteract={currentUser?.role === "user"}
          onClose={() => {
            window.location.href = "/";
          }}
          onOpenPlace={openPlace}
          onAction={handleAction}
          interactionUI={interactionUI}
        />
        {detail && (
          <DetailModal place={detail} onClose={() => setDetail(null)} />
        )}
      </>
    );
  if (isItinerary)
    return (
      <>
        <ItineraryPage
          onClose={() => {
            window.location.href = "/";
          }}
          onOpenPlace={openPlace}
          token={authToken}
          canUseSaved={currentUser?.role === "user"}
        />
        {detail && (
          <DetailModal place={detail} onClose={() => setDetail(null)} />
        )}
      </>
    );
  if (assistant)
    return (
      <>
        <AssistantPage
          onClose={() => setAssistant(false)}
          onOpenPlace={openPlace}
        />
        {detail && (
          <DetailModal place={detail} onClose={() => setDetail(null)} />
        )}
      </>
    );
  return (
    <main className="site-shell">
      <header className="site-header">
        <a className="brand" href="/">
          <span className="brand-icon">
            <Compass />
          </span>
          <b>
            Smart<span>Destination</span>
          </b>
        </a>
        <div className="demo-user-control">
          {currentUser ? (
            <>
              <span className="account-greeting">
                Hi, <b>{currentUser.username}</b>
              </span>
              {currentUser.role === "user" && (
                <button
                  type="button"
                  onClick={() => loadPersonalized(userId, authToken)}
                >
                  For you
                </button>
              )}
              {(currentUser.role === "admin" ||
                currentUser.role === "superadmin") && (
                <a href="/admin">Admin</a>
              )}
              <button type="button" className="account-logout" onClick={logout}>
                <LogOut size={14} /> Logout
              </button>
            </>
          ) : (
            <>
              <a href="/login">Login</a>
              <span>|</span>
              <a href="/register">Register</a>
            </>
          )}
        </div>
        <form className="header-search" onSubmit={search}>
          <Search />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="ရှာဖွေရန်"
          />
          <button>Search</button>
        </form>
        <nav>
          <button onClick={() => setAssistant(true)}>
            <Sparkles /> Plan with AI
          </button>
          <a href="/itinerary">Itinerary Planner</a>
          <a href="/mobile-app" className="mobile-app-nav-link">Mobile App</a>
          <a
            href="#discover"
            onClick={(e) => {
              e.preventDefault();
              setResults([]);
              setSearched(false);
              setPersonalization(null);
              setCategory("All");
              setShowAllPlaces(false);
              setPage(1);
              document
                .getElementById("discover")
                ?.scrollIntoView({ behavior: "smooth", block: "start" });
              window.history.replaceState(null, "", "#discover");
            }}
          >
            Discover
          </a>
          <a
            href="#popular"
            onClick={(e) => {
              e.preventDefault();
              setResults([]);
              setSearched(false);
              setPersonalization(null);
              setCategory("All");
              setShowAllPlaces(false);
              setPage(1);
              document
                .getElementById("popular")
                ?.scrollIntoView({ behavior: "smooth", block: "start" });
              window.history.replaceState(null, "", "#popular");
            }}
          >
            Popular
          </a>
          {(currentUser?.role === "admin" || currentUser?.role === "superadmin") && (
            <a href="/admin" className="admin-dashboard-link">Admin Dashboard</a>
          )}
          {currentUser?.role === "user" && (
            <a href="/saved">Saved</a>
          )}
        </nav>
      </header>
      <section className="welcome-strip">
        <div className="welcome-copy">
          <span className="eyebrow">DISCOVER MYANMAR · TRAVEL DIFFERENTLY</span>
          <h1>
            Find places that
            <br />
            <em>stay with you.</em>
          </h1>
          <p>
            မြန်မာနိုင်ငံတစ်ဝန်းက သွားရောက်လည်ပတ်သင့်တဲ့ နေရာတွေကို
            ရှာဖွေလိုက်ပါ။
          </p>
          <button className="primary-button" onClick={() => setAssistant(true)}>
            <Sparkles size={17} /> Plan your trip with AI{" "}
            <ArrowRight size={16} />
          </button>
        </div>
        <div
          className="welcome-slideshow"
          aria-label="Myanmar travel photo slideshow"
        >
          <div className="welcome-slides-track">
            {[1, 2, 3, 4].map((n, i) => (
              <img
                key={n}
                className={
                  "welcome-slide " + (i === welcomeSlide ? "active" : "")
                }
                src={"/images/heading/" + n + ".jpg"}
                alt={"Myanmar travel inspiration " + n}
                loading={i === 0 ? "eager" : "lazy"}
              />
            ))}
          </div>
          <div className="welcome-slide-shade"></div>
          <div className="welcome-slide-caption">
            <span>EXPLORE · EXPERIENCE · REMEMBER</span>
            <b>Discover the beauty of Myanmar</b>
          </div>
          <div className="welcome-slide-controls">
            <button
              type="button"
              aria-label="Previous photo"
              onClick={() => setWelcomeSlide((i) => (i + 3) % 4)}
            >
              ‹
            </button>
            <div>
              {[0, 1, 2, 3].map((i) => (
                <button
                  type="button"
                  key={i}
                  aria-label={"Show photo " + (i + 1)}
                  className={welcomeSlide === i ? "active" : ""}
                  onClick={() => setWelcomeSlide(i)}
                />
              ))}
            </div>
            <button
              type="button"
              aria-label="Next photo"
              onClick={() => setWelcomeSlide((i) => (i + 1) % 4)}
            >
              ›
            </button>
          </div>
        </div>
      </section>
      <section className="category-section" id="discover">
        <div className="section-title">
          <div>
            <small>EXPLORE BY INTEREST</small>
            <h2>Whatever you're into, we've got it</h2>
          </div>
          <span className="count-pill">4 INTEREST CATEGORIES</span>
        </div>
        <div className="category-grid">
          {categories.map((c) => {
            const term =
              c.name === "Outdoors" ? "nature" : c.name.toLowerCase();
            return (
              <button
                key={c.name}
                className={"category-tile " + c.name.toLowerCase()}
                style={{
                  backgroundImage:
                    "linear-gradient(0deg,#061e18c9,transparent 75%),url(" +
                    c.image +
                    ")",
                }}
                onClick={() => {
                  setShowAllPlaces(true);
                  setCategory(c.name === "Outdoors" ? "Nature" : c.name);
                  setResults([]);
                  setSearched(false);
                  setError("");
                  setPage(1);
                  document
                    .getElementById("popular")
                    ?.scrollIntoView({ behavior: "smooth" });
                }}
              >
                <span>{c.icon}</span>
                <b>{c.name}</b>
              </button>
            );
          })}
        </div>
      </section>
      <section className="popular-section" id="popular">
        <div className="section-title">
          <div>
            <small>POPULAR DESTINATIONS · AI + CATALOGUE RANKING</small>
            <h2>
              {personalization
                ? "Recommended for " + (currentUser?.username || "you")
                : results.length
                  ? "Recommended for your search"
                  : "Popular places to explore"}
            </h2>
            <p>
              {personalization
                ? personalization.note ||
                  `${personalization.event_count || 0} actions from your account shape these recommendations.`
                : results.length
                  ? "AI-ranked results based on your query"
                  : `Explore all ${places.length.toLocaleString()} destinations, prioritised by popularity and catalogue ranking. Select a card to see its full guide.`}
            </p>
            {personalization?.top_preferences && (
              <div className="personalization-tags">
                {Object.entries(personalization.top_preferences).flatMap(
                  ([field, values]) =>
                    (values || []).slice(0, 3).map((value) => (
                      <span key={field + value}>
                        {field.replaceAll("_", " ")} · {value}
                      </span>
                    )),
                )}
              </div>
            )}
          </div>
          <button className="text-button" onClick={() => { setShowAllPlaces(true); setPage(1); }}>
            {showAllPlaces || searched ? `${searched ? results.length : filtered.length} places` : `Top ${Math.min(12, filtered.length)} places`} <ArrowRight size={15}/>
          </button>
        </div>
        <div className="filter-row">
          <button
            className={category === "All" ? "active" : ""}
            onClick={() => showCatalogue("All")}
          >
            All places
          </button>
          {[
            "Nature",
            "Religious",
            "Culture",
            "Shopping",
            "History",
            "Food",
          ].map((c) => (
            <button
              key={c}
              className={category === c ? "active" : ""}
              onClick={() => {
                showCatalogue(c);
              }}
            >
              {c}
            </button>
          ))}
          <span>
            <SlidersHorizontal size={14} />{" "}
            {health?.unique_destination_count || places.length || "—"}{" "}
            destinations
          </span>
        </div>
        {error && <div className="notice">{error}</div>}
        {loading ? (
          <div className="loading-state">
            <LoaderCircle className="spin" /> Finding places…
          </div>
        ) : (
          <div className="destination-grid">
            {pageItems.map((p, i) => (
              <DestinationCard
                key={p.id || p.source_destination_id || i}
                place={p}
                onOpen={openPlace}
                userId={userId}
                onAction={handleAction}
                interactionUI={interactionUI}
                canInteract={Boolean(currentUser)}
              />
            ))}
          </div>
        )}
        <div className="home-pagination">
          <button disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
            Previous
          </button>
          <span>
            Page {page} of {pageCount} ·{" "}
            {(results.length
              ? results.length
              : filtered.length
            ).toLocaleString()}{" "}
            destinations
          </span>
          <button
            disabled={page >= pageCount}
            onClick={() => setPage((p) => p + 1)}
          >
            Next
          </button>
        </div>
        {!places.length && (
          <p className="empty-note">
            Destination database ကို load လုပ်နေပါတယ်…
          </p>
        )}
      </section>
      <section className="ai-banner">
        <div>
          <small>YOUR PERSONAL TRAVEL PLANNER</small>
          <h2>
            Not sure where to go?
            <br />
            Let AI plan something memorable.
          </h2>
          <p>
            သွားမယ့်ရက်၊ ခရီးသွားအဖွဲ့နဲ့ စိတ်ဝင်စားမှုအလိုက် ခရီးစဉ်အကြံပြုချက်
            ရယူပါ။
          </p>
          <button className="light-button" onClick={() => setAssistant(true)}>
            Start planning <ArrowRight size={16} />
          </button>
        </div>
        <Sparkles size={74} />
      </section>
      <footer>
        <div className="brand">
          <span className="brand-icon">
            <Compass />
          </span>
          <b>
            Smart<span>Destination</span>
          </b>
        </div>
        <p>AI Engineering Level 1 · Myanmar Travel Discovery</p>
        <small>
          Destination details and estimated travel information should be
          verified before travel.
        </small>
      </footer>
      {detail && <DetailModal place={detail} onClose={() => setDetail(null)} />}
    </main>
  );
}
