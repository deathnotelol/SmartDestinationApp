import React, { useState } from "react";
import { X, MapPin, Compass, Clock3, Wallet, Camera, CalendarDays, ArrowRight } from "lucide-react";
import { MapContainer, TileLayer, Marker, Popup } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import "../lib/leafletIcon";
import { imageList, title, area } from "../lib/api";

export default function DetailModal({ place, onClose }) {
  const pics = place ? imageList(place) : [];
  const [failedImages, setFailedImages] = useState({});
  if (!place) return null;
  const visiblePics = pics.slice(0, 6).filter((_, i) => !failedImages[i]);
  const galleryClass = visiblePics.length === 1 ? "detail-gallery single-image" : visiblePics.length === 2 ? "detail-gallery two-images" : "detail-gallery";
  const coordinates = [place.latitude ?? place.lat ?? place.coordinates?.latitude ?? place.coordinates?.lat, place.longitude ?? place.lon ?? place.lng ?? place.long ?? place.coordinates?.longitude ?? place.coordinates?.lng ?? place.coordinates?.lon].map(Number);
  const [lat, lon] = coordinates;
  const hasCoordinates = Number.isFinite(lat) && Number.isFinite(lon) && lat !== 0 && lon !== 0 && Math.abs(lat) <= 90 && Math.abs(lon) <= 180;

  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <section className="detail-modal">
        <button className="icon-button modal-close" onClick={onClose}><X /></button>
        <div className={galleryClass}>
          {visiblePics.length ? visiblePics.map((src) => (
            <img key={src} src={src} alt={title(place)}
              onError={() => setFailedImages((current) => ({ ...current, [pics.indexOf(src)]: true }))} />
          )) : <div className="photo-placeholder"><Camera size={36} />Photo not available yet</div>}
        </div>
        <div className="detail-content">
          <div className="eyebrow">DESTINATION GUIDE · {area(place)}</div>
          <h2>{title(place)}</h2>
          <p>{place.description || "Discover this destination in Myanmar."}</p>
          <div className="detail-facts">
            <span><MapPin /> {area(place)}</span>
            <span><Compass /> {place.category || place.attraction_type || "Attraction"}</span>
            {place.recommended_duration && <span><Clock3 /> {place.recommended_duration}</span>}
            {(place.budget_level || place.budget) && <span><Wallet /> {place.budget_level || place.budget}</span>}
          </div>
          <button className="detail-itinerary-cta" onClick={() => {
            sessionStorage.setItem("sd_itinerary_destination", title(place) + " (" + area(place) + ")");
            window.location.href = "/itinerary";
          }}><CalendarDays size={17} /> Plan a trip to this destination <ArrowRight size={16} /></button>
          <h3>About this place</h3>
          <p>{place.planning_guidance || place.activity_details || place.visitor_fit || "More visitor information can be added from the admin dashboard."}</p>
          <div className="detail-grid">
            {[
              ["Best season", place.best_season], ["Opening hours", place.opening_hours],
              ["Entrance fee", place.entrance_fee_status], ["Transport", place.transport_options],
              ["Nearby food", place.food_options_nearby], ["Accommodation", place.accommodation_nearby],
              ["Accessibility", place.mobility_accessibility], ["Data confidence", place.data_confidence],
            ].filter((item) => item[1]).map(([key, value]) => (
              <div key={key}><small>{key}</small><strong>{value}</strong></div>
            ))}
          </div>
          {hasCoordinates && (
            <div className="detail-map">
              <MapContainer center={[lat, lon]} zoom={13} scrollWheelZoom={false} style={{ height: 230, width: "100%" }}>
                <TileLayer attribution="&copy; OpenStreetMap" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
                <Marker position={[lat, lon]}><Popup>{title(place)}</Popup></Marker>
              </MapContainer>
            </div>
          )}
          <small className="data-note">Database information and approximate costs/coordinates should be verified before travel.</small>
        </div>
      </section>
    </div>
  );
}
