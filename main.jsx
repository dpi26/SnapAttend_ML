import React, {useEffect, useState} from "react";
import {createRoot} from "react-dom/client";
import "./style.css";

const API = "http://127.0.0.1:5000/api";
function App(){
  const [token,setToken]=useState(localStorage.getItem("token")||"");
  const [user,setUser]=useState(JSON.parse(localStorage.getItem("user")||"null"));
  const [page,setPage]=useState("home"), [message,setMessage]=useState("");
  const [subjects,setSubjects]=useState([]), [records,setRecords]=useState([]);
  const [email,setEmail]=useState(""), [password,setPassword]=useState(""), [name,setName]=useState(""), [role,setRole]=useState("student");
  const [subject,setSubject]=useState(""), [className,setClassName]=useState(""), [section,setSection]=useState("");
  const [selected,setSelected]=useState("");
  const headers={"Authorization":`Bearer ${token}`};
  async function api(path, opts={}) {
    const r=await fetch(API+path,{...opts,headers:{...(opts.body instanceof FormData?{}:{"Content-Type":"application/json"}),...(opts.headers||{}),...(token?headers:{})}});
    const d=await r.json(); if(!r.ok) throw Error(d.error||"Request failed"); return d;
  }
  async function auth(path){
    try{
      const d=await api(path,{method:"POST",body:JSON.stringify(path.endsWith("register")?{name,email,password,role}:{email,password})});
      if(path.endsWith("login")){localStorage.setItem("token",d.token);localStorage.setItem("user",JSON.stringify(d.user));setToken(d.token);setUser(d.user);setPage("dashboard");}
      else setMessage("Account created. Please log in.");
    }catch(e){setMessage(e.message)}
  }
  async function load(){
    try{const s=await api("/subjects");setSubjects(s.subjects);const a=await api("/attendance");setRecords(a.records)}catch(e){setMessage(e.message)}
  }
  useEffect(()=>{if(token)load()},[token]);
  async function addSubject(e){e.preventDefault();try{await api("/subjects",{method:"POST",body:JSON.stringify({subject,class_name:className,section})});setMessage("Subject added");setSubject("");setClassName("");setSection("");load()}catch(e){setMessage(e.message)}}
  async function enroll(e){e.preventDefault();const f=new FormData(e.target);try{const d=await api("/biometrics/enroll",{method:"POST",body:f});setMessage(d.message)}catch(err){setMessage(err.message)}}
  async function mark(e){e.preventDefault();const f=new FormData(e.target);try{const d=await api("/attendance/verify",{method:"POST",body:f});setMessage(d.message);load()}catch(err){setMessage(err.message)}}
  function logout(){localStorage.clear();setToken("");setUser(null);setPage("home");setMessage("")}
  return <><header><div className="brand"><span className="logo">▣</span> SnapAttend</div><nav><button onClick={()=>setPage("home")}>Home</button>{token&&<button onClick={()=>{setPage("dashboard");load()}}>Dashboard</button>}{token&&<button className="outline" onClick={logout}>↪ Logout</button>}</nav></header>
  {page==="home" ? <main className="hero"><section><small>AI-POWERED ATTENDANCE</small><h1>Attendance made<br/><em>smart & simple.</em></h1><p>SnapAttend combines face recognition, voice verification and intelligent attendance management for modern classrooms.</p><div className="actions"><button className="primary" onClick={()=>{setRole("student");setPage("login")}}>Student Login</button><button className="soft" onClick={()=>{setRole("teacher");setPage("login")}}>Teacher Login</button></div><div className="features">♧ Smart verification · Digital reports · Secure access</div></section><aside className="scan"><div className="scanbox"><small>LIVE FACE SCAN <b>● DEMO</b></small><div className="face"><span>◡</span></div><small>AI verification interface <b>Ready to scan</b></small></div></aside></main>:page==="login"?<main className="auth"><h2>{role==="student"?"Student":"Teacher"} account</h2><p>Sign in or create an account to continue.</p><input placeholder="Full name (for registration)" value={name} onChange={e=>setName(e.target.value)}/><input placeholder="Email" value={email} onChange={e=>setEmail(e.target.value)}/><input placeholder="Password" type="password" value={password} onChange={e=>setPassword(e.target.value)}/><div className="actions"><button className="primary" onClick={()=>auth("/auth/login")}>Login</button><button className="soft" onClick={()=>auth("/auth/register")}>Create account</button></div><button onClick={()=>setPage("home")}>Back</button></main>:<main className="workspace"><small>YOUR WORKSPACE</small><h1>Hello, {user?.name||"there"}</h1><p>Manage your {user?.role} activities from one place.</p><div className="columns">{user?.role==="teacher"?<><section className="panel"><h3>▱ Add class subject</h3><form onSubmit={addSubject}><input required placeholder="Subject name" value={subject} onChange={e=>setSubject(e.target.value)}/><input required placeholder="Class / semester" value={className} onChange={e=>setClassName(e.target.value)}/><input required placeholder="Section" value={section} onChange={e=>setSection(e.target.value)}/><button className="primary full">Add Subject</button></form></section><section className="panel"><h3>▣ Attendance reports</h3><button className="soft full" onClick={load}>Refresh records</button><Records records={records}/></section></>:<><section className="panel"><h3>Face & voice enrollment</h3><p>Enroll a clear face photo and a short voice sample before taking attendance.</p><form onSubmit={enroll} encType="multipart/form-data"><label>Face photo<input required type="file" name="face" accept="image/*"/></label><label>Voice sample<input required type="file" name="voice" accept="audio/*"/></label><button className="primary full">Enroll biometrics</button></form></section><section className="panel"><h3>▣ Take attendance</h3><form onSubmit={mark} encType="multipart/form-data"><select required name="subject_id" value={selected} onChange={e=>setSelected(e.target.value)}><option value="">Select subject</option>{subjects.map(s=><option value={s.id} key={s.id}>{s.subject} · {s.class_name} · {s.section}</option>)}</select><label>Capture/upload face image<input required type="file" name="face" accept="image/*" capture="user"/></label><label>Record/upload voice sample<input required type="file" name="voice" accept="audio/*"/></label><button className="primary full">Verify & mark attendance</button></form></section><section className="panel wide"><h3>My attendance</h3><Records records={records}/></section></>}</div>{message&&<p className="message">{message}</p>}</main>}
  {message&&page!=="dashboard"&&<p className="toast">{message}</p>}</>;
}
function Records({records}){return <div className="records">{records.length?records.map((r,i)=><div className="record" key={i}><b>{r.subject}</b><span>{r.student||"You"} · {r.date} · {r.time}</span><strong>{r.status}</strong></div>):<p>No attendance records yet.</p>}</div>}
createRoot(document.getElementById("root")).render(<App/>);
