"use strict";
(() => {
const page = $("#page");
const landing = $("#overview");
const title = key => $('[data-section="'+key+'"]')?.innerText.trim();
const link = (path,text,glyph="arrow-right",style="primary")=>`<a class="${style}" href="#${path}">${icon(glyph)}${text}</a>`;
const crumb = (label="Overview",route="overview")=>`<div class="breadcrumb">${link(route,label,"arrow-left","textlink")}</div>`;
const head = (name,desc,action="")=>`<div class="pagehead"><div><h1>${name}</h1><p>${desc}</p></div>${action}</div>`;
const print = `<button class="secondary" data-act="print">${icon("printer")} Print</button>`;
const registers = {
  requests: {
    desc:"Field records and samples sent to reception.", icon:"clipboard-list",
    action:["new","Start sampling","plus"], columns:"Reference|Consignment|Priority|Due date|Status",
    tabs:{submitted:["Submitted","No registered samples","Sampling records will appear here."],drafts:["Drafts","No saved drafts","Private drafts are available to their owners in the staff workspace."]},
    next:["journey/0","How sampling works"]
  },
  samples:{
    desc:"Follow each field sample from declaration to the laboratory.", icon:"test-tubes",
    action:["receive","Receive a sample","package-plus"],columns:"Field code|Laboratory ID|Commodity|Due date|Status",
    tabs:{expected:["Expected","No expected arrivals","Saving a field sample for reception creates an expected arrival."],received:["Received","No samples received yet","Physical receipt creates a unique laboratory ID and custody entry."],issues:["Discrepancies","No unresolved discrepancies","Differences stay on hold until an independent decision."]},
    next:["scan","Check a label"]
  },
  analysis:{
    desc:"Assigned work, technical checks and release decisions.",icon:"microscope",
    action:["checks/analysis","Worksheet checklist","list-checks"], columns:"Laboratory ID|Service|Method|Instrument|Status",
    tabs:{assigned:["In analysis","No assigned worksheets","Eligible samples need a method, equipment and an authorised analyst."],review:["Review","No results awaiting review","An independent reviewer checks the raw evidence and quality controls."],release:["Release","No reports awaiting release","Only approved results can reach a signatory."]},
    next:["journey/3","Explore laboratory work"]
  },
  reports:{
    desc:"Find the current authorised issue and check delivery separately.",icon:"file-check-2",
    action:["checks/reports","Report checklist","list-checks"],columns:"Report ID|Reference|Issue date|Version|Delivery",
    tabs:{current:["Current","No issued reports","Released reports available to your assignment will appear here."],past:["Previous versions","No previous versions","Superseded and withdrawn reports are retained in the history."],assessment:["Under assessment","No reports under assessment","Impacted reports require review before further use."]},
    next:["journey/5","How release works"]
  },
  quality:{
    desc:"Check run controls, trace failures and verify corrective action. Sign in to review the ISO/IEC 17025:2017 implementation register.",icon:"shield-check",
    action:["capa","Log a quality issue","plus"],columns:"Reference|Finding|Owner|Due date|State",
    tabs:{actions:["Corrective actions","No corrective actions","Track containment, cause, action and evidence of effectiveness."],runs:["Run checks","No run checks","Quality controls are linked to analytical runs."]},
    next:["checks/quality","Quality review checklist"]
  },
  equipment:{
    desc:"Track instruments, validity periods and restrictions.",icon:"ruler",
    action:["checks/equipment","Equipment checklist","list-checks"],columns:"Instrument|Version|Evidence|Valid until|Status",
    tabs:{current:["Equipment","No registered instruments","Quality staff register equipment against approved evidence."],blocked:["Quarantined","No quarantined instruments","A failed check can block further use."]},
    next:["quality","Quality control"]
  },
  inventory:{
    desc:"Check material lots before they are used in a run.",icon:"boxes",
    action:["checks/inventory","Lot checklist","list-checks"],columns:"Material lot|Version|Evidence|Valid until|Status",
    tabs:{lots:["Material lots","No registered lots","Released material lots will appear here."],recalled:["Recalled","No recalled lots","A recall prompts an assessment of affected work."]},
    next:["quality","Quality control"]
  },
  documents:{
    desc:"Controlled methods, documents and publication evidence.",icon:"library-big",
    action:["checks/documents","Publication checklist","list-checks"],columns:"Code|Version|Evidence|Valid from|Status",
    tabs:{documents:["Documents","No controlled documents","Only released versions should be used."],methods:["Methods","No published methods","A method needs a controlled version and supporting evidence."],catalogue:["Catalogue","No approved mappings","An authorised source and independent publication are required."]},
    next:["quality","Quality control"]
  },
  audit:{
    desc:"Reconstruct the history of a case within an approved audit scope.",icon:"history",
    action:["checks/audit","Evidence checklist","list-checks"],columns:"Case|Authority|Access expires|Evidence",
    tabs:{cases:["Granted cases","No case grants","An auditor needs an active, time-limited case grant."]},
    next:["journey","Trace the workflow"]
  }
};
// Preview data never connects to the staff workspace. Nothing enters these registers.
const records = Object.fromEntries(Object.keys(registers).map(k=>[k,[]]));
const count = (k,state)=>records[k].filter(row=>row.state===state).length;
const totals = [count("samples","expected"), count("samples","received"), count("analysis","assigned"), count("reports","current")];
all("[data-value]").forEach(n=>n.textContent=totals[n.dataset.value]);
const queues = {all:"Your queue is empty",today:"Nothing due today",overdue:"No overdue work",hold:"No work on hold"};
function updateQueue(key){
    const active = Object.hasOwn(queues,key)?key:"all";
    const priority=$("#filterline").dataset.priority;
    all("[data-queue]").forEach(a=>{
        if(a.dataset.queue===active)a.setAttribute("aria-current","page");
        else a.removeAttribute("aria-current");
    });
    $("#filterline").innerHTML=priority?`<button class="pill" id="resetPriority">${priority==="urgent"?"Urgent":"Routine"} ${icon("x")}</button>`:"";
    if(priority)$("#resetPriority").onclick=()=>{$("#filterline").dataset.priority="";updateQueue(active)};
    $("#empty-work h3").textContent=priority?"No matching tasks":queues[active];
    $("#empty-work p").textContent=priority?"Clear the priority filter to see all priorities.":active==="all"?"Samples and tasks will appear here.":"This preview contains no laboratory records.";
}
all("[data-queue]").forEach(a=>a.addEventListener("apply",e=>{location.hash="overview/"+e.detail;updateQueue(e.detail)}));
function register(key,tab){
    const cfg=registers[key];
    if(!Object.hasOwn(cfg.tabs,tab)) tab=Object.keys(cfg.tabs)[0];
    const [,empty,desc]=cfg.tabs[tab];
    const tabs=Object.entries(cfg.tabs).map(([t,[label]])=>`<a href="#${key}/${t}" ${tab===t?'aria-current="page"':""}>${label}</a>`).join("");
    const columns = key==="quality"&&tab==="runs"?"Run|Method|Check|Status":cfg.columns;
    page.innerHTML=crumb()+head(title(key),cfg.desc,link(...cfg.action))+`<section class="card"><div class="tabs register">${tabs}</div>
    <div class="filters"><label>Search ${title(key).toLowerCase()}<input type="search" autocomplete="off" id="find" placeholder="${columns.split("|").slice(0,2).join(" or ")}"></label>
    ${["requests","samples"].includes(key)?'<label>Priority<select id="urgency"><option value="">All priorities</option><option>Urgent</option><option>Routine</option></select></label>':""}
    <button class="secondary" id="resetSearch">${icon("rotate-ccw")} Reset</button></div>
    <div class="scroll" tabindex="0" role="region" aria-label="Register columns"><table><thead><tr>${columns.split("|").map(c=>"<th>"+c+"</th>").join("")}</tr></thead></table></div>
    <div class="empty" aria-live="polite"><span class="tile">${icon(cfg.icon)}</span><h3>${empty}</h3><p>${desc}</p>${link(...cfg.next,"arrow-right","textlink")}</div></section>`;
    const update=()=>{
        const filtered=$("#find").value.trim()||$("#urgency")?.value;
        $(".empty h3",page).textContent=filtered?"No matching records":empty;
        $(".empty p",page).textContent=filtered?"This preview searches an empty register. Reset to clear filters.":desc;
    };
    $(".filters",page).oninput=update;
    $("#resetSearch").onclick=()=>{$("#find").value="";if($("#urgency"))$("#urgency").value="";update();$("#find").focus()};
}
const path = [
    ["Sampling","Sampling officer","Confirm the scope, agreement and sampling plan. Record the field sample ID, site, date and time, sampling officer reference, lot, seal, quantity, condition and test type. The next step is physical receipt.","new","Start sampling"],
    ["Receipt","Reception","Compare identifiers, seal, quantity, unit and condition. Physical receipt creates a laboratory ID and starts custody. Isolate discrepancies for review.","receive","Reception checks"],
    ["Acceptance","Supervisor","An independent supervisor checks differences and records acceptance, qualified acceptance or rejection with reasons. Border clearance is a separate decision.","samples/issues","View discrepancies"],
    ["Analysis","Analyst","A competent analyst uses the assigned method, instrument and materials. Retain raw evidence and check for quality holds before submission.","analysis","View worksheets"],
    ["Review","Technical reviewer","Review the evidence and controls independently. Return unsatisfactory work with reasons and preserve the earlier version.","analysis/review","Review queue"],
    ["Release","Signatory","Confirm the reviewed result and current authorisations. Check for holds and identify the specific issued version. Prior versions remain traceable.","reports","View reports"],
    ["Sample disposal","Supervisor and waste officer","After result release, retain each sample for the approved number of days for its sample type and test. Confirm repeats are complete and holds, complaints and investigations are cleared. Record actual disposal with its date, officer and evidence reference.","checks/disposal","Disposal checks"]
];
function journey(step){
    const i=Number(step);
    page.innerHTML=crumb()+head("Laboratory workflow","Follow seven stages from sampling to disposal.",print)+path.map(([stage,role,desc,to,label],n)=>
    `<details class="card" ${step===undefined||i===n?"open":""}><summary>${n+1} &nbsp; ${stage} · ${role}</summary><p>${desc}</p>${link(to,label,"arrow-right","textlink")}</details>`).join("");
}
const checks = {
    disposal:["Match the laboratory ID, sample type and test","Check the approved retention period and release time","Verify that testing and repeats are complete","Check for holds, complaints and investigations","Record the disposal time, waste officer and supporting reference"],
    analysis:["Confirm sample identity, assignment, matrix and service","Check method version and analyst competence","Check calibration coverage, traceability and material lot validity","Record relevant conditions and evaluate uncertainty","Record raw evidence, units and calculation trace","Review run controls, holds and repeat reasons","Send to an independent technical reviewer"],
    reports:["Match the tracking reference and sample","Check uncertainty and the approved specification and decision rule for any conformity statement","Check the issue date and version","Check for withdrawal, supersession and quality impacts","Verify signatory and authorised recipient","Confirm delivery evidence separately"],
    quality:["Contain the issue and identify the affected period","Trace affected runs, results and issued reports","Record the cause, action, owner and due date","Check evidence and verify effectiveness independently"],
    equipment:["Check the instrument code and version","Identify calibration and verification evidence and the traceability chain","Confirm validity period and release status","Check for restrictions and identify affected work"],
    inventory:["Confirm the lot and source evidence","Check the period of validity and storage conditions","Check release status and any recall","Trace runs that used this lot"],
    documents:["Identify the source owner and version","Check scope, effective dates and approval evidence","Resolve validation errors","Confirm independent approval and supersede obsolete copies"],
    audit:["Verify the case grant and expiry","Trace sampling, receipt and custody","Check the decision and staff authority","Link raw data, method, equipment and controls","Trace peer review, issue, amendments and delivery","Identify other results affected by failures"],
    samples:["Find the expected sample and field identifier","Record the observed seal and identifier separately","Compare quantity, unit and condition","Record receipt location, time and custodian","Flag differences for a supervisor","Print and verify the laboratory label after receipt"]
};
const isoTopics={disposal:"7.4, 8.4",samples:"7.3, 7.4",analysis:"6.2, 6.4, 7.2, 7.5–7.7",reports:"7.8",quality:"7.10, 8.7",equipment:"6.4, 6.5",inventory:"6.4–6.6",documents:"8.3, 8.4",audit:"7.5, 7.11, 8.8"};
function checklist(key){
    if(!Object.hasOwn(checks,key))key="samples";
    const list=checks[key];
    const target=key==="disposal"?"samples":key;
    page.innerHTML=crumb(title(target),target)+head(key==="disposal"?"Sample disposal":key==="samples"?"Receive a sample":registers[key].action[1],`ISO/IEC 17025:2017 · ${isoTopics[key]} · Preparation only. Ticks clear when you leave this page.`,print)+
    `<div class="panel"><progress value="0" max="${list.length}"></progress><small aria-live="polite" id="done"></small>${list.map(s=>`<label class="tick"><input type="checkbox">${s}</label>`).join("")}
    <div class="formfoot"><button class="secondary" id="resetChecks">Reset</button>${link(target,key==="samples"?"View expected arrivals":"Open register")}</div></div>`;
    function change(){
        const marked=all(".tick input:checked",page).length;
        $("progress",page).value=marked;
        $("#done").textContent=marked+" of "+list.length+" checks marked · No official action recorded";
    }
    $(".panel",page).onchange=change;
    $("#resetChecks").onclick=()=>{all(".tick input",page).forEach(i=>i.checked=false);change()};
    change();
}
function scan(){
    page.innerHTML=crumb("Samples","samples")+`<div class="panel narrow"><h1>Scan label</h1><p>Use a keyboard scanner or enter the opaque QR code. This preview checks the format only. Leave real labels for the staff workspace.</p><form autocomplete="off" id="reader"><label class="field">Label code<input maxlength="80" spellcheck="false" required></label><button class="primary">${icon("scan-line")} Check format</button></form><div id="scanResult" aria-live="polite"></div></div>`;
    const input=$("#reader input");
    input.focus();
    $("#reader").onsubmit=e=>{
        e.preventDefault();
        const valid=/^[a-f\d]{8}-(?:[a-f\d]{4}-){3}[a-f\d]{12}$/i.test(input.value.trim());
        $("#scanResult").innerHTML=valid?'<p role="status">Valid UUID format. No matching label in this preview. Custody is unchanged.</p>':'<p role="alert">Use a hyphenated UUID from a laboratory QR label.</p>';
        input.value="";
        input.focus();
    };
}
const samplingSteps=[
    ["Sampling",["Field sample ID"],["Collection date and time · EAT","datetime-local"],["Collection site reference"],["Sampling officer reference"],["Sampling plan or custody record reference"],["Lot or batch"],["Commodity or matrix"],["Seal or seal state"],["Quantity","number"],["Unit"],["Condition"],["Test type","service"],["Sample origin",["Border","Non-border"]],["AFIIS or authorised reference"],["Consignment"],["Priority",["Routine","Urgent"]],["Due date","date"]]
];
const qualitySteps=[
    ["Finding",["Finding","textarea"],["Immediate containment","textarea"]],
    ["Action",["Cause","textarea"],["Corrective action","textarea"],["Due date","date"],["Supporting evidence"]]
];
function walk(isIssue){
    const flow=isIssue?qualitySteps:samplingSteps;
    const target=isIssue?"quality":"requests";
    const labels=flow.map(x=>x[0]).concat("Review");
    const values=new Map();
    function render(step){
        const review=step===flow.length;
        const field=([name,type="text"])=>{
            const value=esc(values.get(name)||"");
            let html;
            if(Array.isArray(type))html=`<select><option value="">Choose…</option>${type.map(v=>`<option ${value===v?"selected":""}>${v}</option>`).join("")}</select>`;
            else if(type==="textarea")html=`<textarea maxlength="1200">${value}</textarea>`;
            else if(type==="datetime-local"){
                const now=new Date().toLocaleString("sv-SE",{timeZone:zone}).slice(0,16).replace(" ","T");
                html=`<input type="datetime-local" max="${now}" value="${value}">`;
            }
            else if(type==="service")html='<select disabled><option>No published services</option></select>';
            else html=`<input type="${type}" value="${value}" maxlength="100" ${type==="number"?'min="0.00001" step="0.00001"':""} ${type==="date"?'min="'+new Date().toLocaleDateString("sv-SE",{timeZone:zone})+'"':""}>`;
            return `<label class="field ${type==="textarea"?"full":""}" data-name="${name}">${name}${html}</label>`;
        };
        const summary=()=>flow.map(([label,...fields])=>`<h2>${label}</h2><div class="facts">${fields.map(([name,type])=>{
            let value=values.get(name);
            if(value&&type==="date")value=new Date(value+"T00:00:00Z").toLocaleDateString("en-GB",{timeZone:zone,dateStyle:"long"});
            return `<div><small>${name}</small><span>${esc(value||(type==="service"?"Requires approved scope":"—"))}</span></div>`;
        }).join("")}</div>`).join("");
        page.innerHTML=crumb(title(target),target)+`<div class="narrow">${head(isIssue?"Log a quality issue":"Start sampling","Preview only · Leave sensitive and operational details out.")}
        <section class="panel"><div class="steps">${labels.map((s,i)=>`<span ${step===i?'class="selected" aria-current="step"':""}><b>${i+1}</b> ${s}</span>`).join("")}</div>
        ${review?`<div class="notice">Nothing has been saved or submitted. ${isIssue?"A quality officer can open a corrective action in the staff workspace.":"In the staff workspace, saved samples go directly to reception."}</div>${summary()}`:`<p>Explore the fields or continue with a blank form. Entries clear when you leave.</p><div class="fields">${flow[step].slice(1).map(field).join("")}</div>`}
        <div class="formfoot">${step?'<button class="secondary" id="prev">Back</button>':link(target,"Cancel","x","secondary")}
        ${review?link(target,"Finish preview","check"):`<button class="primary" id="next">${step?"Review":"Continue"} ${icon("arrow-right")}</button>`}</div></section></div>`;
        const navigate=n=>{
            for(const label of all("[data-name]",page)){
                const input=$("input,select,textarea",label);
                if(n>step&&!input.reportValidity())return;
                if(!input.disabled)values.set(label.dataset.name,input.value.trim());
            }
            render(n);
            $("#main").focus();
            window.scrollTo(0,0);
        };
        if(!review)$("#next").onclick=()=>navigate(step+1);
        if(step)$("#prev").onclick=()=>navigate(step-1);
    }
    render(0);
}
function staffPlan(){
    page.innerHTML=crumb()+head("Staff roles","Malaba Laboratory · Draft only. This plan grants no access.",print);
    page.append($("#staffPlan").content.cloneNode(true));
    const rows=all(".planRow[data-role]",page);
    // Both views stay mounted so comparing designations preserves the draft.
    const guide=$("#qaGuide",page);
    const plan=$("#rosterPlan",page);
    const selection=$("#qaSelection",page);
    const track=$("#qaTrack",guide);
    const grade=$("#qaGrade",guide);
    const views=all(".staffView",page);
    function showView(target){
        for(const button of views){
            const active=button.getAttribute("aria-controls")===target.id;
            button.setAttribute("aria-pressed",String(active));
            if(active)button.setAttribute("aria-current","true");
            else button.removeAttribute("aria-current");
        }
        guide.hidden=target!==guide;
        plan.hidden=target!==plan;
        selection.hidden=true;
    }
    for(const button of views){
        button.onclick=()=>showView(document.getElementById(button.getAttribute("aria-controls")));
    }
    function filterProfiles(){
        for(const group of all("[data-track]",guide)){
            for(const item of all(".qaProfile",group)){
                item.hidden=Boolean(grade.value && item.dataset.grade!==grade.value);
            }
            group.hidden=Boolean(track.value && group.dataset.track!==track.value)||!$(".qaProfile:not([hidden])",group);
        }
        $("#qaEmpty",guide).hidden=Boolean($("[data-track]:not([hidden])",guide));
    }
    track.onchange=grade.onchange=filterProfiles;
    $("#clearQA",guide).onclick=()=>{
        track.value=grade.value="";
        filterProfiles();
    };
    for(const button of all("[data-proposal]",guide)){
        button.onclick=()=>{
            const profile=button.closest(".qaProfile");
            const row=rows.find(r=>r.dataset.role===button.dataset.proposal);
            showView(plan);
            selection.textContent=$("h4",profile).textContent+" · "+$("strong",row).textContent+". "+$("p + small",profile).textContent;
            row.append(selection);
            selection.hidden=false;
            $("input",row).focus({preventScroll:true});
            row.scrollIntoView({block:"center"});
        };
    }
    showView(guide);
    function check(){
        const assignments=new Map();
        const warnings=new Map();
        for(const row of rows){
            const seen=new Set();
            const warning=$(".planWarning",row);
            const messages=new Set();
            for(const field of all("input",row)){
                const value=field.value.trim();
                const numbers=value?value.split(",").map(s=>s.trim()):[];
                const valid=numbers.every(n=>/^[1-9][0-9]{0,4}$/.test(n));
                const duplicate=numbers.some(n=>seen.has(n))||new Set(numbers).size!==numbers.length;
                if(!valid)messages.add("Enter positive row numbers up to 99999, separated by commas.");
                else if(duplicate)messages.add("List each person only once for this role, either as primary or deputy.");
                const error=!valid||duplicate;
                field.setAttribute("aria-invalid",String(error));
                if(error)field.setAttribute("aria-describedby",warning.id);
                else field.removeAttribute("aria-describedby");
                field.nextElementSibling.textContent=error?"Check entry":numbers.join(", ")||"—";
                if(valid)for(const n of numbers)seen.add(n);
            }
            warning.textContent=Array.from(messages).join(" ");
            warnings.set(row.dataset.role,warning);
            assignments.set(row.dataset.role,seen);
        }
        // Roles may overlap across cases. Independence is required on the same work.
        function overlaps(role,others,message){
            const matches=[...assignments.get(role)].filter(n=>others.some(key=>assignments.get(key).has(n)));
            if(matches.length){
                const text="Roster "+(matches.length===1?"row ":"rows ")+matches.join(", ")+". "+message;
                warnings.get(role).textContent+=" "+text;
            }
        }
        overlaps("supervise",["request","receive"],"Use another supervisor for a sampling record or receipt handled by this person.");
        overlaps("review",["analyse"],"Use an independent reviewer for results submitted by this analyst.");
        overlaps("sign",["analyse","review"],"Use another signatory for results this person submitted or reviewed.");
    }
    $(".planning",page).addEventListener("input",check);
    check();
}
function help(){
    page.innerHTML=crumb()+head("Help centre","Explore the laboratory workspace at Malaba Laboratory.")+
        `<div class="pair">${[["journey","Laboratory workflow","Follow the handovers","workflow"],["new","Start sampling","Explore the declaration form","clipboard-list"],["receive","Sample reception","Check arrival requirements","package-check"],["reports","Issued reports","Check version and delivery","file-search"]].map(([to,label,desc,g])=>`<a class="service" href="#${to}"><span class="tile">${icon(g)}</span><span>${label}<small>${desc}</small></span>${icon("chevron-right")}</a>`).join("")}</div>
        <article class="panel"><h2>How do I sign in?</h2><p>${mode==="offline"?"Open your laboratory’s approved LIMS address in a current browser on a computer, tablet or phone and choose Staff sign in. This preview has no staff connection.":"Choose Staff sign in above."} Use your assigned account and current authenticator code. Select your active laboratory role. Contact ICT for enrolment or recovery.</p>
        <h2>Where are my records?</h2><p>This preview works without database access. Its counts refer only to empty preview registers. No information typed into a walkthrough is sent to staff.</p>
        <h2>How do I search?</h2><p>Tap the search icon or press ${searchKey} to open the service finder. Type a service name, then press Enter. Use Escape to close a dialog.</p>
        <h2>What can I print?</h2><p>Use the print action on preparation checklists or the journey. These are orientation aids. Use approved laboratory procedures for official work.</p></article>`;
}
function route(){
    if(location.hash==="#main")return;
    const [key,tab]=location.hash.slice(1).split("/");
    let section=key;
    dialog.close();
    page.replaceChildren();
    if(Object.hasOwn(registers,key))register(key,tab);
    else if(key==="new"||key==="capa"){walk(key==="capa");section=key==="new"?"requests":"quality"}
    else if(key==="journey"){journey(tab);section="overview"}
    else if(key==="staff")staffPlan();
    else if(key==="help")help();
    else if(key==="scan"){scan();section="samples"}
    else if(key==="receive"){checklist("samples");section="samples"}
    else if(key==="checks"){checklist(tab);section=Object.hasOwn(checks,tab)?tab:"samples"}
    else {section="overview";updateQueue(tab)}
    const wasOverview=!landing.hidden;
    page.hidden=!page.childElementCount;
    landing.hidden=!page.hidden;
    for(const a of all("[data-section]")){
        if(a.dataset.section===section)a.setAttribute("aria-current","page");
        else a.removeAttribute("aria-current");
    }
    document.title=($("h1",page)?.textContent||"Laboratory overview")+" · AFA LIMS";
    if(!(wasOverview && page.hidden && tab)){
        window.scrollTo(0,0);
        if(key==="scan")$("#reader input").focus();
        else if(key)$("#main").focus({preventScroll:true});
    }
}
$(".skip").onclick=e=>{e.preventDefault();$("#main").focus()};
window.addEventListener("hashchange",route);
window.addEventListener("pagehide",()=>{page.replaceChildren();dialog.close();$("#modal-body").replaceChildren()});
window.addEventListener("pageshow",e=>{if(e.persisted)route()});
route();
})();
