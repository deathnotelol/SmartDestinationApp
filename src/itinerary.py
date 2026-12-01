from typing import Dict, List, Any
import pandas as pd


def generate_itinerary(
    ranked_df: pd.DataFrame,
    days: int = 3,
    places_per_day: int = 2,
) -> Dict[str, Any]:
    """Ranked destinations ကို Day 1, Day 2, ... ခရီးစဉ်အဖြစ် ခွဲခြားသည်။"""
    days = max(1, int(days))
    places_per_day = max(1, int(places_per_day))

    day_plan: Dict[str, List[Dict[str, Any]]] = {}
    if ranked_df is None or ranked_df.empty:
        return {"days": day_plan, "total_places": 0, "estimated_total_mmk": 0}

    usable_df = ranked_df.head(days * places_per_day).reset_index(drop=True)
    total_cost = 0

    for d_idx in range(days):
        start = d_idx * places_per_day
        end = start + places_per_day
        chunk = usable_df.iloc[start:end]
        if chunk.empty:
            continue

        day_items: List[Dict[str, Any]] = []
        for _, row in chunk.iterrows():
            rec = row.to_dict()
            cost_val = int(pd.to_numeric(rec.get("est_cost_mmk", 0), errors="coerce") or 0)
            total_cost += cost_val
            day_items.append(rec)

        day_plan[f"Day {d_idx + 1}"] = day_items

    return {
        "days": day_plan,
        "total_places": len(usable_df),
        "estimated_total_mmk": total_cost,
    }