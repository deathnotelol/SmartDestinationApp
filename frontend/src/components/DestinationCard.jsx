import React, { useState } from "react";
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
  const [imageIndex, setImageIndex] = useState(0);
  const src = pics[imageIndex] || "";
  const destinationId = String(
    place.destination_id || place.source_destination_id || place.id || "",
  );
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
  return (
    <div className="destination-card-wrap">
      <button
        className={"destination-card" + (compact ? " compact" : "")}
        onClick={() => onOpen(place)}
      >
        <div className="card-photo">
          {src ? (
            <img
              src={src}
              alt={title(place)}
              loading="lazy"
              onError={() => setImageIndex((index) => index + 1)}
            />
          ) : (
            <div className="photo-placeholder">
              <Camera size={27} />
              <span>Myanmar discovery</span>
            </div>
          )}
          <span className="photo-category">{place.category || "Explore"}</span>
          <span className="heart">
            <Heart size={17} />
          </span>
        </div>
        <div className="card-body">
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
      </button>
      {canInteract ? (
        <div
          className="destination-actions"
          aria-label={"Actions for " + title(place)}
        >
          <button
            type="button"
            className={like.active ? "is-active" : ""}
            aria-pressed={like.active}
            onClick={() => onAction?.(place, "like")}
          >
            ♥ {like.active ? "Liked" : "Like"}{" "}
            <span className="action-count">{like.count}</span>
          </button>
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
              onChange={(e) => {
                if (e.target.value)
                  onAction?.(place, "rating", Number(e.target.value));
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
          <a href="/login">Login to Like, Save, Visit or Rate</a>
        </div>
      )}
    </div>
  );
}
