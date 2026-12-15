import React,{useEffect,useMemo,useState} from "react";
import {Building2,Plus,Pencil,Trash2,Save,RefreshCw,ExternalLink,MapPin,Phone} from "lucide-react";
import {request} from "../lib/api";

const blank={business_type:"hotel",name:"",city:"Yangon",region:"Yangon Region",address:"",details:"",price_range:"",phone:"",website_url:"",source_url:"",image_url:"",verification_status:"source_listed_not_live_verified",is_active:true};
const cities=["Yangon","Mandalay","Naypyidaw","Bagan","Taunggyi"];
const regions={"Yangon":"Yangon Region","Mandalay":"Mandalay Region","Naypyidaw":"Naypyidaw Union Territory","Bagan":"Mandalay Region","Taunggyi":"Shan State"};

export default function BusinessManager({token}){
 const [rows,setRows]=useState([]),[form,setForm]=useState(blank),[editing,setEditing]=useState(null);
 const [city,setCity]=useState("All"),[kind,setKind]=useState("All"),[search,setSearch]=useState("");
 const [busy,setBusy]=useState(false),[error,setError]=useState(""),[success,setSuccess]=useState("");
 async function load(){setBusy(true);setError("");try{const r=await request("/api/admin/businesses",null,token);setRows(r.results||[]);}catch(e){setError(e.message);}finally{setBusy(false);}}
 useEffect(()=>{load();},[token]);
 const filtered=useMemo(()=>rows.filter(x=>(city==="All"||x.city===city)&&(kind==="All"||x.business_type===kind)&&(!search.trim()||[x.name,x.city,x.address,x.details].some(v=>String(v||"").toLowerCase().includes(search.toLowerCase())))),[rows,city,kind,search]);
 function edit(row){setEditing(row.id);setForm({...blank,...row});setError("");setSuccess("");window.scrollTo({top:0,behavior:"smooth"});}
 function clear(){setEditing(null);setForm(blank);}
 async function save(e){e.preventDefault();setBusy(true);setError("");setSuccess("");try{const payload={...form,region:form.region||regions[form.city]};if(editing)await request("/api/admin/businesses/"+editing,{method:"PUT",payload},token);else await request("/api/admin/businesses",{method:"POST",payload},token);clear();await load();setSuccess(editing?"Business updated.":"Business added.");}catch(e){setError(e.message);}finally{setBusy(false);}}
 async function remove(row){if(!confirm("ဒီလုပ်ငန်းစာရင်းကို ဖျက်မှာ သေချာပါသလား။"))return;setError("");try{await request("/api/admin/businesses/"+row.id,{method:"DELETE",payload:{}},token);await load();setSuccess("Business deleted.");}catch(e){setError(e.message);}}
 return <div className="business-admin">
  <div className="admin-heading"><div><small>PILOT CITY DIRECTORY</small><h1>Hotels & Restaurants</h1><p>တကယ်ရှိသော လုပ်ငန်းစာရင်းများကို ထည့်သွင်း၊ ပြင်ဆင်၊ ဖျက်နိုင်သည်။</p></div><span>{rows.length} records</span></div>
  <form className="admin-editor" onSubmit={save}>
   <h2>{editing?"Edit business":"Add hotel / restaurant"}</h2>
   <div className="admin-fields business-fields">
    <label>Business type<select value={form.business_type} onChange={e=>setForm(f=>({...f,business_type:e.target.value}))}><option value="hotel">Hotel</option><option value="restaurant">Restaurant</option></select></label>
    <label>Business name *<input required maxLength="160" value={form.name} onChange={e=>setForm(f=>({...f,name:e.target.value}))}/></label>
    <label>Pilot city *<select value={form.city} onChange={e=>setForm(f=>({...f,city:e.target.value,region:regions[e.target.value]}))}>{cities.map(x=><option key={x}>{x}</option>)}</select></label>
    <label>State / Region<input value={form.region} onChange={e=>setForm(f=>({...f,region:e.target.value}))}/></label>
    <label className="wide">Address / Area<input value={form.address} onChange={e=>setForm(f=>({...f,address:e.target.value}))}/></label>
    <label className="wide">Description / Cuisine / Facilities<textarea value={form.details} onChange={e=>setForm(f=>({...f,details:e.target.value}))}/></label>
    <label>Price range<input placeholder="Leave blank if unknown" value={form.price_range} onChange={e=>setForm(f=>({...f,price_range:e.target.value}))}/></label>
    <label>Phone<input value={form.phone} onChange={e=>setForm(f=>({...f,phone:e.target.value}))}/></label>
    <label>Website URL<input type="url" value={form.website_url} onChange={e=>setForm(f=>({...f,website_url:e.target.value}))}/></label>
    <label>Source URL *<input required type="url" value={form.source_url} onChange={e=>setForm(f=>({...f,source_url:e.target.value}))}/></label>
    <label className="wide">Image URL (optional)<input type="url" value={form.image_url} onChange={e=>setForm(f=>({...f,image_url:e.target.value}))}/></label>
    <label>Verification status<select value={form.verification_status} onChange={e=>setForm(f=>({...f,verification_status:e.target.value}))}><option value="source_listed_not_live_verified">Source listed · not live verified</option><option value="admin_verified">Admin verified</option></select></label>
    <label className="business-active"><input type="checkbox" checked={!!form.is_active} onChange={e=>setForm(f=>({...f,is_active:e.target.checked}))}/> Show in recommendations</label>
   </div>
   <p className="business-admin-note">Admin verified ကို လုပ်ငန်းနှင့် တိုက်ရိုက်အတည်ပြုပြီးမှသာ ရွေးပါ။ စျေးနှုန်းမသိပါက အလွတ်ထားနိုင်သည်။</p>
   <div className="admin-form-actions"><button className="primary-button" disabled={busy}><Save size={16}/>{editing?"Save changes":"Add business"}</button><button type="button" className="secondary-button" onClick={clear}>Clear</button></div>
  </form>
  <div className="business-directory-tools"><input placeholder="လုပ်ငန်းအမည်၊ မြို့၊ လိပ်စာ ရှာရန်…" value={search} onChange={e=>setSearch(e.target.value)}/><select value={city} onChange={e=>setCity(e.target.value)}><option value="All">မြို့အားလုံး</option>{cities.map(x=><option key={x}>{x}</option>)}</select><select value={kind} onChange={e=>setKind(e.target.value)}><option value="All">Hotel & Restaurant</option><option value="hotel">Hotels</option><option value="restaurant">Restaurants</option></select><button onClick={load} disabled={busy}><RefreshCw size={15}/> Refresh</button></div>
  <div className="business-directory-list">{filtered.map(row=><article key={row.id}><div className="business-type-icon"><Building2 size={19}/></div><div className="business-row-main"><b>{row.name}</b><small><MapPin size={12}/> {row.city} · {row.business_type} · {row.verification_status==="admin_verified"?"Admin verified":"Source listed"}</small>{row.address&&<small>{row.address}</small>}{row.phone&&<small><Phone size={12}/> {row.phone}</small>}</div>{row.source_url&&<a href={row.source_url} target="_blank" rel="noreferrer" title="Open source"><ExternalLink size={15}/></a>}<button onClick={()=>edit(row)} aria-label="Edit"><Pencil size={16}/></button><button className="danger" onClick={()=>remove(row)} aria-label="Delete"><Trash2 size={16}/></button></article>)}{!filtered.length&&<p className="analytics-empty">လုပ်ငန်းစာရင်း မရှိသေးပါ။</p>}</div>
  {success&&<div className="notice success" role="status">{success}</div>}{error&&<div className="notice error" role="alert">{error}</div>}
 </div>;
}
