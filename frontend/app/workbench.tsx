"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { PanelLeftClose, Menu, Command, SlidersHorizontal, ScanLine, Gauge, ListChecks, Layers, ListTodo, History, GitCompareArrows, FileText } from "lucide-react";
import { levels, type Report } from "./report";

const groups = [
  {name:"Workspace", items:[{id:"scan-input",label:"New scan",icon:ScanLine},{id:"overview",label:"Overview",icon:Gauge},{id:"findings",label:"Findings",icon:ListChecks},{id:"details",label:"Repository details",icon:Layers}]},
  {name:"Analysis",items:[{id:"roadmap",label:"Improvement roadmap",icon:ListTodo},{id:"compare",label:"Compare scans",icon:GitCompareArrows},{id:"history",label:"Scan history",icon:History}]},
  {name:"Tools",items:[{id:"review",label:"Reports",icon:FileText},{id:"preferences",label:"Preferences",icon:SlidersHorizontal}]},
];
const all = groups.flatMap(group => group.items);
type Theme = "system" | "dark" | "light";
function applyTheme(value: Theme) {
  document.documentElement.dataset.theme = value === "system" ? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light") : value;
}

export function WorkspaceNav({ready,actions}:{ready:boolean;actions:{label:string;run:()=>void}[]}) {
  const [collapsed,setCollapsed]=useState(false);
  const [active,setActive]=useState("scan-input");
  const [mode,setMode]=useState<"commands"|"preferences"|"menu">("commands");
  const [query,setQuery]=useState("");
  const [theme,setTheme]=useState<Theme>("system");
  const dialog=useRef<HTMLDialogElement>(null);
  const enabled=(id:string)=>ready || ["scan-input","history","compare","preferences"].includes(id);
  const open = useCallback((kind: "commands" | "preferences" | "menu") => { setMode(kind); setQuery(""); dialog.current?.showModal(); }, []);
  useEffect(()=>{
    const stored=localStorage.getItem("repopulse-theme");
    const initial=stored==="dark"||stored==="light"?stored:"system";
    const timer=window.setTimeout(()=>{setTheme(initial); applyTheme(initial);},0);
    const media=matchMedia("(prefers-color-scheme: dark)");
    const change=()=>{if ((localStorage.getItem("repopulse-theme")??"system")==="system") applyTheme("system");};
    const key=(e:KeyboardEvent)=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k"){e.preventDefault();open("commands");}};
    const hash=()=>setActive(location.hash.slice(1)||"scan-input");
    media.addEventListener("change",change); window.addEventListener("keydown",key);window.addEventListener("hashchange",hash);
    return ()=>{clearTimeout(timer);media.removeEventListener("change",change);window.removeEventListener("keydown",key);window.removeEventListener("hashchange",hash);};
  },[open]);
  function go(id:string) {
    if(id==="preferences"){open("preferences");return;}
    dialog.current?.close(); setActive(id); window.history.pushState(null, "", "#"+id);
    document.getElementById(id)?.scrollIntoView();
  }
  function links() {return groups.map(group=><div className="navgroup" key={group.name}><small>{group.name}</small>{group.items.map(({id,label,icon:Icon})=><button title={label} aria-label={label} key={id} disabled={!enabled(id)} aria-current={active===id?"location":undefined} onClick={()=>go(id)}><Icon size={16}/><span>{label}</span></button>)}</div>);}
  return <><aside className={"rail"+(collapsed?" compact":"")}><a className="wordmark" href="#scan-input" aria-label="RepoLens new scan"><Brand/><b>repolens.</b></a><nav aria-label="Workspace navigation">{links()}</nav><div className="rail-foot"><button title="Command palette (Ctrl+K)" aria-label="Open command palette" onClick={()=>open("commands")}><Command size={16}/><span>Commands <kbd>Ctrl K</kbd></span></button><button aria-label="Toggle sidebar" title="Toggle sidebar" onClick={()=>setCollapsed(!collapsed)}><PanelLeftClose size={16}/><span>Collapse sidebar</span></button></div></aside>
  <button className="mobile-menu" aria-label="Open navigation" onClick={()=>open("menu")}><Menu size={17}/></button>
  <dialog ref={dialog} className="work-dialog" aria-label={mode} onClick={event=>{if(event.target===dialog.current) dialog.current.close();}}><div><header><h2>{mode==="preferences"?"Preferences":mode==="commands"?"Command palette":"Navigation"}</h2><button aria-label="Close dialog" onClick={()=>dialog.current?.close()}>Esc</button></header>
  {mode==="preferences"?<label>Appearance<select value={theme} onChange={event=>{const value=event.target.value as Theme;setTheme(value);localStorage.setItem("repopulse-theme",value);applyTheme(value);}}><option value="system">System</option><option value="dark">Dark</option><option value="light">Light</option></select></label>:mode==="menu"?<nav>{links()}<button onClick={()=>open("commands")}>Command palette</button></nav>:<><input autoFocus placeholder="Find a command…" aria-label="Find a command" value={query} onChange={e=>setQuery(e.target.value)}/>{all.filter(item=>enabled(item.id)&&item.label.toLowerCase().includes(query.toLowerCase())).map(item=><button className="command-item" key={item.id} onClick={()=>go(item.id)}>{item.label}</button>)}{actions.filter(item=>item.label.toLowerCase().includes(query.toLowerCase())).map(item=><button key={item.label} className="command-item" onClick={()=>{dialog.current?.close();item.run();}}>{item.label}</button>)}{!actions.some(item=>item.label.toLowerCase().includes(query.toLowerCase()))&&!all.some(item=>enabled(item.id)&&item.label.toLowerCase().includes(query.toLowerCase()))&&<p>No matching commands.</p>}</>}</div></dialog></>;
}
export function Brand(){return <svg viewBox="0 0 40 40" width="32" height="32" aria-hidden="true"><g fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinejoin="round" strokeLinecap="round"><path d="M7 24h7l4-12 5 17 4-10h6M13 24v-9l5-5"/><circle cx="19" cy="9" r="2.3"/></g></svg>;}

const categories:Record<string,string>={DOC:"Documentation",SEC:"Environment",GIT:"Git",QA:"Tests",FILE:"Files",SIZE:"Files",REPO:"Repository",SCAN:"Coverage"};
export function Inspector({report}:{report:Report}){
 const [query,setQuery]=useState(""),[severity,setSeverity]=useState(""),[category,setCategory]=useState(""),[selected,setSelected]=useState(-1),[status,setStatus]=useState("");
 const items=report.intelligence.findings.map((finding,index)=>({finding,index,group:categories[finding.code.replace(/\d+$/,"")]??"Other"}));
 const visible=items.filter(({finding,group})=>(!severity||severity===finding.severity)&&(!category||category===group)&&[finding.code,finding.title,...finding.evidence].join(" ").toLowerCase().includes(query.toLowerCase()));
 const current=visible.find(item=>item.index===selected)??visible[0];
 const finding=current?.finding;
 const evidence=finding?.evidence.join("\n")??"";
 return <><div className="inspector-tools"><input aria-label="Search findings" placeholder="Search findings or paths…" value={query} onChange={e=>setQuery(e.target.value)}/><select aria-label="Severity filter" value={severity} onChange={e=>setSeverity(e.target.value)}><option value="">All severities</option>{levels.map(level=><option key={level}>{level}</option>)}</select><select aria-label="Category filter" value={category} onChange={e=>setCategory(e.target.value)}><option value="">All categories</option>{[...new Set(items.map(i=>i.group))].map(g=><option key={g}>{g}</option>)}</select></div>
 {finding?<div className="inspector"><div className="finding-list">{visible.map(({finding:f,index})=><button key={index} aria-pressed={index===current.index} onClick={()=>{setSelected(index);setStatus("");}}><small>{f.code} · {f.severity}</small>{f.title}</button>)}</div><details className="evidence" open key={current.index}><summary>{finding.title}</summary><small>{current.group} · {report.intelligence.score.deductions.find(d=>d.code===finding.code)?.points??0} points per rule</small><h3>Evidence</h3><pre>{evidence}</pre><button onClick={async()=>{try{await navigator.clipboard.writeText(evidence);setStatus("Copied");}catch{setStatus("Select the evidence to copy it manually.");}}}>Copy evidence</button> <span role="status">{status}</span><h3>Recommended action</h3><p>{finding.recommendation}</p><h3>Verify with the team</h3><p>{report.intelligence.reviewer_questions.find(q=>q.code===finding.code)?.question}</p></details></div>:<p className="empty-state">No findings match these filters.</p>}</>;
}