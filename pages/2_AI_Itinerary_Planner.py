import os
import sys

import pandas as pd
import streamlit as st

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from src.database import get_all_destinations
from src.recommender import rank_destinations
from src.itinerary import generate_itinerary_options

st.set_page_config(
    page_title="AI Itinerary Planner",
    page_icon="🧳",
    layout="wide",
    initial_sidebar_state="expanded",
)

@st.cache_data(ttl=60, show_spinner=False)
def load_destinations():
    return get_all_destinations()

df_all = load_destinations()

def safe_value(value, default=""):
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

st.page_link("app.py", label="← Back to Destination Recommender")
st.title("🧳 AI Itinerary Planner")
st.caption(
    "Create a day-by-day travel plan using AI-ranked destinations "
    "from the Myanmar tourism dataset."
)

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

