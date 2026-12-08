
import base64
import html
import json
import mimetypes
import os
import re
import sys

import pandas as pd
import pydeck as pdk
import streamlit as st
import streamlit.components.v1 as components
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

def get_destination_images(raw_image_field):
    """Return every available local or remote image for a destination."""

    if not safe_value(raw_image_field):
        return []

    try:
        image_paths = parse_image_list(raw_image_field)
    except Exception:
        image_paths = []

    valid_images = []
    for image_path in image_paths:
        path = str(image_path).strip()
        if not path:
            continue

        if path.startswith(("http://", "https://")):
            valid_images.append(path)
            continue

        full_path = path if os.path.isabs(path) else os.path.join(BASE_DIR, path)
        if os.path.isfile(full_path):
            valid_images.append(full_path)

    return list(dict.fromkeys(valid_images))


def get_destination_image(raw_image_field):
    """Get the first available destination image (legacy helper)."""
    images = get_destination_images(raw_image_field)
    return images[0] if images else None


def render_destination_image_slider(raw_image_field, height=165):
    """Render a card image area that advances automatically every 10 seconds."""
    images = [
        image_to_data_uri(path)
        for path in get_destination_images(raw_image_field)
    ]
    images = [image for image in images if image]

    if not images:
        st.markdown(
            '<div class="popular-destination-image popular-image-placeholder">🖼️ No photo available</div>',
            unsafe_allow_html=True,
        )
        return

    if len(images) == 1:
        st.markdown(
            f'<div class="popular-destination-image"><img src="{html.escape(images[0], quote=True)}" alt="Destination photo"></div>',
            unsafe_allow_html=True,
        )
        return

    image_data = json.dumps(images).replace("<", "\\u003c")
    slider_html = f"""
    <!doctype html>
    <html>
      <head>
        <style>
          html, body {{ margin: 0; padding: 0; overflow: hidden; background: transparent; }}
          .destination-slider {{ position: relative; width: 100%; height: {int(height)}px; overflow: hidden; border-radius: 10px; }}
          .destination-slider img {{ width: 100%; height: 100%; object-fit: cover; display: block; opacity: 1; transition: opacity .5s ease; }}
          .destination-slider img.fade {{ opacity: .15; }}
          .slider-dots {{ position: absolute; left: 0; right: 0; bottom: 8px; display: flex; justify-content: center; gap: 5px; }}
          .slider-dot {{ width: 6px; height: 6px; border-radius: 50%; background: rgba(255,255,255,.55); box-shadow: 0 1px 3px rgba(0,0,0,.4); }}
          .slider-dot.active {{ background: #fff; transform: scale(1.25); }}
        </style>
      </head>
      <body>
        <div class="destination-slider">
          <img id="destination-slide" src="" alt="Destination photos">
          <div class="slider-dots" id="destination-dots"></div>
        </div>
        <script>
          const images = {image_data};
          const slide = document.getElementById("destination-slide");
          const dots = document.getElementById("destination-dots");
          let current = 0;
          slide.src = images[0];
          images.forEach((_, index) => {{
            const dot = document.createElement("span");
            dot.className = "slider-dot" + (index === 0 ? " active" : "");
            dots.appendChild(dot);
          }});
          setInterval(() => {{
            slide.classList.add("fade");
            setTimeout(() => {{
              current = (current + 1) % images.length;
              slide.src = images[current];
              slide.classList.remove("fade");
              Array.from(dots.children).forEach((dot, index) => {{
                dot.classList.toggle("active", index === current);
              }});
            }}, 250);
          }}, 10000);
        </script>
      </body>
    </html>
    """
    components.html(slider_html, height=int(height), scrolling=False)

def image_to_data_uri(image_path):
    """Convert a local image to an embeddable URI; preserve remote URLs."""
    if not image_path:
        return None
    image_path = str(image_path)
    if image_path.startswith(("http://", "https://", "data:image/")):
        return image_path
    try:
        mime_type = mimetypes.guess_type(image_path)[0] or "image/jpeg"
        with open(image_path, "rb") as image_file:
            encoded = base64.b64encode(image_file.read()).decode("ascii")
        return f"data:{mime_type};base64,{encoded}"
    except (OSError, ValueError):
        return None


def find_destinations_in_answer(
    answer,
    dataframe,
    recommendation_only=False,
):
    """Find destinations in an assistant response.

    For recommendation responses, extract only numbered recommendation
    entries so the reference destination in the introduction is not shown
    as a recommended result.
    """

    if dataframe.empty or not answer:
        return pd.DataFrame()

    if "name" not in dataframe.columns:
        return pd.DataFrame()

    if recommendation_only:
        numbered_names = re.findall(
            r"(?m)^\s*\*\*\d+\.\s*(.+?)\*\*\s*$",
            answer,
        )

        selected_rows = []
        seen_names = set()
        normalized_names = (
            dataframe["name"].fillna("").astype(str).str.strip().str.lower()
        )

        for recommended_name in numbered_names:
            target_name = recommended_name.strip().lower()

            if not target_name or target_name in seen_names:
                continue

            matches = dataframe.loc[normalized_names == target_name]

            if not matches.empty:
                selected_rows.append(matches.iloc[0])
                seen_names.add(target_name)

        if not selected_rows:
            return pd.DataFrame()

        return pd.DataFrame(selected_rows).reset_index(drop=True)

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

        is_recommendation = "recommendation" in str(source).lower()

        # A generic clarification response may contain example destination
        # names (e.g. "Inle Lake") that are not actual search results.
        # Do not turn those examples into destination cards.
        if str(source).strip().lower() == "knowledge base assistant":
            result_df = pd.DataFrame()
        else:
            result_df = find_destinations_in_answer(
                answer,
                df_all,
                recommendation_only=is_recommendation,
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
    if not st.session_state.last_question and not df_all.empty:
        featured_df = df_all.copy()
        popularity_order = {
            "very high": 0, "very popular": 0, "high": 1, "popular": 1,
            "medium": 2, "moderate": 2, "low": 3,
        }
        if "popularity_level" in featured_df.columns:
            featured_df["_popularity_rank"] = (
                featured_df["popularity_level"].fillna("").astype(str).str.strip().str.lower()
                .map(popularity_order).fillna(4)
            )
        else:
            featured_df["_popularity_rank"] = 4
        primary_rating = pd.to_numeric(
            featured_df.get("user_rating", pd.Series(index=featured_df.index, dtype="float64")),
            errors="coerce",
        )
        legacy_rating = pd.to_numeric(
            featured_df.get("rating", pd.Series(0, index=featured_df.index)),
            errors="coerce",
        )
        featured_df["_rating_sort"] = primary_rating.fillna(legacy_rating).fillna(0)
        featured_df["_review_sort"] = pd.to_numeric(
            featured_df.get("review_count", pd.Series(0, index=featured_df.index)),
            errors="coerce",
        ).fillna(0)
        result_df = (
            featured_df.sort_values(
                ["_popularity_rank", "_rating_sort", "_review_sort"],
                ascending=[True, False, False],
            )
            .head(5)
            .drop(columns=["_popularity_rank", "_rating_sort", "_review_sort"])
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
        st.caption("Popular destinations to start exploring Myanmar.")

    st.markdown(
        """
        <style>
        .popular-destination-image {
            width: 100%;
            height: 175px;
            overflow: hidden;
            border-radius: 10px;
            background: rgba(128,128,128,0.10);
            display: flex;
            align-items: center;
            justify-content: center;
            color: gray;
        }
        .popular-destination-image img {
            width: 100%;
            height: 175px;
            object-fit: cover;
            display: block;
        }
        .browse-destination-card {
            height: 310px;
            overflow: hidden;
            border: 1px solid rgba(128,128,128,0.25);
            border-radius: 12px;
            margin-bottom: 12px;
            background: var(--secondary-background-color);
        }
        .browse-card-image {
            display: block;
            width: 100%;
            height: 142px;
            object-fit: cover;
            background: rgba(128,128,128,0.10);
        }
        .browse-image-placeholder {
            display: flex;
            align-items: center;
            justify-content: center;
            color: gray;
        }
        .browse-card-content {
            padding: 10px 12px;
        }
        .browse-card-title {
            font-weight: 650;
            font-size: 0.98rem;
            line-height: 1.3;
            height: 2.55em;
            overflow: hidden;
            display: -webkit-box;
            -webkit-line-clamp: 2;
            -webkit-box-orient: vertical;
        }
        .browse-card-location {
            font-size: 0.78rem;
            opacity: 0.78;
            line-height: 1.3;
            height: 1.35em;
            overflow: hidden;
            white-space: nowrap;
            text-overflow: ellipsis;
            margin-top: 5px;
        }
        .browse-card-description {
            font-size: 0.82rem;
            line-height: 1.35;
            opacity: 0.88;
            height: 3.95em;
            overflow: hidden;
            display: -webkit-box;
            -webkit-line-clamp: 3;
            -webkit-box-orient: vertical;
            margin-top: 7px;
        }
        @media (max-width: 700px) {
            .popular-destination-image,
            .popular-destination-image img { height: 145px; }
            .browse-destination-card { height: 290px; }
            .browse-card-image { height: 125px; }
        }
        </style>
        """,
        unsafe_allow_html=True,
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
        st.markdown("### 🏞️ " + ("Recommended Destinations" if st.session_state.last_question else "Popular Destinations"))
        if is_recommendation_result:
            st.caption(f"{len(result_df)} destinations recommended for your question.")

        for index, (_, rec) in enumerate(result_df.iterrows(), start=1):
            with st.container(border=True):
                render_destination_image_slider(rec.get("image_path", ""), height=165)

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
                    if st.session_state.last_question and score_index < len(similarity_scores)
                    else safe_value(rec.get("popularity_level"), "Featured")
                )
                metric_col3.metric(
                    "Similarity Score" if st.session_state.last_question else "Popularity",
                    score_value,
                )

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

    # Lightweight catalogue browser: only the current page is rendered.
    st.divider()
    st.markdown("### 🧭 Explore All Destinations")
    st.caption("Search and browse the remaining catalogue without rendering all 1,000 cards at once.")

    if not df_all.empty:
        browse_df = df_all.copy()
        if not st.session_state.last_question and not result_df.empty and "id" in browse_df.columns:
            browse_df = browse_df[~browse_df["id"].isin(result_df["id"].tolist())]

        browse_filters = st.columns([2, 1, 1])
        browse_query = browse_filters[0].text_input(
            "Search destinations",
            placeholder="Name, town or keyword...",
            key="home_destination_search",
        )
        region_values = ["All"] + sorted(
            browse_df["region"].dropna().astype(str).str.strip().replace("", pd.NA).dropna().unique().tolist()
        ) if "region" in browse_df.columns else ["All"]
        category_values = ["All"] + sorted(
            browse_df["category"].dropna().astype(str).str.strip().replace("", pd.NA).dropna().unique().tolist()
        ) if "category" in browse_df.columns else ["All"]
        browse_region = browse_filters[1].selectbox("Region", region_values, key="home_browse_region")
        browse_category = browse_filters[2].selectbox("Category", category_values, key="home_browse_category")

        if browse_query.strip():
            search_cols = [col for col in ["name", "town_or_area", "region", "category", "tags"] if col in browse_df.columns]
            search_mask = pd.Series(False, index=browse_df.index)
            for col in search_cols:
                search_mask |= browse_df[col].fillna("").astype(str).str.contains(
                    re.escape(browse_query.strip()), case=False, na=False
                )
            browse_df = browse_df[search_mask]
        if browse_region != "All":
            browse_df = browse_df[browse_df["region"].astype(str) == browse_region]
        if browse_category != "All":
            browse_df = browse_df[browse_df["category"].astype(str) == browse_category]

        browse_page_size = 6
        browse_total_pages = max(1, (len(browse_df) + browse_page_size - 1) // browse_page_size)
        browse_page = st.selectbox(
            "Page",
            options=list(range(1, browse_total_pages + 1)),
            format_func=lambda value: f"{value} / {browse_total_pages}",
            key="home_browse_page",
        )
        browse_start = (browse_page - 1) * browse_page_size
        browse_page_df = browse_df.iloc[browse_start:browse_start + browse_page_size]
        st.caption(
            f"Showing {browse_start + 1 if len(browse_df) else 0}–"
            f"{min(browse_start + browse_page_size, len(browse_df))} of {len(browse_df)} destinations."
        )

        if browse_page_df.empty:
            st.info("No destinations match these filters.")
        else:
            for card_start in range(0, len(browse_page_df), 2):
                card_cols = st.columns(2)
                for offset, (_, browse_rec) in enumerate(browse_page_df.iloc[card_start:card_start + 2].iterrows()):
                    with card_cols[offset]:
                        st.markdown('<div class="browse-destination-card">', unsafe_allow_html=True)
                        render_destination_image_slider(browse_rec.get("image_path", ""), height=145)
                        browse_name = html.escape(safe_value(browse_rec.get("name"), "Destination"))
                        browse_location = html.escape(f"{get_region(browse_rec)} · {get_category(browse_rec)}")
                        browse_description = html.escape(safe_value(browse_rec.get("description"))[:125])
                        st.markdown(
                            f'''
                                <div class="browse-card-content">
                                    <div class="browse-card-title">{browse_name}</div>
                                    <div class="browse-card-location">📍 {browse_location}</div>
                                    <div class="browse-card-description">{browse_description}</div>
                                </div>
                            </div>
                            ''',
                            unsafe_allow_html=True,
                        )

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
    st.markdown("### 🧭 Regional Trip Alternatives")
    st.caption(
        "ရွေးချယ်ထားသော ဒေသအလိုက် ခရီးစဉ်များကို ကုန်ကျစရိတ်၊ နေရာအရေအတွက်နှင့် ရက်အလိုက် အစီအစဉ်တို့ဖြင့် နှိုင်းယှဉ်နိုင်ပါတယ်။"
    )

    # Compact comparison cards keep the available alternatives easy to scan.
    summary_columns = st.columns(min(3, len(itinerary_options)))
    for index, option in enumerate(itinerary_options):
        with summary_columns[index % len(summary_columns)]:
            with st.container(border=True):
                st.caption(f"OPTION {index + 1} · {option.get('destination_region', 'Region')}")
                st.metric("Estimated cost", f"{option.get('estimated_total_mmk', 0):,.0f} MMK")
                st.caption(
                    f"{option.get('total_places', 0)} places · "
                    f"{option.get('planned_days', itinerary_days)} days"
                )
                if option.get("budget_sufficient", True):
                    st.caption("Within budget" if int(max_budget) > 0 else "Budget not limited")
                else:
                    st.caption(f"Over budget by {option.get('budget_shortfall_mmk', 0):,.0f} MMK")

    option_labels = [
        f"Option {i + 1} · {item.get('destination_region', 'Region')} · "
        f"{item.get('estimated_total_mmk', 0):,.0f} MMK"
        for i, item in enumerate(itinerary_options)
    ]
    selected_option_label = st.selectbox(
        "Choose a regional trip to view its daily plan",
        option_labels,
        key="selected_itinerary_option",
    )
    selected_option_index = option_labels.index(selected_option_label)
    itinerary_result = itinerary_options[selected_option_index]

    st.divider()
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
                "No destinations from the current recommendations fit the daily travel limits. "
                "Try another starting city, more travel days, or a different region."
            )
        else:
            st.warning("No destinations match the selected filters. Try changing your selections.")
else:
    itinerary_result = None
    if "generated_itinerary_options" in st.session_state:
        st.info(
            "No separate regional trip options fit the selected days, budget and estimated travel limits. "
            "Try a larger budget, more days, or another starting city."
        )

if itinerary_result and itinerary_result.get("total_places", 0) > 0:
    st.markdown("#### Trip Overview")
    metric1, metric2, metric3, metric4 = st.columns(4)
    metric1.metric("Destinations", itinerary_result["total_places"])
    metric2.metric("Travel days", len(itinerary_result["days"]))
    estimated_total = itinerary_result["estimated_total_mmk"]
    metric3.metric("Estimated total", f"{estimated_total:,.0f} MMK")

    remaining = itinerary_result.get("remaining_budget_mmk")
    if not itinerary_result.get("budget_sufficient", True) and itinerary_result.get("budget_shortfall_mmk", 0) > 0:
        metric4.metric("Additional budget", f"{itinerary_result['budget_shortfall_mmk']:,.0f} MMK")
    else:
        metric4.metric("Budget remaining", f"{remaining:,.0f} MMK" if remaining is not None else "No limit")

    if not itinerary_result.get("budget_sufficient", True):
        st.warning(
            f"Your budget is below the estimated minimum for the full plan. "
            f"Estimated minimum: {itinerary_result.get('minimum_budget_mmk', 0):,.0f} MMK; "
            f"shortfall: {itinerary_result.get('budget_shortfall_mmk', 0):,.0f} MMK."
        )

    st.markdown("#### 💰 Cost Breakdown")
    cost = itinerary_result.get("cost_breakdown", {})
    cost_labels = [
        ("Intercity transport", "transport_mmk"),
        ("Accommodation", "accommodation_mmk"),
        ("Food", "food_mmk"),
        ("Entrance fees", "entrance_mmk"),
        ("Local transport", "local_transport_mmk"),
        ("Other", "other_mmk"),
    ]
    cost_columns = st.columns(3)
    for index, (label, key) in enumerate(cost_labels):
        cost_columns[index % 3].metric(label, f"{cost.get(key, 0):,.0f} MMK")

    st.caption(f"Starting city: {itinerary_result.get('origin', origin_location)}")
    st.info(itinerary_result.get("estimate_note", "Travel times and costs are illustrative estimates, not live route data."))

    if itinerary_result.get("planned_days", 0) < itinerary_result.get("requested_days", 0):
        st.caption(
            f"{itinerary_result.get('planned_days', 0)} of "
            f"{itinerary_result.get('requested_days', itinerary_days)} requested days contain planned destinations. "
            "The planner avoids adding distant places only to fill the schedule."
        )

    st.markdown("#### 📅 Day-by-Day Plan")
    for day_index, (day_name, places) in enumerate(itinerary_result["days"].items()):
        daily_cost = itinerary_result.get("daily_breakdown", {}).get(day_name, {})
        with st.expander(
            f"{day_name}  ·  {len(places)} destination(s)  ·  "
            f"{daily_cost.get('total_time_hours', 0):.1f} h  ·  "
            f"{daily_cost.get('total_mmk', 0):,.0f} MMK",
            expanded=(day_index == 0),
        ):
            schedule_col1, schedule_col2, schedule_col3 = st.columns(3)
            schedule_col1.metric("Travel", f"{daily_cost.get('travel_hours', 0):.1f} h")
            schedule_col2.metric("Visits", f"{daily_cost.get('visit_hours', 0):.1f} h")
            schedule_col3.metric("Route estimate", f"{daily_cost.get('route_distance_km', 0):,.0f} km")

            daily_labels = [
                ("Transport", "transport_mmk"),
                ("Stay", "accommodation_mmk"),
                ("Food", "food_mmk"),
                ("Entry", "entrance_mmk"),
                ("Local", "local_transport_mmk"),
                ("Other", "other_mmk"),
            ]
            expense_text = " · ".join(
                f"{label}: {daily_cost.get(key, 0):,.0f}"
                for label, key in daily_labels
            )
            st.caption(f"Daily expenses (MMK): {expense_text}")
            st.markdown(f"**Day total: {daily_cost.get('total_mmk', 0):,.0f} MMK**")
            st.divider()

            for place in places:
                place_name = safe_value(place.get("name"), "Unknown Destination")
                place_region = safe_value(place.get("region"), "Myanmar")
                place_category = safe_value(place.get("category"), "General")
                entrance_fee = place.get("estimated_cost_mmk", 0)
                visit_hours = place.get("estimated_visit_duration_hours", 0)

                with st.container(border=True):
                    st.markdown(f"**{place.get('visit_order', '')}. {place_name}**")
                    st.caption(f"📍 {place_region}  ·  🏷️ {place_category}")
                    detail_col1, detail_col2 = st.columns(2)
                    detail_col1.caption(f"🎟️ Entrance: {entrance_fee:,.0f} MMK")
                    detail_col2.caption(f"⏱️ Visit estimate: {visit_hours:.1f} h")
                    description = safe_value(place.get("description"))
                    if description:
                        st.write(description)

    st.caption(
        "Daily feasibility uses an illustrative maximum of 10 total hours, 6 travel hours "
        "and 250 estimated road-km per day. Return travel to the starting city is included "
        "in the final day. Actual routes, fares and schedules may differ."
    )

# Keep the requested regional cost comparison at the bottom of the itinerary output.
if itinerary_options:
    st.divider()
    st.markdown("### 📊 Regional Trip Cost Comparison")
    st.caption("Regional trip alternatives များ၏ ခန့်မှန်းကုန်ကျစရိတ်။")
    comparison_df = pd.DataFrame(
        [
            {
                "Region": item.get("destination_region", f"Option {index + 1}"),
                "Estimated Cost (MMK)": int(item.get("estimated_total_mmk") or 0),
            }
            for index, item in enumerate(itinerary_options)
        ]
    )
    if not comparison_df.empty:
        # Use an explicit Vega-Lite encoding so Region is always the
        # vertical category axis and cost is always the horizontal value axis.
        chart_left, chart_center, chart_right = st.columns([1, 2, 1])
        with chart_center:
            st.vega_lite_chart(
                comparison_df,
                {
                    "mark": {
                        "type": "bar",
                        "cornerRadiusEnd": 5,
                        "height": 22,
                    },
                    "encoding": {
                        "y": {
                            "field": "Region",
                            "type": "nominal",
                            "sort": "-x",
                            "axis": {
                                "title": None,
                                "labelAngle": 0,
                                "labelLimit": 150,
                            },
                        },
                        "x": {
                            "field": "Estimated Cost (MMK)",
                            "type": "quantitative",
                            "axis": {
                                "title": "Estimated cost (MMK)",
                                "format": ",.0f",
                                "grid": True,
                            },
                        },
                        "tooltip": [
                            {"field": "Region", "type": "nominal"},
                            {
                                "field": "Estimated Cost (MMK)",
                                "type": "quantitative",
                                "format": ",.0f",
                            },
                        ],
                    },
                    "height": 175,
                    "config": {
                        "view": {"stroke": None},
                        "axis": {"labelFontSize": 11, "titleFontSize": 11},
                    },
                },
                use_container_width=True,
            )
        st.caption("Chart သည် ခန့်မှန်းကုန်ကျစရိတ်ကိုသာ နှိုင်းယှဉ်ပြထားပြီး အမှန်တကယ် သယ်ယူပို့ဆောင်ရေးဈေးနှုန်း မဟုတ်ပါ။")

st.divider()

st.caption(
    "Smart Destination & Itinerary Recommender | "
    "Powered by Curated Myanmar Tourism Dataset, "
    "Autoencoder and TF-IDF"
)