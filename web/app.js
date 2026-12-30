(() => {
"use strict";
localStorage.removeItem("h27_api_key");
localStorage.removeItem("h27_provider");
localStorage.removeItem("h27_model");
// Capacitor server.url points to the Render origin; relative requests stay same-origin in web and APK.
const $=id=>document.getElementById(id),form=$("chat-form"),input=$("message"),conversation=$("conversation"),pending=$("pending"),send=$("send");
// Follow Android WebView's visual viewport so the composer remains above the soft keyboard.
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
 if(role==="assistant"&&metadata){const line=document.createElement("div");line.className="research-meta";const provider=metadata.research_provider||"Sin proveedor";const tor=metadata.tor_status||"disabled";const torLabel=tor==="ok"?"TOR · Ahmia consultado":tor==="empty"?"TOR · conectado; sin coincidencias":tor==="unavailable"?"TOR · sin conexión":"TOR · desactivado";line.textContent="INTERNET · "+provider+"  |  "+torLabel;card.append(line);}
 conversation.append(card);conversation.scrollTo({top:conversation.scrollHeight,behavior:"smooth"});
}
async function health(){status("Comprobando motor propio...","");try{const r=await fetch("/health",{cache:"no-store"});if(!r.ok)throw Error();const d=await r.json();status("Motor local · Python","active");}catch(_){status("Servidor no disponible","error");}}
$("settings-open")?.addEventListener("click",()=>{const el=$("engine-info");if(el)el.hidden=!el.hidden;});
form.addEventListener("submit",async e=>{e.preventDefault();const message=input.value.trim();if(!message||send.disabled)return;append("user",message);history.push({role:"user",content:message});save();input.value="";input.style.height="auto";send.disabled=true;pending.hidden=false;status("Analizando con reglas explícitas...","");
try{
 let r,data,lastError;for(const delay of [0,2000,5000,10000]){if(delay){status("H27 está despertando...","");await new Promise(resolve=>setTimeout(resolve,delay));}
 try{r=await fetch("/chat",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({message,history:history.slice(-8,-1)}),signal:AbortSignal.timeout(45000)});if(r.ok){data=await r.json();break;}lastError=Error("HTTP "+r.status);}catch(err){lastError=err;}
 }
 if(!data)throw lastError||Error("Servidor no disponible");
 append("assistant",data.answer||"No hay resultado.",data.sources||[],data.confidence||null,data);history.push({role:"assistant",content:data.answer||""});save();const tor=data.tor_status||"disabled";const searchLabel=data.research_status==="unavailable"?"Búsqueda no disponible":tor==="ok"?"Internet + Tor · Ahmia consultado":tor==="empty"?"Internet activo · Tor conectado; sin coincidencias":tor==="unavailable"?"Internet activo · Tor sin conexión":"Internet activo · Tor desactivado";status(searchLabel,data.research_status==="unavailable"?"error":"active");
}catch(err){const msg="No pude completar el análisis. "+(err.message||"Error de conexión.")+" No asumiré que la búsqueda se realizó.";append("assistant",msg);history.push({role:"assistant",content:msg});save();status("Conexión interrumpida","error");}
finally{pending.hidden=true;send.disabled=false;input.focus();}});
input.addEventListener("input",()=>{input.style.height="auto";input.style.height=Math.min(input.scrollHeight,112)+"px";});
input.addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();form.requestSubmit();}});
history.slice(-30).forEach(x=>append(x.role,x.content));
if(!localStorage.getItem(AI_NAME_KEY))openNameDialog();
health();
})();
