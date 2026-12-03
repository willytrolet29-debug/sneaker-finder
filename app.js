let listings=[],favorites=JSON.parse(localStorage.getItem("sf_favs")||"[]"),onlyFav=false;
const $=id=>document.getElementById(id);
function money(v){return (Number(v)||0).toLocaleString("fr-FR",{maximumFractionDigits:2})+" €"}
function margin(d){return Number(d.resale||0)-Number(d.price||0)-Number(d.fees||0)}
function esc(s){return String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
function toast(s){$("toast").textContent=s;$("toast").style.display="block";setTimeout(()=>$("toast").style.display="none",2800)}
async function load(){
 try{let [a,b]=await Promise.all([fetch("/api/listings"),fetch("/api/stats")]);if(!a.ok||!b.ok)throw Error("API indisponible");let data=await a.json(),stats=await b.json();listings=data.items;$("apiStatus").textContent="Service en ligne";$("apiStatus").className="status ok";$("count").textContent=stats.count;$("avgMargin").textContent=money(stats.avg_margin);$("bestMargin");render()}
 catch(e){$("apiStatus").textContent="Service momentanément indisponible";$("apiStatus").className="status";$("count").textContent="—";$("avgMargin").textContent="—";$("empty").classList.remove("hidden")}
}
function render(){
 let q=$("q").value.toLowerCase(),s=$("source").value,z=$("size").value,b=Number($("budget").value)||Infinity;
 let rows=listings.filter(d=>(!q||d.name.toLowerCase().includes(q))&&(!s||d.source.toLowerCase()===s.toLowerCase())&&(!z||String(d.size)===z)&&Number(d.price)<=b&&(!onlyFav||favorites.includes(String(d.id))));
 rows.sort((a,b)=>margin(b)-margin(a));$("favCount").textContent=favorites.length;$("resultLabel").textContent=rows.length+" résultat(s)";$("listTitle").textContent=onlyFav?"Mes favoris":"Annonces disponibles";
 $("cards").innerHTML=rows.map(d=>{let href=d.url||"#";return `<article class="deal"><div class="shoe-art" aria-hidden="true">👟</div><div class="deal-body"><div class="deal-top"><h3>${esc(d.name)}</h3><span class="source">${esc(d.source)}</span></div><div class="meta">Pointure ${esc(d.size||"NC")} · ${esc(d.condition||"État non renseigné")}</div><div class="numbers"><div><small>ACHAT</small><b>${money(d.price)}</b></div><div><small>REVENTE EST.</small><b>${money(d.resale)}</b></div><div><small>MARGE NETTE*</small><b class="profit">${margin(d)>=0?"+":""}${money(margin(d))}</b></div></div><div class="card-actions"><a href="${esc(href)}" target="_blank" rel="noopener noreferrer">Voir annonce ↗</a><button data-fav="${esc(d.id)}">${favorites.includes(String(d.id))?"♥ Enregistré":"♡ Favori"}</button></div></div></article>`}).join("");
 $("empty").classList.toggle("hidden",rows.length>0);document.querySelectorAll("[data-fav]").forEach(btn=>btn.onclick=()=>{let id=btn.dataset.fav;favorites=favorites.includes(id)?favorites.filter(x=>x!==id):[...favorites,id];localStorage.setItem("sf_favs",JSON.stringify(favorites));render()});
}
["q","source","size","budget"].forEach(id=>$(id).addEventListener("input",()=>{onlyFav=false;render()}));$("searchBtn").onclick=()=>{onlyFav=false;render()};$("resetBtn").onclick=()=>{["q","source","size","budget"].forEach(id=>$(id).value="");onlyFav=false;render()};$("favBtn").onclick=()=>{onlyFav=!onlyFav;render()};$("refreshBtn").onclick=load;
function calc(){let n=Number($("sell").value||0)-Number($("buy").value||0)-Number($("fees").value||0);$("net").value=money(n)}["buy","sell","fees"].forEach(id=>$(id).oninput=calc);
$("year").textContent=new Date().getFullYear();calc();load();
