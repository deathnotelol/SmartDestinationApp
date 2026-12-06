
import os
import sys

import pandas as pd
import pydeck as pdk
import streamlit as st

# =========================================================
# PROJECT PATH & IMPORTS
# =========================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from src.database import get_all_destinations, parse_image_list
from src.ai_assistant import ask_about_destination

# =========================================================
# PAGE CONFIG
# =========================================================

st.set_page_config(
    page_title="Smart Destination & Itinerary Recommender",
    page_icon="🗺️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# =========================================================
# CUSTOM CSS
# =========================================================

st.markdown(
    """
    <style>
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}

    .block-container {
        padding-top: 2rem;
        padding-bottom: 2rem;
        padding-left: 2rem;
        padding-right: 2rem;
        max-width: 100%;
    }

    [data-testid="stHorizontalBlock"] {
        gap: 1.1rem;
    }

    .app-header {
        font-size: 29px;
        font-weight: 800;
        margin-bottom: 3px;
        letter-spacing: -0.5px;
    }

    .app-subtitle {
        color: #87909c;
        font-size: 14px;
        margin-bottom: 22px;
    }

    .section-title {
        font-size: 19px;
        font-weight: 750;
        margin-bottom: 5px;
    }

    .section-description {
        font-size: 13px;
        color: #87909c;
        margin-bottom: 12px;
    }

    .destination-title {
        font-size: 19px;
        font-weight: 750;
        margin-top: 8px;
        margin-bottom: 5px;
    }

    .destination-meta {
        font-size: 13px;
        color: #87909c;
        margin-bottom: 10px;
    }

    div[data-testid="stForm"] {
        border: none;
        padding: 0;
    }

    div[data-testid="stChatMessage"] {
        padding: 0.75rem;
        border-radius: 12px;
    }

    div[data-testid="stMetric"] {
        background: rgba(128,128,128,0.06);
        border: 1px solid rgba(128,128,128,0.15);
        border-radius: 10px;
        padding: 10px;
    }

    div[data-testid="stButton"] button {
        border-radius: 10px;
        min-height: 40px;
    }

    div[data-testid="stTextInput"] input {
        border-radius: 10px;
    }

    .muted-text {
        color: #87909c;
        font-size: 12px;
    }

    @media (max-width: 900px) {
        .block-container {
            padding-left: 1rem;
            padding-right: 1rem;
        }

        .app-header {
            font-size: 24px;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# =========================================================
# DATABASE
# =========================================================

@st.cache_data(ttl=60, show_spinner=False)
def load_destinations():
    return get_all_destinations()

df_all = load_destinations()

# =========================================================
# SESSION STATE
# =========================================================

if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": (
                "မင်္ဂလာပါ။ 👋 Smart Destination & Itinerary Recommender မှ ကြိုဆိုပါတယ်။\n\n"
                "မြန်မာနိုင်ငံအတွင်း ခရီးသွားမယ့်နေရာတွေ၊ "
                "ဆင်တူတဲ့နေရာတွေ၊ ဒေသအလိုက် ခရီးသွားအကြံပြုချက်တွေ "
                "မေးမြန်းနိုင်ပါတယ်။"
            ),
        }
    ]

if "result_names" not in st.session_state:
    st.session_state.result_names = []

if "last_question" not in st.session_state:
    st.session_state.last_question = ""

if "last_answer" not in st.session_state:
    st.session_state.last_answer = ""

if "last_source" not in st.session_state:
    st.session_state.last_source = ""

if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = None

# =========================================================
# HELPER FUNCTIONS
# =========================================================

def safe_value(value, default=""):
    """Handle None, NaN and empty values safely."""

    if value is None:
        return default

    try:
        if pd.isna(value):
            return default
    except (TypeError, ValueError):
        pass

    value = str(value).strip()

    if value.lower() in ("", "nan", "none", "null"):
        return default

    return value

def get_destination_image(raw_image_field):
    """Get first available destination image."""

    if not safe_value(raw_image_field):
        return None

    try:
        image_paths = parse_image_list(raw_image_field)
    except Exception:
        image_paths = []

    for image_path in image_paths:
        path = str(image_path).strip()

        if not path:
            continue

        if path.startswith(("http://", "https://")):
            return path

        full_path = (
            path
            if os.path.isabs(path)
            else os.path.join(BASE_DIR, path)
        )

        if os.path.isfile(full_path):
            return full_path

    return None

def find_destinations_in_answer(answer, dataframe):
    """Find destination names mentioned in assistant response."""

    if dataframe.empty or not answer:
        return pd.DataFrame()

    if "name" not in dataframe.columns:
        return pd.DataFrame()

    answer_lower = answer.lower()
    matches = []

    for _, row in dataframe.iterrows():
        name = safe_value(row.get("name"))

        if len(name) < 3:
            continue

        position = answer_lower.find(name.lower())

        if position >= 0:
            matches.append((position, row))

    matches.sort(key=lambda item: item[0])

    selected_rows = []
    seen_names = set()

    for _, row in matches:
        name = safe_value(row.get("name"))

        if name.lower() in seen_names:
            continue

        seen_names.add(name.lower())
        selected_rows.append(row)

        if len(selected_rows) >= 8:
            break

    if not selected_rows:
        return pd.DataFrame()

    return pd.DataFrame(selected_rows).reset_index(drop=True)


def get_duration(row):
    """Return a readable destination duration."""

    duration = safe_value(row.get("recommended_duration"))

    if duration:
        return duration

    hours = safe_value(row.get("recommended_duration_hours"))

    if hours:
        try:
            hours_num = float(hours)

            if hours_num.is_integer():
                hours_num = int(hours_num)

            return f"{hours_num} hours"
        except (ValueError, TypeError):
            return f"{hours} hours"

    days = safe_value(row.get("recommended_days"))

    if days:
        return f"{days} days"

    return "Not available"

def get_budget(row):
    """Return available budget information without inventing MMK."""

    for column in (
        "budget",
        "budget_level",
        "estimated_cost_tier",
    ):
        value = safe_value(row.get(column))

        if value:
            return value

    return "Not available"

def get_region(row):
    return (
        safe_value(row.get("region"))
        or safe_value(row.get("state_region"))
        or "Myanmar"
    )

def get_category(row):
    return (
        safe_value(row.get("category"))
        or safe_value(row.get("attraction_type"))
        or "General"
    )

def get_rating(row):
    rating = safe_value(row.get("rating"))

    if not rating:
        rating = safe_value(row.get("user_rating"))

    return rating or "N/A"

# =========================================================
# PROCESS QUESTION
# =========================================================

def process_question(question):

    question = str(question).strip()

    if not question:
        return

    try:
        answer, source = ask_about_destination(
            place={},
            question=question,
            chat_history=st.session_state.messages,
            provider_mode="database",
        )

        if not answer:
            answer = "တောင်းပန်ပါတယ်။ သက်ဆိုင်တဲ့အချက်အလက် မတွေ့ပါ။"

        st.session_state.messages.append(
            {
                "role": "user",
                "content": question,
            }
        )

        st.session_state.messages.append(
            {
                "role": "assistant",
                "content": answer,
                "source": source,
            }
        )

        st.session_state.last_question = question
        st.session_state.last_answer = answer
        st.session_state.last_source = source or ""

        result_df = find_destinations_in_answer(
            answer,
            df_all,
        )

        st.session_state.result_names = (
            result_df["name"].astype(str).tolist()
            if not result_df.empty
            else []
        )

    except Exception as error:

        error_message = (
            "အဖြေထုတ်ရာမှာ ပြဿနာတစ်ခု ဖြစ်သွားပါတယ်။ "
            "မေးခွန်းကို ပြန်လည်စမ်းသပ်ပေးပါ။"
        )

        st.session_state.messages.append(
            {
                "role": "user",
                "content": question,
            }
        )

        st.session_state.messages.append(
            {
                "role": "assistant",
                "content": error_message,
            }
        )

        st.session_state.last_question = question
        st.session_state.last_answer = error_message
        st.session_state.last_source = "System"
        st.session_state.result_names = []

        print("AI Assistant Error:", error)

# =========================================================
# PROCESS SUGGESTION
# =========================================================

if st.session_state.pending_prompt:

    prompt = st.session_state.pending_prompt
    st.session_state.pending_prompt = None

    process_question(prompt)

# =========================================================
# PAGE HEADER
# =========================================================

st.markdown(
    '<div class="app-header">🗺️ Smart Destination & Itinerary Recommender</div>',
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="app-subtitle">
        Discover Myanmar destinations with your AI travel assistant
    </div>
    """,
    unsafe_allow_html=True,
)

# =========================================================
# GET RESULT DATA
# =========================================================

if st.session_state.result_names and not df_all.empty:

    result_df = df_all[
        df_all["name"].astype(str).isin(
            st.session_state.result_names
        )
    ].copy()

    order_map = {
        name: index
        for index, name in enumerate(
            st.session_state.result_names
        )
    }

    result_df["_order"] = (
        result_df["name"]
        .astype(str)
        .map(order_map)
    )

    result_df = (
        result_df
        .sort_values("_order")
        .drop(columns=["_order"])
        .reset_index(drop=True)
    )

else:
    result_df = pd.DataFrame()

# =========================================================
# MAIN THREE-COLUMN LAYOUT
# =========================================================

chat_col, result_col, map_col = st.columns(
    [0.28, 0.42, 0.30],
    gap="medium",
)

# =========================================================
# LEFT COLUMN - TRAVEL ASSISTANT
# =========================================================

with chat_col:

    st.markdown(
        '<div class="section-title">💬 Travel Assistant</div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="section-description">'
        'Ask anything about travelling in Myanmar.'
        '</div>',
        unsafe_allow_html=True,
    )

    # Chat history
    chat_container = st.container(
        height=420,
        border=True,
    )

    with chat_container:

        for message in st.session_state.messages:

            with st.chat_message(message["role"]):

                st.markdown(message["content"])

                if message.get("source"):
                    st.caption(
                        f"Source: {message['source']}"
                    )

    st.markdown("**💡 Suggested questions**")

    suggestions = [
        "Tell me about Inle Lake",
        "Recommend places similar to Bagan",
        "Where should I visit in Shan State?",
        "ဘယ်နေရာတွေက Nature အမျိုးအစားလဲ။",
        "Recommend beautiful places in Myanmar",
    ]

    for index, suggestion in enumerate(suggestions):

        if st.button(
            suggestion,
            key=f"suggestion_{index}",
            use_container_width=True,
        ):

            st.session_state.pending_prompt = suggestion
            st.rerun()

    # Chat input
    with st.form(
        "chat_form",
        clear_on_submit=True,
    ):

        user_input = st.text_input(
            "Message",
            placeholder="Ask about a destination...",
            label_visibility="collapsed",
        )

        submitted = st.form_submit_button(
            "➤ Send",
            use_container_width=True,
            type="primary",
        )

        if submitted and user_input.strip():

            process_question(user_input)
            st.rerun()

    # Clear conversation
    if st.button(
        "🗑️ Clear conversation",
        use_container_width=True,
    ):

        st.session_state.messages = [
            {
                "role": "assistant",
                "content": (
                    "မင်္ဂလာပါ။ 👋 ဘယ်နေရာအကြောင်း "
                    "သိချင်ပါသလဲ။"
                ),
            }
        ]

        st.session_state.result_names = []
        st.session_state.last_question = ""
        st.session_state.last_answer = ""
        st.session_state.last_source = ""

        st.rerun()

# =========================================================
# CENTER COLUMN - DESTINATION RESULTS
# =========================================================

with result_col:

    st.markdown(
        '<div class="section-title">📍 Destination Results</div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="section-description">'
        'Recommended destinations based on your question.'
        '</div>',
        unsafe_allow_html=True,
    )

    if st.session_state.last_question:

        st.caption(
            f"Results for: {st.session_state.last_question}"
        )

    else:

        st.info(
            "ဘယ်ဘက် Chat မှာ မေးခွန်းတစ်ခု ရွေးပါ "
            "သို့မဟုတ် ကိုယ်တိုင် ရိုက်ထည့်ပါ။"
        )

    # Assistant response
    if st.session_state.last_answer:

        with st.container(border=True):

            st.markdown("**🤖 Assistant Response**")

            st.markdown(
                st.session_state.last_answer
            )

            if st.session_state.last_source:
                st.caption(
                    f"Source: {st.session_state.last_source}"
                )

    # Destination cards
    if not result_df.empty:

        st.markdown("### 🏞️ Related Destinations")

        for _, rec in result_df.iterrows():

            with st.container(border=True):

                image = get_destination_image(
                    rec.get("image_path", "")
                )

                if image:

                    st.image(
                        image,
                        use_container_width=True,
                    )

                else:

                    st.markdown(
                        """
                        <div style="
                            height:150px;
                            background:rgba(128,128,128,0.10);
                            border-radius:12px;
                            display:flex;
                            align-items:center;
                            justify-content:center;
                            font-size:16px;
                            color:gray;
                        ">
                            🖼️ No photo available
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                st.markdown(
                    f"### {safe_value(rec.get('name'), 'Unknown Destination')}"
                )

                st.caption(
                    f"📍 {get_region(rec)} "
                    f"| 🏷️ {get_category(rec)} "
                    f"| ⭐ {get_rating(rec)}"
                )

                metric_col1, metric_col2 = st.columns(2)

                metric_col1.metric(
                    "Budget",
                    get_budget(rec),
                )

                metric_col2.metric(
                    "Recommended Duration",
                    get_duration(rec),
                )

                description = safe_value(
                    rec.get("description")
                )

                if not description:
                    description = safe_value(
                        rec.get("description")
                    )

                if description:
                    st.write(description)

                season = (
                    safe_value(rec.get("season"))
                    or safe_value(rec.get("best_season"))
                )

                if season:
                    st.caption(
                        f"🌤️ Best Season: {season}"
                    )

                activities = safe_value(
                    rec.get("activity_tags")
                )

                if activities:
                    st.caption(
                        f"🎯 Activities: {activities}"
                    )

    elif st.session_state.last_question:

        st.info(
            "ဒီမေးခွန်းအတွက် Destination Card "
            "အဖြစ်ပြသနိုင်တဲ့ အချက်အလက် မတွေ့သေးပါ။ "
            "Assistant ရဲ့ အဖြေကို အပေါ်မှာ ဖတ်ရှုနိုင်ပါတယ်။"
        )

# =========================================================
# RIGHT COLUMN - MAP & APPROXIMATE ROUTE
# =========================================================

with map_col:

    st.markdown(
        '<div class="section-title">🗺️ Map & Route</div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="section-description">'
        'Destination markers and approximate straight-line route.'
        '</div>',
        unsafe_allow_html=True,
    )

    # Check coordinate columns
    if (
        not result_df.empty
        and "latitude" in result_df.columns
        and "longitude" in result_df.columns
    ):

        map_df = result_df.copy()

        map_df["latitude"] = pd.to_numeric(
            map_df["latitude"],
            errors="coerce",
        )

        map_df["longitude"] = pd.to_numeric(
            map_df["longitude"],
            errors="coerce",
        )

        map_df = map_df.dropna(
            subset=["latitude", "longitude"]
        )

        # Myanmar coordinate bounds
        map_df = map_df[
            map_df["latitude"].between(8, 29)
            & map_df["longitude"].between(91, 102)
        ]

    else:

        map_df = pd.DataFrame()

    # CARTO basemap - no personal API key required
    CARTO_MAP_STYLE = (
        "https://basemaps.cartocdn.com/gl/"
        "positron-gl-style/style.json"
    )

    # Draw map
    if not map_df.empty:

        map_points = []

        for _, row in map_df.iterrows():

            latitude = float(row["latitude"])
            longitude = float(row["longitude"])

            map_points.append(
                {
                    "name": safe_value(
                        row.get("name"),
                        "Destination",
                    ),
                    "region": get_region(row),
                    "latitude": latitude,
                    "longitude": longitude,
                    "position": [
                        longitude,
                        latitude,
                    ],
                }
            )

        center_lat = map_df["latitude"].mean()
        center_lon = map_df["longitude"].mean()

        layers = []

        # Approximate straight-line route
        if len(map_points) >= 2:

            route_coordinates = [
                point["position"]
                for point in map_points
            ]

            route_layer = pdk.Layer(
                "PathLayer",
                data=[
                    {
                        "path": route_coordinates,
                    }
                ],
                get_path="path",
                get_width=4,
                width_min_pixels=3,
                get_color=[30, 144, 255],
                pickable=True,
            )

            layers.append(route_layer)

        # Destination markers
        marker_layer = pdk.Layer(
            "ScatterplotLayer",
            data=map_points,
            get_position="position",
            get_radius=6500,
            radius_min_pixels=7,
            radius_max_pixels=18,
            get_fill_color=[220, 65, 65],
            get_line_color=[255, 255, 255],
            line_width_min_pixels=2,
            stroked=True,
            pickable=True,
        )

        layers.append(marker_layer)

        deck = pdk.Deck(
            layers=layers,
            initial_view_state=pdk.ViewState(
                latitude=float(center_lat),
                longitude=float(center_lon),
                zoom=5,
                pitch=0,
                bearing=0,
            ),
            tooltip={
                "html": (
                    "<b>{name}</b><br/>"
                    "Region: {region}"
                ),
                "style": {
                    "backgroundColor": "#222",
                    "color": "white",
                },
            },
            map_style=CARTO_MAP_STYLE,
        )

        st.pydeck_chart(
            deck,
            use_container_width=True,
            height=480,
        )

        st.markdown("**📌 Selected Locations**")

        for index, point in enumerate(map_points):

            st.caption(
                f"{index + 1}. 📍 {point['name']} "
                f"— {point['region']}"
            )

        if len(map_points) >= 2:

            st.info(
                "အပြာရောင်မျဉ်းသည် Destination များကို "
                "ချိတ်ဆက်ထားသော Approximate Route ဖြစ်ပါတယ်။ "
                "တကယ့်ကားလမ်းကြောင်း မဟုတ်ပါ။"
            )

        else:

            st.info(
                "လက်ရှိ Destination တစ်ခုတည်း ရွေးထားပါတယ်။ "
                "နောက်ထပ် Destination များပါဝင်လာမှ "
                "Route မျဉ်းကို ပြသနိုင်ပါမယ်။"
            )

    else:

        st.info(
            "Map ပြသရန် Destination တစ်ခုကို မေးမြန်းပါ။ "
            "ရွေးချယ်ထားသော Destination များမှာ "
            "Latitude / Longitude ရှိရပါမယ်။"
        )

        # Default Myanmar map
        default_deck = pdk.Deck(
            layers=[],
            initial_view_state=pdk.ViewState(
                latitude=19.7633,
                longitude=96.0785,
                zoom=4.5,
                pitch=0,
                bearing=0,
            ),
            map_style=CARTO_MAP_STYLE,
        )

        st.pydeck_chart(
            default_deck,
            use_container_width=True,
            height=480,
        )

# =========================================================
# FOOTER
# =========================================================

st.divider()

st.caption(
    "Smart Destination & Itinerary Recommender | "
    "Powered by Curated Myanmar Tourism Dataset, "
    "Autoencoder and TF-IDF"
)