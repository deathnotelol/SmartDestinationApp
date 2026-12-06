
import os
import re
import sys

import pandas as pd
import pydeck as pdk
import streamlit as st
from src.ai_assistant import ask_about_destination
from src.recommender import rank_destinations
from src.itinerary import generate_itinerary_options

# =========================================================
# PROJECT PATH & IMPORTS
# =========================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from src.database import get_all_destinations, get_destination_cost_coverage, get_travel_data_coverage, parse_image_list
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

    # Context-aware suggested questions
    def get_contextual_suggestions(question, answer):
        q = str(question or "").lower()
        a = str(answer or "").lower()

        if any(word in q for word in ["similar", "ဆင်တူ", "အလားတူ", "တူညီ"]):
            return [
                "ဒီနေရာတွေထဲက ဘယ်နေရာကို ပိုအကြံပြုချင်လဲ။",
                "ဒီနေရာတွေကို ၃ ရက်တာ itinerary ဆွဲပေးပါ။",
                "အကြံပြုထားတဲ့ နေရာတွေရဲ့ ကုန်ကျစရိတ်ကို နှိုင်းယှဉ်ပေးပါ။",
            ]

        if any(word in q for word in ["itinerary", "ခရီးစဉ်", "ခရီးစီစဉ်"]):
            return [
                "ဒီခရီးစဉ်ရဲ့ ကုန်ကျစရိတ်ကို လျှော့ချနိုင်မလား။",
                "အစားထိုးသွားရောက်နိုင်တဲ့ နေရာတွေ အကြံပြုပေးပါ။",
                "တစ်ရက်ချင်းစီအတွက် လည်ပတ်စရာတွေ ထပ်ရှင်းပြပါ။",
            ]

        if any(word in q for word in ["nature", "သဘာဝ", "beach", "ကမ်းခြေ", "religious", "ဘုရား"]):
            return [
                "ဒီအမျိုးအစားထဲက လူကြိုက်များတဲ့ နေရာ ၅ ခု ပြပေးပါ။",
                "ဒီနေရာတွေကို သွားဖို့ အကောင်းဆုံးရာသီက ဘယ်အချိန်လဲ။",
                "ဒီနေရာတွေကို အခြေခံပြီး ၃ ရက်တာ ခရီးစဉ်ဆွဲပေးပါ။",
            ]

        if any(word in q for word in ["shan", "ရှမ်း", "mandalay", "မန္တလေး", "yangon", "ရန်ကုန်"]):
            return [
                "ဒီဒေသမှာ သွားလည်သင့်တဲ့ နေရာ ၅ ခု ထပ်ပြပေးပါ။",
                "ဒီဒေသကို သွားဖို့ ဘယ်ရာသီက အသင့်တော်ဆုံးလဲ။",
                "ဒီဒေသအတွက် ၃ ရက်တာ itinerary ဆွဲပေးပါ။",
            ]

        if any(word in q for word in ["bagan", "ပုဂံ", "inle", "အင်းလေး", "destination", "နေရာ"]):
            return [
                "ဒီနေရာနဲ့ ဆင်တူတဲ့ ခရီးသွားနေရာတွေ ပြပေးပါ။",
                "ဒီနေရာကို သွားဖို့ အကောင်းဆုံးရာသီက ဘယ်အချိန်လဲ။",
                "ဒီနေရာအတွက် ခန့်မှန်းဘတ်ဂျက်နဲ့ ခရီးစဉ်ဆွဲပေးပါ။",
            ]

        if answer:
            return [
                "ဒီအကြောင်းအရာကို ပိုပြီးအသေးစိတ်ရှင်းပြပါ။",
                "ဆက်စပ်တဲ့ ခရီးသွားနေရာတွေ အကြံပြုပေးပါ။",
                "ဒီအချက်အလက်တွေကို အခြေခံပြီး ခရီးစဉ်ဆွဲပေးပါ။",
            ]

        return [
            "ပုဂံအကြောင်း ပြောပြပါ။",
            "အင်းလေးကန်နဲ့ ဆင်တူတဲ့ နေရာတွေ ပြပေးပါ။",
            "ရှမ်းပြည်နယ်က သဘာဝနေရာတွေ ရှာပေးပါ။",
        ]

    suggestions = get_contextual_suggestions(
        st.session_state.last_question,
        st.session_state.last_answer,
    )

    with st.expander("💡 Suggested questions", expanded=False):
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

    # Recommendation responses are represented by destination cards only.
    is_recommendation_result = (
        not result_df.empty
        and "recommendation" in str(st.session_state.last_source).lower()
    )

    if st.session_state.last_answer and not is_recommendation_result:
        with st.container(border=True):
            st.markdown("**🤖 Assistant Response**")
            st.markdown(st.session_state.last_answer)

            if st.session_state.last_source:
                st.caption(f"Source: {st.session_state.last_source}")

    # Extract the model similarity values in the same order as the answer.
    similarity_scores = re.findall(
        r"(?:Similarity score|တူညီမှုရမှတ်)[^0-9\n]*([0-9]*\.?[0-9]+)",
        str(st.session_state.last_answer or ""),
        flags=re.IGNORECASE,
    )

    # Destination cards
    if not result_df.empty:
        st.markdown("### 🏞️ Recommended Destinations")
        if is_recommendation_result:
            st.caption(f"{len(result_df)} destinations recommended for your question.")

        for index, (_, rec) in enumerate(result_df.iterrows(), start=1):
            with st.container(border=True):
                image = get_destination_image(rec.get("image_path", ""))

                if image:
                    st.image(image, use_container_width=True)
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
                    f"### {index}. {safe_value(rec.get('name'), 'Unknown Destination')}"
                )

                st.caption(
                    f"📍 {get_region(rec)} "
                    f"| 🏷️ {get_category(rec)} "
                    f"| ⭐ {get_rating(rec)}"
                )

                metric_col1, metric_col2, metric_col3 = st.columns(3)
                metric_col1.metric("Budget", get_budget(rec))
                metric_col2.metric("Duration", get_duration(rec))

                score_index = index - 1
                score_value = (
                    f"{float(similarity_scores[score_index]):.3f}"
                    if score_index < len(similarity_scores)
                    else "N/A"
                )
                metric_col3.metric("Similarity Score", score_value)

                description = safe_value(rec.get("description"))
                if description:
                    st.write(description)

                season = (
                    safe_value(rec.get("season"))
                    or safe_value(rec.get("best_season"))
                )
                if season:
                    st.caption(f"🌤️ Best Season: {season}")

                activities = safe_value(rec.get("activity_tags"))
                if activities:
                    st.caption(f"🎯 Activities: {activities}")

    elif st.session_state.last_question:
        if st.session_state.last_answer:
            st.info(
                "ဒီမေးခွန်းအတွက် Destination Card အဖြစ်ပြသနိုင်တဲ့ "
                "အချက်အလက် မတွေ့သေးပါ။ Assistant ရဲ့ အဖြေကို "
                "အပေါ်မှာ ဖတ်ရှုနိုင်ပါတယ်။"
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

# =========================================================
# ITINERARY PLANNER
# =========================================================

st.divider()

st.markdown("## 🧳 AI Itinerary Planner")
st.caption(
    "Create a day-by-day travel plan using AI-ranked destinations "
    "from the Myanmar tourism dataset."
)

# Show real database coverage after automatic schema migration and cost seeding.
try:
    cost_coverage = get_destination_cost_coverage()
    coverage_total = cost_coverage["total_destinations"]
    coverage_complete = cost_coverage["complete_destinations"]
    coverage_missing = cost_coverage["missing_destinations"]
    if coverage_total:
        st.caption(
            f"💾 Destination cost data: {coverage_complete:,}/{coverage_total:,} "
            f"destinations complete ({coverage_complete / coverage_total:.1%}). "
            "All figures are illustrative estimates, not verified market prices."
        )
except Exception as coverage_error:
    st.caption(f"Cost coverage status unavailable: {coverage_error}")

try:
    travel_coverage = get_travel_data_coverage()
    travel_total = travel_coverage["total_destinations"]
    travel_fields = travel_coverage["field_counts"]
    if travel_total:
        coord_count = travel_fields["valid_coordinate_pair"]
        duration_count = travel_fields["visit_duration"]
        st.caption(
            f"🧭 Travel data: coordinates {coord_count:,}/{travel_total:,}; "
            f"visit duration {duration_count:,}/{travel_total:,}; "
            f"transport options {travel_fields['transport_options']:,}/{travel_total:,}; "
            f"accessibility {travel_fields['mobility_accessibility']:,}/{travel_total:,}; "
            f"nearby groups {travel_fields['nearby_destination_group']:,}/{travel_total:,}."
        )
        if coord_count < travel_total:
            st.warning(
                f"{travel_total - coord_count:,} destination(s) have missing or out-of-range coordinates "
                "and will be excluded from travel-feasible itinerary planning."
            )
except Exception as travel_coverage_error:
    st.caption(f"Travel data coverage unavailable: {travel_coverage_error}")

def get_filter_options(dataframe, column):
    if column not in dataframe.columns:
        return ["All"]

    values = (
        dataframe[column]
        .dropna()
        .astype(str)
        .str.strip()
    )

    values = sorted([
        value for value in values.unique()
        if value and value.lower() not in ("nan", "none", "null")
    ])

    return ["All"] + values

with st.container(border=True):

    filter_col1, filter_col2, filter_col3, filter_col4 = st.columns(4)

    origin_options = [
        "Yangon", "Mandalay", "Naypyidaw",
        "Taunggyi", "Mawlamyine", "Bagan",
    ]
    region_options = get_filter_options(df_all, "region")
    category_options = get_filter_options(df_all, "category")
    budget_options = get_filter_options(df_all, "budget")

    with filter_col1:
        origin_location = st.selectbox(
            "🚩 Starting City",
            origin_options,
            key="itinerary_origin",
            help="Transport cost is estimated from this city.",
        )

    with filter_col2:
        selected_region = st.selectbox(
            "📍 Region",
            region_options,
            key="itinerary_region",
        )

    with filter_col3:
        selected_category = st.selectbox(
            "🏷️ Category",
            category_options,
            key="itinerary_category",
        )

    with filter_col4:
        selected_budget = st.selectbox(
            "💰 Budget Level",
            budget_options,
            key="itinerary_budget",
        )

    setting_col1, setting_col2 = st.columns(2)

    with setting_col1:
        itinerary_days = st.number_input(
            "📅 Number of Days",
            min_value=1,
            max_value=14,
            value=3,
            step=1,
            key="itinerary_days",
        )

    with setting_col2:
        max_budget = st.number_input(
            "Maximum Total Budget (MMK)",
            min_value=0,
            value=0,
            step=50000,
            help="Enter 0 to ignore the total budget limit.",
            key="itinerary_max_budget",
        )

    st.caption("The planner selects up to 5 destinations in total and distributes them across your selected travel days.")

    st.caption(
        "Long-distance bus, train, ferry and flight schedules/fares are not connected yet. "
        "Options are filtered using illustrative coordinate-based travel estimates; "
        "do not treat them as confirmed transport bookings."
    )

    option_count = st.selectbox(
        "🧭 Number of trip alternatives",
        [3, 5],
        index=0,
        help="Generate 3 or 5 separate regional trip options to compare.",
        key="itinerary_option_count",
    )

    generate_button = st.button(
        "✨ Generate My Itinerary",
        type="primary",
        use_container_width=True,
        key="generate_itinerary_button",
    )

    if generate_button:

        with st.spinner("Generating your AI-ranked travel plan..."):

            try:
                ranked_destinations = rank_destinations(
                    df=df_all,
                    region=selected_region,
                    category=selected_category,
                    budget=selected_budget,
                    top_n=1000,
                )

                itinerary_options = generate_itinerary_options(
                    ranked_df=ranked_destinations,
                    days=int(itinerary_days),
                    max_total_budget_mmk=int(max_budget),
                    origin=origin_location,
                    max_options=int(option_count),
                    region=selected_region,
                    category=selected_category,
                    budget=selected_budget,
                )

                st.session_state["generated_itinerary_options"] = itinerary_options

            except Exception as error:
                st.error(f"Could not generate itinerary: {error}")
                st.session_state.pop("generated_itinerary_options", None)

# Display generated itinerary alternatives
itinerary_options = st.session_state.get("generated_itinerary_options", [])

if itinerary_options:
    st.markdown("### 🧭 Choose Your Trip")
    st.caption("Each option is a separate regional trip alternative. Compare estimated cost, places and daily schedule before choosing.")

    option_labels = [
        f"Option {i + 1} · {item['destination_region']} · {item['estimated_total_mmk']:,.0f} MMK"
        for i, item in enumerate(itinerary_options)
    ]
    selected_option_label = st.radio(
        "Available trip options",
        option_labels,
        horizontal=True,
        key="selected_itinerary_option",
        label_visibility="collapsed",
    )
    selected_option_index = option_labels.index(selected_option_label)
    itinerary_result = itinerary_options[selected_option_index]

    st.markdown(f"### 🗓️ Option {selected_option_index + 1}: {itinerary_result['option_title']}")
    st.caption(itinerary_result.get("option_summary", ""))

    if itinerary_result["total_places"] == 0:

        if itinerary_result.get("budget_unavailable"):
            st.warning(
                "No travel-feasible destination combination fits the selected total budget. "
                "Try increasing the budget or changing the filters."
            )
        elif itinerary_result.get("travel_data_unavailable"):
            st.warning(
                "No destinations have usable coordinates. Add valid latitude and longitude data before planning this trip."
            )
        elif itinerary_result.get("travel_feasibility_unavailable"):
            st.warning(
                "No destinations from the current recommendations fit the estimated daily travel-time limit. "
                "Try another starting city, more travel days, or a different region."
            )
        else:
            st.warning(
                "No destinations match the selected filters. "
                "Try changing your selections."
            )

else:
    itinerary_result = None
    if "generated_itinerary_options" in st.session_state:
        st.info(
            "No separate regional trip options fit the selected days, budget and estimated travel-time limits. "
            "Try a larger budget, more days, or another starting city."
        )

if itinerary_result:

    metric1, metric2, metric3, metric4 = st.columns(4)

    metric1.metric(
        "Total Places",
        itinerary_result["total_places"],
    )

    metric2.metric(
        "Planned Days",
        len(itinerary_result["days"]),
    )

    estimated_total = itinerary_result["estimated_total_mmk"]
    metric3.metric(
        "Estimated Total",
        f"{estimated_total:,.0f} MMK",
    )

    remaining = itinerary_result.get("remaining_budget_mmk")
    if not itinerary_result.get("budget_sufficient", True) and itinerary_result.get("budget_shortfall_mmk", 0) > 0:
        metric4.metric(
            "Additional Budget Needed",
            f"{itinerary_result['budget_shortfall_mmk']:,.0f} MMK",
        )
    else:
        metric4.metric(
            "Budget Remaining",
            f"{remaining:,.0f} MMK" if remaining is not None else "No limit",
        )

    st.markdown("#### 💰 Estimated Trip Cost Breakdown")
    cost = itinerary_result.get("cost_breakdown", {})
    cost_labels = [
        ("Transport (intercity)", "transport_mmk"),
        ("Accommodation", "accommodation_mmk"),
        ("Food", "food_mmk"),
        ("Entrance fees", "entrance_mmk"),
        ("Local transport", "local_transport_mmk"),
        ("Other expenses", "other_mmk"),
    ]

    cost_columns = st.columns(3)
    for index, (label, key) in enumerate(cost_labels):
        cost_columns[index % 3].metric(
            label,
            f"{cost.get(key, 0):,.0f} MMK",
        )

    st.caption(
        f"Starting city: {itinerary_result.get('origin', origin_location)}"
    )
    st.info(itinerary_result.get("estimate_note", "Travel time and costs are estimates, not live route data."))
    minimum_budget = itinerary_result.get("minimum_budget_mmk")
    if minimum_budget is not None:
        st.caption(
            f"Estimated minimum budget for the full regional plan: {minimum_budget:,.0f} MMK "
            "(illustrative estimate; actual prices may differ)."
        )
    if not itinerary_result.get("budget_sufficient", True):
        st.warning(
            f"Your current budget is not enough for the full {itinerary_result.get('minimum_plan_places', 5)}-place plan "
            f"over {itinerary_result.get('minimum_plan_days', itinerary_days)} day(s). "
            f"Estimated minimum: {minimum_budget:,.0f} MMK. "
            f"Additional amount needed: {itinerary_result.get('budget_shortfall_mmk', 0):,.0f} MMK. "
            "The displayed itinerary shows the best plan that fits your current budget, if one is available."
        )
    if itinerary_result.get("planned_days", 0) < itinerary_result.get("requested_days", 0):
        st.caption(
            f"Only {itinerary_result.get('planned_days', 0)} day(s) could be filled within the travel-time and destination limits. "
            "The planner does not add distant places just to fill every requested day."
        )

    for day_name, places in itinerary_result["days"].items():

        with st.expander(
            f"📅 {day_name} — {len(places)} destination(s)",
            expanded=True,
        ):

            daily_cost = itinerary_result.get("daily_breakdown", {}).get(day_name, {})
            st.markdown("**Estimated daily expenses**")
            daily_labels = [
                ("Transport", "transport_mmk"),
                ("Accommodation", "accommodation_mmk"),
                ("Food", "food_mmk"),
                ("Entrance fees", "entrance_mmk"),
                ("Local transport", "local_transport_mmk"),
                ("Other", "other_mmk"),
            ]
            expense_text = " · ".join(
                f"{label}: {daily_cost.get(key, 0):,.0f} MMK"
                for label, key in daily_labels
            )
            st.caption(expense_text)
            st.markdown(
                f"**Daily total: {daily_cost.get('total_mmk', 0):,.0f} MMK**"
            )
            st.caption(
                f"Estimated schedule: {daily_cost.get('travel_hours', 0):.1f} h travel + "
                f"{daily_cost.get('visit_hours', 0):.1f} h visits = "
                f"{daily_cost.get('total_time_hours', 0):.1f} h / "
                f"{itinerary_result.get('daily_time_limit_hours', 10):.0f} h daily limit · "
                f"Approx. route distance: {daily_cost.get('route_distance_km', 0):,.0f} km"
            )
            st.divider()

            for place in places:

                place_name = safe_value(
                    place.get("name"),
                    "Unknown Destination",
                )

                place_region = safe_value(
                    place.get("region"),
                    "Myanmar",
                )

                place_category = safe_value(
                    place.get("category"),
                    "General",
                )

                entrance_fee = place.get("estimated_cost_mmk", 0)

                st.markdown(
                    f"**{place.get('visit_order', '')}. "
                    f"{place_name}**"
                )

                st.caption(
                    f"📍 {place_region} "
                    f"| 🏷️ {place_category}"
                )
                st.caption(
                    f"🎟️ Estimated entrance fee: {entrance_fee:,.0f} MMK"
                )

                description = safe_value(place.get("description"))
                if description:
                    st.write(description)

                st.divider()

    st.caption(itinerary_result.get("estimate_note", ""))

st.divider()

st.caption(
    "Smart Destination & Itinerary Recommender | "
    "Powered by Curated Myanmar Tourism Dataset, "
    "Autoencoder and TF-IDF"
)