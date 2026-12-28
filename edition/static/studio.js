"use strict";
const $ = (selector, parent=document) => parent.querySelector(selector);
const all = (selector, parent=document) => Array.from(parent.querySelectorAll(selector));
const mode = document.body.dataset.mode;
const platform = navigator.userAgentData?.platform || navigator.platform || "";
const searchKey = /Mac|iPhone|iPad|iPod/i.test(platform) ? "⌘ K" : "Ctrl K";
if ($("#searchKey")) $("#searchKey").textContent = searchKey;
const preview = mode !== "staff";
const icon = name => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"></use></svg>`;
const esc = text => String(text).replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[ch]);
const zone = "Africa/Nairobi";
function clock(){
    const now = new Date();
    if ($("#fullDate")) $("#fullDate").textContent = now.toLocaleDateString("en-GB",{dateStyle:"full",timeZone:zone});
    $("#localTime").textContent = now.toLocaleTimeString("en-GB",{timeStyle:"short",timeZone:zone})+" EAT";
}
clock();
setInterval(clock, 15000);
const dialog = $("#overlay");
function modal(title, html){
    $("#modal-title").textContent = title;
    $("#modal-body").innerHTML = html;
    dialog.showModal();
    dialog.scrollTop = 0;
    const focus = $("input,select",dialog);
    if(focus) focus.focus();
}
dialog.addEventListener("click",e=>{
    if(e.target.closest("a")) dialog.close();
    if(e.target===dialog && !e.target.matches(":hover")) dialog.close();
});
function menu(open){
    $("#sidebar").classList.toggle("open",open);
    $("#veil").hidden = !open;
    $(".shell").inert = open;
    $(".mobile").setAttribute("aria-expanded",String(open));
    if(open) $(".brand").focus();
    else $(".mobile").focus();
}
$("#veil").onclick=()=>menu(false);
window.matchMedia("(min-width:1081px)").addEventListener("change",()=>{if(!$("#veil").hidden)menu(false)});
function search(){
    const sources = all("#sidebar a, .hero a, .quick>a").map(a=>[a.getAttribute("href"),a.innerText.trim().split("\n")[0],$("use",a)?.getAttribute("href").slice(3) || "arrow-right"]);
    if(preview) sources.push(["#journey","Laboratory workflow","workflow"],["#samples/received","Received samples","package-check"],["#samples/issues","Discrepancies","triangle-alert"],["#analysis/review","Review results","clipboard-check"]);
    const urls = sources.map(([href,label,glyph])=>[href,[label,glyph]]);
    modal("Search workspace",`<label>Find a service or register<input id="term" type="search" autocomplete="off"></label><div id="suggestions" aria-live="polite"></div>`);
    const input=$("#term");
    function suggest(){
        const q=input.value.trim().toLowerCase();
        const matches = Array.from(urls).filter(([, [label]])=>label.toLowerCase().includes(q));
        if(!preview && q){
            for(const [href,label,glyph] of sources){
                if(["/intake/register/","/intake/received/","/reports/"].includes(href) && !matches.some(x=>x[0].startsWith(href+"?"))) matches.unshift([href+"?q="+encodeURIComponent(input.value.trim().slice(0,80)),["Search · "+label,glyph]]);
            }
        }
        $("#suggestions").innerHTML=matches.map(([href,[label,glyph]])=>`<a class="suggest" href="${esc(href)}"><span class="tile">${icon(glyph)}</span>${esc(label)}${icon("arrow-up-right")}</a>`).join("") || "<p>No matching service. Try another term.</p>";
    }
    input.oninput=suggest;
    input.onkeydown=e=>{if(e.key==="Enter") $("#suggestions a")?.click()};
    suggest();
}
function filter(){
    const active=$("[data-queue][aria-current]");
    const priority=preview ? $("#filterline").dataset.priority : new URLSearchParams(location.search).get("priority");
    modal("Filter work queue",`<form id="criteria"><label class="field">Queue<select name="queue">${all("[data-queue]").map(a=>`<option value="${a.dataset.queue}" ${a===active?"selected":""}>${a.textContent}</option>`).join("")}</select></label><label>Priority<select name="priority"><option value="">All priorities</option><option value="urgent">Urgent</option><option value="routine">Routine</option></select></label><div class="actions"><button type="button" class="secondary" id="clear">Reset</button><button class="primary">Apply filters</button></div></form>`);
    const form=$("#criteria");
    form.elements.priority.value=priority || "";
    $("#clear").onclick=()=>{form.elements.queue.value="all";form.elements.priority.value=""};
    if(preview) form.onsubmit=e=>{
        e.preventDefault();
        $("#filterline").dataset.priority=form.elements.priority.value;
        active.dispatchEvent(new CustomEvent("apply",{detail:form.elements.queue.value}));
        dialog.close();
    };
}
const actions = {
    close:()=>dialog.close(),menu:()=>menu(true),search,filter,
    about:()=>modal("Explore AFA LIMS",`<p>This preview is separate from the laboratory database. The registers start empty. Nothing you type here will be submitted. Use no personal or operational details.</p><ol><li>Open <b>Start sampling</b> to walk through the intake form.</li><li>Follow the <b>Laboratory workflow</b> to see who acts at each stage.</li><li>Tap Search or press <b>${searchKey}</b> to find a service.</li></ol><p>${mode==="offline"?"For staff access, open your laboratory’s approved LIMS address in a browser. Use the demo sign-in link when available to try example roles.":"Use Staff sign in for an approved laboratory assignment."}</p><div class="actions"><a class="secondary" href="#help">Help centre</a><a class="primary" href="#journey">View workflow ${icon("arrow-right")}</a></div>`),
    privacy:()=>modal("Privacy and terms",$("#notices").innerHTML),
    account:()=>modal("Your account",`<p>${esc($(".identity").innerText)} · ${esc($(".location").innerText)}</p><div class="actions"><a class="secondary" href="${document.body.dataset.assignments}">Change assignment</a><a class="primary" href="${document.body.dataset.account}">My account</a></div>`),
    location:()=>modal("Laboratory",`<h3>${esc($(".location").innerText)}</h3><p>${preview?"Malaba Laboratory · Kenya":"Your site is linked to your assignment."}</p><p>East Africa Time · Africa/Nairobi</p>${!preview&&$(".identity")?`<div class="actions"><a class="primary" href="${document.body.dataset.assignments}">Choose assignment</a></div>`:""}`),
    notifications:()=>modal("Notifications",`<div class="empty"><span class="tile">${icon("bell")}</span><h3>No notifications</h3><p>Sign in to see updates and reminders for your role.</p></div>`),
    preferences:()=>{
        modal("Workspace settings",`<label class="field">Theme<select id="themeChoice"><option value="system">Use device setting</option><option value="light">Light</option><option value="dark">Dark</option></select></label><label class="field">Display density<select id="density"><option value="">Comfortable</option><option value="compact">Compact</option></select></label><p>Your browser remembers your theme when storage is available. Display density resets on reload. Times use the Nairobi time zone.</p><div class="actions"><button data-act="close" class="primary">Done</button></div>`);
        $("#themeChoice").value=appearance.choice;
        $("#themeChoice").onchange=e=>appearance.select(e.target.value);
        $("#density").value=document.body.classList.contains("compactMode")?"compact":"";
        $("#density").onchange=e=>document.body.classList.toggle("compactMode",Boolean(e.target.value));
    },
    print:()=>window.print(),
};
document.addEventListener("click",e=>{
    const btn=e.target.closest("[data-act]");
    if(!$("#veil").hidden && e.target.closest("#sidebar a,#sidebar button"))menu(false);
    if(btn) actions[btn.dataset.act]?.();
});
document.addEventListener("keydown",e=>{
    if(e.key==="Escape" && !$("#veil").hidden)menu(false);
    if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k"){
        e.preventDefault();
        if(!$("#veil").hidden)menu(false);
        if(!dialog.open)search();
    }
});
if(!preview){
    $("#errors")?.focus();
    if($("#print"))$("#print").onclick=actions.print;
    const connected=()=>$("#network").hidden=navigator.onLine;
    connected();
    window.addEventListener("online",connected);
    window.addEventListener("offline",connected);
    window.addEventListener("submit",e=>{
        if(!navigator.onLine){e.preventDefault();$("#network").scrollIntoView({block:"center"})}
    });
    if($("#expiry")){
        setTimeout(()=>$("#expiry").hidden=false, 13*60*1000);
        setTimeout(()=>location.replace(document.body.dataset.authUrl), 15*60*1000+1000);
        window.addEventListener("pageshow",e=>{if(e.persisted)location.reload()});
    }
}

if(!preview){
    let pending;
    function clearProgress(){
        clearTimeout(pending);
        $("#loading").hidden=true;
        $("#main").removeAttribute("aria-busy");
    }
    window.addEventListener("submit", e=>{
        if(e.defaultPrevented || e.target.target==="_blank")return;
        pending=setTimeout(()=>{
            $("#main").setAttribute("aria-busy","true");
            $("#loading").hidden=false;
        },350);
    });
    window.addEventListener("pageshow",clearProgress);
    window.addEventListener("offline",clearProgress);
}

for(const choice of all(".demoChoice")){
    choice.onclick=()=>{
        for(const item of all(".demoChoice"))item.setAttribute("aria-pressed",String(item===choice));
        $("#id_username").value=choice.dataset.address;
        $("#id_password").value=choice.dataset.example;
        $(".demoLogin .primary").focus();
    };
}

const metricPicker = $(".metricPicker");
if (metricPicker) {
    const choices = all('input[name="metric"]', metricPicker);
    const apply = $('button[type="submit"]', metricPicker.closest("form"));
    function showSelection() {
        const selected = choices.filter(choice => choice.checked);
        const count = selected.length;
        $("#metricCount").textContent = count === choices.length ? "All metrics" :
            count === 1 ? selected[0].nextElementSibling.textContent : count + " selected";
        apply.disabled = count === 0;
    }
    $(".metricActions", metricPicker).hidden = false;
    for (const id of ["selectMetrics", "clearMetrics"]) {
        $("#" + id).onclick = () => {
            choices.forEach(choice => choice.checked = id === "selectMetrics");
            showSelection();
        };
    }
    metricPicker.addEventListener("change", showSelection);
    window.addEventListener("pageshow", showSelection);
    showSelection();
}
