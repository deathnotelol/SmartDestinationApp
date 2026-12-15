import React, { useEffect, useState } from "react";
import {
  MapPin,
  Star,
  Clock3,
  Wallet,
  Camera,
  ArrowRight,
  Heart,
} from "lucide-react";
import { imageList, title, area, description } from "../lib/api";

export default function DestinationCard({
  place,
  onOpen,
  compact = false,
  userId = "guest",
  onAction,
  interactionUI = {},
  canInteract = false,
}) {
  const pics = imageList(place);
  const destinationId = String(
    place.destination_id || place.source_destination_id || place.id || "",
  );
  const [imageIndex, setImageIndex] = useState(0);
  const [failedPics, setFailedPics] = useState([]);
  const availablePics = pics.filter((image) => !failedPics.includes(image));
  // A failed image can shrink the list while the slideshow index is still high.
  // Wrap the index so the next valid photo is always shown instead of a blank card.
  const src = availablePics.length ? availablePics[imageIndex % availablePics.length] : "";

  // Keep cards visually alive when a destination has multiple verified photos.
  // Failed URLs are skipped so a blocked host cannot leave a broken card image.
  useEffect(() => {
    setImageIndex(0);
    setFailedPics([]);
  }, [destinationId, pics.join("|")]);
  useEffect(() => {
    if (availablePics.length < 2) return undefined;
    const timer = window.setInterval(() => {
      setImageIndex((current) => (current + 1) % availablePics.length);
    }, 10000);
    return () => window.clearInterval(timer);
  }, [availablePics.length]);
  const action = (type) =>
    interactionUI[[userId, destinationId, type].join(":")] || {
      count: 0,
      active: false,
    };
  const like = action("like"),
    save = action("save"),
    visited = action("visited"),
    dismiss = action("dismiss"),
    rating = action("rating");
  const openWithKeyboard = (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onOpen(place);
    }
  };

  return (
    <div className="destination-card-wrap">
      <article className={"destination-card" + (compact ? " compact" : "")}>
        <div className="card-photo">
          <button
            type="button"
            className="card-photo-open"
            aria-label={"Explore " + title(place)}
            onClick={() => onOpen(place)}
          >
            {src ? (
              <img
                src={src}
                alt={title(place)}
                loading="lazy"
                onError={() => setFailedPics((current) => current.includes(src) ? current : [...current, src])}
              />
            ) : (
              <div className="photo-placeholder">
                <Camera size={27} />
                <span>Myanmar discovery</span>
              </div>
            )}
            <span className="photo-category">{place.category || "Explore"}</span>
          </button>
          <button
            type="button"
            className={"heart" + (like.active ? " is-active" : "")}
            aria-label={(like.active ? "Unlike " : "Like ") + title(place)}
            aria-pressed={Boolean(like.active)}
            title={like.active ? "Unlike" : "Like"}
            onClick={(event) => {
              event.stopPropagation();
              onAction?.(place, "like");
            }}
          >
            <Heart size={18} fill={like.active ? "currentColor" : "none"} />
            <span className="heart-count">{Number(like.count || 0).toLocaleString()}</span>
          </button>
        </div>
        <div
          className="card-body"
          role="button"
          tabIndex={0}
          onClick={() => onOpen(place)}
          onKeyDown={openWithKeyboard}
        >
          <div className="card-area">
            <MapPin size={13} />
            {area(place)}
          </div>
          <h3>{title(place)}</h3>
          <p>{description(place)}</p>
          <div className="card-facts">
            {place.user_rating ? (
              <span>
                <Star size={13} fill="currentColor" />{" "}
                {Number(place.user_rating).toFixed(1)}
              </span>
            ) : null}
            {place.recommended_duration ? (
              <span>
                <Clock3 size={13} />
                {place.recommended_duration}
              </span>
            ) : null}
            {place.budget_level || place.budget ? (
              <span>
                <Wallet size={13} />
                {place.budget_level || place.budget}
              </span>
            ) : null}
          </div>
          <span className="card-link">
            Explore details <ArrowRight size={14} />
          </span>
        </div>
      </article>
      {canInteract ? (
        <div
          className="destination-actions"
          aria-label={"Actions for " + title(place)}
        >
          <button
            type="button"
            className={save.active ? "is-active" : ""}
            aria-pressed={save.active}
            onClick={() => onAction?.(place, "save")}
          >
            ▣ {save.active ? "Saved" : "Save"}{" "}
            <span className="action-count">{save.count}</span>
          </button>
          <button
            type="button"
            className={visited.active ? "is-active" : ""}
            aria-pressed={visited.active}
            onClick={() => onAction?.(place, "visited")}
          >
            ✓ Visited <span className="action-count">{visited.count}</span>
          </button>
          <label className={rating.active ? "is-active" : ""}>
            Rate{" "}
            <select
              value={rating.rating || ""}
              onChange={(event) => {
                if (event.target.value)
                  onAction?.(place, "rating", Number(event.target.value));
              }}
            >
              <option value="">★</option>
              {[1, 2, 3, 4, 5].map((n) => (
                <option key={n} value={n}>
                  {n} ★
                </option>
              ))}
            </select>
            {rating.active ? (
              <span className="action-count">{rating.rating}/5</span>
            ) : null}
          </label>
          <button
            type="button"
            className={"not-interested" + (dismiss.active ? " is-active" : "")}
            aria-pressed={dismiss.active}
            onClick={() => onAction?.(place, "dismiss")}
          >
            ✕ {dismiss.active ? "Hidden" : "Not interested"}
          </button>
        </div>
      ) : (
        <div className="destination-actions guest-actions">
          <a href="/login">Login to Save, Visit or Rate</a>
        </div>
      )}
    </div>
  );
}
