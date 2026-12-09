import os
import sys

import pandas as pd
import streamlit as st

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from src.database import get_all_destinations
from src.recommender import rank_destinations
from src.itinerary import generate_itinerary_options, ORIGIN_HUBS
from ai_model.recommend_supporting import recommend as recommend_supporting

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

selected_destination_context = st.session_state.get("selected_destination_for_itinerary") or {}
selected_destination = None
if selected_destination_context and not df_all.empty:
    for id_column, context_key in (
        ("id", "id"),
        ("source_destination_id", "source_destination_id"),
        ("destination_id", "source_destination_id"),
    ):
        requested_id = str(selected_destination_context.get(context_key) or "").strip()
        if requested_id and id_column in df_all.columns:
            matches = df_all[df_all[id_column].astype(str).str.strip() == requested_id]
            if not matches.empty:
                selected_destination = matches.iloc[0].to_dict()
                break
    if selected_destination is None:
        requested_name = str(selected_destination_context.get("name") or "").strip().casefold()
        if requested_name and "name" in df_all.columns:
            matches = df_all[df_all["name"].astype(str).str.strip().str.casefold() == requested_name]
            if not matches.empty:
                selected_destination = matches.iloc[0].to_dict()

selected_destination_name = safe_value(
    (selected_destination or {}).get("name") or selected_destination_context.get("name")
)
selected_destination_region = safe_value(
    (selected_destination or {}).get("region") or selected_destination_context.get("region")
)
selected_context_key = str(
    (selected_destination or {}).get("id")
    or (selected_destination or {}).get("source_destination_id")
    or selected_destination_name
)
if selected_destination and st.session_state.get("_itinerary_prefill_key") != selected_context_key:
    st.session_state["itinerary_region"] = selected_destination_region
    st.session_state["itinerary_category"] = "All"
    st.session_state["itinerary_budget"] = "All"

    # Default to the nearest supported starting hub so the selected destination
    # is not rejected immediately by the planner's daily travel-time limits.
    try:
        destination_lat = float(selected_destination.get("latitude"))
        destination_lon = float(selected_destination.get("longitude"))
        nearest_origin = min(
            ORIGIN_HUBS,
            key=lambda city: (
                (ORIGIN_HUBS[city][0] - destination_lat) ** 2
                + (ORIGIN_HUBS[city][1] - destination_lon) ** 2
            ),
        )
        st.session_state["itinerary_origin"] = nearest_origin
    except (TypeError, ValueError):
        pass

    st.session_state["_itinerary_prefill_key"] = selected_context_key
    st.session_state.pop("generated_itinerary_options", None)

st.page_link("app.py", label="← Back to Destination Recommender")
st.title("🧳 AI Itinerary Planner")
if selected_destination:
    st.info(
        f"Selected destination: **{selected_destination_name}** · {selected_destination_region}. "
        "This destination is used as the trip anchor while it matches your selected filters; "
        "changing Region, Category or Budget Level lets the planner prioritize those filters instead."
    )
elif selected_destination_context:
    st.warning("The selected destination could not be found in the database. Please choose it again from the destination page.")
st.caption(
    "Create a day-by-day travel plan using AI-ranked destinations "
    "from the Myanmar tourism dataset."
)

# ITINERARY PLANNER
# =========================================================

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

    selected_destination_matches_filters = bool(
        selected_destination
        and (selected_region == "All" or selected_region.casefold() == selected_destination_region.casefold())
        and (selected_category == "All" or selected_category.casefold() == safe_value(selected_destination.get("category")).casefold())
        and (selected_budget == "All" or selected_budget.casefold() == safe_value(selected_destination.get("budget")).casefold())
    )
    use_selected_destination_anchor = selected_destination_matches_filters
    if selected_destination and not use_selected_destination_anchor:
        st.info(
            "The selected destination does not match the current Region / Category / Budget filters. "
            "The planner will prioritize the filters you selected instead of forcing that destination."
        )

    option_count = st.selectbox(
        "🧭 Number of trip alternatives",
        [1] if use_selected_destination_anchor else [3, 5],
        index=0,
        help=(
            "Generate one itinerary centered on the selected destination."
            if use_selected_destination_anchor
            else "Generate 3 or 5 separate regional trip options to compare."
        ),
        key="itinerary_option_count",
        disabled=use_selected_destination_anchor,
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
                if use_selected_destination_anchor:
                    # Keep the selected destination as a mandatory anchor only
                    # while it remains compatible with the user's active filters.
                    ranked_destinations = rank_destinations(
                        df=df_all,
                        keyword=selected_destination_name,
                        region=selected_region,
                        category=selected_category,
                        budget=selected_budget,
                        top_n=1000,
                    )
                    if "match_score" not in ranked_destinations.columns:
                        ranked_destinations["match_score"] = 0.0
                    max_score = pd.to_numeric(
                        ranked_destinations["match_score"], errors="coerce"
                    ).max()
                    if pd.isna(max_score):
                        max_score = 0.0

                    anchor = dict(selected_destination)
                    anchor["match_score"] = float(max_score) + 1.0
                    itinerary_candidates = pd.concat(
                        [pd.DataFrame([anchor]), ranked_destinations],
                        ignore_index=True,
                        sort=False,
                    )
                    if "region" in itinerary_candidates.columns and selected_destination_region:
                        itinerary_candidates = itinerary_candidates[
                            itinerary_candidates["region"].fillna("").astype(str).str.casefold()
                            == selected_destination_region.casefold()
                        ].copy()

                    # Preserve the anchor region while applying category and budget-level filters.
                    itinerary_options = generate_itinerary_options(
                        ranked_df=itinerary_candidates,
                        days=int(itinerary_days),
                        max_total_budget_mmk=0,
                        origin=origin_location,
                        max_options=1,
                        region=selected_destination_region or selected_region or "All",
                        category=selected_category,
                        budget=selected_budget,
                    )
                    for option in itinerary_options:
                        estimated_total = int(option.get("estimated_total_mmk") or 0)
                        option["budget_sufficient"] = (
                            int(max_budget) <= 0 or estimated_total <= int(max_budget)
                        )
                        option["minimum_budget_mmk"] = estimated_total
                        option["budget_shortfall_mmk"] = (
                            max(0, estimated_total - int(max_budget))
                            if int(max_budget) > 0 else 0
                        )
                        option["remaining_budget_mmk"] = (
                            int(max_budget) - estimated_total
                            if int(max_budget) > 0 and estimated_total <= int(max_budget)
                            else None
                        )
                        option["option_title"] = (
                            f"{selected_destination_name} and nearby destinations"
                        )
                        option["option_summary"] = (
                            f"Starting from {selected_destination_name} · "
                            f"{option.get('total_places', 0)} places · "
                            f"{estimated_total:,.0f} MMK"
                        )
                else:
                    ranked_destinations = rank_destinations(
                        df=df_all,
                        region=selected_region,
                        category=selected_category,
                        budget=selected_budget,
                        keyword=" ".join(
                            value for value in (
                                selected_region if selected_region != "All" else "",
                                selected_category if selected_category != "All" else "",
                                selected_budget if selected_budget != "All" else "",
                            ) if value
                        ),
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
    st.markdown(
        "### 🧭 Destination-Based Itinerary"
        if use_selected_destination_anchor
        else "### 🧭 Regional Trip Alternatives"
    )
    st.caption(
        f"{selected_destination_name} ကို အဓိကထားပြီး အနီးအနားရှိ ဆင်တူ destination များနှင့် ခရီးစဉ်ဖန်တီးထားပါတယ်။"
        if use_selected_destination_anchor
        else "ရွေးချယ်ထားသော Starting City, Region, Category နှင့် Budget Level တို့ကို ပေါင်းစပ်ပြီး သင့်တော်သော ခရီးစဉ်များကို AI model က အဆင့်သတ်မှတ်ရွေးချယ်ပေးထားပါတယ်။"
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
                option_total = int(option.get("estimated_total_mmk") or 0)
                option_fits_budget = (
                    int(max_budget) <= 0 or option_total <= int(max_budget)
                )
                if option_fits_budget:
                    st.caption("Within budget" if int(max_budget) > 0 else "Budget not limited")
                else:
                    st.caption(
                        f"Over budget by {option_total - int(max_budget):,.0f} MMK"
                    )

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
    actual_budget_shortfall = max(0, int(estimated_total) - int(max_budget)) if int(max_budget) > 0 else 0
    actual_budget_fits = int(max_budget) <= 0 or int(estimated_total) <= int(max_budget)
    if not actual_budget_fits:
        metric4.metric("Additional budget", f"{actual_budget_shortfall:,.0f} MMK")
    else:
        actual_remaining = int(max_budget) - int(estimated_total) if int(max_budget) > 0 else None
        metric4.metric(
            "Budget remaining",
            f"{actual_remaining:,.0f} MMK" if actual_remaining is not None else "No limit"
        )

    if not actual_budget_fits:
        st.warning(
            f"The selected itinerary exceeds your budget by {actual_budget_shortfall:,.0f} MMK. "
            f"Estimated total: {int(estimated_total):,.0f} MMK; "
            f"maximum budget: {int(max_budget):,.0f} MMK."
        )
    elif (
        int(max_budget) > 0
        and int(itinerary_result.get("minimum_budget_mmk") or 0) > int(max_budget)
        and itinerary_result.get("total_places", 0) < itinerary_result.get("minimum_plan_places", 0)
    ):
        st.info(
            "To stay within budget, the planner selected fewer destinations than the full preferred plan."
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
        "Daily local sightseeing feasibility uses an illustrative maximum of 10 total hours, "
        "6 local travel hours and 250 estimated local road-km per day. Long intercity transfer "
        "legs are included in estimated transport cost but excluded from local sightseeing "
        "time/distance limits. Return transfer cost to the starting city is included on the "
        "final day. Actual routes, fares and schedules may differ."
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

# =========================================================
# HOTEL & RESTAURANT RECOMMENDATIONS
# =========================================================

st.divider()
st.markdown("## 🏨 Stay & 🍽️ Dine Near Your Trip")
st.caption(
    "AI က ခရီးစဉ်ဒေသအလိုက် ဟိုတယ်နှင့် စားသောက်ဆိုင်များကို "
    "text similarity ဖြင့် အကြံပြုပေးပါမယ်။"
)

service_anchor = selected_destination if use_selected_destination_anchor else {}
if not service_anchor and itinerary_result and itinerary_result.get("days"):
    first_day_places = next(iter(itinerary_result["days"].values()), [])
    if first_day_places:
        service_anchor = first_day_places[0]

service_area = safe_value(service_anchor.get("town_or_area"))
service_region = safe_value(
    service_anchor.get("region") or service_anchor.get("state_region")
)
service_destination_name = safe_value(
    service_anchor.get("name") or selected_destination_name
)

if not service_area:
    service_area = service_destination_name

if service_area or service_region:
    st.info(
        f"Recommendation area: **{service_area or 'Not specified'}**"
        + (f" · {service_region}" if service_region else "")
        + ". Area association is town-level context, not verified attraction proximity."
    )
else:
    st.info(
        "Destination-based hotel and restaurant recommendations are available "
        "after selecting a destination and generating an itinerary."
    )

hotel_tab, restaurant_tab = st.tabs(["🏨 Hotels", "🍽️ Restaurants"])


def render_supporting_recommendations(kind, query, top_k=100):
    try:
        recommendations, scope_note = recommend_supporting(
            kind=kind,
            query=query,
            area=service_area,
            region=service_region,
            top_k=top_k,
        )
    except FileNotFoundError as error:
        st.error(str(error))
        return
    except Exception as error:
        st.error(f"Could not load {kind} recommendations: {error}")
        return

    real_items = [
        item for item in recommendations
        if item.get("record_type") == "directory_listed_real_business"
    ]
    demo_items = [
        item for item in recommendations
        if item.get("record_type") == "illustrative_placeholder"
    ]

    st.caption(
        f"Search scope: {scope_note} · "
        f"{len(real_items)} directory-listed lead(s) · "
        f"{len(demo_items)} synthetic demo profile(s) returned"
    )

    if real_items:
        st.markdown("### Directory-listed business leads")
        st.caption(
            "Directory listing ရှိကြောင်းသာ အတည်ပြုထားပြီး "
            "လက်ရှိဖွင့်လှစ်မှု၊ အခန်း/စားပွဲရရှိမှုနှင့် ဈေးနှုန်းကို မစစ်ဆေးရသေးပါ။"
        )
        for start in range(0, min(len(real_items), 6), 2):
            columns = st.columns(2)
            for column, item in zip(columns, real_items[start:start + 2]):
                with column:
                    with st.container(border=True):
                        st.markdown(f"**{item.get('name') or 'Unnamed business'}**")
                        st.caption(
                            f"{item.get('town_or_area') or 'Area not supplied'}"
                            + (f" · {item.get('state_region')}" if item.get("state_region") else "")
                        )
                        st.write(
                            f"**Price:** {item.get('price_range') or 'Not supplied'}"
                        )
                        if item.get("features"):
                            st.write(f"**Details:** {item['features']}")
                        if item.get("address_or_area"):
                            st.caption(f"📍 {item['address_or_area']}")
                        st.caption("DIRECTORY-LISTED · current operation not verified")
                        st.caption(
                            f"AI ranking score: {float(item.get('ranking_score') or 0):.3f} "
                            "(ranking score, not a probability or quality rating)"
                        )
                        if item.get("source_url"):
                            st.markdown(f"[View source directory]({item['source_url']})")
                        if item.get("notes"):
                            st.caption(item["notes"])
    else:
        st.warning(
            "ဒီဒေသအတွက် directory-listed business lead မတွေ့ပါ။ "
            "Synthetic demo profile များကို အောက်တွင် သီးခြားကြည့်နိုင်ပါတယ်။"
        )

    with st.expander(
        f"🧪 Show synthetic demo profiles ({len(demo_items)})",
        expanded=False,
    ):
        st.warning(
            "အောက်ပါအမည်၊ ဈေးနှုန်း၊ facilities/cuisine နှင့် rating များသည် "
            "AI model demonstration အတွက် ဖန်တီးထားခြင်းဖြစ်ပြီး တကယ့်လုပ်ငန်းများ မဟုတ်ပါ။"
        )
        for item in demo_items[:5]:
            with st.container(border=True):
                st.markdown(f"**{item.get('name') or 'Demo profile'}**")
                st.caption(
                    f"{item.get('town_or_area') or 'Area not supplied'} · "
                    f"{item.get('price_range') or 'Price not supplied'}"
                )
                if item.get("features"):
                    st.write(item["features"])
                st.caption(
                    f"SYNTHETIC DEMO — NOT A REAL BUSINESS · "
                    f"AI ranking score: {float(item.get('ranking_score') or 0):.3f}"
                )


with hotel_tab:
    with st.form("hotel_recommendation_form"):
        hotel_query = st.text_input(
            "Hotel preferences",
            value="affordable clean hotel breakfast Wi-Fi",
            placeholder="e.g. affordable hotel, garden, breakfast, pool",
            key="hotel_preference_query",
        )
        hotel_submitted = st.form_submit_button(
            "🔎 Recommend hotels",
            use_container_width=True,
        )
    if hotel_submitted:
        st.session_state["hotel_recommendation_query"] = hotel_query
        st.session_state["hotel_recommendation_results_requested"] = True
    if st.session_state.get("hotel_recommendation_results_requested"):
        render_supporting_recommendations(
            "hotel",
            st.session_state.get("hotel_recommendation_query", ""),
        )

with restaurant_tab:
    with st.form("restaurant_recommendation_form"):
        restaurant_query = st.text_input(
            "Food and restaurant preferences",
            value="Myanmar local food affordable vegetarian-friendly",
            placeholder="e.g. Myanmar food, Shan noodles, vegetarian, cafe",
            key="restaurant_preference_query",
        )
        restaurant_submitted = st.form_submit_button(
            "🔎 Recommend restaurants",
            use_container_width=True,
        )
    if restaurant_submitted:
        st.session_state["restaurant_recommendation_query"] = restaurant_query
        st.session_state["restaurant_recommendation_results_requested"] = True
    if st.session_state.get("restaurant_recommendation_results_requested"):
        render_supporting_recommendations(
            "restaurant",
            st.session_state.get("restaurant_recommendation_query", ""),
        )

