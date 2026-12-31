'use strict';
// All values are rendered with textContent (never innerHTML): evidence text is untrusted.

const sessionLife = new AbortController();
const state = { view: 0, meta: null, userId: null, currency: null };
const $ = (sel) => document.querySelector(sel);

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === 'class') node.className = v;
    else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v);
  }
  for (const c of children.flat()) node.append(c instanceof Node ? c : document.createTextNode(c ?? ''));
  return node;
}

async function api(path, body, operation) {
  const opts = body === undefined ? {} : body instanceof File ? {method:'POST',body} : { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                           body: body === null ? undefined : JSON.stringify(body) };
  if (state.expires) opts.headers = { ...opts.headers, 'X-Demo-Expires': state.expires };
  if(operation) opts.headers['Idempotency-Key']=operation;
  let res;
  try {
    res=await fetch('/api'+path,{...opts,signal:AbortSignal.any([sessionLife.signal,AbortSignal.timeout(90000)])});
  } catch {
    throw Error(body===undefined || path==='/session' ? 'Could not reach Wallnut. Check your connection and retry.' :
      'Connection interrupted. Check whether the change was saved before retrying.');
  }
  const data = await res.json().catch(() => ({}));
  if (res.status === 410) endDemo();
  if (!res.ok) {
    const d = data.detail;
    throw new Error(Array.isArray(d) ? d.map((x) => `${x.loc.at(-1)}: ${x.msg}`).join('; ') : d || res.statusText);
  }
  return data;
}

let toastTimer;
function toast(message, isError = false) {
  const t = $('#toast');
  t.textContent = message;
  t.className = 'toast' + (isError ? ' error' : '');
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, isError ? 7000 : 3500);
}

async function guarded(button, fn) {
  if (button) button.disabled = true;
  try { await fn(); } catch (e) { toast(e.message, true); } finally { if (button) button.disabled = false; }
}

const inr = (v, cur = 'INR') => v == null ? '—' : (Number(v) < 0 ? '−' : '') +
  (cur === 'INR' ? '₹' : cur + ' ') + Math.abs(Number(v)).toLocaleString('en-IN', { minimumFractionDigits: Number.isInteger(+v) ? 0 : 2, maximumFractionDigits: 2 });
const fmtDate = (d) => d ? new Date(d.length === 10 ? d + 'T00:00:00' : d).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }) : '—';
const fmtTime = (d) => d ? new Date(d).toLocaleString('en-GB', { hour: '2-digit', minute: '2-digit' }) : '—';
const fmtStamp = (d) => d ? new Date(d).toLocaleString('en-GB', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', second: '2-digit' }) : '—';
function openResult() {
  if (location.hash !== '#decision') history.pushState(null,'','#decision');
  route();
  $('#result-title').focus({preventScroll:true});
}

function setupAmounts() {
  for (const field of document.querySelectorAll('#quick [name=amount], #goals input, #scenario [name=price], #request-form [name=requested_amount], #option-form [name=processing_fee]')) {
    field.inputMode='decimal';
    field.onfocus=()=>{
      field.value=field.value.replaceAll(',','');
      field.type='number';
      field.select();
    };
    field.onblur=()=>{
      if (!field.value || !field.validity.valid) return;
      field.type='text';
      field.value=inr(field.value.replaceAll(',','')).slice(1);
    };
    field.form.addEventListener('formdata',event=>{
      if(field.type==='text') event.formData.set(field.name,field.value.replaceAll(',',''));
    });
  }
}

const STATUS_LABEL = { SAFE_NOW: 'Safe Now', SPLIT_PLAN: 'Split Plan', WAIT: 'Wait' };
const STATUS_TONE = { SAFE_NOW: 'ok', SPLIT_PLAN: 'warn', WAIT: 'bad', PASSED: 'ok', HELD: 'warn', REJECTED: 'bad',
                      PROMOTED: 'ok', RECEIVED: 'info', EXTRACTED: 'warn', EXTRACTING: 'info' };
const badge = (text, tone) => el('span', { class: 'badge ' + (tone || STATUS_TONE[text] || '') }, STATUS_LABEL[text] || text);
const formData = (form) => Object.fromEntries(new FormData(form).entries());

// ---------- meta and users ----------

async function loadMeta() {
  state.meta = await api('/meta');
  const m = state.meta;
  document.querySelectorAll('[data-currencies]').forEach((s) =>
    s.replaceChildren(...m.currencies.map((c) => el('option', { value: c.currency_code }, c.currency_code))));
  document.querySelectorAll('[data-categories]').forEach((s) => s.replaceChildren(
    ...(s.hasAttribute('data-allow-none') ? [el('option', { value: '' }, s.closest('#filters') ? 'All categories' : '(none)')] : []),
    ...m.categories.map((c) => el('option', { value: s.hasAttribute('data-ids') ? c.category_id : c.category_name },
                                  c.category_name + (!s.closest('#quick') && c.is_discretionary ? ' (discretionary)' : '')))));
  document.querySelector('#event-form [name=event_date]').value = m.as_of;
}

async function loadUser() {
  const p = await api(`/users/${state.userId}/profile`);
  setProfile(p);
  $('#decision-body').hidden = true;
  $('#decision-empty').hidden = false;

  await Promise.all([loadEvidence(), loadEvents(), loadRequests(), loadAudit(), loadHistory()]);
}

// ---------- requests ----------

async function loadRequests(newRequest) {
  const reqs = await api(`/users/${state.userId}/requests`);
  if(state.requests && reqs.length!==state.requests.length) await Promise.all([loadEvents(),loadEvidence()]);
  showSamples(reqs);
  const form = $('#scenario');
  const select = $('#scenario-request');
  const previous = select.value;
  select.replaceChildren(new Option('Without a purchase',''),...reqs.map(r => new Option(r.description+' · '+cash(r.requested_amount),r.request_id)));
  const day = form.elements.proposed_date;
  day.min = state.meta.as_of;
  const end = new Date(day.min);
  end.setUTCDate(end.getUTCDate() + 89);
  day.max = end.toISOString().slice(0,10);
  select.value = newRequest || previous;
  if (newRequest || !previous) setScenario(select.value);
  const optionRequest = $('#option-request');
  const selected = newRequest || optionRequest.value;
  optionRequest.replaceChildren(...reqs.map(r => new Option(r.description + ' · ' + cash(r.requested_amount),r.request_id)));
  if (selected) optionRequest.value = selected;
  $('#purchases').replaceChildren(...reqs.map(r => {
    const terms = el('div');
    const details = el('details',{},el('summary',{},'Payment terms'),terms);
    details.ontoggle = async () => {
      if (!details.open) return;
      terms.textContent = 'Loading terms…';
      try {
        const options = await api('/requests/' + r.request_id + '/options');
        terms.replaceChildren(...options.map(o => el('p',{},o.plan_type === 'FULL' ? 'Pay in full' :
          o.plan_type + ' · ' + o.tenure_months + ' months · ' + o.interest_rate_bps / 100 +
          '% a year · ' + cash(o.processing_fee) + ' fee' + (o.illustrative ? ' · estimated' : ' · entered'))));
      } catch (error) { terms.textContent = error.message + ' Reopen to retry.'; }
    };
    return el('article',{class:'record'},
      el('div',{},el('strong',{},r.description || 'Purchase #' + r.request_id),
        el('small',{},r.category_name + (r.target_deadline ? ' · By ' + fmtDate(r.target_deadline) : '')),
        details),
      el('div',{},el('strong',{},cash(r.requested_amount)),el('br'),r.affordability_status ? badge(r.affordability_status) : ''),
      el('div',{class:'row'},el('button',{type:'button',onclick:e=>decide(r.request_id,e.currentTarget)},
        r.current_decision_id ? 'Re-decide' : 'Decide'),
        r.current_decision_id ? txButton('View',()=>showDecision(r.current_decision_id,r.request_id)) : ''));
  }));
}

function setScenario(id, analysis, term) {
  const form = $('#scenario');
  const r = state.requests.find(r=>r.request_id===+id);
  $('#scenario-request').value = r ? id : '';
  for(const control of form.querySelectorAll('input,button')) control.disabled=!r;
  form.elements.price.value = analysis?.price ?? r?.requested_amount ?? '';
  form.elements.price.onblur();
  form.elements.proposed_date.value = analysis?.proposed_date || state.meta.as_of;
  form.elements.tenure_months.value = term || '';
}

async function decide(requestId, button) {
  const view = ++state.view;
  await guarded(button, async () => {
    const d = await api(`/requests/${requestId}/decide`, null);
    await Promise.all([loadRequests(requestId), loadAudit(), loadHistory()]);
    if (view === state.view && await renderDecision(d, requestId, null, view)) openResult();
  });
}

async function showDecision(decisionId, requestId) {
  const view = ++state.view;
  await guarded(null, async () => {
    const decision = await api('/decisions/' + decisionId);
    if (view === state.view && await renderDecision(decision, requestId, null, view)) openResult();
  });
}

function describeEvents(events, money) {
  return events.map(e => e.label + ' (#' + e.event_id + ') ' + money(e.amount)).join(', ');
}

function optionCard(o, selected, money) {
  const name = o.plan_type === 'FULL' ? 'Cash' : o.plan_type + ' · ' + o.tenure_months + ' months';
  const card = el('article', { class: selected ? 'selected' : '' },
    el('h3', {}, name + (o.illustrative ? ' · estimated' : o.plan_type === 'FULL' ? '' : ' · entered')),
    badge(selected ? 'Recommended' : o.eligible ? 'Eligible' : 'Ineligible', o.eligible ? 'ok' : 'bad'));
  if (!o.schedule.length) {
    card.append(el('p', {}, 'Price too small for a cent per payment.'));
    return card;
  }
  const reasons = [];
  if (o.late) reasons.push('Purchase date misses the deadline.');
  if (+o.floor_shortfall) reasons.push('Reserve shortfall ' + money(o.floor_shortfall) + '.');
  if (+o.goal_shortfall) reasons.push('Savings shortfall ' + money(o.goal_shortfall) + '.');
  const events = describeEvents(o.floor_events, money);
  card.append(
    el('p', {}, 'Total ', el('strong', {}, money(o.total)), ' · extra ', money(o.extra_cost)),
    el('p', {}, 'Principal ', money(o.principal), ' · annual rate ', o.interest_rate_bps / 100,
      '% · interest ', money(o.interest), ' · fee ', money(o.processing_fee)),
    el('p', {}, 'Upfront ', money(o.upfront), ' · final payment ', fmtDate(o.final_date),
      ' · checked through ', fmtDate(o.evaluated_until)),
    el('p', {}, 'Lowest balance ', money(o.lowest_balance), ' on ', fmtDate(o.floor_date),
      ' · margin ', money(o.lowest_margin), events ? ' · ' + events : '',
      +o.floor_payment ? ' · payment ' + money(o.floor_payment) : ''),
    el('p', {}, 'Tightest savings month ', o.goal_month.slice(0, 7), ' · ', money(o.savings_before),
      ' before, ', money(o.savings_after), ' after.'),
    el('strong', {}, reasons.join(' ')),
    el('details', {}, el('summary', {}, 'Payments through ' + fmtDate(o.final_date)),
      el('ol', {}, ...o.schedule.map(s => el('li', {}, fmtDate(s.due_date), ' · ',
        money(s.installment_amount), ' incl. interest ', money(s.interest))))));
  return card;
}

async function renderDecision(d, requestId, scenario, view) {
  const versions = await api('/requests/' + requestId + '/decisions');
  if (view !== state.view || sessionLife.signal.aborted) return false;
  const dec = d.decision;
  const a = dec ? dec.analysis : d;
  $('#decision-detail').hidden = $('#d-status').hidden = !a;
  if (!a) {
    state.trace=null;
    $('#view-preview').hidden=true;
    $('#result-title').textContent = 'Earlier decision';
    $('#decision-empty').textContent = dec.decision_summary + ' No comparison was recorded for this version.';
    $('#decision-empty').hidden = false;
    $('#decision-body').hidden = true;
    return true;
  }
  const money = value => inr(value, a.currency);
  showInsights($('#plan-insights'),dec ? {decision_id:dec.decision_id} : scenario);
  $('#decision-detail').hidden = false;
  setTrace(a,dec,requestId);
  if (dec) setScenario(requestId,a);
  showForecast(a);
  const opt = a.winner;
  const cash = a.options[0];
  const split = a.status==='SPLIT_PLAN';
  const wait = !opt;
  const version = versions.findIndex(v=>v.decision_id===dec?.decision_id)+1;
  const category = state.requests.find(r=>r.request_id===+requestId)?.category_name;
  $('#decision-empty').hidden = true;
  $('#decision-body').hidden = false;
  $('#result-title').replaceChildren(purchaseName(a.description) + ' · ' + money(a.price),
    el('small',{},[category,dec ? 'Saved decision · Version '+version : 'Unsaved preview',fmtDate(a.proposed_date)].filter(Boolean).join(' · ')));
  const equal=split && opt.schedule.every(p=>+p.installment_amount===+opt.schedule[0].installment_amount);
  const status = wait ? 'Wait · Not safe right now' : split ?
    'Split Plan · '+opt.schedule.length+(equal?' × '+money(opt.schedule[0].installment_amount):' payments')+' '+opt.plan_type :
    (a.proposed_date !== a.as_of ? 'Fits on selected date' : 'Safe Now')+' · Pay in full';
  $('#d-status').replaceWith(Object.assign(badge(status, STATUS_TONE[a.status]), {id:'d-status'}));
  const action = $('#try-scenario');
  action.textContent = wait ? 'Test a later date' : 'Try what-if or wait';
  action.hidden = !wait && !split;
  action.onclick = () => {setScenario(requestId,a,scenario?.tenure_months);showForecast(a);location.hash='forecast';};
  $('#compare-link').onclick = () => {setScenario(requestId,a,scenario?.tenure_months);showForecast(a);};
  $('#compare-link').hidden = split || wait;
  $('#add-terms').onclick = () => {$('#option-request').value=requestId;};
  $('#repayments').hidden = !split;
  $('#cuts').hidden = !a.suggestions.length;
  for(const node of $('#decision-detail').querySelectorAll('details')) node.open=false;
  const tightest = opt || cash;
  const facts = [
    [(opt ? 'Lowest balance' : 'Low if paid in full') + ' · ' + shortDate(tightest.floor_date), money(tightest.lowest_balance)],
    [+tightest.lowest_margin < 0 ? 'Reserve shortfall' : 'Reserve margin', money(Math.abs(tightest.lowest_margin))],
    ['Price', money(a.price)], ['Current balance', money(a.current_balance)], ['Capacity today', money(a.capacity)],
    ['Acquisition deadline', a.deadline ? fmtDate(a.deadline) : 'None'],
    ['Earliest full payment', a.earliest_safe_date ? fmtDate(a.earliest_safe_date) +
      (a.outside_deadline ? ' · after deadline' : '') : 'None in 90 days · later unknown'],
    ['Reserve', money(a.minimum)], ['Monthly goal', money(a.goal)]];
  if (dec) facts.push(['Safe toward request today', money(d.audit?.demo_original ?? dec.amount_safe_to_pay)]);
  const figures = facts.map(([k,v]) => el('div', {}, el('dt', {}, k), el('dd', {}, v)));
  const bnpl = a.options.find(o=>o.plan_type==='BNPL' && o.tenure_months===3);
  const event = tightest.floor_events.map(e=>e.label).join(', ');
  const key = figures.slice(0,2);
  key[1].className = +tightest.lowest_margin<0 ? 'debit' : 'credit';
  if(wait && bnpl) {
    key[0]=el('div',{class:'debit'},el('dt',{},'Cash reserve gap'),el('dd',{},money(cash.floor_shortfall)));
    key[1]=el('div',{class:'debit'},el('dt',{},'3× BNPL reserve gap'),el('dd',{},money(bnpl.floor_shortfall)));
  }
  $('#key-figures').replaceChildren(...key);
  $('#d-facts').replaceChildren(...figures.slice(wait && bnpl ? 0 : 2));
  let answer;
  if(wait) {
    answer='Your existing plan stays unchanged. No payment option qualifies.';
  } else if(split) {
    answer = money(opt.upfront)+' upfront. Final payment on '+fmtDate(opt.final_date)+'.';
    if(!a.earliest_safe_date) answer+=' No full payment fits within 90 days.';
  } else {
    answer='Pay '+money(a.price)+' on '+fmtDate(a.proposed_date)+'. Your balance meets the reserve'+
      (event?' after '+event:'')+'. '+new Date(opt.goal_month+'T00:00:00').toLocaleDateString('en-GB',{month:'long'})+
      ' savings would be '+money(opt.savings_after)+'.';
  }
  if (+cash.floor_shortfall) answer += ' Paying in full leaves you ' + money(cash.floor_shortfall) +
    ' below your reserve on ' + fmtDate(cash.floor_date) + (cash.floor_events.length?' after '+cash.floor_events.map(e=>e.label).join(', '):'')+'.';
  if (+cash.goal_shortfall && !+cash.floor_shortfall) answer += ' Full payment misses the savings goal by '+money(cash.goal_shortfall)+'.';
  if (cash.late) answer += ' The selected date is past your deadline.';
  $('#d-summary').textContent = answer + (+cash.existing_floor_gap || +cash.existing_goal_gap ?
    ' Before purchase: reserve gap ' + money(cash.existing_floor_gap) + ', savings gap ' + money(cash.existing_goal_gap) + '.' : '');
  const header = el('div',{class:'compare-head'},...['Payment option','Status','Upfront','Extra','Total','Final payment'].map(t=>el('span',{},t)));
  $('#comparison').replaceChildren(header,...a.options.map(o=>{
    const chosen=o.option_id===opt?.option_id;
    const name = o.plan_type==='FULL' ? 'Pay in full' : o.plan_type+' · '+o.tenure_months+' months';
    const line = el('summary',{},el('span',{},name,el('small',{},o.plan_type==='FULL'?'Cash':(o.illustrative?'Estimated':'Entered')+' · '+o.interest_rate_bps/100+'%')),
      badge(chosen?'Recommended':o.eligible?'Eligible':'Ineligible',o.eligible?'ok':'bad'),
      ...['upfront','extra_cost','total'].map((field,i)=>el('span',{},el('small',{class:'compact'},['Upfront','Extra','Total'][i]),money(o[field]))),
      el('span',{class:'wide'},fmtDate(o.final_date)));
    return el('details',{class:chosen?'selected':''},line,optionCard(o,chosen,money));
  }));
  $('#assumptions').textContent = 'First payment and fee at purchase. Interest accrues monthly on the remaining principal. Recurring events continue at recorded amounts. Future currency conversions use the latest rate known today. No extra income assumed.';
  $('#later').hidden = !a.later_events.length;
  $('#later ul').replaceChildren(...a.later_events.map(r => el('li', {}, fmtDate(r.date), ' · ', describeEvents(r.events, money))));
  $('#curve-title').textContent = '90 days · dashed before, solid after ' + (opt ? opt.plan_type : 'unsafe cash payment') + ' · dotted reserve';
  projection($('#curves'), a.forecast, a.minimum, false);
  $('#plan-table tbody').replaceChildren(...(opt ? opt.schedule.map(p =>
    el('tr', {}, el('td', {}, p.installment_number), el('td', {}, fmtDate(p.due_date)), el('td', { class:'num' }, money(p.installment_amount))))
    : [el('tr', {}, el('td', {colspan:3}, 'Wait · no payment recommended'))]));
  $('#reduction-note').textContent = a.suggestions.length ? 'Hypothetical cuts based on recent spending. Remaining cash gap after cuts: ' +
    money(a.remaining_shortfall) + '. Savings may arrive too late to meet a deadline or monthly goal.' : '';
  $('#cuts-table tbody').replaceChildren(...(a.suggestions.length ? a.suggestions.map(c =>
    el('tr', {}, el('td', {}, c.category_name), el('td', {class:'num'}, money(c.recommended_reduction)), el('td', {}, c.period_days + ' days')))
    : [el('tr', {}, el('td', {colspan:3}, 'No reduction suggested.'))]));
  $('#versions-table tbody').replaceChildren(...versions.map((v,index) => el('tr', {},
    el('td', {}, el('button', {type:'button', class:'secondary', onclick:() => showDecision(v.decision_id, requestId)},
      'Version ' + (index+1) + (v.is_current ? ' (current)' : ''))), el('td', {}, badge(v.affordability_status)),
    el('td', {}, fmtStamp(v.valid_time_start)), el('td', {}, v.valid_time_end ? fmtStamp(v.valid_time_end) : 'open'))));
  return true;
}

// ---------- wiring ----------

function wire() {
  setupAmounts();
  $('#view-preview').onclick = openResult;
  $('#metric').onchange = () => showForecast(state.comparison);
  $('#scenario-request').onchange = () => {
    const id=$('#scenario-request').value;
    setScenario(id);
    $('#view-preview').hidden=true;
    if(id) $('#scenario').requestSubmit();
    else { state.view++; showForecast(null); }
  };
  $('#end-session').onclick = e => guarded(e.currentTarget, async () => {
    if (!confirm('End this session across all tabs? Your edits, messages, uploads and saved decisions will be lost.')) return;
    await api('/session/end',{confirm:true});
    endDemo();
  });
  $('#scenario').addEventListener('submit', e => {
    e.preventDefault();
    guarded(e.submitter, async () => {
      const view = ++state.view;
      const {rid, price, proposed_date, tenure_months} = formData(e.target);
      const scenario = {price, proposed_date, tenure_months: tenure_months || null};
      const a = await api('/requests/' + rid + '/preview', scenario);
      if (view === state.view) await renderDecision(a, rid, {request_id:+rid,...scenario}, view);
    });
  });
  $('#wait-month').addEventListener('click', () => {
    const form = $('#scenario');
    const day = new Date(state.meta.as_of);
    day.setUTCMonth(day.getUTCMonth() + 1);
    form.elements.proposed_date.value = day.toISOString().slice(0,10);
    form.requestSubmit();
  });
  $('#retry').addEventListener('click', () => location.reload());
  $('#reset').addEventListener('click', (e) => guarded(e.target, async () => {
    if (!confirm('Start Over? This removes your changes, evidence, plans, decision history and audit edits across all tabs. Asha’s original data will be restored.')) return;
    await api('/session/reset', { confirm: true });
    location.replace(location.pathname);
  }));
  setupTransactions();
  $('#request-form').addEventListener('submit', (e) => { e.preventDefault(); guarded(e.submitter, async () => {
    const f = formData(e.target);
    const r = await api(`/users/${state.userId}/requests`, { ...f, category_id: Number(f.category_id), target_deadline: f.target_deadline || null });
    e.target.reset();
    await loadRequests(r.request_id);
    toast('Purchase saved. Preview the payment options above.'); }); });
  $('#option-form').addEventListener('submit', (e) => { e.preventDefault(); guarded(e.submitter, async () => {
    const f = formData(e.target);
    await api(`/requests/${f.request_id}/options`, { plan_type: f.plan_type, tenure_months: Number(f.tenure_months),
      interest_rate_bps: Math.round(Number(f.annual_rate) * 100), processing_fee: f.processing_fee });
    toast('Payment plan saved. Recheck the purchase to compare it.'); await loadRequests(); }); });
  setupShowcase();

}

function endDemo(message = 'Your session has ended. Your previous changes are no longer available.') {
  sessionLife.abort();
  $('#editor').close();
  $('main').hidden = true;
  $('#masthead').hidden = true;
  $('#reset').disabled = true;
  $('#session-status').textContent = message;
  $('#retry').hidden = false;
}

async function boot() {
  const session = await api('/session', null);
  state.expires = session.expires_at;
  const remaining = Date.parse(state.expires) - Date.now();
  const expired = () => Date.now() >= Date.parse(state.expires);
  setTimeout(() => endDemo(), Math.max(0, remaining));
  window.addEventListener('pageshow', (e) => { if (e.persisted) location.reload(); });
  await loadMeta();
  state.userId = (await api('/users'))[0].user_id;
  await loadUser();
  if (expired()) return endDemo();
  $('#session-status').textContent = '';
  $('#expiry').textContent = 'Session changes expire at ' + fmtTime(state.expires) + ' (local time)';
  if (session.replaced) toast('Your session expired. Your original records have been restored.');
  $('main').hidden = false;
  route();
  $('#reset').disabled = false;
}

setupDashboard();
wire();
const slowBoot=setTimeout(()=>{
  $('#session-status').textContent='Still loading your records…';
},4000);
boot().catch(error => {
  endDemo(error.message || 'Could not open Wallnut. Check your connection and allow cookies, then retry.');
  $('#retry').textContent = 'Retry';
}).finally(()=>clearTimeout(slowBoot));
