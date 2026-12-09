import React from "react";
import {MapPin,Star,Clock3,Wallet,Camera,ArrowRight,Heart} from "lucide-react";
import {photo,title,area,description} from "../lib/api";
export default function DestinationCard({place,onOpen,compact=false,userId="demo_user_001",onAction}) {
 const src=photo(place);
 return <div className="destination-card-wrap"><button className={"destination-card"+(compact?" compact":"")} onClick={()=>onOpen(place)}>
  <div className="card-photo">{src?<img src={src} alt={title(place)} loading="lazy"/>:<div className="photo-placeholder"><Camera size={27}/><span>Myanmar discovery</span></div>}<span className="photo-category">{place.category||"Explore"}</span><span className="heart"><Heart size={17}/></span></div>
  <div className="card-body"><div className="card-area"><MapPin size={13}/>{area(place)}</div><h3>{title(place)}</h3><p>{description(place)}</p><div className="card-facts">{place.user_rating?<span><Star size={13} fill="currentColor"/> {Number(place.user_rating).toFixed(1)}</span>:null}{place.recommended_duration?<span><Clock3 size={13}/>{place.recommended_duration}</span>:null}{place.budget_level||place.budget?<span><Wallet size={13}/>{place.budget_level||place.budget}</span>:null}</div><span className="card-link">Explore details <ArrowRight size={14}/></span></div>
 </button>
 <div className="destination-actions" aria-label={"Actions for "+title(place)}>
  <button type="button" onClick={()=>onAction?.(place,"like")}>♥ Like</button>
  <button type="button" onClick={()=>onAction?.(place,"save")}>▣ Save</button>
  <button type="button" onClick={()=>onAction?.(place,"visited")}>✓ Visited</button>
  <label>Rate <select defaultValue="" onChange={e=>{if(e.target.value)onAction?.(place,"rating",Number(e.target.value));e.target.value="";}}><option value="" disabled>★</option>{[1,2,3,4,5].map(n=><option key={n} value={n}>{n} ★</option>)}</select></label>
 </div></div>;
}