import React, {useEffect, useRef, useState} from 'react';
import {Mic, Square, Send, Sparkles, ShoppingBag, Plus, Check, RotateCcw, Printer, Search, Wallet, CircleCheck, Keyboard, ShieldCheck} from 'lucide-react';
import {api, post, patch, money} from '../api.js';
import {Empty, Stat, Modal} from '../components/UI.jsx';
import {useVoice} from '../hooks/useVoice.js';

export default function Sell({setup, products, customers, report, language, refresh, notify, fail, speak, speaking}) {
  const [conversation,setConversation] = useState(null), [text,setText] = useState(''), [busy,setBusy] = useState(false), [query,setQuery] = useState(''), [receipt,setReceipt] = useState(null), [reset,setReset] = useState(false);
  const input = useRef(), lock = useRef(false), session = useRef(sessionStorage.getItem('kv-session') || crypto.randomUUID());
  const latest = useRef({conversation,language}); latest.current = {conversation,language};
  useEffect(()=>{sessionStorage.setItem('kv-session',session.current); let alive=true;
    post('/conversations',{session_id:session.current,language}).then(c=>{if(alive)setConversation(c);}).catch(fail);
    return ()=>{alive=false;};
  },[]);
  useEffect(()=>{if(conversation && conversation.language!==language) patch(`/conversations/${conversation.id}`,{language}).then(setConversation).catch(fail);},[language,conversation?.id]);
  async function run(action) {
    if(lock.current) return;
    lock.current=true;setBusy(true);
    try {await action();} catch(e){fail(e);} finally{setBusy(false);lock.current=false;}
  }
  async function accept(result, spoken = '') {
    const id = result.conversation_id || conversation.id;
    setConversation({...result,id,language,last_reply:result.reply_text});
    if(spoken) setText(spoken);
    if(result.committed) {if(result.committed.kind==='sale')setReceipt({...result.committed,items:conversation?.draft?.items || [],shop:setup.shop});notify(result.committed.message || 'Saved successfully');}
    speak(result.reply_text);
    await refresh();
  }
  function send(command=text) {
    if(!command.trim() || !conversation) return;
    run(async()=>{
      const result = await post(`/conversations/${conversation.id}/turns`,{text:command.trim()});
      setText(''); await accept(result);
    });
  }
  const voice = useVoice({onError:fail,onAudio:(blob,filename)=>run(async()=>{
    const data=new FormData();data.append('file',blob,filename);
    const c=latest.current.conversation;
    const result=await post(`/conversations/${c.id}/voice`,data);
    await accept(result);
    if(result.transcript) notify(`Heard: ${result.transcript}`);
  })});
  const draft=conversation?.draft, proposal=conversation?.proposal?.status==='pending'?conversation.proposal:null;
  const disabled=busy||!conversation||voice.recording||voice.starting||speaking;
  function confirm() {
    if(!proposal) return;
    run(async()=>{
      const keyName=`kv-confirm-${proposal.id}`;
      let key=localStorage.getItem(keyName);
      if(!key){key=crypto.randomUUID();localStorage.setItem(keyName,key);}
      let result;
      try {result=await post(`/proposals/${proposal.id}/confirm`,{version:proposal.version,idempotency_key:key});}
      catch(error) {
        try {result=await api(`/confirmations/${key}`);} catch {throw error;}
      }
      if(result.kind==='sale') setReceipt({...result,items:draft?.items||[],shop:setup.shop});
      setConversation(await api(`/conversations/${conversation.id}`));
      notify(result.message||'Confirmed and saved');speak(result.message);await refresh();
    });
  }
  const samples=setup.sample_turns[language]||[];
  return <>
    <div className="stats-grid"><Stat label="Sales today" value={money(report?.sales_paise)} detail={`${report?.sales_count||0} confirmed bills`} icon={ShoppingBag}/><Stat label="Collected today" value={money(report?.collections_paise)} detail="Cash, UPI & khata collections" icon={Wallet}/><Stat label="Outstanding khata" value={money(report?.outstanding_paise)} detail="Across your customers" icon={ShieldCheck}/></div>
    <div className="sell-grid"><section className="voice-column"><div className="voice-panel"><div className="section-heading"><span className="eyebrow light">YOUR VOICE COUNTER</span><span className="voice-mode">{setup.services.stt?'Microphone ready':'Wispr Flow / text'}</span></div><h2>Say it. Review it.<br/>Bill it.</h2><p>Add items, collect a payment, or ask about stock.<br/>Speak naturally. We’ll keep the numbers straight.</p><div className="mic-row"><button className={`mic-button ${voice.recording?'recording':''}`} disabled={busy||!conversation||voice.starting||speaking||!setup.services.stt} onClick={voice.recording?voice.stop:voice.start} aria-label={voice.recording?'Stop recording and send':'Start recording'}>{voice.recording?<Square size={25}/>:<Mic size={31}/>}</button><div><strong>{speaking?'Playing reply…':voice.recording?'Listening… tap to finish':voice.starting?'Opening microphone…':setup.services.stt?'Tap to speak':'Dictate with Wispr Flow'}</strong><span>{setup.services.stt?'Hindi · తెలుగు · English':'Focus the box below, then use your Flow shortcut.'}</span></div><span className="sound-bars large"><i/><i/><i/><i/><i/><i/><i/></span></div></div>
      <div className="panel command-panel"><label htmlFor="command" className="section-heading"><strong><Keyboard size={18}/> Your command</strong><span>Voice or text</span></label><form onSubmit={e=>{e.preventDefault();send();}}><textarea ref={input} id="command" placeholder={language==='hi'?'दो किलो चावल और एक अमूल दूध जोड़ो…':language==='te'?'రెండు కిలో బియ్యం మరియు ఒక అమూల్ పాలు…':'Try “Add two kilos of rice and one Amul milk”'} value={text} maxLength={1000} onChange={e=>setText(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();send();}}}/><div className="command-bottom"><span>Review your words, then send.</span><button className="button primary" disabled={disabled||!text.trim()}><Send size={16}/>{busy?'Working…':'Send'}</button></div></form>
      <div className="suggestions"><span>TRY SAYING</span>{samples.slice(0,4).map(s=><button key={s.label} onClick={()=>{setText(s.text);input.current.focus();}} disabled={disabled}>{s.label}<Plus size={13}/></button>)}</div>
      </div>
      {conversation?.last_reply && <div className="reply" role="status"><span className="reply-icon"><Sparkles size={20}/></span><div><strong>KiranaVani</strong><p>{conversation.last_reply}</p></div></div>}
      {conversation?.clarification?.options?.length>0 && <div className="panel"><h3>Which one did you mean?</h3><div className="choice-list">{conversation.clarification.options.map((o,index)=><button key={o.id} className="button secondary" disabled={disabled} onClick={()=>send(String(index+1))}>{o.label}<small>{o.detail}</small></button>)}</div></div>}
      {proposal && <div className="confirmation panel"><span className="eyebrow">REVIEW BEFORE SAVING</span><h3>{proposal.kind==='sale'?'Ready to confirm this bill?':'Confirm this change?'}</h3><p>{proposal.summary}</p><div className="actions"><button className="button primary" disabled={disabled} onClick={confirm}><Check size={18}/>Confirm & save</button><button className="button secondary" disabled={disabled} onClick={()=>run(async()=>{await accept(await post(`/conversations/${conversation.id}/cancel-proposal`));})}>Cancel</button></div><small>Stock and balances change only after confirmation.</small></div>}
    </section>
    <section className="panel bill-panel"><div className="section-heading"><h2><ShoppingBag size={20}/> Current bill</h2><span className="badge">{draft?.status==='committed'?'Saved':'Draft'}</span></div><label className="field"><span>Customer</span><select aria-label="Bill customer" value={draft?.customer?.id||''} disabled={disabled||draft?.status==='committed'} onChange={e=>{const c=customers.find(c=>c.id===Number(e.target.value));if(c)send(`Set customer ${c.name} ${c.detail||''}`);}}><option value="">Walk-in customer</option>{customers.map(c=><option key={c.id} value={c.id}>{c.name}{c.detail?` · ${c.detail}`:''}</option>)}</select></label>
      {!draft?.items?.length?<Empty title="A fresh start">Your items will appear here.<br/>Speak a command or pick a product below.</Empty>:<div className="bill-items">{draft.items.map(i=><div className="bill-item" key={i.id}><div><strong>{i.name}</strong><span>{i.qty_label} × {money(i.unit_price_paise)}</span></div><b>{money(i.line_total_paise)}</b></div>)}</div>}
      <div className="bill-total"><span>Total</span><strong>{money(draft?.subtotal_paise)}</strong></div>
      {draft?.items?.length>0 && draft.status!=='committed' && <><p className="muted">How is this bill being paid?</p><div className="payment-options">{[['cash','Cash'],['upi','UPI'],['credit','Khata']].map(([id,label])=><button key={id} className={`button ${draft.payment_method===id?'selected':'secondary'}`} disabled={disabled||(id==='credit'&&!draft.customer)} onClick={()=>send(id==='credit'?'Full credit':`Full ${id} received`)}>{label}</button>)}</div><small className="muted">Choose a customer for khata. For partial payment, say “Received 50 rupees cash”.</small></>}
      {draft?.status==='committed' && <div className="saved"><CircleCheck size={18}/> Bill saved</div>}
      <button className="button text-button new-bill" disabled={disabled} onClick={()=>draft?.items?.length && draft.status!=='committed'?setReset(true):run(async()=>{setConversation(await post('/conversations',{session_id:session.current,language}));setReceipt(null);})}><RotateCcw size={16}/>New bill</button>
      <div className="bill-foot"><ShieldCheck size={16}/>You review. You confirm. We keep the record.</div>
    </section></div>
    <section className="panel quick-add"><div className="section-heading"><div><h2>Quick add</h2><p>For the everyday essentials.</p></div><label className="search"><Search size={17}/><input aria-label="Search quick add products" placeholder="Find a product…" value={query} onChange={e=>setQuery(e.target.value)}/></label></div><div className="product-grid">{products.filter(p=>`${p.name} ${p.aliases.join(' ')}`.toLowerCase().includes(query.toLowerCase())).slice(0,8).map(p=><button className="product-card" key={p.id} disabled={disabled||p.stock_milli<=0} onClick={()=>send(`Add 1 ${p.selling_unit} ${p.name}`)}><span className="product-initial">{p.name[0]}</span><span><strong>{p.name}</strong><small>{money(p.price_paise)} / {p.selling_unit}</small></span><Plus size={18}/></button>)}</div></section>
    {receipt && <div className="receipt-strip"><CircleCheck size={20}/><span>Bill #{receipt.sale_id} saved · {money(receipt.subtotal_paise)}</span><button className="button secondary compact" onClick={()=>window.print()}><Printer size={15}/>Print receipt</button><button className="icon-button" aria-label="Dismiss receipt" onClick={()=>setReceipt(null)}>×</button><div className="print-receipt"><h2>{receipt.shop.name}</h2><p>{receipt.shop.address}</p><p>Bill #{receipt.sale_id} · {receipt.customer_name||'Walk-in'}</p>{receipt.items.map((i,index)=><p key={index}>{i.name} · {i.qty_label} — {money(i.line_total_paise)}</p>)}<h3>Total {money(receipt.subtotal_paise)}</h3><p>Paid {money(receipt.paid_paise)} · Credit {money(receipt.credit_paise)}</p><p>Thank you for shopping with us.</p></div></div>}
    {reset && <Modal title="Start a fresh bill?" onClose={()=>setReset(false)}><p>The current draft will be cleared. Confirmed sales stay saved.</p><div className="actions"><button className="button secondary" onClick={()=>setReset(false)}>Keep draft</button><button className="button primary" disabled={busy} onClick={()=>run(async()=>{await accept(await post(`/conversations/${conversation.id}/reset`));setReset(false);})}>Clear draft</button></div></Modal>}
  </>;
}
