import os
import sys
from typing import List
import streamlit as st
import base64

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.append(BASE_DIR)

from src.database import get_all_destinations, parse_image_list
from src.itinerary import generate_itinerary
from src.recommender import rank_destinations

st.set_page_config(
    page_title="Smart Destination & Itinerary Recommender",
    page_icon="🗺️",
    layout="wide",
    initial_sidebar_state="expanded",
)


def resolve_image_sources(raw_image_field: str) -> List[str]:
    paths = parse_image_list(raw_image_field)
    valid: List[str] = []
    for p in paths:
        s = str(p).strip()
        if s.startswith(("http://", "https://")):
            valid.append(s)
        else:
            full = s if os.path.isabs(s) else os.path.join(BASE_DIR, s)
            if os.path.exists(full):
                valid.append(full)
    return valid


def _to_img_src(src: str) -> str | None:
    """Local path သို့မဟုတ် URL ကို HTML <img> src အဖြစ် ပြောင်းပေးသည်။"""
    if not src:
        return None
    s = str(src).strip()
    if s.startswith(("http://", "https://")):
        return s
    if not os.path.exists(s):
        return None
    ext = os.path.splitext(s)[1].lower().lstrip(".")
    mime = "jpeg" if ext in {"jpg", "jpeg"} else (ext or "png")
    with open(s, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
    return f"data:image/{mime};base64,{b64}"


def render_photo_slider(card_uid: str, raw_image_field: str, height_px: int = 350) -> None:
    """Card တစ်ခုအတွင်း ရှိသမျှပုံများကို အရွယ်အစားညီ frame ဖြင့် slide ပြသသည်။"""
    sources = resolve_image_sources(raw_image_field)
    if not sources:
        st.markdown(
            f"""
            <div style="height:{height_px}px; border-radius:10px; background:#f1f5f9;
                        color:#64748b; display:flex; align-items:center; justify-content:center;
                        border:1px dashed #cbd5e1; margin-bottom:8px;">
                🖼️ No photo available
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    state_key = f"slider_{card_uid}"
    if state_key not in st.session_state:
        st.session_state[state_key] = 0

    idx = st.session_state[state_key] % len(sources)
    img_src = _to_img_src(sources[idx])

    if img_src:
        st.markdown(
            f"""
            <div style="width:100%; height:{height_px}px; overflow:hidden;
                        border-radius:10px; border:1px solid #e2e8f0; margin-bottom:8px;">
                <img src="{img_src}"
                     style="width:100%; height:100%; object-fit:cover; display:block;" />
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.image(sources[idx], width=320)

    if len(sources) > 1:
        c_prev, c_pos, c_next = st.columns([1, 2, 1])
        if c_prev.button("◀", key=f"prev_{card_uid}", use_container_width=True):
            st.session_state[state_key] = (idx - 1) % len(sources)
            st.rerun()
        c_pos.markdown(
            f"<div style='text-align:center; font-size:12px; padding-top:6px;'>Photo {idx + 1} / {len(sources)}</div>",
            unsafe_allow_html=True,
        )
        if c_next.button("▶", key=f"next_{card_uid}", use_container_width=True):
            st.session_state[state_key] = (idx + 1) % len(sources)
            st.rerun()


def render_destination_card(rec: dict, card_uid: str, show_score: bool = True) -> None:
    with st.container(border=True):
        render_photo_slider(card_uid=card_uid, raw_image_field=rec.get("image_path", ""))
        st.markdown(f"### {rec.get('name', 'Unnamed')}")
        st.caption(f"📍 {rec.get('region', 'Myanmar')}  |  🏷️ {rec.get('category', 'General')}  |  ⭐ {float(rec.get('rating', 4.5)):.1f}")
        cost_val = int(rec.get("est_cost_mmk", 0) or 0)
        st.markdown(
            f"💰 **{rec.get('budget', 'Medium')}** (~{cost_val:,} MMK/day)  \n"
            f"🗓️ Best Season: **{rec.get('season', 'All')}**  |  Rec: **{rec.get('recommended_days', 2)} day(s)**"
        )
        if rec.get("hotel_name"):
            st.markdown(f"🏨 **Hotel:** {rec['hotel_name']}")
        if show_score and "match_score" in rec:
            st.caption(f"🎯 Match Score: `{float(rec['match_score']):.3f}`")
        if rec.get("description"):
            st.write(rec["description"])


df_all = get_all_destinations()

# --- SIDEBAR ---
with st.sidebar:
    st.markdown("## 🧭 Navigation")
    st.page_link("app.py", label="🗺️ User Recommender (Card View)")
    admin_page_path = os.path.join(BASE_DIR, "pages", "1_Manage_Destinations.py")
    if os.path.exists(admin_page_path):
        st.page_link("pages/1_Manage_Destinations.py", label="🛠️ Admin CRUD Manager")

    st.divider()
    st.markdown("## 🎯 Trip Preferences")

    cat_choices = ["All"] + sorted([c for c in df_all["category"].dropna().unique() if str(c).strip()]) if not df_all.empty else ["All"]
    reg_choices = ["All"] + sorted([r for r in df_all["region"].dropna().unique() if str(r).strip()]) if not df_all.empty else ["All"]

    sel_category = st.selectbox("Category", cat_choices)
    sel_region = st.selectbox("Region / State", reg_choices)
    sel_budget = st.selectbox("Budget Level", ["All", "Low", "Medium", "High"])
    sel_season = st.selectbox("Best Season", ["All", "Winter", "Summer", "Rainy"])
    sel_keyword = st.text_input("Keyword / Tag Search", placeholder="e.g., pagoda, lake, beach...")

    st.divider()
    st.markdown("## 📅 Itinerary Settings")
    sel_days = st.slider("Trip Days", min_value=1, max_value=7, value=3)
    sel_per_day = st.slider("Places per Day", min_value=1, max_value=4, value=2)
    st.button("✨ Generate Plan", type="primary", use_container_width=True)

# --- MAIN UI ---
st.title("🗺️ Smart Destination & Itinerary Recommender")
st.caption("Curated Tourism Dataset • TF-IDF & Cosine Similarity • Day-by-Day Itinerary with Photo Slides")

if df_all.empty:
    st.warning("Database ထဲတွင် destination data မရှိသေးပါ။ Sidebar မှ **Admin CRUD Manager** သို့သွားပြီး data ထည့်သွင်းပါ။")
    st.stop()

ranked_df = rank_destinations(
    df=df_all,
    category=sel_category,
    region=sel_region,
    budget=sel_budget,
    season=sel_season,
    keyword=sel_keyword,
)

itinerary_result = generate_itinerary(
    ranked_df=ranked_df,
    days=sel_days,
    places_per_day=sel_per_day,
)

tab_itin, tab_all = st.tabs(["📅 Day-by-Day Itinerary", "🃏 All Ranked Destinations"])

with tab_itin:
    s1, s2, s3 = st.columns(3)
    s1.metric("Planned Days", len(itinerary_result["days"]))
    s2.metric("Scheduled Places", itinerary_result["total_places"])
    s3.metric("Est. Places Cost", f"{itinerary_result['estimated_total_mmk']:,} MMK")

    if not itinerary_result["days"]:
        st.info("ရွေးချယ်ထားသော preference နှင့် ကိုက်ညီသည့် နေရာ မတွေ့ပါ။")
    else:
        for day_label, places_list in itinerary_result["days"].items():
            st.markdown(f"## 📌 {day_label}")
            cols = st.columns(min(len(places_list), 3))
            for idx, place_rec in enumerate(places_list):
                with cols[idx % len(cols)]:
                    render_destination_card(
                        rec=place_rec,
                        card_uid=f"{day_label.replace(' ', '_')}_{place_rec.get('id', idx)}_{idx}",
                        show_score=True,
                    )
            st.divider()

with tab_all:
    st.subheader(f"Top Recommended Destinations ({len(ranked_df)} available)")
    grid_cols = 3
    records = ranked_df.to_dict(orient="records")
    for start_i in range(0, len(records), grid_cols):
        row_cols = st.columns(grid_cols)
        for offset, rec in enumerate(records[start_i : start_i + grid_cols]):
            with row_cols[offset]:
                render_destination_card(
                    rec=rec,
                    card_uid=f"all_{rec.get('id', start_i + offset)}_{start_i + offset}",
                    show_score=True,
                )