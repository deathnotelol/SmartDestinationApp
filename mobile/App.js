import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator, Alert, FlatList, Image, KeyboardAvoidingView, Platform,
  SafeAreaView, ScrollView, StatusBar, StyleSheet, Text, TextInput,
  TouchableOpacity, View
} from "react-native";
import * as SecureStore from "expo-secure-store";

const API = (process.env.EXPO_PUBLIC_API_BASE_URL || "https://app.moha.gov.mm").replace(/\/$/, "");
const C = {
  ink: "#163D2D", green: "#176044", green2: "#E8F2EA", mint: "#F3F7F1",
  paper: "#FFFFFF", muted: "#718176", line: "#E2EAE1", gold: "#C38A32",
  red: "#A43D3D", soft: "#F8FAF7", dark: "#254B39"
};
const money = value => Number(value || 0).toLocaleString() + " MMK";
const titleOf = p => p?.name || p?.destination_name || "Myanmar destination";
const areaOf = p => p?.town_or_area || p?.township || p?.region || p?.state_region || "Myanmar";
const descriptionOf = p => p?.description || p?.experience_profile || p?.recommendation_text || "Discover this destination in Myanmar.";
const coordinatesOf = place => {
  const lat = Number(place?.latitude ?? place?.lat ?? place?.coordinates?.latitude ?? place?.coordinates?.lat);
  const lon = Number(place?.longitude ?? place?.lon ?? place?.lng ?? place?.long ?? place?.coordinates?.longitude ?? place?.coordinates?.lng ?? place?.coordinates?.lon);
  return Number.isFinite(lat) && Number.isFinite(lon) && lat !== 0 && lon !== 0 && Math.abs(lat) <= 90 && Math.abs(lon) <= 180 ? { lat, lon } : null;
};
function mapTileFor({ lat, lon }, zoom = 12) {
  const scale = 2 ** zoom;
  const x = Math.floor((lon + 180) / 360 * scale);
  const rad = lat * Math.PI / 180;
  const y = Math.floor((1 - Math.asinh(Math.tan(rad)) / Math.PI) / 2 * scale);
  return `https://tile.openstreetmap.org/${zoom}/${x}/${y}.png`;
}

function imageSources(place) {
  const candidates = [place?.images, place?.image_path, place?.image_url];
  const raw = candidates.find(v => Array.isArray(v) ? v.length : typeof v === "string" && v.trim()) || "";
  let values = [];
  if (Array.isArray(raw)) values = raw;
  else if (typeof raw === "string") {
    try { const parsed = JSON.parse(raw); values = Array.isArray(parsed) ? parsed : raw.split(","); }
    catch { values = raw.split(","); }
  }
  return values.map(v => String(v || "").trim()).filter(Boolean).map(value => {
    if (value.startsWith("data/images/")) return API + "/media/images/" + value.slice(12).split("/").map(encodeURIComponent).join("/");
    if (value.startsWith("/")) return API + value;
    return value;
  }).sort((a,b) => {
    const rank = x => x.includes("/media/images/") || x.includes("raw.githubusercontent.com") ? 0 : x.includes("wikimedia") ? 2 : 1;
    return rank(a)-rank(b);
  });
}
async function api(path, body, token) {
  const response = await fetch(API + path, {
    method: body ? "POST" : "GET",
    headers: { ...(body ? { "Content-Type": "application/json" } : {}), ...(token ? { "X-Admin-Token": token } : {}) },
    body: body ? JSON.stringify(body) : undefined
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "API request failed (" + response.status + ")");
  return data;
}
function Action({ label, onPress, secondary=false, disabled=false, compact=false }) {
  return <TouchableOpacity activeOpacity={.82} disabled={disabled} onPress={onPress} style={[s.action, secondary && s.actionSecondary, compact && s.actionCompact, disabled && {opacity:.5}]}>
    <Text style={[s.actionText, secondary && s.actionSecondaryText, compact && s.actionCompactText]}>{label}</Text>
  </TouchableOpacity>;
}
function Input({ label, value, onChangeText, placeholder, keyboardType, multiline=false, secureTextEntry=false }) {
  return <View style={s.field}><Text style={s.fieldLabel}>{label}</Text><TextInput value={String(value ?? "")} onChangeText={onChangeText} placeholder={placeholder} placeholderTextColor="#9AA69D" keyboardType={keyboardType} multiline={multiline} secureTextEntry={secureTextEntry} autoCapitalize={secureTextEntry ? "none" : "sentences"} style={[s.input, multiline && s.textarea]} /></View>;
}
function Chips({ values, value, onChange }) {
  return <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.chips}>{values.map(item => <TouchableOpacity key={String(item.value ?? item)} onPress={() => onChange(item.value ?? item)} style={[s.chip, value === (item.value ?? item) && s.chipActive]}><Text style={[s.chipText, value === (item.value ?? item) && s.chipTextActive]}>{item.label ?? item}</Text></TouchableOpacity>)}</ScrollView>;
}
function Photo({ place, style, resizeMode="cover" }) {
  const sources = useMemo(() => imageSources(place), [place]);
  const [index, setIndex] = useState(0);
  useEffect(() => setIndex(0), [sources.join("|")]);
  if (!sources.length || index >= sources.length) return <View style={[s.photoFallback, style]}><Text style={s.photoFallbackIcon}>⌖</Text><Text style={s.photoFallbackText}>Myanmar discovery</Text></View>;
  return <Image source={{uri:sources[index]}} style={style} resizeMode={resizeMode} onError={() => setIndex(v => v + 1)} />;
}
function SectionTitle({ eyebrow, title, right }) {
  return <View style={s.sectionTitle}><View>{eyebrow ? <Text style={s.eyebrow}>{eyebrow}</Text> : null}<Text style={s.sectionHeading}>{title}</Text></View>{right}</View>;
}
function PlaceCard({ place, onPress, onSave, saved=false, compact=false }) {
  return <TouchableOpacity activeOpacity={.9} onPress={onPress} style={[s.placeCard, compact && s.placeCardCompact]}>
    <Photo place={place} style={compact ? s.compactPhoto : s.placePhoto}/>
    <View style={s.placeInfo}><Text style={s.placeArea}>⌖  {areaOf(place)}{place.category ? "  ·  " + place.category : ""}</Text><Text style={s.placeName} numberOfLines={2}>{titleOf(place)}</Text><Text style={s.placeDesc} numberOfLines={compact ? 2 : 3}>{descriptionOf(place)}</Text>
      <View style={s.placeBottom}><Text style={s.linkText}>Explore details  ›</Text>{onSave ? <TouchableOpacity onPress={onSave} style={[s.savePill, saved && s.savePillActive]}><Text style={[s.savePillText, saved && s.savePillTextActive]}>{saved ? "♥ Saved" : "♡ Save"}</Text></TouchableOpacity> : null}</View>
    </View>
  </TouchableOpacity>;
}
function PlaceDetail({ place, onClose, onSave, saved }) {
  if (!place) return null;
  const coordinates = coordinatesOf(place);
  return <View style={s.modalBackdrop}>
    <View style={s.detailSheet}>
      <TouchableOpacity onPress={onClose} style={s.closeButton} accessibilityLabel="Close destination details"><Text style={s.closeButtonText}>×</Text></TouchableOpacity>
      <ScrollView style={s.detailScroll} contentContainerStyle={s.detailScrollContent} showsVerticalScrollIndicator={false}>
        <Photo place={place} style={s.detailPhoto}/>
        <View style={s.detailContent}>
          <Text style={s.placeArea}>⌖  {areaOf(place)}</Text><Text style={s.detailTitle}>{titleOf(place)}</Text><Text style={s.detailDescription}>{descriptionOf(place)}</Text>
          {place.category ? <Text style={s.detailMeta}>Category · {place.category}</Text> : null}
          {place.recommended_duration ? <Text style={s.detailMeta}>Suggested visit · {place.recommended_duration}</Text> : null}
          {place.budget_level || place.budget ? <Text style={s.detailMeta}>Budget · {place.budget_level || place.budget}</Text> : null}
          {coordinates ? <View style={s.detailMapWrap}>
            <Text style={s.detailMapTitle}>Location on map</Text>
            <View style={s.detailMap}>
              <Image source={{ uri: mapTileFor(coordinates) }} style={s.detailMapTile} resizeMode="cover"/>
              <View style={s.detailMapPin}><Text style={s.detailMapPinText}>●</Text></View>
            </View>
            <Text style={s.detailMapCaption}>OpenStreetMap · {coordinates.lat.toFixed(4)}, {coordinates.lon.toFixed(4)}</Text>
          </View> : <Text style={s.detailMeta}>Map location is not available for this destination yet.</Text>}
        </View>
      </ScrollView>
      <View style={s.detailActions}>
        <View style={s.detailSaveAction}><Action label={saved ? "♥ Saved" : "♡ Save destination"} onPress={onSave} secondary/></View>
        <View style={s.detailCloseAction}><Action label="Close" onPress={onClose}/></View>
      </View>
    </View>
  </View>;
}
export default function App() {
  const [tab,setTab] = useState("Explore");
  const [token,setToken] = useState("");
  const [user,setUser] = useState(null);
  const [places,setPlaces] = useState([]);
  const [saved,setSaved] = useState([]);
  const [query,setQuery] = useState("");
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  const [notice,setNotice] = useState("");
  const [detail,setDetail] = useState(null);
  const [authMode,setAuthMode] = useState("login");
  const [username,setUsername] = useState("");
  const [password,setPassword] = useState("");
  const [chatInput,setChatInput] = useState("");
  const [messages,setMessages] = useState([{role:"assistant",text:"မင်္ဂလာပါ။ မြန်မာနိုင်ငံအတွင်း ဘယ်နေရာကို သွားချင်ပါသလဲ။ သွားမည့်ရက်၊ စိတ်ဝင်စားမှုနဲ့ ဘတ်ဂျက်ကို ပြောပြနိုင်ပါတယ်။"}]);
  const [chatPlaces,setChatPlaces] = useState([]);
  const [origin,setOrigin] = useState("Yangon");
  const [destination,setDestination] = useState("Bagan");
  const [returnDestination,setReturnDestination] = useState("Yangon");
  const [days,setDays] = useState("3");
  const [placesPerDay,setPlacesPerDay] = useState("2");
  const [travelers,setTravelers] = useState("1");
  const [region,setRegion] = useState("All");
  const [category,setCategory] = useState("All");
  const [budget,setBudget] = useState("All");
  const [season,setSeason] = useState("All");
  const [interests,setInterests] = useState("");
  const [maxBudget,setMaxBudget] = useState("0");
  const [plan,setPlan] = useState(null);
  const [supporting,setSupporting] = useState(null);
  const [supportingBusy,setSupportingBusy] = useState(false);

  const loadPlaces = useCallback(async () => {
    try { const data = await api("/api/destinations?limit=30",null,token); setPlaces(data.results || []); setError(""); }
    catch(e) { setError(e.message); }
  }, [token]);
  const loadSaved = useCallback(async currentToken => {
    if (!currentToken) { setSaved([]); return; }
    try { const data = await api("/api/personalization/saved",null,currentToken); setSaved(data.results || []); }
    catch(e) { if (e.message.includes("401") || e.message.includes("403")) setSaved([]); }
  }, []);
  useEffect(() => {
    let active = true;
    (async () => {
      const stored = await SecureStore.getItemAsync("sd_auth_token");
      if (stored && active) {
        try { const me = await api("/api/auth/me",null,stored); if (active) { setToken(stored); setUser(me.user); await loadSaved(stored); } }
        catch { await SecureStore.deleteItemAsync("sd_auth_token"); }
      }
      if (active) await loadPlaces();
    })();
    return () => { active = false; };
  }, []);
  useEffect(() => { if (tab === "Explore") loadPlaces(); if (tab === "Saved") loadSaved(token); }, [tab,token,loadPlaces,loadSaved]);

  async function searchPlaces() {
    if (!query.trim() || busy) return;
    setBusy(true); setError("");
    try { const data = await api("/api/recommendations",{query:query.trim(),limit:20},token); setPlaces(data.results || []); if (!(data.results||[]).length) setNotice("ကိုက်ညီသော နေရာ မတွေ့ပါ။"); }
    catch(e) { setError(e.message); } finally { setBusy(false); }
  }
  async function toggleSave(place) {
    if (!token) { setNotice("Save လုပ်ရန် Account သို့ Login ဝင်ပါ။"); setTab("Account"); return; }
    const id = Number(place.destination_id || place.source_destination_id || place.id);
    if (!Number.isFinite(id) || id <= 0) { setError("ဒီ Destination ကို Save မလုပ်နိုင်သေးပါ။"); return; }
    try {
      const result = await api("/api/personalization/event",{destination_id:id,event_type:"save"},token);
      const active = Boolean(result.active);
      setSaved(current => active ? (current.some(x => String(x.id) === String(id)) ? current : [place,...current]) : current.filter(x => String(x.id) !== String(id)));
      setNotice(active ? "Saved destinations ထဲသို့ ထည့်ပြီးပါပြီ။" : "Saved list မှ ဖယ်ရှားပြီးပါပြီ။");
    } catch(e) { setError(e.message); }
  }
  async function auth() {
    if (!username.trim() || !password) { setError("Username နဲ့ Password ဖြည့်ပါ။"); return; }
    setBusy(true); setError("");
    try {
      const data = await api(authMode === "login" ? "/api/auth/login" : "/api/auth/register",{username:username.trim(),password});
      await SecureStore.setItemAsync("sd_auth_token",data.token);
      setToken(data.token); setUser(data.user); setPassword(""); await loadSaved(data.token); setNotice("အကောင့်ဝင်ရောက်ပြီးပါပြီ။");
    } catch(e) { setError(e.message); } finally { setBusy(false); }
  }
  async function logout() {
    await SecureStore.deleteItemAsync("sd_auth_token"); setToken(""); setUser(null); setSaved([]); setNotice("အကောင့်မှ ထွက်ပြီးပါပြီ။");
  }
  async function sendChat(text=chatInput) {
    const question = text.trim(); if (!question || busy) return;
    setMessages(current => [...current,{role:"user",text:question}]); setChatInput(""); setBusy(true); setError("");
    try {
      const [chat,recommendations] = await Promise.all([
        api("/api/chat",{question}), api("/api/recommendations",{query:question,limit:8},token)
      ]);
      setMessages(current => [...current,{role:"assistant",text:chat.answer || "အကြံပြုချက်တွေကို ပြင်ဆင်ပေးထားပါတယ်။"}]);
      setChatPlaces(recommendations.results || []);
    } catch(e) { setMessages(current => [...current,{role:"assistant",text:e.message}]); }
    finally { setBusy(false); }
  }
  async function buildPlan() {
    if (!destination.trim() || !origin.trim() || busy) return;
    setBusy(true); setError(""); setNotice(""); setPlan(null); setSupporting(null);
    try {
      const result = await api("/api/itinerary",{
        query:destination.trim(), origin:origin.trim(), return_destination:returnDestination.trim() || origin.trim(),
        days:Number(days), places_per_day:Number(placesPerDay), travelers:Number(travelers),
        region, category, budget, season, interests:interests.split(",").map(x=>x.trim()).filter(Boolean),
        via_stop_ids:[], include_saved:false, max_total_budget_mmk:Number(maxBudget || 0)
      },token);
      setPlan(result);
      if (!result.feasible) setError(result.message || "ရွေးချယ်ထားသော အချက်အလက်များအတွက် ခရီးစဉ် မရရှိပါ။");
    } catch(e) { setError(e.message); } finally { setBusy(false); }
  }
  async function loadSupporting() {
    if (!plan?.feasible || supportingBusy) return;
    const stops = Object.values(plan.days || {}).flat().filter(Boolean);
    const anchor = stops.find(x=>!x.is_route_stopover) || stops[0] || {};
    setSupportingBusy(true);
    try { const data = await api("/api/supporting-recommendations",{area:anchor.town_or_area||anchor.township||destination,region:anchor.state_region||anchor.region||"",top_k:5}); setSupporting(data); }
    catch(e) { setError(e.message); } finally { setSupportingBusy(false); }
  }
  const savedIds = useMemo(() => new Set(saved.map(x=>String(x.id || x.destination_id))),[saved]);
  function renderPlace({item}) {
    const id = String(item.id || item.destination_id || item.source_destination_id);
    return <PlaceCard place={item} onPress={()=>setDetail(item)} saved={savedIds.has(id)} onSave={()=>toggleSave(item)}/>;
  }
  const allDays = Object.entries(plan?.days || {});
  const totalPlaces = allDays.reduce((n,[,items])=>n+(items||[]).length,0);
  const estimatedTotal = plan?.estimated_total_mmk || plan?.cost_breakdown?.total_mmk || 0;

  return <SafeAreaView style={s.safe}>
    <StatusBar barStyle="dark-content" backgroundColor={C.mint}/>
    <View style={s.topbar}><View><Text style={s.brand}>◉ SmartDestination</Text><Text style={s.brandCaption}>DISCOVER MYANMAR · AI TRAVEL</Text></View><View style={s.avatar}><Text style={s.avatarText}>{user?.username?.[0]?.toUpperCase() || "旅"}</Text></View></View>
    <View style={s.tabBar}>{["Explore","AI Assistant","AI Plan","Saved","Account"].map((name,i)=><TouchableOpacity key={name} onPress={()=>{setTab(name);setError("");setNotice("");}} style={[s.tab,tab===name&&s.tabActive]}><Text style={[s.tabGlyph,tab===name&&s.tabGlyphActive]}>{["⌕","✦","▤","♡","●"][i]}</Text><Text style={[s.tabText,tab===name&&s.tabTextActive]}>{name}</Text></TouchableOpacity>)}</View>
    <KeyboardAvoidingView style={{flex:1}} behavior="padding" keyboardVerticalOffset={Platform.OS==="ios"?8:0}>
      {tab==="Explore" && <ScrollView contentContainerStyle={s.page} keyboardShouldPersistTaps="handled">
        <View style={s.hero}><Text style={s.heroEyebrow}>YOUR NEXT JOURNEY STARTS HERE</Text><Text style={s.heroTitle}>Find your kind of{"\n"}Myanmar.</Text><Text style={s.heroCopy}>မြန်မာနိုင်ငံရဲ့ အလှပဆုံးနေရာတွေကို ရှာဖွေလိုက်ပါ။</Text><View style={s.searchBox}><TextInput value={query} onChangeText={setQuery} onSubmitEditing={searchPlaces} placeholder="နေရာ၊ မြို့၊ စိတ်ဝင်စားမှု ရှာရန်…" placeholderTextColor="#9AA69D" style={s.searchInput}/><TouchableOpacity onPress={searchPlaces} style={s.searchButton}><Text style={s.searchButtonText}>⌕</Text></TouchableOpacity></View></View>
        <View style={s.quickRow}><TouchableOpacity onPress={()=>setTab("AI Assistant")} style={s.quickCard}><Text style={s.quickIcon}>✦</Text><Text style={s.quickTitle}>AI Assistant</Text><Text style={s.quickCopy}>Ask & discover</Text></TouchableOpacity><TouchableOpacity onPress={()=>setTab("AI Plan")} style={s.quickCard}><Text style={s.quickIcon}>▤</Text><Text style={s.quickTitle}>AI Plan</Text><Text style={s.quickCopy}>Build your journey</Text></TouchableOpacity></View>
        <SectionTitle eyebrow="CURATED FOR YOU" title="Explore destinations" right={<TouchableOpacity onPress={loadPlaces}><Text style={s.linkText}>Refresh ↻</Text></TouchableOpacity>}/>
        {busy ? <ActivityIndicator color={C.green} style={{margin:24}}/> : <FlatList data={places} renderItem={renderPlace} keyExtractor={(item,i)=>String(item.id||item.destination_id||i)} scrollEnabled={false} contentContainerStyle={{paddingBottom:16}} ListEmptyComponent={<Text style={s.emptyText}>Destination များ မရရှိသေးပါ။</Text>}/>}
      </ScrollView>}
      {tab==="AI Assistant" && <View style={s.flex}>
        <View style={s.assistantHeader}><View style={s.aiBadge}><Text style={s.aiBadgeText}>✦</Text></View><View style={{flex:1}}><Text style={s.assistantTitle}>AI Travel Assistant</Text><Text style={s.assistantSub}>မြန်မာခရီးစဉ်အတွက် မေးမြန်းနိုင်ပါတယ်</Text></View><View style={s.onlineDot}/></View>
        <ScrollView style={s.chatScroll} contentContainerStyle={s.chatContent} keyboardShouldPersistTaps="handled">
          {messages.map((m,i)=><View key={i} style={[s.messageRow,m.role==="user"&&s.messageRowUser]}><View style={[s.messageBubble,m.role==="user"?s.userBubble:s.botBubble]}><Text style={[s.messageText,m.role==="user"&&s.userMessageText]}>{m.text}</Text></View></View>)}
          {busy&&<View style={s.messageRow}><View style={s.botBubble}><ActivityIndicator color={C.green}/></View></View>}
          {chatPlaces.length>0&&<><Text style={s.suggestionHeading}>Recommended destinations</Text>{chatPlaces.map((place,i)=><PlaceCard key={String(place.id||i)} place={place} compact onPress={()=>setDetail(place)} saved={savedIds.has(String(place.id))} onSave={()=>toggleSave(place)}/>)}</>}
        </ScrollView>
        <View style={s.promptRow}>{["ပုဂံ ၃ ရက်","သဘာဝအလှ","မိသားစုခရီး"].map(x=><TouchableOpacity key={x} onPress={()=>sendChat(x)} style={s.promptChip}><Text style={s.promptText}>{x}</Text></TouchableOpacity>)}</View>
        <View style={s.chatComposer}><TextInput value={chatInput} onChangeText={setChatInput} onSubmitEditing={()=>sendChat()} placeholder="မေးချင်တာ ရိုက်ထည့်ပါ…" placeholderTextColor="#9AA69D" style={s.chatInput}/><TouchableOpacity onPress={()=>sendChat()} disabled={busy||!chatInput.trim()} style={[s.sendButton,(busy||!chatInput.trim())&&{opacity:.45}]}><Text style={s.sendButtonText}>➤</Text></TouchableOpacity></View>
      </View>}
      {tab==="AI Plan" && <ScrollView contentContainerStyle={s.page} keyboardShouldPersistTaps="handled">
        <View style={s.planHero}><Text style={s.heroEyebrow}>SMART TRIP BUILDER</Text><Text style={s.heroTitle}>Make every{"\n"}travel day count.</Text><Text style={s.heroCopy}>သွားမယ့်နေရာ၊ ရက်အရေအတွက်နဲ့ ဘတ်ဂျက်ကို ရွေးပြီး AI နဲ့ ခရီးစဉ်တည်ဆောက်ပါ။</Text></View>
        <View style={s.formCard}><SectionTitle eyebrow="01 · TRIP DETAILS" title="Your journey"/>
          <Input label="Where would you like to go?" value={destination} onChangeText={setDestination} placeholder="ဥပမာ ပုဂံ / Bagan"/>
          <Input label="Starting city / township" value={origin} onChangeText={setOrigin} placeholder="Yangon"/>
          <Input label="Return destination" value={returnDestination} onChangeText={setReturnDestination} placeholder="Yangon"/>
          <Text style={s.fieldLabel}>Destination region</Text><Chips values={["All","Shan State","Mandalay Region","Yangon Region","Sagaing Region","Mon State","Bago Region"]} value={region} onChange={setRegion}/>
          <View style={s.twoFields}><View style={s.fieldFlex}><Text style={s.fieldLabel}>Duration</Text><Chips values={["1","2","3","4","5","7","10","14"].map(x=>({value:x,label:x+" days"}))} value={days} onChange={setDays}/></View><View style={s.fieldFlex}><Text style={s.fieldLabel}>Places / day</Text><Chips values={["1","2","3","4","5"]} value={placesPerDay} onChange={setPlacesPerDay}/></View></View>
          <Text style={s.fieldLabel}>Category</Text><Chips values={["All","Nature","Religious","Culture","History","Beach","Adventure","Food and drink"]} value={category} onChange={setCategory}/>
          <Text style={s.fieldLabel}>Budget level</Text><Chips values={["All","Low","Medium","High"]} value={budget} onChange={setBudget}/>
          <Text style={s.fieldLabel}>Travel season</Text><Chips values={[{value:"All",label:"All seasons"},{value:"winter",label:"Winter"},{value:"summer",label:"Summer"},{value:"rainy",label:"Rainy"}]} value={season} onChange={setSeason}/>
          <Input label="Travellers" value={travelers} onChangeText={setTravelers} keyboardType="number-pad"/>
          <Input label="Travel interests" value={interests} onChangeText={setInterests} placeholder="temple, nature, hiking, photography"/>
          <Input label="Maximum total budget (MMK)" value={maxBudget} onChangeText={setMaxBudget} keyboardType="numeric" placeholder="0 = no budget cap"/>
          <Action label={busy ? "Building your route…" : "✦  Generate my itinerary"} onPress={buildPlan} disabled={busy}/>
          {busy&&<ActivityIndicator color={C.green} style={{margin:12}}/>}
        </View>
        {plan&&<View style={s.resultsWrap}>
          <View style={s.costHero}><Text style={s.heroEyebrow}>ESTIMATED TRIP COST</Text><Text style={s.costTotal}>{money(estimatedTotal)}</Text><Text style={s.costMeta}>{totalPlaces} places · {plan.actual_days||allDays.length||days} days · {plan.travelers||travelers} traveller(s)</Text><Text style={s.costRoute}>{plan.origin||origin}  →  {plan.return_destination||returnDestination}</Text></View>
          <SectionTitle eyebrow="02 · YOUR ROUTE" title="Day-by-day itinerary"/>
          {allDays.map(([day,items],idx)=>{
            const db=plan.daily_breakdown?.[day]||{};
            const isTransfer=!(items||[]).length;
            return <View key={day} style={s.dayCard}><View style={s.dayHeader}><View><Text style={s.dayNumber}>DAY {idx+1}</Text><Text style={s.dayTitle}>{day}</Text></View><View style={s.dayTime}><Text style={s.dayTimeText}>◷ {db.total_time_hours||"—"} hrs</Text></View></View>
              <Text style={s.dayMeta}>{db.route_distance_km!=null?db.route_distance_km+" km ခန့် · ":""}{db.overnight_stop?"ညအိပ်ရန် "+db.overnight_stop:""}</Text>
              {isTransfer?<View style={s.transferCard}><Text style={s.transferIcon}>⇢</Text><View style={{flex:1}}><Text style={s.placeName}>Travel / transfer day</Text><Text style={s.placeDesc}>{idx===allDays.length-1?"Return journey to "+(plan.return_destination||returnDestination):"Travel from "+(plan.origin||origin)+" to "+destination}</Text><Text style={s.dayMeta}>{money(db.transport_mmk)}</Text></View></View>:(items||[]).map((place,i)=><TouchableOpacity key={String(place.id||i)} style={s.itineraryPlace} onPress={()=>setDetail(place)}><Photo place={place} style={s.itineraryPhoto}/><View style={s.itineraryInfo}><Text style={s.placeArea}>{place.is_route_stopover?"ROUTE STOPOVER":"VISIT "+(i+1)} · {areaOf(place)}</Text><Text style={s.placeName}>{titleOf(place)}</Text><Text numberOfLines={2} style={s.placeDesc}>{descriptionOf(place)}</Text><Text style={s.dayMeta}>{place.estimated_visit_duration_hours||"—"} hrs visit {place.estimated_leg_road_distance_km!=null?" · "+place.estimated_leg_road_distance_km+" km":""}</Text></View><Text style={s.chevron}>›</Text></TouchableOpacity>)}
              <View style={s.dayCost}><Text style={s.dayMeta}>Daily estimated cost</Text><Text style={s.dayCostValue}>{money(db.total_mmk)}</Text></View>
            </View>;
          })}
          <SectionTitle eyebrow="03 · COST DETAILS" title="Estimated cost breakdown"/>
          <View style={s.breakdownCard}>{[["Transport",plan.cost_breakdown?.transport_mmk],["Accommodation",plan.cost_breakdown?.accommodation_mmk],["Food",plan.cost_breakdown?.food_mmk],["Entrance fees",plan.cost_breakdown?.entrance_mmk],["Local transport",plan.cost_breakdown?.local_transport_mmk],["Other",plan.cost_breakdown?.other_mmk]].map(([label,value])=><View key={label} style={s.breakdownRow}><Text style={s.breakdownLabel}>{label}</Text><Text style={s.breakdownValue}>{money(value)}</Text></View>)}</View>
          <View style={s.supportCard}><SectionTitle eyebrow="04 · AROUND YOUR STOPS" title="Hotels & restaurants"/><Text style={s.placeDesc}>ခရီးစဉ်အနီးအနားရှိ source-listed လုပ်ငန်းများကို ရှာဖွေပါ။</Text><Action label={supportingBusy?"Searching…":"Find hotels & restaurants"} onPress={loadSupporting} secondary disabled={supportingBusy}/>{supporting&&["hotels","restaurants"].map(key=><View key={key}><Text style={s.supportTitle}>{key==="hotels"?"Hotels":"Restaurants"}</Text>{(supporting[key]?.directory_listed||[]).map(item=><View key={item.id} style={s.supportItem}><Text style={s.placeName}>{item.name}</Text><Text style={s.placeDesc}>{item.town_or_area} · {item.price_range||"Price not supplied"}</Text>{item.phone?<Text style={s.dayMeta}>Phone: {item.phone}</Text>:null}</View>)}</View>)}</View>
          <Text style={s.disclaimer}>ခရီးအကွာအဝေး၊ အချိန်နှင့် ကုန်ကျစရိတ်များသည် ခန့်မှန်းချက်များဖြစ်သည်။ ခရီးမထွက်မီ လက်ရှိအခြေအနေကို ထပ်မံစစ်ဆေးပါ။</Text>
        </View>}
      </ScrollView>}
      {tab==="Saved" && <ScrollView contentContainerStyle={s.page}><SectionTitle eyebrow="YOUR COLLECTION" title="Saved destinations"/>{!user?<View style={s.emptyCard}><Text style={s.emptyTitle}>Sign in to see your saved places</Text><Action label="Go to Account" onPress={()=>setTab("Account")}/></View>:saved.length?<FlatList data={saved} renderItem={renderPlace} keyExtractor={(item,i)=>String(item.id||i)} scrollEnabled={false}/>:<View style={s.emptyCard}><Text style={s.emptyTitle}>No saved destinations yet</Text><Text style={s.placeDesc}>Explore နေရာတွေထဲက ♡ Save ကိုနှိပ်ပြီး ဒီမှာသိမ်းထားနိုင်ပါတယ်။</Text><Action label="Explore destinations" onPress={()=>setTab("Explore")} secondary/></View>}</ScrollView>}
      {tab==="Account" && <ScrollView contentContainerStyle={s.page}><View style={s.accountHero}><View style={s.accountAvatar}><Text style={s.accountAvatarText}>{user?.username?.[0]?.toUpperCase()||"旅"}</Text></View><Text style={s.accountTitle}>{user ? user.username : "Your travel account"}</Text><Text style={s.accountSub}>{user ? "SmartDestination member" : "Sign in to save destinations and preferences"}</Text></View><View style={s.formCard}>{user?<><Text style={s.sectionHeading}>Account settings</Text><Text style={s.placeDesc}>Login ဝင်ထားပါသည်။ Saved destinations နှင့် ခရီးသွားမှတ်တမ်းများကို သင့်အကောင့်တွင် သိမ်းဆည်းနိုင်ပါတယ်။</Text><Action label="Sign out" onPress={logout} secondary/></>:<><SectionTitle eyebrow="WELCOME BACK" title={authMode==="login"?"Sign in":"Create account"}/><View style={s.twoFields}><Action label="Login" onPress={()=>setAuthMode("login")} secondary={authMode!=="login"}/><Action label="Register" onPress={()=>setAuthMode("register")} secondary={authMode!=="register"}/></View><Input label="Username" value={username} onChangeText={setUsername} placeholder="Username"/><Input label="Password" value={password} onChangeText={setPassword} placeholder="At least 8 characters" secureTextEntry/><Action label={busy?"Please wait…":authMode==="login"?"Sign in":"Create account"} onPress={auth} disabled={busy}/></>}</View></ScrollView>}
    </KeyboardAvoidingView>
    {!!error&&<TouchableOpacity onPress={()=>setError("")} style={s.errorBanner}><Text style={s.errorText}>{error}  ×</Text></TouchableOpacity>}
    {!!notice&&<TouchableOpacity onPress={()=>setNotice("")} style={s.noticeBanner}><Text style={s.noticeText}>{notice}  ×</Text></TouchableOpacity>}
    <View style={s.footer}><Text style={s.footerText}>SMARTDESTINATION  ·  EXPLORE MYANMAR</Text></View>
    <PlaceDetail place={detail} onClose={()=>setDetail(null)} saved={detail?savedIds.has(String(detail.id||detail.destination_id)):false} onSave={()=>detail&&toggleSave(detail)}/>
  </SafeAreaView>;
}

const s=StyleSheet.create({
  safe:{flex:1,backgroundColor:C.mint},flex:{flex:1},topbar:{paddingHorizontal:18,paddingTop:9,paddingBottom:12,flexDirection:"row",alignItems:"center",justifyContent:"space-between"},
  brand:{fontSize:19,fontWeight:"900",color:C.ink,letterSpacing:-.5},brandCaption:{fontSize:9,fontWeight:"800",letterSpacing:1.2,color:C.muted,marginTop:3},
  avatar:{width:34,height:34,borderRadius:17,backgroundColor:C.green2,alignItems:"center",justifyContent:"center"},avatarText:{fontWeight:"900",color:C.green},
  tabBar:{flexDirection:"row",marginHorizontal:10,marginBottom:8,padding:4,borderRadius:15,backgroundColor:"#E7EEE7"},
  tab:{flex:1,minWidth:0,paddingVertical:8,alignItems:"center",justifyContent:"center",borderRadius:11},tabActive:{backgroundColor:C.green},
  tabGlyph:{fontSize:15,color:"#66796C",fontWeight:"800"},tabGlyphActive:{color:"#FFFFFF"},tabText:{fontSize:9,fontWeight:"800",color:"#64766A",marginTop:2},tabTextActive:{color:"#FFFFFF"},
  page:{padding:16,paddingBottom:32},hero:{backgroundColor:C.ink,borderRadius:22,padding:21,overflow:"hidden",marginBottom:15},planHero:{backgroundColor:"#DCEBE0",borderRadius:22,padding:20,marginBottom:15},
  heroEyebrow:{fontSize:9,fontWeight:"900",letterSpacing:1.5,color:C.gold,marginBottom:10},heroTitle:{fontSize:30,fontWeight:"900",lineHeight:34,color:"#FFFFFF",letterSpacing:-.7},planHero:{backgroundColor:C.green2,borderRadius:22,padding:20,marginBottom:15},planHeroTitle:{color:C.ink},
  heroCopy:{fontSize:12,color:"#D4E2D7",lineHeight:19,marginTop:8},searchBox:{marginTop:17,backgroundColor:"#FFFFFF",borderRadius:13,padding:5,flexDirection:"row",alignItems:"center"},searchInput:{flex:1,paddingHorizontal:11,paddingVertical:10,color:C.ink,fontSize:13},searchButton:{width:40,height:40,borderRadius:10,backgroundColor:C.green,alignItems:"center",justifyContent:"center"},searchButtonText:{fontSize:23,color:"#FFFFFF"},
  quickRow:{flexDirection:"row",gap:10,marginBottom:22},quickCard:{flex:1,backgroundColor:"#FFFFFF",borderRadius:15,padding:14,borderWidth:1,borderColor:C.line},quickIcon:{fontSize:20,color:C.green},quickTitle:{fontSize:13,fontWeight:"900",color:C.ink,marginTop:6},quickCopy:{fontSize:10,color:C.muted,marginTop:3},
  sectionTitle:{flexDirection:"row",alignItems:"center",justifyContent:"space-between",marginTop:13,marginBottom:10},eyebrow:{fontSize:9,fontWeight:"900",letterSpacing:1.2,color:C.gold,marginBottom:4},sectionHeading:{fontSize:19,fontWeight:"900",color:C.ink},
  placeCard:{backgroundColor:"#FFFFFF",borderRadius:17,overflow:"hidden",marginBottom:13,borderWidth:1,borderColor:C.line},placeCardCompact:{marginTop:9,marginBottom:5},placePhoto:{width:"100%",height:174,backgroundColor:"#E5ECE5"},compactPhoto:{width:"100%",height:125,backgroundColor:"#E5ECE5"},
  photoFallback:{backgroundColor:"#E6EEE6",alignItems:"center",justifyContent:"center"},photoFallbackIcon:{fontSize:31,color:"#78927E"},photoFallbackText:{fontSize:10,color:C.muted,fontWeight:"700"},
  placeInfo:{padding:13},placeArea:{fontSize:10,color:C.green,fontWeight:"800"},placeName:{fontSize:16,color:C.ink,fontWeight:"900",marginTop:5},placeDesc:{fontSize:12,color:"#627267",lineHeight:18,marginTop:5},placeBottom:{flexDirection:"row",justifyContent:"space-between",alignItems:"center",marginTop:11},linkText:{fontSize:11,color:C.green,fontWeight:"900"},savePill:{borderRadius:20,backgroundColor:C.soft,paddingHorizontal:11,paddingVertical:6,borderWidth:1,borderColor:C.line},savePillActive:{backgroundColor:C.green2,borderColor:"#C8DDCB"},savePillText:{fontSize:10,color:C.green,fontWeight:"900"},savePillTextActive:{color:C.ink},
  action:{backgroundColor:C.green,borderRadius:12,padding:14,alignItems:"center",justifyContent:"center",marginTop:13},actionSecondary:{backgroundColor:C.green2,borderWidth:1,borderColor:"#C9DCCB"},actionText:{color:"#FFFFFF",fontSize:13,fontWeight:"900"},actionSecondaryText:{color:C.green},actionCompact:{padding:10},actionCompactText:{fontSize:11},
  field:{marginTop:13},fieldLabel:{fontSize:11,fontWeight:"900",color:"#365444",marginBottom:7},input:{backgroundColor:"#FFFFFF",borderWidth:1,borderColor:C.line,borderRadius:11,paddingHorizontal:12,paddingVertical:12,color:C.ink,fontSize:13},textarea:{minHeight:75,textAlignVertical:"top"},
  chips:{gap:7,paddingBottom:8},chip:{borderRadius:20,paddingHorizontal:12,paddingVertical:9,backgroundColor:"#F5F8F4",borderWidth:1,borderColor:C.line},chipActive:{backgroundColor:C.green,borderColor:C.green},chipText:{fontSize:10,color:"#5E7064",fontWeight:"800"},chipTextActive:{color:"#FFFFFF"},
  twoFields:{flexDirection:"row",gap:10,marginTop:12},fieldFlex:{flex:1,minWidth:0},formCard:{backgroundColor:"#FFFFFF",padding:15,borderRadius:18,borderWidth:1,borderColor:C.line,marginBottom:16},
  planHero:{backgroundColor:C.ink,borderRadius:22,padding:20,marginBottom:15},costHero:{backgroundColor:C.ink,borderRadius:18,padding:18,marginBottom:18},costTotal:{fontSize:27,fontWeight:"900",color:"#FFFFFF",marginTop:5},costMeta:{fontSize:11,color:"#D6E3D8",marginTop:5},costRoute:{fontSize:11,color:"#B9D0BE",marginTop:8,fontWeight:"800"},
  resultsWrap:{marginTop:5},dayCard:{backgroundColor:"#FFFFFF",borderRadius:16,padding:13,borderWidth:1,borderColor:C.line,marginBottom:12},dayHeader:{flexDirection:"row",justifyContent:"space-between",alignItems:"center"},dayNumber:{fontSize:9,fontWeight:"900",color:C.gold,letterSpacing:1.2},dayTitle:{fontSize:16,fontWeight:"900",color:C.ink,marginTop:3},dayTime:{backgroundColor:C.green2,borderRadius:20,paddingHorizontal:10,paddingVertical:6},dayTimeText:{fontSize:10,color:C.green,fontWeight:"900"},dayMeta:{fontSize:10,color:C.muted,marginTop:5},itineraryPlace:{flexDirection:"row",alignItems:"center",gap:10,paddingVertical:11,borderTopWidth:1,borderTopColor:"#EEF2ED",marginTop:10},itineraryPhoto:{width:88,height:83,borderRadius:11,backgroundColor:"#E5ECE5"},itineraryInfo:{flex:1},chevron:{fontSize:24,color:C.green},transferCard:{flexDirection:"row",alignItems:"center",gap:12,padding:12,backgroundColor:C.soft,borderRadius:12,marginTop:10},transferIcon:{fontSize:24,color:C.green},dayCost:{borderTopWidth:1,borderTopColor:C.line,marginTop:8,paddingTop:10,flexDirection:"row",justifyContent:"space-between",alignItems:"center"},dayCostValue:{fontSize:12,fontWeight:"900",color:C.ink},
  breakdownCard:{backgroundColor:"#FFFFFF",borderRadius:15,padding:14,borderWidth:1,borderColor:C.line},breakdownRow:{flexDirection:"row",justifyContent:"space-between",paddingVertical:9,borderBottomWidth:1,borderBottomColor:"#EEF2ED"},breakdownLabel:{fontSize:12,color:C.muted},breakdownValue:{fontSize:12,color:C.ink,fontWeight:"900"},supportCard:{backgroundColor:"#FFFFFF",borderRadius:15,padding:14,marginTop:15,borderWidth:1,borderColor:C.line},supportTitle:{fontSize:13,fontWeight:"900",color:C.green,marginTop:12},supportItem:{paddingVertical:9,borderBottomWidth:1,borderBottomColor:C.line},disclaimer:{fontSize:10,color:C.muted,lineHeight:16,marginTop:14},
  assistantHeader:{backgroundColor:"#FFFFFF",padding:14,flexDirection:"row",alignItems:"center",gap:10,borderBottomWidth:1,borderBottomColor:C.line},aiBadge:{width:36,height:36,borderRadius:12,backgroundColor:C.green2,alignItems:"center",justifyContent:"center"},aiBadgeText:{fontSize:19,color:C.green},assistantTitle:{fontSize:14,fontWeight:"900",color:C.ink},assistantSub:{fontSize:10,color:C.muted,marginTop:3},onlineDot:{width:8,height:8,borderRadius:4,backgroundColor:"#48A66B"},chatScroll:{flex:1},chatContent:{padding:14,paddingBottom:20},messageRow:{alignItems:"flex-start",marginBottom:11},messageRowUser:{alignItems:"flex-end"},messageBubble:{maxWidth:"88%",borderRadius:15,padding:12},botBubble:{backgroundColor:"#FFFFFF",borderWidth:1,borderColor:C.line,borderTopLeftRadius:4},userBubble:{backgroundColor:C.green,borderTopRightRadius:4},messageText:{fontSize:12,lineHeight:19,color:C.ink},userMessageText:{color:"#FFFFFF"},suggestionHeading:{fontSize:12,fontWeight:"900",color:C.ink,marginTop:8},promptRow:{flexDirection:"row",gap:7,paddingHorizontal:12,paddingBottom:8},promptChip:{backgroundColor:C.green2,borderRadius:20,paddingHorizontal:10,paddingVertical:7},promptText:{fontSize:10,color:C.green,fontWeight:"800"},chatComposer:{flexDirection:"row",alignItems:"center",padding:10,backgroundColor:"#FFFFFF",borderTopWidth:1,borderTopColor:C.line},chatInput:{flex:1,backgroundColor:C.soft,borderRadius:12,paddingHorizontal:13,paddingVertical:11,color:C.ink,fontSize:12},sendButton:{width:42,height:42,borderRadius:12,backgroundColor:C.green,alignItems:"center",justifyContent:"center",marginLeft:8},sendButtonText:{color:"#FFFFFF",fontSize:18,fontWeight:"900"},
  emptyCard:{backgroundColor:"#FFFFFF",padding:20,borderRadius:16,marginTop:16,borderWidth:1,borderColor:C.line},emptyTitle:{fontSize:16,fontWeight:"900",color:C.ink},emptyText:{fontSize:12,color:C.muted,textAlign:"center",padding:20},
  accountHero:{alignItems:"center",padding:25,backgroundColor:C.green2,borderRadius:18,marginBottom:15},accountAvatar:{width:58,height:58,borderRadius:29,backgroundColor:C.green,alignItems:"center",justifyContent:"center"},accountAvatarText:{fontSize:23,color:"#FFFFFF",fontWeight:"900"},accountTitle:{fontSize:19,fontWeight:"900",color:C.ink,marginTop:10},accountSub:{fontSize:11,color:C.muted,marginTop:4,textAlign:"center"},
  modalBackdrop:{position:"absolute",left:0,right:0,top:0,bottom:0,backgroundColor:"rgba(12,30,20,.55)",justifyContent:"flex-end",paddingTop:StatusBar.currentHeight||0},detailSheet:{height:"84%",maxHeight:"84%",backgroundColor:"#FFFFFF",borderTopLeftRadius:23,borderTopRightRadius:23,overflow:"hidden",flexShrink:1},detailScroll:{flex:1},detailScrollContent:{paddingBottom:14},detailPhoto:{width:"100%",height:230,backgroundColor:"#E5ECE5"},closeButton:{position:"absolute",right:14,top:14,width:35,height:35,borderRadius:18,backgroundColor:"rgba(0,0,0,.55)",alignItems:"center",justifyContent:"center"},closeButtonText:{fontSize:27,color:"#FFFFFF",lineHeight:29},detailContent:{padding:18,paddingBottom:10},detailMapWrap:{marginTop:18},detailMapTitle:{fontSize:13,fontWeight:"900",color:C.ink,marginBottom:8},detailMap:{height:190,borderRadius:13,overflow:"hidden",backgroundColor:"#E5ECE5",alignItems:"center",justifyContent:"center"},detailMapTile:{width:"100%",height:"100%"},detailMapPin:{position:"absolute",width:30,height:30,borderRadius:15,backgroundColor:"#FFFFFFE8",alignItems:"center",justifyContent:"center",borderWidth:2,borderColor:C.green},detailMapPinText:{color:"#D7473F",fontSize:18,lineHeight:20},detailMapCaption:{fontSize:9,color:C.muted,marginTop:6},detailActions:{flexDirection:"row",gap:10,paddingHorizontal:16,paddingTop:9,paddingBottom:Platform.OS==="android"?30:14,borderTopWidth:1,borderTopColor:C.line,backgroundColor:"#FFFFFF"},detailSaveAction:{flex:1},detailCloseAction:{flex:1},detailActionsButton:{flex:1},detailTitle:{fontSize:23,fontWeight:"900",color:C.ink,marginTop:6},detailDescription:{fontSize:13,color:"#596D60",lineHeight:21,marginTop:10},detailMeta:{fontSize:11,color:C.muted,marginTop:9},
  errorBanner:{backgroundColor:"#FBEAEA",padding:10,marginHorizontal:12,borderRadius:10},errorText:{fontSize:11,color:C.red,fontWeight:"700"},noticeBanner:{backgroundColor:C.green2,padding:10,marginHorizontal:12,borderRadius:10},noticeText:{fontSize:11,color:C.green,fontWeight:"700"},footer:{paddingVertical:7,alignItems:"center"},footerText:{fontSize:8,color:"#9AA69D",letterSpacing:1.1}
});
