
import os
import sys

import pandas as pd
import pydeck as pdk
import streamlit as st

# ==========================================
# PROJECT PATH
# ==========================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

# ==========================================
# PROJECT IMPORTS
# ==========================================

from src.database import get_all_destinations, parse_image_list
from src.ai_assistant import ask_about_destination

# ==========================================
# PAGE CONFIG
# ==========================================

st.set_page_config(
    page_title="Smart Destination AI",
    page_icon="🗺️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ==========================================
# CUSTOM CSS
# ==========================================

st.markdown(
    """
    <style>
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}

    .block-container {
        padding-top: 1.2rem;
        padding-bottom: 1rem;
        max-width: 100%;
    }

    [data-testid="stHorizontalBlock"] {
        gap: 1rem;
    }

    .app-header {
        font-size: 26px;
        font-weight: 750;
        margin-bottom: 2px;
    }

    .app-subtitle {
        color: #87909c;
        font-size: 13px;
        margin-bottom: 15px;
    }

    .section-title {
        font-size: 18px;
        font-weight: 700;
        margin-bottom: 8px;
    }

    .destination-card {
        border: 1px solid rgba(128,128,128,0.25);
        border-radius: 13px;
        padding: 12px;
        margin-bottom: 12px;
    }

    .destination-name {
        font-size: 17px;
        font-weight: 700;
        margin-top: 7px;
        margin-bottom: 4px;
    }

    .destination-meta {
        font-size: 12px;
        color: #87909c;
        margin-bottom: 8px;
    }

    .chat-panel {
        border-right: 1px solid rgba(128,128,128,0.2);
        padding-right: 10px;
    }

    .small-muted {
        color: #87909c;
        font-size: 12px;
    }

    div[data-testid="stChatMessage"] {
        padding: 0.65rem;
    }

    div[data-testid="stForm"] {
        border: none;
        padding: 0;
    }

    </style>
    """,
    unsafe_allow_html=True,
)

# ==========================================
# DATABASE CACHE
# ==========================================

@st.cache_data(ttl=60, show_spinner=False)
def load_destinations():
    return get_all_destinations()

df_all = load_destinations()

# ==========================================
# SESSION STATE
# ==========================================

if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": (
                "မင်္ဂလာပါ။ 👋 Smart Destination AI မှ ကြိုဆိုပါတယ်။\n\n"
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

# ==========================================
# HELPER: GET IMAGE
# ==========================================

def get_destination_image(raw_image_field):

    if raw_image_field is None:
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

# ==========================================
# HELPER: FIND DESTINATIONS IN ANSWER
# ==========================================

def find_destinations_in_answer(answer, dataframe):

    if dataframe.empty or not answer:
        return pd.DataFrame()

    if "name" not in dataframe.columns:
        return pd.DataFrame()

    answer_lower = answer.lower()

    matches = []

    for _, row in dataframe.iterrows():

        name = str(row.get("name", "")).strip()

        if len(name) < 3:
            continue

        position = answer_lower.find(name.lower())

        if position >= 0:
            matches.append((position, row))

    # Answer ထဲမှာ ဖော်ပြထားတဲ့ အစဉ်အတိုင်း စီသည်
    matches.sort(key=lambda item: item[0])

    selected_rows = []
    seen_names = set()

    for _, row in matches:

        name = str(row.get("name", "")).strip()

        if name.lower() in seen_names:
            continue

        seen_names.add(name.lower())
        selected_rows.append(row)

        if len(selected_rows) >= 8:
            break

    if not selected_rows:
        return pd.DataFrame()

    return pd.DataFrame(selected_rows).reset_index(drop=True)

# ==========================================
# HELPER: PROCESS QUESTION
# ==========================================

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

        # Answer ထဲမှာ ဖော်ပြထားတဲ့ Destination များကိုသာ ရွေးသည်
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

        # အသေးစိတ် error ကို terminal မှာ ကြည့်နိုင်သည်
        print("AI Assistant Error:", error)

# ==========================================
# PROCESS SUGGESTION BEFORE RENDER
# ==========================================

if st.session_state.pending_prompt:

    prompt = st.session_state.pending_prompt
    st.session_state.pending_prompt = None

    process_question(prompt)

# ==========================================
# PAGE HEADER
# ==========================================

st.markdown(
    '<div class="app-header">🗺️ Smart Destination AI</div>',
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

# ==========================================
# MAIN 3-COLUMN LAYOUT
# ==========================================

chat_col, result_col, map_col = st.columns(
    [0.27, 0.43, 0.30],
    gap="medium",
)

# ==========================================
# LEFT: CHAT PANEL
# ==========================================

with chat_col:

    st.markdown(
        '<div class="section-title">💬 Travel Assistant</div>',
        unsafe_allow_html=True,
    )

    st.caption(
        "Ask anything about travelling in Myanmar."
    )

    # --------------------------------------
    # CHAT HISTORY
    # --------------------------------------

    chat_container = st.container(
        height=430,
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

    # --------------------------------------
    # SUGGESTION BUTTONS
    # --------------------------------------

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

    # --------------------------------------
    # CHAT INPUT
    # --------------------------------------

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

    # --------------------------------------
    # CLEAR CHAT
    # --------------------------------------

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

# ==========================================
# GET CURRENT RESULT DATA
# ==========================================

if (
    st.session_state.result_names
    and not df_all.empty
):

    result_df = df_all[
        df_all["name"].astype(str).isin(
            st.session_state.result_names
        )
    ].copy()

    # Answer ထဲက အစဉ်အတိုင်း ပြန်စီသည်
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

# ==========================================
# CENTER: DESTINATION RESULTS
# ==========================================

with result_col:

    st.markdown(
        '<div class="section-title">📍 Destination Results</div>',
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

    # --------------------------------------
    # ASSISTANT ANSWER
    # --------------------------------------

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

    # --------------------------------------
    # DESTINATION CARDS
    # --------------------------------------

    if not result_df.empty:

        st.markdown(
            "### 🏞️ Related Destinations"
        )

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
                            height:130px;
                            background:rgba(128,128,128,0.12);
                            border-radius:10px;
                            display:flex;
                            align-items:center;
                            justify-content:center;
                        ">
                            🖼️ No photo available
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                st.markdown(
                    f"### {rec.get('name', 'Unknown Destination')}"
                )

                st.caption(
                    f"📍 {rec.get('region', 'Myanmar')} "
                    f"| 🏷️ {rec.get('category', 'General')} "
                    f"| ⭐ {rec.get('rating', 'N/A')}"
                )

                meta1, meta2 = st.columns(2)

                meta1.metric(
                    "Budget",
                    str(rec.get("budget", "Unknown")),
                )

                meta2.metric(
                    "Recommended Days",
                    str(rec.get("recommended_days", "N/A")),
                )

                if rec.get("description"):

                    st.write(
                        rec.get("description")
                    )

                if rec.get("season"):

                    st.caption(
                        f"🌤️ Best Season: {rec.get('season')}"
                    )

    elif st.session_state.last_question:

        st.info(
            "ဒီမေးခွန်းအတွက် Destination Card "
            "အဖြစ်ပြသနိုင်တဲ့ အချက်အလက် မတွေ့သေးပါ။ "
            "Assistant ရဲ့ အဖြေကို အပေါ်မှာ ဖတ်ရှုနိုင်ပါတယ်။"
        )

# ==========================================
# RIGHT: APPROXIMATE MAP & ROUTE
# ==========================================

with map_col:

    st.markdown(
        '<div class="section-title">🗺️ Map & Route</div>',
        unsafe_allow_html=True,
    )

    st.caption(
        "Destination markers and approximate straight-line route"
    )

    # --------------------------------------
    # CHECK COORDINATE COLUMNS
    # --------------------------------------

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

    # --------------------------------------
    # DRAW MAP
    # --------------------------------------

    if not map_df.empty:

        map_points = []

        for _, row in map_df.iterrows():

            map_points.append(
                {
                    "name": str(row.get("name", "Destination")),
                    "region": str(row.get("region", "")),
                    "latitude": float(row["latitude"]),
                    "longitude": float(row["longitude"]),
                    "position": [
                        float(row["longitude"]),
                        float(row["latitude"]),
                    ],
                }
            )

        # Center of selected destinations
        center_lat = map_df["latitude"].mean()
        center_lon = map_df["longitude"].mean()

        layers = []

        # Approximate straight-line path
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
            map_style="light",
        )

        st.pydeck_chart(
            deck,
            use_container_width=True,
            height=470,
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

        # Default Myanmar map center
        default_deck = pdk.Deck(
            layers=[],
            initial_view_state=pdk.ViewState(
                latitude=19.7633,
                longitude=96.0785,
                zoom=4.5,
                pitch=0,
            ),
            map_style="light",
        )

        st.pydeck_chart(
            default_deck,
            use_container_width=True,
            height=470,
        )

# ==========================================
# FOOTER
# ==========================================

st.divider()

st.caption(
    "Smart Destination & Itinerary Recommender | "
    "Powered by Curated Myanmar Tourism Dataset, "
    "Autoencoder and TF-IDF"
)