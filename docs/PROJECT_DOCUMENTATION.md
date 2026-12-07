# Smart Destination & Itinerary Recommender
## Project Documentation — Current Progress

**Repository:** [deathnotelol/SmartDestinationApp](https://github.com/deathnotelol/SmartDestinationApp)  
**Status:** Functional prototype / ongoing development

## 1. Project Overview

Smart Destination & Itinerary Recommender is a web application for discovering tourist destinations in Myanmar. It provides two main, currently independent features:

1. **AI Destination Recommendation** — recommends destinations similar to a selected or queried destination.
2. **AI Itinerary Planner** — creates regional, day-by-day trip alternatives based on a starting city, travel duration, filters, and an estimated budget.

The two features operate independently; itinerary generation does not currently consume the recommendation feature's output.

## 2. Project Objectives

- Make Myanmar tourist destinations easier to explore and discover.
- Apply machine-learning and text-similarity techniques to destination recommendation.
- Allow users to compare destinations using attributes such as category, region, budget, season, and rating.
- Generate illustrative multi-day travel plans with estimated expenses.
- Present recommendation and itinerary results through an accessible web interface.

## 3. Technology Stack

| Technology | Role |
|---|---|
| Python | Main application and data-processing language |
| Streamlit | Interactive web application |
| SQLite | Destination data storage |
| Pandas / NumPy | Dataset processing and numerical operations |
| Scikit-learn | TF-IDF and similarity calculations |
| PyTorch | Autoencoder model development |
| GitHub | Version control and source-code hosting |

## 4. Dataset and Database

The project uses an enriched Myanmar tourism dataset containing approximately 1,000 destination records. The dataset includes destination names, regions, categories, budget levels, descriptions, ratings, recommended visit durations, seasonal information, and geographic coordinates.

The data is imported into an SQLite database for application use. Geographic coordinates are also used by the itinerary planner for approximate distance and travel-time calculations.

Supporting documentation:
- [Dataset Audit](DATASET_AUDIT.md)
- [Geographic Audit](GEOGRAPHIC_AUDIT.md)
- [Model and Database Workflow](MODEL_DATABASE_WORKFLOW.md)

## 5. AI Destination Recommendation

The recommendation feature combines learned destination representations with text-based similarity.

### 5.1 Autoencoder

- Uses an unsupervised reconstruction-learning approach.
- Encodes destination feature data into a lower-dimensional latent representation.
- The current embedding representation has 128 dimensions.

### 5.2 TF-IDF and Cosine Similarity

- Converts destination text and descriptive information into numerical text features.
- Uses cosine similarity to estimate textual similarity between destinations.

### 5.3 Hybrid Ranking

The current hybrid weighting is:
- Autoencoder similarity: **80%**
- TF-IDF similarity: **20%**

Additional destination metadata, including category, region, budget, season, and rating, can influence ranking.

Implemented recommendation capabilities include destination lookup, similar-destination ranking, top-N results, similarity-score display, alias handling for selected destination names, and basic diversity handling to reduce repeated attraction families.

### 5.4 Evaluation Notes

Previous model evaluation runs reported:
- Embedding matrix size: **1,000 × 128**
- Category match rate: **92.32%**
- Region match rate: **84.60%**
- Best validation loss: **0.0003066**

These figures describe the recorded model/evaluation run. Category and region match rates are metadata-consistency indicators; they are **not** supervised user-preference accuracy or proof that every recommendation is relevant.

## 6. AI Itinerary Planner

The itinerary planner independently creates regional trip alternatives using user-selected inputs, including:

- Starting city
- Region
- Destination category
- Budget level
- Number of travel days
- Maximum total budget
- Number of trip alternatives

The planner can display:
- Regional trip alternatives
- Destination lists grouped by day
- Estimated visit and travel durations
- Approximate route distance
- Estimated intercity and local transport costs
- Entrance fees, accommodation, food, and other expenses
- Daily and total cost breakdowns
- Remaining budget or estimated budget shortfall
- Regional trip cost comparison chart

### 6.1 Geographic Estimation

Travel distance is estimated from destination coordinates using straight-line geographic distance and a road-distance multiplier. Estimated travel time and transport costs are derived from illustrative assumptions.

The current planner applies approximate daily feasibility limits, including:
- Up to 10 hours of combined estimated travel and visits
- Up to 6 hours of estimated travel per day
- Up to 250 km of estimated route distance per day

Return travel to the starting city is considered in the final day's plan.

**Important limitation:** These are planning estimates, not verified road directions or live transport information. The application is not currently connected to live traffic, bus, train, ferry, or flight schedules and fares. Actual travel times, availability, and prices may differ.

## 7. Current Testing Progress

### 7.1 Destination Recommendation

Test queries have included:
- Similar destinations to Inle Lake
- Similar destinations to Bagan

Testing has covered destination resolution, exclusion of the original query destination from results, duplicate-attraction reduction, result rendering, and similarity-score display. Ranking relevance still requires further evaluation and improvement.

### 7.2 Itinerary Planner

A sample test used:
- Starting city: Yangon
- Duration: 3 days
- Maximum budget: 500,000 MMK
- Alternatives: 3

Regional alternatives have been generated for Yangon Region, Bago Region, and Mon State. The interface displays trip summaries, daily schedules, expense breakdowns, and a regional cost comparison chart.

These are application test results based on illustrative estimates, not confirmed travel quotations.

## 8. Current Limitations and Future Work

The following areas remain suitable for improvement:

1. Improve semantic relevance and consistency of destination rankings.
2. Add and report recommendation metrics such as Precision@K, Recall@K, and NDCG@K using an appropriate evaluation dataset or relevance labels.
3. Continue checking geographic coordinates and destination metadata against reliable references.
4. Improve itinerary route ordering and the realism of estimated costs and travel durations.
5. Connect reliable transport or route data if suitable sources become available.
6. Expand functional testing and document test cases and results.
7. Complete final project documentation and prepare the demonstration.

## 9. Conclusion

The current project has a working foundation consisting of a Myanmar tourism dataset, an SQLite-backed data layer, a hybrid AI destination recommendation feature, and an independent itinerary-planning feature. Users can explore similar destinations and generate illustrative regional travel plans with day-by-day schedules and estimated costs.

The application is currently a functional prototype under development. Further work is focused on recommendation relevance, data quality, itinerary-estimation quality, evaluation, and final testing.


---

# မြန်မာဘာသာဖြင့် Project Documentation
## လက်ရှိပြီးစီးမှုအခြေအနေ

### ၁။ Project အကြောင်းအကျဉ်း

**Smart Destination & Itinerary Recommender** သည် မြန်မာနိုင်ငံအတွင်းရှိ ခရီးသွားနေရာများကို ရှာဖွေလေ့လာနိုင်ရန်၊ ဆင်တူသော ခရီးသွားနေရာများကို AI နည်းပညာဖြင့် အကြံပြုနိုင်ရန်နှင့် အသုံးပြုသူသတ်မှတ်ထားသော ရက်အရေအတွက်၊ စတင်မည့်မြို့နှင့် ခန့်မှန်းဘတ်ဂျက်အပေါ်မူတည်၍ ခရီးစဉ်အစီအစဉ်များ ဖန်တီးပေးနိုင်ရန် တည်ဆောက်ထားသော Web Application ဖြစ်သည်။

လက်ရှိတွင် အဓိက Feature နှစ်ခု ပါဝင်သည်။

1. **AI Destination Recommendation** — ရွေးချယ်ထားသော သို့မဟုတ် မေးမြန်းထားသော ခရီးသွားနေရာနှင့် ဆင်တူသည့် အခြားနေရာများကို အကြံပြုပေးသည်။
2. **AI Itinerary Planner** — စတင်မည့်မြို့၊ ခရီးသွားရက်၊ စစ်ထုတ်မှုများနှင့် ခန့်မှန်းဘတ်ဂျက်ကို အခြေခံ၍ ဒေသအလိုက် ခရီးစဉ်ရွေးချယ်စရာများနှင့် နေ့စဉ်အစီအစဉ်များ ဖန်တီးပေးသည်။

ဤ Feature နှစ်ခုသည် လက်ရှိတွင် သီးခြားစီ လုပ်ဆောင်နေပြီး Itinerary Planner သည် Recommendation Feature ၏ ရလဒ်များကို တိုက်ရိုက်အသုံးပြုခြင်း မရှိသေးပါ။

### ၂။ Project ၏ ရည်ရွယ်ချက်များ

- မြန်မာနိုင်ငံရှိ ခရီးသွားနေရာများကို အလွယ်တကူ ရှာဖွေလေ့လာနိုင်စေရန်။
- Machine Learning နှင့် Text Similarity နည်းလမ်းများကို အသုံးပြု၍ ဆင်တူသော ခရီးသွားနေရာများကို အကြံပြုရန်။
- Category၊ Region၊ Budget၊ Season နှင့် Rating ကဲ့သို့သော အချက်အလက်များကို နှိုင်းယှဉ်စဉ်းစားရန်။
- ခရီးသွားမည့်ရက်နှင့် ခန့်မှန်းဘတ်ဂျက်အလိုက် ရက်အလိုက် ခရီးစဉ်များ ဖန်တီးရန်။
- ခရီးစရိတ်ခန့်မှန်းချက်နှင့် နေ့စဉ်အစီအစဉ်များကို အသုံးပြုသူ နားလည်လွယ်အောင် ဖော်ပြရန်။

### ၃။ အသုံးပြုထားသော နည်းပညာများ

| နည်းပညာ | အသုံးပြုရသည့် ရည်ရွယ်ချက် |
|---|---|
| Python | အဓိက Programming Language |
| Streamlit | Web Application UI တည်ဆောက်ရန် |
| SQLite | ခရီးသွားနေရာအချက်အလက်များ သိမ်းဆည်းရန် |
| Pandas / NumPy | Dataset ပြုပြင်ခြင်းနှင့် တွက်ချက်ခြင်း |
| Scikit-learn | TF-IDF နှင့် Similarity တွက်ချက်ခြင်း |
| PyTorch | Autoencoder Model တည်ဆောက်လေ့ကျင့်ရန် |
| GitHub | Source Code သိမ်းဆည်းခြင်းနှင့် Version Control |

### ၄။ Dataset နှင့် Database

Project တွင် မြန်မာနိုင်ငံရှိ ခရီးသွားနေရာမှတ်တမ်း ၁,၀၀၀ ခန့် ပါဝင်သော Enriched Myanmar Tourism Dataset ကို အသုံးပြုထားသည်။

Dataset တွင် အဓိကအားဖြင့် အောက်ပါအချက်အလက်များ ပါဝင်သည်။

- ခရီးသွားနေရာအမည်
- ပြည်နယ် / တိုင်းဒေသကြီး
- ခရီးသွားနေရာအမျိုးအစား (Category)
- Budget Level
- ဖော်ပြချက် (Description)
- Rating
- သွားရောက်လည်ပတ်ရန် အကြံပြုထားသော ကြာချိန်
- သွားရောက်ရန် သင့်တော်သော ရာသီ
- Latitude နှင့် Longitude ကိုဩဒိနိတ်များ

Dataset ကို SQLite Database ထဲသို့ Import ပြုလုပ်ပြီး Application မှ အသုံးပြုသည်။ ကိုဩဒိနိတ်အချက်အလက်များကို Itinerary Planner ၏ ခန့်မှန်းခရီးအကွာအဝေးနှင့် ခရီးသွားချိန်တွက်ချက်ရာတွင်လည်း အသုံးပြုထားသည်။

အသေးစိတ်အချက်အလက်များကို [Dataset Audit](DATASET_AUDIT.md)၊ [Geographic Audit](GEOGRAPHIC_AUDIT.md) နှင့် [Model and Database Workflow](MODEL_DATABASE_WORKFLOW.md) တို့တွင် ကြည့်ရှုနိုင်သည်။

### ၅။ AI Destination Recommendation

ဤ Feature သည် အသုံးပြုသူ ရှာဖွေထားသော ခရီးသွားနေရာနှင့် ဆင်တူသည့် အခြားနေရာများကို အဆင့်သတ်မှတ်ပြီး အကြံပြုပေးသည်။ Autoencoder မှ ရရှိသော Feature Representation နှင့် TF-IDF မှ ရရှိသော Text Similarity ကို ပေါင်းစပ်အသုံးပြုထားသည်။

#### ၅.၁ Autoencoder

- Unsupervised Learning နည်းလမ်းကို အသုံးပြုထားသည်။
- Destination တစ်ခုချင်းစီ၏ Feature အချက်အလက်များကို Latent Representation အဖြစ် Encode လုပ်ပေးသည်။
- လက်ရှိ Embedding Representation တွင် Dimension 128 ခု ပါဝင်သည်။

#### ၅.၂ TF-IDF နှင့် Cosine Similarity

- Destination အမည်၊ ဖော်ပြချက်နှင့် သက်ဆိုင်ရာ Text အချက်အလက်များကို ကိန်းဂဏန်း Feature များအဖြစ် ပြောင်းလဲပေးသည်။
- Cosine Similarity ကို အသုံးပြု၍ Destination နှစ်ခုအကြား Text အခြေခံ ဆင်တူမှုကို တွက်ချက်သည်။

#### ၅.၃ Hybrid Ranking

လက်ရှိ Hybrid Recommendation တွင် အောက်ပါ Weight များကို အသုံးပြုထားသည်။

- Autoencoder Similarity — **၈၀%**
- TF-IDF Similarity — **၂၀%**

ထို့အပြင် Category၊ Region၊ Budget၊ Season နှင့် Rating ကဲ့သို့သော Metadata များကိုလည်း Ranking အပေါ် သက်ရောက်စေနိုင်သည်။

လက်ရှိ ထည့်သွင်းထားသော လုပ်ဆောင်ချက်များတွင် Destination ရှာဖွေခြင်း၊ ဆင်တူမှုအလိုက် အဆင့်သတ်မှတ်ခြင်း၊ Top-N ရလဒ်များ ပြသခြင်း၊ Similarity Score ဖော်ပြခြင်း၊ အချို့သော အမည်ကွဲများကို သိရှိခြင်းနှင့် ဆွဲဆောင်မှုတစ်ခုတည်း ထပ်ခါထပ်ခါ ပါဝင်မှုကို လျှော့ချခြင်းတို့ ပါဝင်သည်။

#### ၅.၄ Model Evaluation ရလဒ်များ

ယခင် Evaluation Run တွင် အောက်ပါရလဒ်များ ရရှိခဲ့သည်။

- Embedding Matrix အရွယ်အစား — **၁,၀၀၀ × ၁၂၈**
- Category Match Rate — **၉၂.၃၂%**
- Region Match Rate — **၈၄.၆၀%**
- အကောင်းဆုံး Validation Loss — **၀.၀၀၀၃၀၆၆**

ဤတန်ဖိုးများသည် မှတ်တမ်းတင်ထားသော Model Evaluation Run ၏ ရလဒ်များဖြစ်သည်။ Category နှင့် Region Match Rate များသည် Metadata တူညီမှုကို ဖော်ပြခြင်းဖြစ်ပြီး အသုံးပြုသူ၏ စိတ်ကြိုက်ရွေးချယ်မှုကို ခန့်မှန်းနိုင်သည့် Accuracy သို့မဟုတ် Recommendation အားလုံး သက်ဆိုင်မှုရှိကြောင်း သက်သေပြချက် မဟုတ်ပါ။

### ၆။ AI Itinerary Planner

ဤ Feature သည် Recommendation Feature နှင့် သီးခြားစီ လုပ်ဆောင်သည်။ အသုံးပြုသူ ရွေးချယ်ထားသော အချက်အလက်များကို အခြေခံ၍ ဒေသအလိုက် ခရီးစဉ်ရွေးချယ်စရာများနှင့် Day-by-Day Plan များ ဖန်တီးပေးသည်။

အသုံးပြုသူ သတ်မှတ်နိုင်သော အချက်အလက်များမှာ -

- စတင်မည့်မြို့ (Starting City)
- ဒေသ (Region)
- ခရီးသွားနေရာအမျိုးအစား (Category)
- Budget Level
- ခရီးသွားမည့်ရက်အရေအတွက်
- စုစုပေါင်း အများဆုံးအသုံးစရိတ်
- ခရီးစဉ်ရွေးချယ်စရာ အရေအတွက်

Planner မှ ဖော်ပြပေးနိုင်သော ရလဒ်များမှာ -

- ဒေသအလိုက် ခရီးစဉ်ရွေးချယ်စရာများ
- နေ့အလိုက် Destination များ
- ခန့်မှန်းသွားလာချိန်နှင့် လည်ပတ်ချိန်
- ခန့်မှန်းခရီးအကွာအဝေး
- ခရီးဝေးသွားလာရေးနှင့် ဒေသတွင်းသွားလာရေး ကုန်ကျစရိတ်
- ဝင်ကြေး၊ တည်းခိုခ၊ အစားအသောက်နှင့် အခြားအသုံးစရိတ်များ
- နေ့စဉ်နှင့် စုစုပေါင်း ကုန်ကျစရိတ်စာရင်း
- ကျန်ရှိသော Budget သို့မဟုတ် လိုအပ်နေသော Budget
- ဒေသအလိုက် ခရီးစရိတ် နှိုင်းယှဉ်ပြသသော Chart

#### ၆.၁ ခရီးအကွာအဝေးနှင့် အချိန် ခန့်မှန်းတွက်ချက်ခြင်း

Destination များ၏ Latitude နှင့် Longitude ကို အသုံးပြုပြီး တိုက်ရိုက်အကွာအဝေးကို တွက်ချက်သည်။ ထို့နောက် Road Distance Multiplier ဖြင့် ခန့်မှန်းလမ်းအကွာအဝေးကို ရယူကာ သတ်မှတ်ထားသော ပျမ်းမျှအမြန်နှုန်းနှင့် အခြားယူဆချက်များအပေါ်မူတည်၍ ခရီးသွားချိန်နှင့် ကုန်ကျစရိတ်ကို ခန့်မှန်းသည်။

လက်ရှိ Planner တွင် အသုံးပြုထားသော နေ့စဉ်ဖြစ်နိုင်ခြေ ကန့်သတ်ချက်များမှာ -

- ခရီးသွားချိန်နှင့် လည်ပတ်ချိန် စုစုပေါင်း ၁၀ နာရီအထိ
- ခန့်မှန်းခရီးသွားချိန် ၆ နာရီအထိ
- ခန့်မှန်းလမ်းအကွာအဝေး ၂၅၀ ကီလိုမီတာအထိ

နောက်ဆုံးနေ့တွင် စတင်ခဲ့သောမြို့သို့ ပြန်လည်ရောက်ရှိမည့် ခရီးကိုလည်း ထည့်သွင်းစဉ်းစားထားသည်။

**အရေးကြီးသော ကန့်သတ်ချက်:** ဤခရီးအကွာအဝေး၊ အချိန်နှင့် ကုန်ကျစရိတ်များသည် ခန့်မှန်းတန်ဖိုးများသာ ဖြစ်သည်။ Live Road Route၊ Traffic၊ Bus၊ Train၊ Ferry နှင့် Flight အချိန်ဇယားများ သို့မဟုတ် လက်ရှိယာဉ်စီးခများနှင့် ချိတ်ဆက်ထားခြင်း မရှိသေးပါ။ လက်တွေ့ခရီးသွားချိန်နှင့် ကုန်ကျစရိတ်များ ကွာခြားနိုင်သည်။

### ၇။ လက်ရှိ စမ်းသပ်ပြီးသော အပိုင်းများ

#### ၇.၁ Destination Recommendation

အောက်ပါ Query များဖြင့် စမ်းသပ်ထားသည်။

- Inle Lake နှင့် ဆင်တူသော နေရာများ ရှာဖွေခြင်း
- Bagan နှင့် ဆင်တူသော နေရာများ ရှာဖွေခြင်း

စမ်းသပ်မှုများတွင် Destination အမည်ရှာဖွေမှု၊ မူလရှာဖွေထားသော နေရာကို Recommendation Result ထဲမှ ဖယ်ရှားမှု၊ ထပ်နေသော ဆွဲဆောင်မှုများ လျှော့ချမှု၊ Result ပြသမှုနှင့် Similarity Score တို့ကို စစ်ဆေးထားသည်။ သို့သော် Ranking ၏ အဓိပ္ပာယ်ပိုင်းဆိုင်ရာ သက်ဆိုင်မှုကို ထပ်မံတိုးတက်အောင် လုပ်ဆောင်ရန် လိုအပ်နေသေးသည်။

#### ၇.၂ Itinerary Planner

အခြေခံစမ်းသပ်မှုတွင် အောက်ပါ Input များကို အသုံးပြုခဲ့သည်။

- Starting City — Yangon
- ခရီးသွားရက် — ၃ ရက်
- အများဆုံး Budget — ၅၀၀,၀၀၀ MMK
- Alternatives — ၃ ခု

စမ်းသပ်မှုတွင် Yangon Region၊ Bago Region နှင့် Mon State အတွက် ခရီးစဉ်ရွေးချယ်စရာများ ထုတ်ပေးနိုင်ခဲ့သည်။ UI တွင် Trip Summary၊ နေ့စဉ်အစီအစဉ်၊ ကုန်ကျစရိတ်ခွဲခြမ်းစိတ်ဖြာချက်နှင့် ဒေသအလိုက် ကုန်ကျစရိတ်နှိုင်းယှဉ် Chart တို့ကို ဖော်ပြနိုင်သည်။

ဤရလဒ်များသည် ခန့်မှန်းတွက်ချက်မှုများအပေါ် အခြေခံထားခြင်းဖြစ်ပြီး လက်တွေ့ခရီးသွားဝန်ဆောင်မှုများမှ အတည်ပြုထားသော ဈေးနှုန်းများ မဟုတ်ပါ။

### ၈။ လက်ရှိ ကန့်သတ်ချက်များနှင့် ဆက်လက်လုပ်ဆောင်ရန်များ

1. Recommendation ရလဒ်များ၏ အဓိပ္ပာယ်ပိုင်းဆိုင်ရာ သက်ဆိုင်မှုနှင့် Ranking Quality ကို ပိုမိုကောင်းမွန်အောင် ပြင်ဆင်ရန်။
2. သင့်လျော်သော Evaluation Dataset သို့မဟုတ် Relevance Labels များကို အသုံးပြုပြီး Precision@K၊ Recall@K နှင့် NDCG@K တို့ကို တွက်ချက်ဖော်ပြရန်။
3. Geographic Coordinates နှင့် Destination Metadata များကို ယုံကြည်စိတ်ချရသော ရင်းမြစ်များဖြင့် ဆက်လက်စစ်ဆေးရန်။
4. Itinerary Route Ordering၊ ခရီးသွားချိန်နှင့် ကုန်ကျစရိတ် ခန့်မှန်းမှုများကို ပိုမိုလက်တွေ့ကျအောင် ပြုပြင်ရန်။
5. သင့်လျော်သော ရင်းမြစ်များ ရရှိပါက လက်တွေ့သယ်ယူပို့ဆောင်ရေး သို့မဟုတ် Route Data များနှင့် ချိတ်ဆက်ရန်။
6. Functional Testing များ တိုးချဲ့ပြီး Test Cases နှင့် ရလဒ်များကို မှတ်တမ်းတင်ရန်။
7. နောက်ဆုံး Project Documentation နှင့် Demonstration ကို ပြီးစီးအောင် ဆောင်ရွက်ရန်။

### ၉။ နိဂုံးချုပ်

လက်ရှိ Smart Destination & Itinerary Recommender Project တွင် Myanmar Tourism Dataset၊ SQLite Database၊ Hybrid AI Destination Recommendation နှင့် သီးခြားလုပ်ဆောင်သော Itinerary Planner တို့၏ အခြေခံလုပ်ဆောင်ချက်များကို တည်ဆောက်ပြီးဖြစ်သည်။

အသုံးပြုသူသည် ဆင်တူသော ခရီးသွားနေရာများကို ရှာဖွေနိုင်သည့်အပြင် သတ်မှတ်ထားသော ခရီးသွားရက်နှင့် Budget အပေါ်မူတည်၍ ဒေသအလိုက် ခရီးစဉ်ရွေးချယ်စရာများ၊ နေ့စဉ်အစီအစဉ်များနှင့် ခန့်မှန်းကုန်ကျစရိတ်များကိုလည်း ကြည့်ရှုနိုင်သည်။

လက်ရှိအခြေအနေတွင် Project သည် ဆက်လက်တိုးတက်အောင် လုပ်ဆောင်နေသော Functional Prototype အဆင့်တွင် ရှိသည်။ Recommendation Quality၊ Data Quality၊ Itinerary ခန့်မှန်းတွက်ချက်မှု၊ Model Evaluation နှင့် နောက်ဆုံးစမ်းသပ်မှုများကို ဆက်လက်လုပ်ဆောင်ရန် ကျန်ရှိနေသည်။
