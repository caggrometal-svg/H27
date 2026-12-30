(() => {
"use strict";
localStorage.removeItem("h27_api_key");
localStorage.removeItem("h27_provider");
localStorage.removeItem("h27_model");
const isLocalApp=["localhost","127.0.0.1"].includes(window.location.hostname);
const API_BASE=isLocalApp?"https://h27.onrender.com":"";
const apiUrl=path=>API_BASE+path;
const $=id=>document.getElementById(id),form=$("chat-form"),input=$("message"),conversation=$("conversation"),pending=$("pending"),send=$("send");
function syncViewport(){const vv=window.visualViewport;if(vv){document.documentElement.style.setProperty("--h27-viewport-height",vv.height+"px");document.documentElement.style.setProperty("--h27-viewport-top",vv.offsetTop+"px");}else{document.documentElement.style.setProperty("--h27-viewport-height",window.innerHeight+"px");}}
syncViewport();window.addEventListener("resize",syncViewport,{passive:true});if(window.visualViewport){window.visualViewport.addEventListener("resize",syncViewport,{passive:true});window.visualViewport.addEventListener("scroll",syncViewport,{passive:true});}
let history=[];try{history=JSON.parse(localStorage.getItem("h27_history")||"[]");}catch(_){}
const AI_NAME_KEY="h27_ai_name";
let aiName=(localStorage.getItem(AI_NAME_KEY)||"H27").trim().slice(0,32)||"H27";
const nameDialog=$("name-dialog"),nameInput=$("ai-name"),nameForm=$("name-form");
function openNameDialog(){nameInput.value=aiName;nameDialog.hidden=false;requestAnimationFrame(()=>{nameInput.focus();nameInput.select();});}
function saveAiName(value){aiName=(value||"").trim().replace(/\s+/g," ").slice(0,32)||"H27";try{localStorage.setItem(AI_NAME_KEY,aiName);}catch(_){}nameDialog.hidden=true;document.querySelectorAll(".message.assistant .message-meta").forEach(node=>{node.textContent=aiName;});}
nameForm.addEventListener("submit",e=>{e.preventDefault();saveAiName(nameInput.value);});
$("rename-ai").addEventListener("click",openNameDialog);
function status(t,mode){$("status-text").textContent=t;$("status").className="status"+(mode?" "+mode:"");}
function save(){try{localStorage.setItem("h27_history",JSON.stringify(history.slice(-30)));}catch(_){}}
function append(role,content,sources=[],confidence=null,metadata=null){
 const card=document.createElement("article");card.className="message "+role;const meta=document.createElement("div");meta.className="message-meta";meta.textContent=role==="user"?"CONSULTA":aiName;
 const body=document.createElement("div");body.className="message-body";body.textContent=content;card.append(meta,body);
 if(role==="assistant"&&sources.length){const d=document.createElement("details"),s=document.createElement("summary"),box=document.createElement("div");d.className="sources-disclosure";s.textContent="Fuentes clasificadas ("+sources.length+")";box.className="sources";
 sources.forEach((x,i)=>{try{const u=new URL(x.url);if(!["http:","https:"].includes(u.protocol))return;const a=document.createElement("a");a.className="source-link";a.href=u.href;a.target="_blank";a.rel="noopener noreferrer";a.textContent=(i+1)+". "+x.title+" ["+x.tipo+"] · peso "+x.peso;box.append(a);}catch(_){}});d.append(s,box);card.append(d);}
 if(role==="assistant"&&confidence){const d=document.createElement("details"),s=document.createElement("summary"),pre=document.createElement("pre");d.className="sources-disclosure";s.textContent="CONFIANZA · "+confidence.level+" ("+confidence.score+")";pre.className="confidence-breakdown";pre.textContent=JSON.stringify(confidence,null,2);d.append(s,pre);card.append(d);}
 if(role==="assistant"&&metadata){const line=document.createElement("div");line.className="research-meta";const skipped=metadata.research_status==="skipped";const provider=skipped?"no consultado":metadata.research_provider||"Sin proveedor";const tor=metadata.tor_status||"disabled";const torLabel=skipped?"TOR · no consultado":tor==="ok"?"TOR · Ahmia consultado":tor==="empty"?"TOR · conectado; sin coincidencias":tor==="unavailable"?"TOR · sin conexión":"TOR · desactivado";line.textContent="INTERNET · "+provider+"  |  "+torLabel;card.append(line);}
 conversation.append(card);conversation.scrollTo({top:conversation.scrollHeight,behavior:"smooth"});
}
async function health(){
 try{const r=await fetch(apiUrl("/health"),{cache:"no-store",signal:AbortSignal.timeout(15000)});if(!r.ok)throw Error("HTTP "+r.status);await r.json();status("Motor conectado · Python","active");return true;}
 catch(_){status("Reconectando servidor…","error");return false;}
}
health();
setInterval(()=>{if(document.visibilityState==="visible")health();},4*60*1000);
document.addEventListener("visibilitychange",()=>{if(document.visibilityState==="visible")health();});
window.addEventListener("online",()=>health());
window.addEventListener("offline",()=>status("Sin Internet en el dispositivo","error"));
$("settings-open")?.addEventListener("click",()=>{const el=$("engine-info");if(el)el.hidden=!el.hidden;});
form.addEventListener("submit",async e=>{
 e.preventDefault();const message=input.value.trim();if(!message||send.disabled)return;
 append("user",message);history.push({role:"user",content:message});save();input.value="";input.style.height="auto";send.disabled=true;pending.hidden=false;status("Conectando con H27…","");
 try{
  let data,lastError;
  const waits=[0,4000,8000,12000];
  for(let attempt=0;attempt<waits.length;attempt++){
   if(waits[attempt]){status("Servidor despertando; reintentando…","");await new Promise(resolve=>setTimeout(resolve,waits[attempt]));}
   try{
    const r=await fetch(apiUrl("/chat"),{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({message,history:history.slice(-8,-1)}),signal:AbortSignal.timeout(90000)});
    if(r.ok){data=await r.json();break;}
    if(r.status===429){const retry=Math.min(60,Math.max(1,Number(r.headers.get("Retry-After")||1)));lastError=Error("H27 está limitando consultas. Reintento en "+retry+" s.");if(attempt<waits.length-1){await new Promise(resolve=>setTimeout(resolve,retry*1000));continue;}throw lastError;}
    lastError=Error("HTTP "+r.status);if(r.status<500)throw lastError;
   }catch(err){lastError=err;if(["AbortError","TypeError","TimeoutError"].includes(err?.name)){status("Conexión lenta; H27 sigue intentando…","");}else if(attempt===waits.length-1)throw err;}
  }
  if(!data)throw lastError||Error("Servidor no disponible");
  append("assistant",data.answer||"No hay resultado.",data.sources||[],data.confidence||null,data);history.push({role:"assistant",content:data.answer||""});save();
  const tor=data.tor_status||"disabled";const searchLabel=data.research_status==="skipped"?"Conversación local · sin búsqueda web":data.research_status==="unavailable"?"Búsqueda no disponible":tor==="ok"?"Internet + Tor · Ahmia consultado":tor==="empty"?"Internet activo · Tor conectado; sin coincidencias":tor==="unavailable"?"Internet activo · Tor sin conexión":"Internet activo · Tor desactivado";
  status(searchLabel,data.research_status==="unavailable"?"error":"active");
 }catch(err){const msg="No pude completar el análisis. "+(err.message||"Error de conexión.")+" La consulta no se dio por realizada.";append("assistant",msg);history.push({role:"assistant",content:msg});save();status("Conexión interrumpida","error");}
 finally{pending.hidden=true;send.disabled=false;input.focus();}
});
input.addEventListener("input",()=>{input.style.height="auto";input.style.height=Math.min(input.scrollHeight,112)+"px";});
input.addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();form.requestSubmit();}});
history.slice(-30).forEach(x=>append(x.role,x.content));
if(!localStorage.getItem(AI_NAME_KEY))openNameDialog();
})();
