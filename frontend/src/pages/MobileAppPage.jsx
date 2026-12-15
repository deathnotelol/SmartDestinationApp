import React, { useEffect, useMemo, useState } from "react";
import { ArrowLeft, Download, Smartphone, Apple, ShieldCheck, Clock3 } from "lucide-react";

const APK_URL = "https://github.com/deathnotelol/SmartDestinationApp/releases/latest/download/smartdestination-android.apk";

export default function MobileAppPage() {
  const [release, setRelease] = useState(null);
  useEffect(() => {
    fetch("https://api.github.com/repos/deathnotelol/SmartDestinationApp/releases/latest")
      .then((response) => response.ok ? response.json() : null)
      .then((data) => data && setRelease(data))
      .catch(() => {});
  }, []);
  const apk = useMemo(() => release?.assets?.find((asset) => asset.name === "smartdestination-android.apk"), [release]);
  return (
    <main className="mobile-app-page">
      <a className="mobile-app-back" href="/"><ArrowLeft size={16}/> Back to SmartDestination</a>
      <section className="mobile-app-hero">
        <div>
          <small className="eyebrow">SMARTDESTINATION · MOBILE</small>
          <h1>Your Myanmar travel companion, in your pocket.</h1>
          <p>Explore destinations, discover AI recommendations and plan your Myanmar journey from your Android phone.</p>
        </div>
        <div className="mobile-app-hero-art" aria-hidden="true"><Smartphone size={112} strokeWidth={1.1}/></div>
      </section>
      <section className="mobile-app-download-grid">
        <article className="mobile-app-card">
          <span className="mobile-app-status">{apk ? "Available now" : "Android release pending"}</span>
          <Smartphone size={34} style={{display:"block",marginTop:16,color:"#236a49"}}/>
          <h2>Android Application</h2>
          <p>{apk ? "Download the latest Android installation package from the official GitHub release." : "The Android application is being prepared. The download will become available here after the first APK build is published."}</p>
          {apk ? <a className="primary-button" href={APK_URL}><Download size={16}/> Download APK</a> : <a className="primary-button" href="https://github.com/deathnotelol/SmartDestinationApp/releases" target="_blank" rel="noreferrer"><Clock3 size={16}/> View GitHub Releases</a>}
          {release && <p className="mobile-app-note">Latest release: {release.tag_name} · {apk ? (apk.size/1024/1024).toFixed(1)+" MB" : "APK asset not attached yet"}</p>}
        </article>
        <article className="mobile-app-card">
          <span className="mobile-app-status pending">Under Development</span>
          <Apple size={34} style={{display:"block",marginTop:16,color:"#52645a"}}/>
          <h2>iOS Application</h2>
          <p>The iOS version is planned for a future development phase. We will announce availability when it is ready.</p>
          <span className="mobile-app-status pending">Coming Soon</span>
        </article>
      </section>
      <p className="mobile-app-note"><ShieldCheck size={14} style={{verticalAlign:"middle"}}/> Download Android packages only from the official SmartDestination GitHub Releases page.</p>
    </main>
  );
}
