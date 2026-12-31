// Only text nodes receive ledger values, documents or database output.
const views = {architecture:'Architecture',model:'Data model','evidence-lab':'Evidence',breakdown:'Decision',inside:'Queries',audit:'Audit'};
const steps = [
  ['Browser','A session cookie links Asha’s records to this browser. The browser sends a receipt, message or purchase terms to the API.','evidence-lab'],
  ['FastAPI','The server checks the session, limits uploads and validates inputs. A session lock keeps simultaneous changes in order.','evidence-lab'],
  ['MongoDB','The original document and proposed interpretation stay linked. GridFS holds the receipt image.','evidence-lab'],
  ['Validation','Local rules or optional Gemini propose fields. The gate checks dates, currency rates, ownership and duplicates. You review imports before posting.','evidence-lab'],
  ['PostgreSQL','Effective events feed dated movements. fn_plan checks reserve, savings and deadline constraints over competing schedules. Gemini cannot choose a plan.','inside'],
  ['Decision','A preview is read-only. Saving creates a version, forecast and linked audit record. Gemini can organize verified explanation choices.','breakdown']
];
const fold=(title,...content)=>el('details',{},el('summary',{},title),...content);
const codeBlock=value=>el('pre',{class:'code'},typeof value==='string'?value:JSON.stringify(value,null,2));
const note=text=>el('p',{class:'muted'},text);

function showTool(id) {
  state.view++;
  state.tool=id;
  const trace=state.trace;
  const record=state.chain?.find(r=>r.decision_id===trace?.decision?.decision_id);
  $('#return-planner').href=trace?'#decision':'#planner';
  $('#trace-name').textContent=trace ? purchaseName(trace.a.description)+' · '+cash(trace.a.price)+' · '+(record?'Version '+record.version:'Unsaved preview') : 'Engineering tools';
  for(const key of Object.keys(views)) {
    $('#'+key).hidden=key!==id;
    $('#tab-'+key).setAttribute('aria-pressed',String(key===id));
  }
  if(id==='breakdown') renderTrace();
  if(id==='evidence-lab') displayEvidence();
  if(id==='model') guarded($('#tab-model'),loadModel);
  if(id==='inside') $('#explain-out').replaceChildren();
  if(id==='audit') renderAudit();
  if(location.hash==='#technical' && $('#tools').getBoundingClientRect().bottom<0) $('#tools').scrollIntoView();
}

function setupShowcase(){
  for(const [key,title] of Object.entries(views)) {
    const b=txButton(title,()=>showTool(key));
    b.id='tab-'+key;
    $('#tools').append(b);
  }
  steps.forEach(([title,body,target],i)=>{
    const b=txButton('',()=>{
      for(const other of $('#flow').children) other.setAttribute('aria-pressed',String(other===b));
      $('#step').replaceChildren(el('h3',{},title),el('p',{},body),txButton('Explore '+views[target],()=>showTool(target)));
    });
    b.append(el('small',{},'0'+(i+1)),icon(['laptop','code','bill','settings','salary','chart'][i]),title);
    $('#flow').append(b);
  });
  $('#flow button').click();
  $('#trace-link').onclick=()=>{state.tool='breakdown';};
  $('#entity').onchange=()=>drawEntity($('#entity').value);
  $('#purchase-map').onchange=()=>guarded(null,drawPurchase);
  $('#source-select').onchange=()=>displayEvidence($('#source-select').value);
  $('#version-pick').onchange=()=>openVersion(+$('#version-pick').value);
  $('#run-sample').onclick=e=>guarded(e.currentTarget,async()=>{
    const doc=await api(currentUser('evidence'),{kind:'SMS',raw_text:'INR 125 spent at PaperWorks on 20-11-2026.'});
    await api('/evidence/'+doc._id+'/process',null);
    await loadEvidence();
    displayEvidence(doc._id);
  });
  $('#query-name').onchange=()=>$('#explain-out').replaceChildren();
  $('#explain-btn').onclick=e=>guarded(e.currentTarget,runQuery);
  $('#verify-btn').onclick=e=>guarded(e.currentTarget,async()=>verification(await api('/audit/verify',null)));
}

async function loadModel(){
  state.catalog ||= await api('/catalog');
  $('#entity').replaceChildren(...state.catalog.map(t=>new Option(t.entity,t.entity)));
  drawEntity('financial_events');
  $('#purchase-map').replaceChildren(...state.requests.map(r=>new Option('#'+r.request_id+' · '+r.description,r.request_id)));
  $('#purchase-map').value=state.trace?.rid||state.requestMap||state.requests[0].request_id;
  await drawPurchase();
}
function drawEntity(name){
  const t=state.catalog.find(t=>t.entity===name);
  $('#entity').value=name;
  const neighbors=(incoming)=>{
    const list=el('div',{class:'neighbors'},el('strong',{},incoming?'Referenced by':'References'));
    for(const source of state.catalog) for(const fk of source.constraints.filter(c=>c.kind==='f')){
      if(incoming?fk.parent!==name:source.entity!==name) continue;
      const target=incoming?source.entity:fk.parent;
      const count=incoming?(fk.unique?'0…1':'0…many'):(fk.required?'1':'0…1');
      list.append(txButton((incoming?'← ':'→ ')+target+' · '+count+' via '+fk.field,()=>drawEntity(target)));
    }
    if(list.children.length===1) list.append(note('None'));
    return list;
  };
  $('#relations').replaceChildren(neighbors(true),el('div',{class:'entity-node'},name,
    el('small',{},t.constraints.find(c=>c.kind==='p')?.rule)),neighbors(false));
  $('#columns').replaceChildren(fold('Columns and constraints · '+name,
    codeBlock(t.fields.map(f=>(f.name==='demo_original'?'Original amount before integrity test':f.name)+' · '+f.type+(f.required?' · required':'')).join('\n')),
    ...t.constraints.map(c=>codeBlock(c.rule))));
}
async function drawPurchase(){
  const id=state.requestMap=+$('#purchase-map').value;
  const data=await api('/queries/versions?request_id='+id);
  if(id!==state.requestMap) return;
  const first=data.rows[0];
  $('#request-path').replaceChildren(el('strong',{},'Request #'+id+' → event #'+first.event_id+' → options '+first.options.join(', ')),
    ...data.rows.map(r=>r.decision_id?txButton('Decision #'+r.decision_id+' · '+r.affordability_status+' → '+r.days+' days → audit #'+r.audit_id,()=>openVersion(r.decision_id)):note('No saved versions yet.')));
}

function displayEvidence(id){
  const list=$('#source-select');
  const doc=state.docs.find(d=>d._id===(id||list.value))||state.docs.find(d=>d.candidate?.action==='AMEND')||state.docs[0];
  list.replaceChildren(...state.docs.map(d=>new Option([d.status,d.candidate?.action,sourceTitle(d),d.raw_text?.slice(0,72)].filter(Boolean).join(' · '),d._id)));
  list.value=doc._id;
  const c=doc.candidate;
  const event=state.events.find(e=>e.source_doc_id===doc._id);
  const raw=el('article',{},el('h3',{},'1 · MongoDB'),note('Saved source · '+doc.kind),badge(doc.status),el('p',{},doc.raw_text),codeBlock('_id = '+doc._id));
  if(doc.file_ref) raw.append(el('img',{src:'/api/evidence/'+doc._id+'/image',alt:'Receipt evidence'}),note(doc.ocr?.origin||'Saved receipt text'),codeBlock(doc.ocr?.text||''));
  const gate=el('article',{},el('h3',{},'2 · Validation'));
  if(c) {
    gate.append(badge(c.validation.result),note((c.action||'No event')+' · confidence '+c.confidence),
      codeBlock(c.original||c.extracted),el('p',{},c.validation.errors.join(' ')||'Passed date, amount, category and currency checks.'));
    if(c.original) gate.append(fold('Confirmed fields',codeBlock(c.extracted)));
    if(c.resolved?.parent_event_id) gate.append(note('Linked to #'+c.resolved.parent_event_id));
  } else gate.append(note('No extraction proposal.'));
  if(doc.status==='REVIEW') gate.append(txButton('Review proposal',()=>{
    const old=state.outlook;
    $('#editor').addEventListener('close',()=>guarded(null,async()=>{
      await loadEvidence();
      displayEvidence(doc._id);
      $('#lab-effect').textContent='Balance '+cash(old.current_balance)+' → '+cash(state.outlook.current_balance)+' · Safe to spend '+cash(old.capacity)+' → '+cash(state.outlook.capacity);
    }),{once:true});
    inspectSource(doc);
  }));
  const row=el('article',{},el('h3',{},'3 · PostgreSQL'));
  if(event){
    row.append(codeBlock('source_doc_id = '+event.source_doc_id),el('strong',{},txSummary(event)),el('p',{},event.status+' · '+(event.is_effective?'Counted':'Excluded')+' · family winner #'+event.winner_id));
    const family=state.events.filter(e=>e.root_id===event.root_id && e!==event);
    for(const other of family) row.append(txButton(txSummary(other)+' · '+other.status,()=>displayEvidence(other.source_doc_id)));
    const days=state.outlook.days.flatMap(d=>d.events.filter(e=>e.event_id===event.event_id).map(e=>fmtDate(d.forecast_date)+' · '+cash(e.amount)));
    row.append(note(!event.is_effective?'No forecast effect.':days.length?days.join(' / '):event.event_date<state.meta.as_of?'Included in the opening balance.':'Outside the 90-day window.'),
      fold('Stored row',codeBlock({...event,evidence:undefined})));
  } else row.append(note(c?.promoted_event_id?'Removed from the active ledger.':'No financial row. No forecast effect.'));
  $('#pair').replaceChildren(raw,gate,row);
  $('#lab-effect').textContent='';
}


function setTrace(a,decision,rid){
  state.trace={a,decision,rid:+rid};
}
function openVersion(id){
  if(!id) return;
  const view=++state.view;
  guarded(null,async()=>{
    const data=await api('/decisions/'+id);
    if(view!==state.view || !await renderDecision(data,data.decision.request_id,null,view)) return;
    showTool('breakdown');
    $('#tools').scrollIntoView();
  });
}
function renderTrace(){
  const out=$('#trace'), current=state.trace;
  const picker=$('#version-pick');
  picker.replaceChildren(new Option(current&&!current.decision?'Unsaved scenario':'Choose a decision',''),
    ...state.chain.map(r=>new Option('Request #'+r.request_id+' · Version '+r.version+' · Decision #'+r.decision_id,r.decision_id)));
  picker.value=current?.decision?.decision_id||'';
  if(!current) return out.replaceChildren(note('Choose a saved version or check a purchase first.'),el('a',{href:'#dashboard'},'Check a purchase'));
  const {a,decision}=current;
  const opt=a.winner||a.options[0];
  const money=n=>inr(n,a.currency);
  const record=state.chain.find(r=>r.decision_id===decision?.decision_id);
  const heading=decision?'Decision #'+decision.decision_id+' · Version '+record?.version:'Read-only scenario';
  const links=el('div',{class:'row'},txButton('Return to planner',openResult),
    txButton('Inspect query',()=>{showTool('inside');$('#query-name').value=decision?'daily':'winners';$('#explain-btn').click();}));
  if(record) links.append(txButton('Audit #'+record.audit_id,()=>{
    showTool('audit');
    $('#seal-'+record.decision_id).scrollIntoView({block:'nearest'});
  }));
  out.replaceChildren(el('h2',{},heading),el('strong',{},a.description+' · '+money(a.price)+' · '+fmtDate(a.proposed_date)),' ',badge(a.status),
    el('p',{},readable(a.summary)),links,
    el('div',{class:'focus-box'},el('h3',{},'Tightest day · '+fmtDate(opt.floor_date)),
      a.winner?'Selected '+opt.plan_type:'Cash projection only · Wait preserves the baseline',
      el('p',{},'Balance '+money(opt.lowest_balance)+' · reserve '+money(a.minimum)+' · margin '+money(opt.lowest_margin)),
      el('p',{},describeEvents(opt.floor_events,money)||'No ledger movements that day',' · payment '+money(opt.floor_payment)),
      el('p',{},'Savings in '+opt.goal_month.slice(0,7)+' · '+money(opt.savings_after)+' against '+money(a.goal)+' · deadline '+(a.deadline?fmtDate(a.deadline):'none'))));
  if(record?.demo_original!=null) out.prepend(badge('Integrity test · safe amount changed','warn'));
  if(a.ledger){
    const events=a.ledger.events;
    out.append(el('h3',{},'Recorded inputs'),el('p',{},'Opening '+money(a.ledger.opening)+' · available on '+fmtDate(a.as_of)+' '+money(a.current_balance)),
      note('The opening includes earlier movements. Same-day scheduled credits cannot fund a purchase. Source links open the original evidence beside today’s ledger.'));
    for(const counted of [true,false]){
      const items=events.filter(e=>e.is_effective===counted);
      out.append(fold((counted?'Counted':'Excluded')+' · '+items.length,...items.map(e=>{
        const why=e.event_id!==e.winner_id?'superseded by #'+e.winner_id:e.forecast_rule==='EXCLUDE'?e.status:e.status==='PENDING'?'pending credit':'unrealised gain';
        const reason=counted?'opening contribution '+money(e.opening_contribution):why;
        return el('div',{class:'record'},el('span',{},txSummary(e),el('br'),e.status+' · '+(e.recurrence_interval||'Once')+' · '+reason),
          txButton('Evidence #'+e.event_id,()=>{showTool('evidence-lab');displayEvidence(e.source_doc_id);$('#tools').scrollIntoView();}));
      })));
    }
  } else out.append(note('This older version has no input snapshot. Its recorded forecast follows.'));
  const day=el('select',{'aria-label':'Forecast date'},...a.forecast.map((d,i)=>new Option(fmtDate(d.forecast_date),i)));
  day.value=Math.max(0,a.forecast.findIndex(d=>d.forecast_date===opt.floor_date));
  const amounts=el('div',{'aria-live':'polite'});
  day.onchange=()=>{
    const d=a.forecast[+day.value];
    amounts.replaceChildren(el('p',{},'Before '+money(d.before_balance)+' − payment '+money(d.payment)+' → '+money(d.projected_balance)+' · day-end reserve margin '+money(d.headroom_above_min)),
      el('p',{},'Month total '+money(d.month_total)+' · '+(describeEvents(d.events,money)||'No movements')));
  };
  day.onchange();
  out.append(el('h3',{},'Daily movements · 90 days'),day,amounts,
    fold('Recurring occurrences',...a.forecast.flatMap(d=>d.events.filter(e=>e.recurrence).map(e=>el('p',{},fmtDate(d.forecast_date)+' · '+e.label+' · '+money(e.amount)+' · '+e.recurrence)))),
    el('h3',{},'How the options ranked'),note('Eligibility requires the deadline, reserve and monthly savings goal. Prefer eligible cash, then lowest total cost, shortest term and option ID.'),
    ...a.options.map(o=>fold('#'+o.option_id+' · '+o.plan_type+' · '+(o.eligible?'Eligible':'Blocked')+' · '+money(o.total),optionCard(o,o.option_id===a.winner?.option_id,money))),
    fold('Full recorded calculation',codeBlock(a)));
}

async function runQuery(){
  const field=$('#query-name'), name=field.value, output=$('#explain-out');
  const id=state.trace?.decision?.decision_id||state.chain.at(-1)?.decision_id;
  const rid=state.requestMap||state.trace?.rid||state.requests[0].request_id;
  if(name==='daily'&&!id) return output.replaceChildren(note('Save a decision first.'));
  output.replaceChildren(note('Measuring the live query…'));
  if(name==='index') {
    const plan=await api(currentUser('explain'));
    if(field.value===name) output.replaceChildren(note(plan.strategy),note(fmtDate(plan.start)+' to '+fmtDate(plan.end)),codeBlock(plan.plan.join('\n')));
    return;
  }
  const data=await api('/queries/'+name+'?request_id='+rid+(id?'&decision_id='+id:''));
  if(name!==field.value) return;
  const tree=(node,level=0)=>{
    const explain=node.operation==='Seq Scan'?'Reads the table directly. This can be cheaper for a small table.':
      node.index?'Uses an index to locate matching rows.':'Provides rows to the operation above.';
    return el('div',{class:'plan-node'},el('strong',{},node.operation+' '+(node.relation||node.index||'')),
      el('p',{},'Estimated '+node.estimated+' rows · measured '+node.measured+' per loop × '+node.loops+' · '+node.ms+' ms'),
      note(level||node.index||node.operation==='Seq Scan'?explain:'Produces the final result.'),
      ...node.children.map(c=>tree(c,level+1)));
  };
  output.replaceChildren(el('p',{},data.purpose),codeBlock(data.sql),codeBlock(data.params),
    el('h3',{},data.rows.length+' rows · '+data.execution_ms+' ms execution · '+data.planning_ms+' ms planning'),
    fold('Inspect results',codeBlock(data.rows)),
    note('Live plan · estimates are planner predictions. Measured rows and time are per loop. Parent timings include child work.'),
    name==='events'?note('ix_events_user_date groups dates by user. A narrow range can skip unrelated rows. PostgreSQL decides whether that saves work.'):'',
    tree(data.plan));
}

async function loadAudit(){
  state.chain=await api('/audit');
  $('#verify-result').textContent='';
  renderAudit();
}
function verification(result){
  state.chain=result.records;
  const failed=result.records.filter(r=>r.tamper_flag).map(r=>'#'+r.decision_id);
  $('#verify-result').textContent=!state.chain.length?'No records yet.':failed.length?'Failed verification · decision '+failed.join(', '):'Chain intact · all recorded links and covered fields agree.';
  renderAudit();
}
function renderAudit(){
  $('#audit-list').replaceChildren(...state.chain.map(r=>{
    const edited=r.demo_original!=null;
    const act=txButton(edited?'Restore amount':'Test integrity',e=>guarded(e.currentTarget,async()=>{
      if(edited) verification(await api('/decisions/'+r.decision_id+'/restore',null));
      else {
        if(!confirm('Change the sealed amount for decision #'+r.decision_id+'? You can restore it here.')) return;
        await api('/decisions/'+r.decision_id+'/tamper',null);
        await loadAudit();
        $('#verify-result').textContent='Integrity test applied. Verify the chain to locate it.';
      }
    }),edited?'secondary':'danger');
    const current=state.trace?.decision?.decision_id===r.decision_id;
    return el('article',{class:'audit-row'+(current?' current-seal':''),id:'seal-'+r.decision_id},
      el('h3',{},'Audit #'+r.audit_id+' → Decision #'+r.decision_id+' · Version '+r.version),
      badge(r.tamper_flag?'Verification failed':edited?'Integrity test':'Sealed',r.tamper_flag?'bad':edited?'warn':'ok'),
      el('p',{},'Request #'+r.request_id+' · '+fmtStamp(r.valid_time_start)+' → '+(r.valid_time_end?fmtStamp(r.valid_time_end):'current')),
      el('p',{},'Safe amount · '+(edited?'changed from '+cash(r.demo_original)+' → ':'')+cash(r.amount_safe_to_pay)),
      fold('Inspect chain link',codeBlock('Previous · '+(r.previous_hash||'GENESIS')+'\nCurrent · '+r.current_hash)),
      el('div',{class:'row'},txButton('Open decision',()=>openVersion(r.decision_id)),act));
  }));
  if(!state.chain.length) $('#audit-list').append(note('No saved decisions yet.'));
}
