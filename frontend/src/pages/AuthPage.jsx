import React,{useState} from "react";
import {Compass,LogIn,UserPlus,ArrowLeft} from "lucide-react";
import {request} from "../lib/api";
import "../styles.css";

export default function AuthPage(){
 const mode=window.location.pathname.replace(/\/+$/,"")==="/register"?"register":"login";
 const requestedNext=new URLSearchParams(window.location.search).get("next");
 const safeNext=requestedNext&&requestedNext.startsWith("/")&&!requestedNext.startsWith("//")?requestedNext:"/admin";
 const [username,setUsername]=useState("");
 const [password,setPassword]=useState("");
 const [confirm,setConfirm]=useState("");
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState("");
 const isRegister=mode==="register";
 async function submit(e){
  e.preventDefault();setError("");
  if(isRegister&&password!==confirm){setError("Passwords do not match.");return;}
  setBusy(true);
  try{
   const result=await request(isRegister?"/api/auth/register":"/api/auth/login",{username,password});
   localStorage.setItem("sd_auth_token",result.token);
   localStorage.setItem("sd_auth_user",JSON.stringify(result.user));
   if(result.user.role==="admin"||result.user.role==="superadmin"){
    sessionStorage.setItem("sd_admin_token",result.token);
    window.location.replace(safeNext);
   }else{
    sessionStorage.removeItem("sd_admin_token");
    window.location.href="/";
   }
  }catch(err){setError(err.message||"Unable to authenticate.");}
  finally{setBusy(false);}
 }
 return <main className="auth-page">
  <form className="auth-card" onSubmit={submit}>
   <a href="/" className="auth-back"><ArrowLeft size={16}/> Back to home</a>
   <div className="auth-brand"><span><Compass size={24}/></span><b>Smart<span>Destination</span></b></div>
   <small className="auth-eyebrow">YOUR MYANMAR TRAVEL ACCOUNT</small>
   <h1>{isRegister?"Create your account":"Welcome back"}</h1>
   <p>{isRegister?"Register to save places and build recommendations around your interests.":"Sign in to continue with your saved places and personal recommendations."}</p>
   <label>Username<input value={username} onChange={e=>setUsername(e.target.value)} minLength={3} maxLength={40} autoComplete="username" required placeholder="Choose a username"/></label>
   <label>Password<input type="password" value={password} onChange={e=>setPassword(e.target.value)} minLength={8} autoComplete={isRegister?"new-password":"current-password"} required placeholder="At least 8 characters"/></label>
   {isRegister&&<label>Confirm password<input type="password" value={confirm} onChange={e=>setConfirm(e.target.value)} minLength={8} autoComplete="new-password" required placeholder="Enter password again"/></label>}
   {error&&<div className="notice">{error}</div>}
   <button className="auth-submit" disabled={busy}>{isRegister?<UserPlus size={17}/>:<LogIn size={17}/>} {busy?"Please wait…":isRegister?"Create account":"Sign in"}</button>
   <div className="auth-switch">{isRegister?"Already have an account?":"New to Smart Destination?"} <a href={isRegister?"/login":"/register"}>{isRegister?"Login":"Register"}</a></div>
   <small className="auth-guest-note">You can still explore destinations and use the itinerary planner without signing in. An account is required to save interactions.</small>
  </form>
 </main>;
}
