import base64
import os
import re
import sys
import uuid
from typing import List
import streamlit as st

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.append(BASE_DIR)

from src.database import (
    DB_PATH,
    IMAGES_DIR,
    create_destination,
    delete_destination,
    get_all_destinations,
    get_destination_by_id,
    parse_image_list,
    update_destination,
)

st.set_page_config(
    page_title="Admin - Manage Destinations",
    page_icon="🛠️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
        .thumb-wrap {
            display: flex;
            align-items: center;
            gap: 6px;
        }
        .thumb-img {
            width: 64px;
            height: 44px;
            object-fit: cover;
            border-radius: 6px;
            border: 1px solid #cbd5e1;
        }
        .img-badge {
            font-size: 11px;
            background: #e2e8f0;
            color: #1e293b;
            padding: 2px 6px;
            border-radius: 999px;
            font-weight: 600;
        }
        .no-thumb {
            width: 64px;
            height: 44px;
            border-radius: 6px;
            background: #f1f5f9;
            color: #64748b;
            font-size: 11px;
            display: flex;
            align-items: center;
            justify-content: center;
            border: 1px dashed #cbd5e1;
        }
        div[data-testid="stButton"] > button {
            white-space: nowrap;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

CATEGORY_OPTIONS = ["History", "Nature", "Culture", "Beach", "Adventure", "Food"]
BUDGET_OPTIONS = ["Low", "Medium", "High"]
SEASON_OPTIONS = ["All", "Winter", "Summer", "Rainy"]

if "editing_id" not in st.session_state:
    st.session_state.editing_id = None
if "viewing_id" not in st.session_state:
    st.session_state.viewing_id = None


def save_uploaded_images(uploaded_files, place_name: str) -> List[str]:
    if not uploaded_files:
        return []
    if not isinstance(uploaded_files, list):
        uploaded_files = [uploaded_files]

    os.makedirs(IMAGES_DIR, exist_ok=True)
    safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", place_name.strip().lower()).strip("_") or "place"
    saved_paths: List[str] = []

    for idx, up_file in enumerate(uploaded_files, start=1):
        ext = os.path.splitext(up_file.name)[1].lower()
        if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
            ext = ".jpg"
        filename = f"{safe_slug}_{idx}_{uuid.uuid4().hex[:6]}{ext}"
        full_path = os.path.join(IMAGES_DIR, filename)
        with open(full_path, "wb") as f:
            f.write(up_file.getbuffer())
        saved_paths.append(os.path.join("data", "images", filename).replace("\\", "/"))

    return saved_paths


def resolve_image_source(img_val: str) -> str | None:
    if not img_val:
        return None
    s = str(img_val).strip()
    if s.startswith(("http://", "https://")):
        return s
    full = s if os.path.isabs(s) else os.path.join(BASE_DIR, s)
    return full if os.path.exists(full) else None


def img_to_data_uri(img_val: str) -> str | None:
    if not img_val:
        return None
    s = str(img_val).strip()
    if s.startswith(("http://", "https://")):
        return s
    full = resolve_image_source(s)
    if not full:
        return None
    ext = os.path.splitext(full)[1].lower().lstrip(".")
    mime = "jpeg" if ext in {"jpg", "jpeg"} else (ext or "png")
    with open(full, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
    return f"data:image/{mime};base64,{b64}"


df = get_all_destinations()
total_photos = sum(len(parse_image_list(v)) for v in df["image_path"]) if not df.empty else 0
app_file_path = os.path.join(BASE_DIR, "app.py")

with st.sidebar:
    st.markdown("## 🧭 Navigation")
    if os.path.exists(app_file_path):
        st.page_link("app.py", label="🗺️ User Recommender (Card View)")
    st.page_link("pages/1_Manage_Destinations.py", label="🛠️ Admin CRUD Manager")

    st.divider()
    st.markdown("### 📊 Dataset Summary")
    st.metric("Destinations", len(df))
    st.metric("Total Photos", total_photos)

    st.divider()
    st.markdown("### 🗄️ Storage Info")
    st.caption(f"DB: `{os.path.basename(DB_PATH)}`")
    st.caption("Images: `data/images/`")
    if st.button("🔄 Refresh Data", use_container_width=True):
        st.rerun()

st.title("🛠️ Admin: Manage Destinations")
st.caption("Admin CRUD dashboard for Ministry of Hotels & Tourism destination records")

# --- 1. CREATE FORM ---
with st.expander("➕ Add New Destination", expanded=st.session_state.editing_id is None):
    with st.form("create_destination_form", clear_on_submit=True):
        c1, c2, c3, c4 = st.columns(4)
        name = c1.text_input("Destination Name *", placeholder="e.g., Inle Lake")
        region = c2.text_input("Region / State *", placeholder="e.g., Shan")
        category = c3.selectbox("Category", CATEGORY_OPTIONS)
        budget = c4.selectbox("Budget Level", BUDGET_OPTIONS, index=1)

        c5, c6, c7, c8 = st.columns(4)
        season = c5.selectbox("Best Season", SEASON_OPTIONS)
        est_cost_mmk = c6.number_input(
            "Est. Cost / Day (MMK)", min_value=0, max_value=10000000, step=5000, value=80000
        )
        recommended_days = c7.number_input("Recommended Days", min_value=1, max_value=14, value=2)
        rating = c8.number_input("Rating (1.0 - 5.0)", min_value=1.0, max_value=5.0, step=0.1, value=4.5)

        c9, c10, c11 = st.columns([2, 2, 2])
        hotel_name = c9.text_input("Nearby Hotel / Stay", placeholder="e.g., Novotel Inle Lake")
        tags = c10.text_input("Tags", placeholder="e.g., lake floating garden boat")
        uploaded_imgs = c11.file_uploader(
            "Upload Photos (1 or more)",
            type=["jpg", "jpeg", "png", "webp"],
            accept_multiple_files=True,
        )

        description = st.text_area("Description", placeholder="Short description...", height=80)
        submitted = st.form_submit_button("Save Destination", type="primary")

        if submitted:
            if not name.strip() or not region.strip():
                st.error("Destination Name နဲ့ Region / State ဖြည့်ပေးရန် လိုအပ်ပါသည်။")
            else:
                img_paths = save_uploaded_images(uploaded_imgs, name)
                new_id = create_destination({
                    "name": name,
                    "region": region,
                    "category": category,
                    "tags": tags,
                    "budget": budget,
                    "est_cost_mmk": est_cost_mmk,
                    "season": season,
                    "recommended_days": recommended_days,
                    "hotel_name": hotel_name,
                    "rating": rating,
                    "description": description,
                    "images": img_paths,
                })
                st.success(f"Added '{name.strip()}' (ID: {new_id}) with {len(img_paths)} photo(s)!")
                st.rerun()

st.divider()

# --- 2. EDIT FORM ---
if st.session_state.editing_id is not None:
    edit_rec = get_destination_by_id(st.session_state.editing_id)
    if edit_rec is None:
        st.session_state.editing_id = None
        st.rerun()

    existing_imgs = parse_image_list(edit_rec.get("image_path", ""))

    st.markdown(f"### ✏️ Edit Destination — #{edit_rec['id']} ({edit_rec['name']})")
    with st.container(border=True):
        with st.form("edit_destination_form"):
            ec1, ec2, ec3, ec4 = st.columns(4)
            e_name = ec1.text_input("Destination Name *", value=edit_rec.get("name", ""))
            e_region = ec2.text_input("Region / State *", value=edit_rec.get("region", ""))
            cat_idx = CATEGORY_OPTIONS.index(edit_rec["category"]) if edit_rec.get("category") in CATEGORY_OPTIONS else 0
            e_category = ec3.selectbox("Category", CATEGORY_OPTIONS, index=cat_idx)
            bud_idx = BUDGET_OPTIONS.index(edit_rec["budget"]) if edit_rec.get("budget") in BUDGET_OPTIONS else 1
            e_budget = ec4.selectbox("Budget Level", BUDGET_OPTIONS, index=bud_idx)

            ec5, ec6, ec7, ec8 = st.columns(4)
            sea_idx = SEASON_OPTIONS.index(edit_rec["season"]) if edit_rec.get("season") in SEASON_OPTIONS else 0
            e_season = ec5.selectbox("Best Season", SEASON_OPTIONS, index=sea_idx)
            e_cost = ec6.number_input(
                "Est. Cost / Day (MMK)",
                min_value=0,
                max_value=10000000,
                step=5000,
                value=int(edit_rec.get("est_cost_mmk", 75000)),
            )
            e_days = ec7.number_input(
                "Recommended Days",
                min_value=1,
                max_value=14,
                value=int(edit_rec.get("recommended_days", 2)),
            )
            e_rating = ec8.number_input(
                "Rating (1.0 - 5.0)",
                min_value=1.0,
                max_value=5.0,
                step=0.1,
                value=float(edit_rec.get("rating", 4.5)),
            )

            ec9, ec10, ec11 = st.columns([2, 2, 2])
            e_hotel = ec9.text_input("Nearby Hotel / Stay", value=edit_rec.get("hotel_name", ""))
            e_tags = ec10.text_input("Tags", value=edit_rec.get("tags", ""))
            e_add_imgs = ec11.file_uploader(
                "Add More Photos",
                type=["jpg", "jpeg", "png", "webp"],
                accept_multiple_files=True,
                key="edit_img_up",
            )

            imgs_to_keep = existing_imgs
            if existing_imgs:
                st.caption("Current Photos (First photo is used as table thumbnail):")
                p_cols = st.columns(min(len(existing_imgs), 4))
                for i, p_str in enumerate(existing_imgs):
                    src = resolve_image_source(p_str)
                    with p_cols[i % len(p_cols)]:
                        if src:
                            st.image(src, width=140)
                        st.caption(f"#{i + 1}: `{os.path.basename(p_str)}`")

                imgs_to_keep = st.multiselect(
                    "Keep these existing photos (unselect to remove)",
                    options=existing_imgs,
                    default=existing_imgs,
                )

            e_desc = st.text_area("Description", value=edit_rec.get("description", ""), height=80)

            b_save, b_cancel = st.columns([1, 1])
            save_edit = b_save.form_submit_button("Update Destination", type="primary")
            cancel_edit = b_cancel.form_submit_button("Cancel")

            if save_edit:
                if not e_name.strip() or not e_region.strip():
                    st.error("Destination Name နဲ့ Region / State လိုအပ်ပါသည်။")
                else:
                    newly_saved = save_uploaded_images(e_add_imgs, e_name)
                    final_imgs = list(imgs_to_keep) + newly_saved

                    update_destination(
                        int(edit_rec["id"]),
                        {
                            "name": e_name,
                            "region": e_region,
                            "category": e_category,
                            "tags": e_tags,
                            "budget": e_budget,
                            "est_cost_mmk": e_cost,
                            "season": e_season,
                            "recommended_days": e_days,
                            "hotel_name": e_hotel,
                            "rating": e_rating,
                            "description": e_desc,
                            "images": final_imgs,
                        },
                    )
                    st.session_state.editing_id = None
                    st.success(f"Updated #{edit_rec['id']} — {e_name.strip()} ({len(final_imgs)} photo(s))!")
                    st.rerun()

            if cancel_edit:
                st.session_state.editing_id = None
                st.rerun()

    st.divider()

# --- 3. VIEW DETAIL PANEL ---
if st.session_state.viewing_id is not None:
    view_rec = get_destination_by_id(st.session_state.viewing_id)
    if view_rec:
        v_imgs = parse_image_list(view_rec.get("image_path", ""))
        with st.container(border=True):
            vc1, vc2 = st.columns([1.2, 2.8])
            with vc1:
                valid_srcs = [s for s in (resolve_image_source(p) for p in v_imgs) if s]
                if valid_srcs:
                    st.image(valid_srcs, use_container_width=True)
                else:
                    st.info("No photo")
            with vc2:
                st.subheader(f"#{view_rec['id']} — {view_rec['name']}")
                st.write(
                    f"**Region:** {view_rec['region']} | **Category:** {view_rec['category']} | "
                    f"**Rating:** ⭐ {view_rec['rating']:.1f}"
                )
                st.write(
                    f"**Budget:** {view_rec['budget']} (~{int(view_rec['est_cost_mmk']):,} MMK/day) | "
                    f"**Season:** {view_rec['season']} | **Rec. Days:** {view_rec['recommended_days']}"
                )
                if view_rec.get("hotel_name"):
                    st.write(f"**Hotel:** {view_rec['hotel_name']}")
                if view_rec.get("tags"):
                    st.write(f"**Tags:** {view_rec['tags']}")
                if view_rec.get("description"):
                    st.write(f"**Description:** {view_rec['description']}")
                if st.button("Close Detail"):
                    st.session_state.viewing_id = None
                    st.rerun()
        st.divider()

# --- 4. ADMIN TABLE VIEW ---
st.subheader(f"📋 Destinations Table ({len(df)} records)")

if df.empty:
    st.info("Data မရှိသေးပါ။ အပေါ်က form မှ ပထမဆုံး data ထည့်သွင်းပါ။")
else:
    f1, f2, f3 = st.columns(3)
    q_text = f1.text_input("Search Name / Region / Tags", placeholder="Type keyword...")
    f_reg = f2.selectbox("Filter Region", ["All"] + sorted(df["region"].dropna().unique().tolist()))
    f_cat = f3.selectbox("Filter Category", ["All"] + sorted(df["category"].dropna().unique().tolist()))

    view_df = df.copy()
    if q_text.strip():
        ql = q_text.strip().lower()
        view_df = view_df[
            view_df["name"].str.lower().str.contains(ql, na=False)
            | view_df["region"].str.lower().str.contains(ql, na=False)
            | view_df["tags"].str.lower().str.contains(ql, na=False)
        ]
    if f_reg != "All":
        view_df = view_df[view_df["region"] == f_reg]
    if f_cat != "All":
        view_df = view_df[view_df["category"] == f_cat]

    h_cols = st.columns([0.55, 1.25, 1.85, 1.15, 1.1, 0.95, 1.05, 3.1])
    headers = ["ID", "Thumb", "Name", "Region", "Category", "Budget", "Cost/Day", "Actions"]
    for hc, h_title in zip(h_cols, headers):
        hc.markdown(f"**{h_title}**")
    st.markdown("<hr style='margin: 4px 0 10px 0;'>", unsafe_allow_html=True)

    for _, r in view_df.iterrows():
        rid = int(r["id"])
        rc1, rc2, rc3, rc4, rc5, rc6, rc7, rc8 = st.columns([0.55, 1.25, 1.85, 1.15, 1.1, 0.95, 1.05, 3.1])

        rc1.write(f"#{rid}")

        imgs = parse_image_list(r.get("image_path", ""))
        first_uri = img_to_data_uri(imgs[0]) if imgs else None
        if first_uri:
            extra_badge = f'<span class="img-badge">+{len(imgs) - 1}</span>' if len(imgs) > 1 else ""
            rc2.markdown(
                f'<div class="thumb-wrap"><img src="{first_uri}" class="thumb-img" />{extra_badge}</div>',
                unsafe_allow_html=True,
            )
        else:
            rc2.markdown('<div class="no-thumb">No Img</div>', unsafe_allow_html=True)

        rc3.write(r["name"])
        rc4.write(r["region"])
        rc5.write(r["category"])
        rc6.write(r["budget"])
        rc7.write(f"{int(r['est_cost_mmk']):,}")

        ac1, ac2, ac3 = rc8.columns([1, 1, 1.15])
        if ac1.button("👁️ View", key=f"view_{rid}", type="secondary", use_container_width=True):
            st.session_state.viewing_id = rid
            st.rerun()

        if ac2.button("✏️ Edit", key=f"edit_{rid}", type="primary", use_container_width=True):
            st.session_state.editing_id = rid
            st.rerun()

        ac3.markdown(
            """
            <style>
                div[data-testid="stButton"] button[key="del_""" + str(rid) + """"] {
                    background-color: #dc2626 !important;
                    color: #ffffff !important;
                    border-color: #b91c1c !important;
                }
            </style>
            """,
            unsafe_allow_html=True,
        )
        if ac3.button("🗑️ Delete", key=f"del_{rid}", use_container_width=True):
            delete_destination(rid)
            if st.session_state.editing_id == rid:
                st.session_state.editing_id = None
            if st.session_state.viewing_id == rid:
                st.session_state.viewing_id = None
            st.toast(f"Deleted #{rid} ({r['name']})")
            st.rerun()