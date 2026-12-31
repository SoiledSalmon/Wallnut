const friendly = value => value ? value.charAt(0)+value.slice(1).toLowerCase().replaceAll('_',' ') : '';
const evidenceStatus = {REJECTED:'Could not verify',REVIEW:'Needs review',PROMOTED:'Recorded',RECEIVED:'Ready to extract',DISCARDED:'Discarded',EXTRACTED:'Read',EXTRACTING:'Reading'};
const txButton = (label, onclick, style='secondary') => el('button',{type:'button',class:style,onclick},label);
const txSummary = e => '#' + e.event_id + ' · ' + (e.merchant || e.event_type) + ' · ' + inr(e.amount,e.currency) + ' · ' + fmtDate(e.event_date);

async function loadEvents() {
  const [events,outlook] = await Promise.all(['events','forecast'].map(path=>api(currentUser(path))));
  state.events = events;
  showDashboard(outlook);
  const status = $('#filters [name=status]');
  const selected = status.value;
  status.replaceChildren(new Option('All statuses',''), ...[...new Set(events.map(e=>e.status))].sort().map(s=>new Option(friendly(s),s)));
  status.value = selected;
  if (!status.value) status.selectedIndex=0;
  renderEvents();
}

function renderEvents() {
  const f = formData($('#filters'));
  const rows = state.events.filter(e =>
    (!f.category || e.category_name===f.category) && (!f.status || e.status===f.status) &&
    (f.scope!=='Recurring' || e.recurrence_interval) &&
    (f.scope!=='Counted' || e.is_effective) && (f.scope!=='Excluded' || !e.is_effective) &&
    [txSummary(e),e.amount,e.event_date,e.event_type,e.source_type,e.currency,e.category_name,e.recurrence_interval,e.evidence.raw_text]
      .join(' ').toLowerCase().includes(f.query.trim().toLowerCase()));
  rows.sort((a,b)=>{
    if (f.sort==='Merchant') return (a.merchant||a.event_type).localeCompare(b.merchant||b.event_type);
    if (f.sort.startsWith('Largest')) return a.currency.localeCompare(b.currency)||Math.abs(b.amount)-Math.abs(a.amount);
    return (a.event_date.localeCompare(b.event_date)||a.event_id-b.event_id)*(f.sort==='Newest'?-1:1);
  });
  $('#found').textContent = rows.length ? rows.length+' of '+state.events.length+' records' : 'No matches. Try clearing the filters.';
  $('#records').replaceChildren(...rows.map(e=>{
    const why = e.is_effective ? 'Counted' : e.winner_id!==e.event_id ?
      'Excluded · replaced by a higher-priority record' :
      'Excluded · '+(e.forecast_rule==='EXCLUDE'?friendly(e.status):e.status==='PENDING'?'pending credit':'unrealised gain');
    const actions = el('div',{class:'row'},txButton('Source',()=>inspectSource(state.docs.find(d=>d._id===e.source_doc_id),e)));
    if(e.editable) actions.append(txButton('Edit',()=>openEditor(e)),txButton('Remove',ev=>guarded(ev.currentTarget,()=>removeEvent(e)),'danger'));
    const source=state.docs?.find(d=>d._id===e.source_doc_id);
    const title=e.merchant || source?.candidate?.extracted?.description || friendly(e.event_type);
    return el('article',{class:'ledger-row'},
      el('div',{},el('strong',{},title),
        el('small',{},[fmtDate(e.event_date),friendly(e.recurrence_interval),e.category_name,e.edited_at?'Edited':''].filter(Boolean).join(' · '))),
      badge(friendly(e.status)+(e.is_effective?' · Counted':' · Excluded'),e.is_effective?(e.status==='PENDING'?'warn':'ok'):''),
      el('strong',{class:e.is_effective?(+e.amount>0?'credit':'debit'):'muted'},inr(e.amount,e.currency)),
      fold('Details',note([why,friendly(e.event_type),friendly(e.source_type),'#'+e.event_id].join(' · ')),actions));
  }));
}

function sourceTitle(d) {
  const kind = {RECEIPT_IMAGE:'Receipt',LEDGER_FILE:'Statement',EMAIL:'Email',FORM:'Manual entry'}[d.kind] || d.kind;
  const fields = d.candidate?.extracted;
  return [d.status==='REJECTED'?'Unverified message':fields?.merchant,kind,fmtDate(fields?.event_date || d.received_at?.slice(0,10))].filter(Boolean).join(' · ');
}

async function loadEvidence() {
  state.docs = (await api(currentUser('evidence'))).reverse();
  if (state.events) renderEvents();
  const docs=state.docs.filter(d=>d.kind!=='FORM'||d.status==='REVIEW');
  const shortcuts=[docs.find(d=>d.status==='REVIEW'),docs.find(d=>d.file_ref),docs.find(d=>d.candidate?.action==='AMEND')];
  $('#recent-scans').replaceChildren(...[...new Set(shortcuts.filter(Boolean))].map(d=>txButton(sourceTitle(d),()=>inspectSource(d))));
  $('#sources').replaceChildren(...docs.map(d=>
    el('article',{class:'record'},el('div',{},el('strong',{},sourceTitle(d)),
      el('small',{},d.status==='REJECTED'?'No transaction added':(d.ocr?.text||d.raw_text||'').slice(0,95)),
      badge(evidenceStatus[d.status]||friendly(d.status),STATUS_TONE[d.status])),
      txButton(d.status==='REVIEW'?'Review':'Inspect',()=>inspectSource(d)),
      d.status==='RECEIVED'?txButton('Extract locally',ev=>guarded(ev.currentTarget,()=>extractSource(d._id,false))):'')));
}

async function extractSource(id,external) {
  try {
    await api('/evidence/'+id+'/process?external='+external,null);
  } finally { await loadEvidence(); }
  inspectSource(state.docs.find(d=>d._id===id));
}

function inspectSource(d,event) {
  if(!d) return toast('Source unavailable. Refresh and try again.',true);
  const c=d.candidate, review=c?.validation?.result==='HELD';
  openEditor(null,d);
  const panel=$('#pipeline');
  panel.append(el('strong',{},sourceTitle(d)),badge(evidenceStatus[d.status]||friendly(d.status),STATUS_TONE[d.status]));
  if(d.status==='REJECTED'){
    panel.append(note('This message could not be verified. No transaction was added.'),txButton('Inspect in Under the Hood',()=>{
      $('#editor').close();
      state.tool='evidence-lab';
      location.hash='technical';
      displayEvidence(d._id);
    }));
    return;
  }
  if(d.file_ref) {
    panel.append(el('p',{},d.ocr?.origin||'Saved receipt text'),el('p',{class:'receipt-text',tabIndex:0},d.ocr?.text),
      fold('Original receipt',el('img',{src:'/api/evidence/'+d._id+'/image',alt:'Original receipt'})));
  } else if(d.kind==='FORM'||d.kind==='LEDGER_FILE') panel.append(fold('Original record',codeBlock(d.raw_text)));
  else panel.append(el('p',{},d.raw_text));
  if(!c) return;
  const parent=state.events.find(e=>e.root_id===c.resolved?.parent_event_id && e.event_id===e.winner_id);
  if(parent && c.action==='CREATE') panel.append(note('Possible match · '+parent.merchant+' · '+inr(parent.amount,parent.currency)+' · '+fmtDate(parent.event_date)),fold('Why these match',note('Same merchant, amount and currency within one day.'),el('p',{},parent.evidence.raw_text)));
  if(review && c.extracted.event_date===null) panel.append(el('p',{},'Check the date. Enter the transaction date before confirming.'));
  else if(review && c.confidence<0.8) panel.append(el('p',{},'Check all fields. Missing dates default to today’s date. Choose the correct category and direction.'));
  if(review && !c.extracted.category) panel.append(el('p',{},'Category unknown. Choose a category if applicable.'));
  const original=c.original||c.extracted;
  if(parent && c.action!=='CREATE') panel.append(note(friendly(c.action)+' · '+txSummary(parent)));
  panel.append(
    el('p',{},c.validation.errors.join(' ')),
    el('details',{},el('summary',{},'Original interpretation · confidence '+c.confidence),
      el('pre',{},JSON.stringify(original,null,2))));
  if(c.original && original.amount && +original.amount!==+c.extracted.amount)
    panel.append(el('p',{},'Amount corrected from '+inr(original.amount,original.currency)+' to '+inr(c.extracted.amount,c.extracted.currency)));
  if(c.promoted_event_id) {
    const current=event||state.events.find(e=>e.event_id===c.promoted_event_id);
    panel.append(el('p',{},current?'Current record '+txSummary(current)+' · '+friendly(current.status):'Removed from transactions'));
  }
  if(review) $('#editor-actions').append(txButton('Discard',ev=>guarded(ev.currentTarget,async()=>{
    if(!confirm('Discard this proposal? No transaction will be added.')) return;
    try {
      await api('/candidates/'+c._id+'/discard',null);
    } catch (error) {
      $('#editor-error').textContent=error.message;
      return;
    }
    $('#editor').close();
    await loadEvidence();
  }),'danger'));
}

function eventFields(e) {
  return {amount:e.amount,event_type:e.event_type,category:e.category_name||e.category||null,
    currency:e.currency,description:e.merchant||'',event_date:e.event_date,
    recurrence_interval:e.recurrence_interval||null,status:['AMENDED','CANCELLED'].includes(e.status)?'SCHEDULED':e.status};
}

async function previewSeries(before,after) {
  if(!before?.recurrence_interval && !after?.recurrence_interval) return true;
  const lines=[(after?'Change':'Remove')+' the entire series from its start, including past dates and dates beyond this 90-day preview?'];
  for(const [label,x] of [['Before',before],['After',after]]) {
    if(!x) continue;
    const dates=await api(currentUser('events/occurrences'),x);
    const schedule=dates.length>15 ? dates.length+' daily dates, '+dates[0]+' through '+dates.at(-1) : dates.join(', ');
    lines.push(label+' · '+(x.recurrence_interval||'Once')+' from '+x.event_date+' · '+inr(x.amount,x.currency)+'\n'+(schedule||'No dates in this window'));
  }
  return confirm(lines.join('\n\n'));
}

async function refreshLedger() {
  const old=state.outlook;
  await loadEvidence();
  await loadEvents();
  const now=state.outlook;
  const impact = location.hash==='#inbox' ? $('#scan-impact') : $('#impact');
  impact.textContent='Balance '+cash(old.current_balance)+' → '+cash(now.current_balance)+' · Safe to spend '+cash(old.capacity)+' → '+cash(now.capacity);
  impact.scrollIntoView({block:'center'});
}

async function removeEvent(e) {
  if(e.recurrence_interval ? !await previewSeries(eventFields(e),null) : !confirm('Remove '+txSummary(e)+' and its linked records from the forecast?')) return;
  await api(currentUser('events/'+e.event_id+'/remove?series=true'),{confirm:true});
  await refreshLedger();
}

function openEditor(event=null,doc=null) {
  const form=$('#event-form'), controls=form.elements, c=doc?.candidate;
  const review=c?.validation?.result==='HELD';
  $('#editor-title').textContent=doc?review?'Review transaction':'Source evidence':event?'Edit transaction':'Add transaction';
  $('#editor-error').textContent='';
  $('#pipeline').replaceChildren();
  $('#editor-actions').replaceChildren();
  form.hidden=!!doc&&!review;
  $('#editor').classList.toggle('reviewing',review);
  $('#extra-fields').open=!review || !c.extracted.event_type || !c.extracted.category;
  form.oninvalid=()=>{$('#extra-fields').open=true;};
  form.reset();
  const initial=event||c?.extracted||{};
  const values=eventFields(initial);
  for(const [key,value] of Object.entries(values)) if(value!=null) controls[key].value=value;
  controls.amount.value=initial.amount?Math.abs(initial.amount):'';
  controls.direction.value=Number(initial.amount)>0?'+':'-';
  controls.currency.value=initial.currency||state.currency;
  controls.event_date.value=initial.event_date===null?'':initial.event_date||state.meta.as_of;
  controls.match.querySelector('[value=same]').disabled=!!event;
  controls.match.parentElement.hidden=!review || !c.resolved?.parent_event_id || c.action!=='CREATE';
  controls.event_type.onchange=()=>{
    const type=controls.event_type.value;
    controls.direction.disabled=!['TRANSFER','INVESTMENT'].includes(type);
    if(controls.direction.disabled) controls.direction.value=type==='INCOME'?'+':'-';
  };
  controls.event_type.onchange();
  const label=()=>{
    form.querySelector('button').textContent=review && controls.amount.value ?
      'Confirm '+inr(controls.amount.value,controls.currency.value)+' '+friendly(controls.event_type.value).toLowerCase() :
      review?'Confirm transaction':'Save transaction';
  };
  form.oninput=label;
  label();
  let submitted, operation;
  form.onsubmit=async ev=>{
    ev.preventDefault();
    const button=ev.submitter;
    button.disabled=true;
    try {
      const {direction,match,...body}=formData(form);
      body.amount=(controls.direction.value==='-'?'-':'')+body.amount.replace(/^-/,'');
      body.category ||= null;
      body.recurrence_interval ||= null;
      const target=event || (c && c.action!=='CREATE' && state.events.find(e=>e.event_id===c?.resolved?.parent_event_id));
      if(!await previewSeries(target?eventFields(target):null,body)) return;
      const path=event?currentUser('events/'+event.event_id+'?series=true&separate='+(match==='separate')):
        review?'/candidates/'+c._id+'/confirm'+(match?'?match='+match:''):currentUser('events');
      if(!event&&!review && submitted!==JSON.stringify(body)) {
        submitted=JSON.stringify(body);
        operation=crypto.randomUUID();
      }
      const result=await api(path,body,operation);
      if(result.candidate?.validation.result==='REJECTED') throw Error(result.candidate.validation.errors.join(' '));
      try {
        if(result.evidence?.status==='REVIEW') await loadEvidence();
        else await refreshLedger();
      } finally { $('#editor').close(); }
      if(result.evidence?.status==='REVIEW') inspectSource(state.docs.find(d=>d._id===result.evidence._id));
    } catch(error) {
      if($('#editor').open) {
        if(error.message.includes('Possible match')) controls.match.parentElement.hidden=false;
        $('#editor-error').textContent=error.message;
        $('#editor-error').scrollIntoView({block:'nearest'});
      } else toast(error.message,true);
    } finally {button.disabled=false;}
  };
  $('#editor').showModal();
  $('#editor').scrollTop=0;
}

function setupTransactions() {
  $('#add-event').onclick=()=>openEditor();
  $('#close-editor').onclick=()=>$('#editor').close();
  $('#filters details').open=innerWidth>=1024;
  $('#filters').onsubmit=e=>e.preventDefault();
  $('#filters').oninput=renderEvents;
  $('#filters').onreset=()=>queueMicrotask(renderEvents);
  const form=$('#evidence-form');
  form.elements.kind.onchange=()=>{
    const receipt=form.elements.kind.value==='receipt';
    for(const field of [form.elements.receipt,form.elements.raw_text]) {
      field.disabled=field.parentElement.hidden=(field.type==='file')!==receipt;
    }
  };
  form.onsubmit=e=>{
    e.preventDefault();
    guarded(e.submitter,async()=>{
      const file=form.elements.receipt.files[0];
      const upload=!form.elements.receipt.disabled;
      const doc=await api(currentUser(upload?'receipts':'evidence'),upload?file:formData(form));
      const external=$('#external').checked;
      form.reset();
      form.elements.kind.onchange();
      await extractSource(doc._id,external);
    });
  };
}
