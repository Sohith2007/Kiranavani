import React, {useCallback, useEffect, useRef, useState} from 'react';
import {Store, ShoppingBag, BookOpen, Package, ChartNoAxesCombined, Settings, RefreshCw, X, CircleCheck, TriangleAlert, Volume2, VolumeX} from 'lucide-react';
import {api, post, patch} from './api.js';
import Sell from './screens/Sell.jsx';
import Khata from './screens/Khata.jsx';
import Inventory from './screens/Inventory.jsx';
import Reports from './screens/Reports.jsx';
import Setup from './screens/Setup.jsx';
const tabs = [{id:'sell',name:'Sell',icon:ShoppingBag},{id:'khata',name:'Khata',icon:BookOpen},{id:'inventory',name:'Inventory',icon:Package},{id:'reports',name:'Today',icon:ChartNoAxesCombined},{id:'setup',name:'Settings',icon:Settings}];
const titles = {sell:['Let’s make a sale.','Your shop, in your words.'],khata:['Every rupee, remembered.','Customer balances and collections.'],inventory:['A shelf ahead.','Manage products, prices and stock.'],reports:['Your day at a glance.','Sales, collections and the things that need attention.'],setup:['Make it your shop.','Shop details, language and voice services.']};
export default function App() {
  const [tab,setTab] = useState('sell'), [setup,setSetup] = useState(null), [products,setProducts] = useState([]), [customers,setCustomers] = useState([]), [report,setReport] = useState(null), [series,setSeries] = useState([]);
  const [language,setLanguage] = useState(() => localStorage.getItem('kv-language') || 'en');
  const [voice,setVoice] = useState(() => localStorage.getItem('kv-playback') === 'true');
  const [speaking,setSpeaking] = useState(false);
  const [error,setError] = useState(''), [notice,setNotice] = useState(''), [loading,setLoading] = useState(true), [refreshing,setRefreshing] = useState(false);
  const audioRef = useRef(null), noticeTimer = useRef(null);
  const notify = useCallback(text => {setNotice(text); clearTimeout(noticeTimer.current); noticeTimer.current = setTimeout(() => setNotice(''), 7000);}, []);
  const fail = useCallback(e => setError(e.message || String(e)), []);
  const refresh = useCallback(async () => {
    setRefreshing(true);
    try {
      const [s,p,c,r,range] = await Promise.all([api('/setup'),api('/products'),api('/customers'),api('/reports/today'),api('/reports/range')]);
      setSetup(s); setProducts(p.products); setCustomers(c.customers); setReport(r); setSeries(range.series);
    } finally {setLoading(false); setRefreshing(false);}
  }, []);
  useEffect(() => {refresh().catch(fail); return () => {clearTimeout(noticeTimer.current); audioRef.current?.pause();};}, [refresh,fail]);
  function changeLanguage(value) {setLanguage(value); localStorage.setItem('kv-language',value);}
  async function speak(text) {
    if(!voice || !text) return;
    audioRef.current?.pause(); window.speechSynthesis?.cancel();
    if(setup?.services.tts) {
      try {
        const response = await fetch('/api/speech/tts', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text,language})});
        if(!response.ok) throw new Error('Playback unavailable');
        const url = URL.createObjectURL(await response.blob()), audio = new Audio(url); audioRef.current = audio;
        audio.onended = () => {setSpeaking(false);URL.revokeObjectURL(url);}; audio.onerror = () => {setSpeaking(false);URL.revokeObjectURL(url);};
        setSpeaking(true); await audio.play(); return;
      } catch { setSpeaking(false); /* Browser speech is the optional fallback. */ }
    }
    if(window.speechSynthesis) {
      const u = new SpeechSynthesisUtterance(text); u.lang = {en:'en-IN',hi:'hi-IN',te:'te-IN'}[language];
      u.onend = () => setSpeaking(false); u.onerror = () => setSpeaking(false);
      setSpeaking(true); window.speechSynthesis.speak(u);
    }
  }
  const shared = {setup,products,customers,report,series,language,refresh,notify,fail,speaking};
  return <div className="app-shell">
    <aside className="sidebar"><a className="brand" href="#sell" onClick={e => {e.preventDefault();setTab('sell');}}><span className="brand-mark"><Store size={24}/></span><span>KiranaVani<small>YOUR SHOP. YOUR VOICE.</small></span></a>
      <div className="nav-label">WORKSPACE</div><nav aria-label="Main navigation">{tabs.map(({id,name,icon:Icon}) => <button key={id} className={tab===id?'active':''} aria-current={tab===id?'page':undefined} onClick={() => setTab(id)}><Icon size={21}/>{name}{id==='inventory' && report?.low_stock.length>0 && <span className="nav-count">{report.low_stock.length}</span>}</button>)}</nav>
      <div className="sidebar-note"><span className="sound-bars"><i/><i/><i/><i/><i/></span><strong>A little less typing.<br/>A lot more doing.</strong><p>Speak in Hindi, Telugu<br/>or English.</p></div>
      <div className="shop-avatar"><span>{(setup?.shop.name || 'K').slice(0,1)}</span><div><strong>{setup?.shop.name || 'Your shop'}</strong><small>Single-shop workspace</small></div></div>
    </aside>
    <main><header className="topbar"><div className="breadcrumb">Workspace <span>/</span> <strong>{tabs.find(t=>t.id===tab).name}</strong></div><div className="top-actions"><span className="date">{new Intl.DateTimeFormat('en-IN',{day:'numeric',month:'short',year:'numeric',timeZone:'Asia/Kolkata'}).format(new Date())}</span><label className="sr-only" htmlFor="language">Response language</label><select id="language" value={language} onChange={e=>changeLanguage(e.target.value)}><option value="en">English</option><option value="hi">हिन्दी</option><option value="te">తెలుగు</option></select><button className="icon-button" title={voice?'Mute replies':'Read replies aloud'} aria-label={voice?'Mute replies':'Read replies aloud'} onClick={()=>{setVoice(!voice);localStorage.setItem('kv-playback',String(!voice));if(voice){audioRef.current?.pause();window.speechSynthesis?.cancel();setSpeaking(false);}}}>{voice?<Volume2 size={20}/>:<VolumeX size={20}/>}</button></div></header>
      <div className="workspace"><div className="page-heading"><div><p className="eyebrow">{setup?.shop.name || 'KIRANAVANI'}</p><h1>{titles[tab][0]}</h1><p>{titles[tab][1]}</p></div><button className="button secondary compact" disabled={refreshing} onClick={()=>refresh().catch(fail)}><RefreshCw size={16} className={refreshing?'spinning':''}/>Refresh</button></div>
      {error && <div className="alert error" role="alert"><TriangleAlert size={20}/><span>{error}</span><button className="icon-button" aria-label="Dismiss error" onClick={()=>setError('')}><X size={18}/></button></div>}
      {notice && <div className="alert success" role="status"><CircleCheck size={20}/><span>{notice}</span><button className="icon-button" aria-label="Dismiss notification" onClick={()=>setNotice('')}><X size={18}/></button></div>}
      {loading ? <div className="loading">Opening your shop…</div> : !setup ? <div className="panel empty"><h2>Couldn’t connect to your shop</h2><p>Start the backend, then use Refresh to reconnect.</p></div> : <>
        <div hidden={tab!=='sell'}><Sell {...shared} speak={speak}/></div>
        {tab==='khata' && <Khata {...shared}/>}{tab==='inventory' && <Inventory {...shared}/>}{tab==='reports' && <Reports {...shared}/>}{tab==='setup' && <Setup {...shared} changeLanguage={changeLanguage}/>}
      </>}
      <footer>Made for the neighbourhood. Built around your voice.<span>KiranaVani · INR · Asia/Kolkata</span></footer></div>
    </main>
  </div>;
}
