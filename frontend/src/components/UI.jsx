import React, {useEffect, useRef} from 'react';
import {X, Inbox} from 'lucide-react';
export function Empty({title, children}) {return <div className="empty"><Inbox size={32}/><h3>{title}</h3><p>{children}</p></div>}
export function Field({label, children, ...props}) {return <label className="field"><span>{label}</span>{children || <input {...props}/>}</label>}
export function Modal({title, children, onClose}) {
  const ref = useRef();
  useEffect(() => {ref.current.showModal();}, []);
  return <dialog ref={ref} onCancel={e => {e.preventDefault(); onClose();}} onClick={e => {if(e.target === e.currentTarget) onClose();}}><div className="modal-head"><h2>{title}</h2><button className="icon-button" onClick={onClose} aria-label="Close dialog"><X/></button></div>{children}</dialog>;
}
export function Stat({label, value, detail, icon: Icon, accent}) {return <div className={`stat ${accent ? 'accent' : ''}`}><div className="stat-label">{label}{Icon && <Icon size={19}/>}</div><strong>{value}</strong><small>{detail}</small></div>}
export function Status({children, good = false}) {return <span className={`badge ${good ? 'good' : ''}`}>{children}</span>}
