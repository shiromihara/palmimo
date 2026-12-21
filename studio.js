"use strict";
const $ = id => document.getElementById(id);
let token = sessionStorage.getItem("studioKey") || "";
let page = "gate", state = {album:[]}, quiet = false, current = null;
let busy = false, timer, viewing = 0, lastLine = "", previewURL = "", dismissed = -1;
let voiceCtx, voiceBank, source, lines = {};
const nowLabel = new Intl.DateTimeFormat("ja-JP", {hour:"2-digit", minute:"2-digit",hour12:false});
const listen = (id, fn) => $(id).addEventListener("click", fn);
const label = (id, text) => $(id).textContent = text;
function notice(message="") {
  label("notice", message);
  $("notice").hidden = !message;
}
function face(key="HAPPY") {
  const paths = {
    THINKING:["M132 108l26 -4","M174 130l15 -5"],
    SLEEP:["M133 108q12 12 24 0","M175 130a5 6 0 1 0 10 0a5 6 0 1 0-10 0"],
    ANGRY:["M132 96l24 15","M170 133q10-10 20 0"],
    LAUGH:["M133 94l23 12 -23 10","M164 126q16 30 32 0Z"],
    HEART:["M145 117C105 90 139 83 145 97C151 83 184 90 145 117Z","M169 127q11 14 22 0"],
    SURPRISED:["M145 94v20","M171 133a9 10 0 1 0 18 0a9 10 0 1 0-18 0"],
  };
  if (key==="LOVE") key="HEART";
  $("art").dataset.face=key;
  const pair = paths[key] || ["M132 113q13-28 26 0","M170 127q10 13 20 0"];
  $("eye").setAttribute("d",pair[0]);
  $("eye").setAttribute("fill", key==="HEART" ? "#ff9278" : "none");
  $("mouth").setAttribute("d",pair[1]);
}
function stopVoice() {
  if (source) { try {source.stop()} catch {} source=null; }
}
function unlockSound() {
  if (quiet) return;
  try {
    voiceCtx ||= new (window.AudioContext || window.webkitAudioContext)();
    voiceCtx.resume().catch(()=>{});
    voiceBank ||= fetch("/voices.wav").then(r=>r.arrayBuffer()).then(b=>voiceCtx.decodeAudioData(b)).catch(()=>null);
  } catch {}
}
async function playVoice(name,key) {
  const bank=await voiceBank;
  if (!bank || key!==lastLine || !lines[name] || page!=="playing") return;
  stopVoice();
  source=voiceCtx.createBufferSource();
  source.buffer=bank;
  source.connect(voiceCtx.destination);
  source.start(0,lines[name].offset/24000,lines[name].samples/24000);
}
function clearPreview() {
  $("view").hidden=true;
  $("preview").removeAttribute("src");
  if (previewURL) URL.revokeObjectURL(previewURL);
  previewURL="";
}
function releaseResult() {
  if (current) current.urls.forEach(url=>URL.revokeObjectURL(url));
  current=null;
  $("strip").removeAttribute("src");
  $("save").removeAttribute("href");
  $("choices").replaceChildren();
}
function show(next) {
  if (page!==next) {
    ++viewing;
    if (page==="result") releaseResult();
    if (page==="gallery") $("roll").replaceChildren();
    if (page==="playing") { stopVoice();clearPreview();lastLine=""; }
    if ($("confirm").open) $("confirm").close();
    window.scrollTo(0,0);
  }
  page=next;
  for(const id of ["gate","home","playing","result","gallery"]) $(id).hidden=(id!==page);
  $("stage").hidden=page==="result"||page==="gallery";
  $("stage").classList.toggle("live",page==="playing");
  const guest=page==="gate";
  $("ticket").hidden=!guest;
  $("shelf").hidden=guest || page==="playing" || page==="gallery";
  $("leave").hidden=guest || page==="playing";
  if(page!=="playing") face();
  if (guest) label("status","同じWi-Fiから接続してください");
  else if (state.demo) label("status","デモ ／ カメラ・実機は使いません");
  else label("status",state.camera?"撮影中 ／ 音声の録音なし":"カメラはオフです");
}
function logout() {
  clearTimeout(timer);
  sessionStorage.removeItem("studioKey");
  token="";dismissed=-1;state={album:[]};
  $("pin").value="";label("count","0");
  show("gate");
}
async function call(path, body, binary=false) {
  const headers={};
  if(token) headers.Authorization="Bearer "+token;
  if(body) headers["Content-Type"]="application/json";
  const control=new AbortController();
  const alarm=setTimeout(()=>control.abort(),5500);
  try {
    const r=await fetch("/api/"+path, {method:body?"POST":"GET",headers,
      body:body?JSON.stringify(body):undefined,signal:control.signal,cache:"no-store"});
    if (r.status===401) { logout();throw Error("Portalの最新のコードで、もう一度入室してください。"); }
    if(!r.ok) {
      const detail=await r.json().catch(()=>({}));
      throw Error(detail.error || (r.status===404?"撮影データが見つかりません。":"接続を確認してください。"));
    }
    return binary ? await r.blob() : await r.json();
  } catch (e) {
    if(e instanceof TypeError || e.name==="AbortError") throw Error("接続を確認中です。Wi-Fiとアプリの起動状態をご確認ください。");
    throw e;
  } finally {clearTimeout(alarm)}
}

function backHome(message="") {
  dismissed=state.number;
  notice(message);
  show("home");
  $("start").querySelector("span").textContent=state.demo?"デモであそぶ":"撮影してあそぶ";
  label("label",state.demo?"約21秒・見本の3コマ":"約21秒・写真3枚");
  label("privacy",state.demo?"デモではカメラを使いません。イラストが3枚並びます。":
    "写る人に確認してから撮影してください。写真は本体に最長30分。アプリの停止で消えます。");
}
async function renderPlay() {
  const s=state;
  show("playing");
  const stopping=s.phase==="stopping";
  $("stop").disabled=stopping;
  const cue=lines[s.cue];
  label("speech",stopping?"おしまいにするね":cue?cue.caption:"じゅんびしてるよ…");
  face(s.face);
  const key=s.number+"-"+s.cue;
  if (cue && s.phone_audio && key!==lastLine && !stopping) {
    lastLine=key;
    playVoice(s.cue,key).catch(()=>{});
  }
  if(stopping) stopVoice();
  document.querySelectorAll(".track b").forEach((item,i)=>{
    const beat=s.cue==="victory"||s.cue==="snap"?3:s.panel;
    item.className=beat===i?"on":beat>i?"past":"";
  });
  label("hint",(s.warning || "")+(s.camera?"みんなの顔が入るように並んでね。":s.demo?"デモで対戦中":s.photos?"":"撮影なしで対戦中"));
  if (s.has_preview && s.camera && !stopping) {
    const blob=await call("preview",null,true).catch(()=>null);
    if(!blob || page!=="playing" || state!==s) return;
    const url=URL.createObjectURL(blob);
    $("preview").src=url;
    $("view").hidden=false;
    if(previewURL) URL.revokeObjectURL(previewURL);
    previewURL=url;
  } else {clearPreview()}
}

// The original JPEG stays unmodified. The comic is drawn on this phone only.
function canvas(w,h) {
  const el=document.createElement("canvas");
  el.width=w; el.height=h;
  return el.getContext("2d");
}
function text(ctx, value, x,y,size,fill="#202a44",align="left") {
  ctx.fillStyle=fill;ctx.textAlign=align;
  ctx.font="900 "+size+"px 'Hiragino Maru Gothic ProN','Hiragino Sans',sans-serif";
  ctx.fillText(value,x,y);
}
function box(ctx,x,y,w,h,fill,stroke="",r=0) {
  ctx.beginPath();
  if (ctx.roundRect) ctx.roundRect(x,y,w,h,r); else ctx.rect(x,y,w,h);
  ctx.fillStyle=fill;ctx.fill();
  if(stroke) {ctx.lineWidth=6;ctx.strokeStyle=stroke;ctx.stroke()}
}
function demoArt(i) {
  const c=canvas(800,600);
  box(c,0,0,800,600,["#97dfd1","#f9b595","#ffe086"][i]);
  const dot=(x,y,r,fill)=>{c.fillStyle=fill;c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.fill()};
  c.save(); c.translate(400,310); c.rotate([0,-.18,.12][i]);
  for(const k of [-1,1]) {
    dot(k*132,-108,66,"#1c3048");dot(k*132,-108,40,"#f69784");
  }
  dot(0,0,184,"#fff4d8");
  for(const k of [-1,1]) {
    dot(k*80,-16,46,"#1c3048");dot(k*80,-23,i===0?12:18,"#fff");
    dot(k*121,43,20,"#ff9586");
  }
  dot(0,27,17,"#1c3048");
  if(i===0) box(c,-36,73,72,10,"#1c3048","",5);
  else if(i===1) {dot(0,88,40,"#1c3048");dot(0,115,28,"#ff8366")}
  else {c.beginPath();c.arc(0,65,66,0,Math.PI);c.fillStyle="#1c3048";c.fill();dot(0,104,25,"#ff7c73")}
  c.restore();
  text(c,"SAMPLE",32,63,27);
  return c.canvas.toDataURL("image/jpeg",.94);
}
async function loadImage(url) {
  const img=new Image(); img.src=url; await img.decode();return img;
}
async function comic(meta,urls) {
  const imgs=await Promise.all(urls.map(loadImage));
  const c=canvas(1200,1540), navy="#202a44", cream="#fff8ea";
  box(c,0,0,1200,1540,cream);
  text(c,"にらめっこ写真館",50,89,61);
  const day=new Date(meta.at), z=n=>String(n).padStart(2,"0");
  text(c,day.getFullYear()+"."+z(day.getMonth()+1)+"."+z(day.getDate()),1145,86,34,navy,"right");
  const frames=[[48,138,538,404],[614,138,538,404],[48,602,1104,828]];
  frames.forEach(([x,y,w,h],i)=>{
    const img=imgs[i], k=Math.min(w/img.width,h/img.height);
    const width=img.width*k,height=img.height*k;
    box(c,x,y,w,h,navy,navy,4);
    c.drawImage(img,x+(w-width)/2,y+(h-height)/2,width,height);
    const words=["① じーっ","② あっぷっぷ！","③ まいりました！"];
    const tw=[213,304,350][i];
    box(c,x+14,y+h-35,tw,65,["#83ded0","#ffdc65","#ff907a"][i],navy,29);
    text(c,words[i],x+14+tw/2,y+h+10,34,navy,"center");
  });
  text(c,meta.demo?"PALMIMO  /  SAMPLE":"PALMIMO  /  PHOTO CLUB",1146,1503,26,navy,"right");
  return await new Promise((resolve,reject)=>c.canvas.toBlob(
    b=>b?resolve(b):reject(Error("3コマの作成に失敗しました。")),"image/jpeg",.94));
}
function choose(n) {
  if(!current || !current.urls[n]) return;
  const url=current.urls[n];
  $("strip").src=url;
  $("strip").alt=n?"にらめっこ "+n+"枚目":"にらめっこの3コマ写真";
  $("save").href=url;
  $("save").download="palmimo-"+current.meta.at+"-"+(n||"comic")+".jpg";
  $("save").querySelector("span").textContent=n?"この1枚を保存":"3コマを保存";
  [...$("choices").children].forEach((b,i)=>b.setAttribute("aria-pressed",String(i===n)));
}
async function result(meta) {
  notice();show("result");
  const start=++viewing;
  releaseResult();
  label("resultTitle","写真を並べています…");
  label("resultNote",""); $("save").hidden=true;
  const images=meta.demo?[0,1,2].map(demoArt):
    await Promise.all([0,1,2].map(i=>call("photo/"+meta.id+"/"+i,null,true)));
  if(viewing!==start) return;
  const urls=images.map(img=>meta.demo?img:URL.createObjectURL(img));
  current={meta,urls};
  let sheet;
  try {sheet=await comic(meta,urls)} catch {sheet=null}
  if(viewing!==start) return;
  urls.unshift(sheet?URL.createObjectURL(sheet):"");
  label("resultTitle",meta.demo?"見本の3コマ":"きみの かち！");
  label("resultNote",!meta.detected?"顔を見つけられず、明るさとブレで選びました。":"★ はパルミモのおすすめ。1枚ずつでも保存できます。");
  ["3コマ","1枚目","2枚目","3枚目"].forEach((name,i)=>{
    const b=document.createElement("button");
    b.textContent=(i===meta.best+1?"★ ":"")+name;
    b.disabled=!urls[i];
    b.onclick=()=>choose(i);
    $("choices").append(b);
  });
  $("save").hidden=false;
  choose(sheet?0:meta.best+1);
  if(!sheet) notice("3コマを作れませんでした。1枚ずつ保存できます。");
}
async function gallery() {
  notice();show("gallery");
  const v=++viewing;
  $("roll").replaceChildren();
  if (!state.album.length) {
    const p=document.createElement("p");p.textContent="まだ写真はありません。";
    $("roll").append(p);
  }
  for (const meta of state.album) {
    const button=document.createElement("button"), img=new Image();
    button.append(img,document.createTextNode(nowLabel.format(meta.at)+" の対戦"));
    img.alt="第"+meta.number+"回";
    button.onclick=()=>result(meta).catch(e=>backHome(e.message));
    $("roll").append(button);
    if (meta.demo) img.src=demoArt(meta.best);
    else {
      const blob=await call("photo/"+meta.id+"/"+meta.best,null,true).catch(()=>null);
      if(v!==viewing) return;
      if (!blob) {button.remove(); continue}
      const url=URL.createObjectURL(blob);
      img.onload=img.onerror=()=>URL.revokeObjectURL(url);
      img.src=url;
    }
  }
}
async function refresh() {
  if(!token || busy) return;
  busy=true;
  clearTimeout(timer);
  try {
    const s=await call("state");
    if(!token) return;
    const previous=state;
    if($("notice").textContent.startsWith("接続を確認中です")) notice();
    state=s;label("count",String(s.album.length));
    if(s.phase==="playing" || s.phase==="stopping") {
      notice();await renderPlay();
    } else if (page==="playing"||page==="gate"||s.number!==previous.number) {
      if(s.phase==="done" && s.result && dismissed!==s.number && s.album.find(m=>m.id===s.result)) {
        await result(s.album.find(m=>m.id===s.result));
      } else {
        backHome(s.phase==="error"?s.error:"");
        if(s.phase==="done" && !s.photos) {
          label("lead","まいりました！ もういっかい、しょうぶしよう。");face("HEART");
        }
      }
    } else if(page==="result" && current && !s.album.some(m=>m.id===current.meta.id)) {
      backHome("写真を本体から削除しました。");
    } else if(page==="gallery" && previous.album.length!==s.album.length) await gallery();
  } catch(e) {notice(e.message)}
  finally {busy=false; if(token) timer=setTimeout(refresh,page==="playing"?165:2300)}
}
async function begin(photos) {
  if(!token || page!=="home") return;
  unlockSound();notice();
  $("start").disabled=$("play").disabled=true;
  try {
    await call("start",{photos,quiet});
    label("speech","じゅんびしてるよ…");
    $("stop").disabled=false;
    show("playing");
    await refresh();
  } catch(e){notice(e.message)}
  finally {$("start").disabled=$("play").disabled=false}
}
$("entry").onsubmit=async event=>{
  event.preventDefault();notice();
  try {
    const response=await call("login",{pin:$("pin").value});
    token=response.token;
    sessionStorage.setItem("studioKey",token);$("pin").value="";
    await refresh();
  }catch(e){notice(e.message)}
};
listen("start",()=>begin(true));
listen("play",()=>begin(false));
listen("mute",()=>{
  quiet=!quiet;
  $("mute").setAttribute("aria-pressed",String(quiet));
  $("mute").querySelector("span").textContent=quiet?"声なし":"声あり";
});
listen("stop",async ()=>{
  stopVoice();
  try {await call("cancel",{});await refresh()}catch(e){notice(e.message)}
});
listen("shelf",()=>gallery().catch(e=>notice(e.message)));
for (const id of ["back","again","newGame"]) listen(id,()=>backHome());
listen("delete",()=>{if(current)$("confirm").showModal()});
listen("keep",()=>$("confirm").close());
listen("accept",async ()=>{
  $("confirm").close();
  if(!current) return;
  try {
    const key=current.meta.id;await call("delete",{id:key});
    state.album=state.album.filter(m=>m.id!==key);label("count",String(state.album.length));
    backHome("3枚を削除しました。");await refresh();
  }catch(e){notice(e.message)}
});
listen("leave",()=>{logout();notice("退室しました。写真をすぐに消すにはPortalでアプリを停止してください。")});
window.addEventListener("pagehide",()=>{stopVoice();clearPreview()});
window.addEventListener("pageshow",e=>{if(e.persisted)location.reload()});
(async function init(){
  show("gate");
  try {
    lines=await fetch("/lines.json").then(r=>r.json());
    const info=await call("info");
    if(info.demo) document.querySelector("#gate p").textContent="撮影なしのデモです。ターミナルに表示された6桁を入力してください。";
    if(token) await refresh();
  } catch(e){notice(e.message)}
})();
