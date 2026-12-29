'use strict';
// All values are rendered with textContent (never innerHTML): evidence text is untrusted.

const state = { meta: null, userId: null, currency: null };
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
    res=await fetch('/api'+path,{...opts,signal:AbortSignal.timeout(90000)});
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
  (cur === 'INR' ? '₹' : cur + ' ') + Math.abs(Number(v)).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const fmtDate = (d) => d ? new Date(d.length === 10 ? d + 'T00:00:00' : d).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' }) : '—';
const fmtTime = (d) => d ? new Date(d).toLocaleString('en-GB', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—';
const fmtStamp = (d) => d ? new Date(d).toLocaleString('en-GB', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', second: '2-digit' }) : '—';
function openResult() {
  if (location.hash !== '#planner') {
    history.pushState(null,'','#planner');
    route();
  }
  $('#decision').hidden = false;
  $('#result-title').focus({preventScroll:true});
  $('#decision').scrollIntoView({block:'start'});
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
                                  c.category_name + (c.is_discretionary ? ' (discretionary)' : '')))));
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
  select.replaceChildren(...reqs.map(r => el('option', {value:r.request_id}, r.description || '#' + r.request_id)));
  const day = form.elements.proposed_date;
  day.min = state.meta.as_of;
  const end = new Date(day.min);
  end.setUTCDate(end.getUTCDate() + 89);
  day.max = end.toISOString().slice(0,10);
  select.onchange = () => {
    form.elements.price.value = reqs[select.selectedIndex].requested_amount;
    day.value = day.min;
    form.elements.tenure_months.value = '';
  };
  if (previous || newRequest) select.value = newRequest || previous;
  if (reqs.length && (!previous || newRequest)) select.onchange();
  const rows = reqs.map((r) => el('tr', {},
    el('td', {}, r.description || '#' + r.request_id), el('td', {}, r.category_name), el('td', { class: 'num' }, inr(r.requested_amount, state.currency)),
    el('td', {}, fmtDate(r.target_deadline)),
    el('td', {}, r.affordability_status ? badge(r.affordability_status) : r.status),
    el('td', { class: 'mono' }, r.options.map((o) => o.plan_type === 'FULL' ? `#${o.option_id} FULL` :
      `#${o.option_id} ${o.plan_type} ${o.tenure_months}m ${o.interest_rate_bps / 100}% fee ${o.processing_fee}${o.illustrative ? ' (illustrative)' : ''}`).join(' · ')),
    el('td', {},
      el('button', { type: 'button', onclick: (e) => decide(r.request_id, e.target) }, r.current_decision_id ? 'Re-decide' : 'Decide'),
      r.current_decision_id ? el('button', { type: 'button', class: 'secondary', onclick: () => showDecision(r.current_decision_id, r.request_id) }, 'View') : '')));
  $('#requests-table tbody').replaceChildren(...(rows.length ? rows : [el('tr', {}, el('td', { colspan: 7, class: 'muted' }, 'No requests yet.'))]));
  $('#option-request').replaceChildren(...reqs.map((r) => el('option', { value: r.request_id }, `#${r.request_id} ${inr(r.requested_amount, state.currency)}`)));
}

async function decide(requestId, button) {
  await guarded(button, async () => {
    const d = await api(`/requests/${requestId}/decide`, null);
    await Promise.all([loadRequests(requestId), loadAudit(), loadHistory()]);
    await renderDecision(d, requestId);
    openResult();
  });
}

async function showDecision(decisionId, requestId) {
  await guarded(null, async () => { await renderDecision(await api(`/decisions/${decisionId}`), requestId); openResult(); });
}

function describeEvents(events, money) {
  return events.map(e => e.label + ' (#' + e.event_id + ') ' + money(e.amount)).join(', ');
}

function optionCard(o, selected, money) {
  const name = o.plan_type === 'FULL' ? 'Cash' : o.plan_type + ' · ' + o.tenure_months + ' months';
  const card = el('article', { class: selected ? 'selected' : '' },
    el('h3', {}, name + (o.illustrative ? ' · illustrative' : '')),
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

async function renderDecision(d, requestId, scenario) {
  const versions = await api('/requests/' + requestId + '/decisions');
  const dec = d.decision;
  const a = dec ? dec.analysis : d;
  if (!a) {
    $('#result-title').textContent = 'Legacy decision #' + dec.decision_id;
    $('#decision-empty').textContent = dec.decision_summary + ' No comparison was recorded for this version.';
    $('#decision-empty').hidden = false;
    $('#decision-body').hidden = true;
    return;
  }
  const money = value => inr(value, a.currency);
  showInsights($('#plan-insights'),dec ? {decision_id:dec.decision_id} : scenario);
  state.preview = a;
  refreshOverlay();
  setTrace(a,dec,requestId);
  const opt = a.winner;
  const cash = a.options[0];
  $('#decision-empty').hidden = true;
  $('#decision-body').hidden = false;
  $('#result-title').textContent = (dec ? 'Saved decision #' + dec.decision_id : 'Hypothetical · unsaved') +
    ' · ' + (a.description || 'Purchase #' + requestId) + ' · ' + fmtDate(a.proposed_date);
  const status = a.status === 'SAFE_NOW' && a.proposed_date !== a.as_of ? 'Fits on selected date' : STATUS_LABEL[a.status];
  $('#d-status').replaceWith(Object.assign(badge(status, STATUS_TONE[a.status]), {id:'d-status'}));
  const facts = [
    ['Price', money(a.price)], ['Current balance', money(a.current_balance)], ['Capacity today', money(a.capacity)],
    ['Acquisition deadline', a.deadline ? fmtDate(a.deadline) : 'None'],
    ['Earliest full payment', a.earliest_safe_date ? fmtDate(a.earliest_safe_date) +
      (a.outside_deadline ? ' · after deadline' : '') : 'None in 90 days · later unknown'],
    ['Reserve', money(a.minimum)], ['Monthly goal', money(a.goal)]];
  if (dec) facts.push(['Safe toward request today', money(d.audit?.demo_original ?? dec.amount_safe_to_pay)]);
  $('#d-facts').replaceChildren(...facts.map(([k,v]) => el('div', {}, el('dt', {}, k), el('dd', {}, v))));
  let answer = 'Wait for a better date. No available plan fits this purchase.';
  if (a.status === 'SAFE_NOW') answer = 'Pay ' + money(a.price) + ' in full on ' + fmtDate(a.proposed_date) +
    '. Your lowest balance would be ' + money(opt.lowest_balance) + ' on ' + fmtDate(opt.floor_date) + '.';
  if (a.status === 'SPLIT_PLAN') answer = 'Pay ' + money(opt.upfront) + ' on ' + fmtDate(a.proposed_date) +
    ' with ' + (opt.plan_type === 'BNPL' ? 'buy now, pay later' : 'monthly installments') +
    '. The lowest-cost eligible plan totals ' + money(opt.total) + ' across ' + opt.schedule.length +
    ' payments ending ' + fmtDate(opt.final_date) + '.';
  if (+cash.floor_shortfall) answer += ' Paying in full would leave you ' + money(cash.floor_shortfall) +
    ' below your reserve on ' + fmtDate(cash.floor_date) + '.';
  if (+cash.goal_shortfall) answer += ' Full payment misses the ' +
    new Date(cash.goal_month+'T00:00:00').toLocaleDateString('en-GB',{month:'long',year:'numeric'}) +
    ' savings goal by ' + money(cash.goal_shortfall) + '.';
  if (cash.late) answer += ' The selected date is past your deadline.';
  $('#d-summary').textContent = answer + (+cash.existing_floor_gap || +cash.existing_goal_gap ?
    ' Before purchase: reserve gap ' + money(cash.existing_floor_gap) + ', savings gap ' + money(cash.existing_goal_gap) + '.' : '');
  $('#comparison').replaceChildren(...a.options.map(o => optionCard(o, o.option_id === opt?.option_id, money)));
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
  $('#versions-table tbody').replaceChildren(...versions.map(v => el('tr', {},
    el('td', {}, el('button', {type:'button', class:'secondary', onclick:() => showDecision(v.decision_id, requestId)},
      '#' + v.decision_id + (v.is_current ? ' (current)' : ''))), el('td', {}, badge(v.affordability_status)),
    el('td', {}, fmtStamp(v.valid_time_start)), el('td', {}, v.valid_time_end ? fmtStamp(v.valid_time_end) : 'open'))));
}

// ---------- wiring ----------

function wire() {
  $('#scenario').addEventListener('submit', e => {
    e.preventDefault();
    guarded(e.submitter, async () => {
      const {rid, price, proposed_date, tenure_months} = formData(e.target);
      const scenario = {price, proposed_date, tenure_months: tenure_months || null};
      const a = await api('/requests/' + rid + '/preview', scenario);
      await renderDecision(a, rid, {request_id:+rid,...scenario});
      openResult();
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
    if (!confirm('Start Over? This removes your changes, evidence, plans, decision history and audit edits from this demo in all tabs. Asha’s original data will be restored.')) return;
    await api('/session/reset', { confirm: true });
    location.replace(location.pathname);
  }));
  setupTransactions();
  $('#request-form').addEventListener('submit', (e) => { e.preventDefault(); guarded(e.submitter, async () => {
    const f = formData(e.target);
    const r = await api(`/users/${state.userId}/requests`, { ...f, category_id: Number(f.category_id), target_deadline: f.target_deadline || null });
    e.target.reset(); toast(`Request ${r.request_id} created. Preview the payment options above.`); await loadRequests(r.request_id); }); });
  $('#option-form').addEventListener('submit', (e) => { e.preventDefault(); guarded(e.submitter, async () => {
    const f = formData(e.target);
    const r = await api(`/requests/${f.request_id}/options`, { plan_type: f.plan_type, tenure_months: Number(f.tenure_months),
      interest_rate_bps: Number(f.interest_rate_bps), processing_fee: f.processing_fee });
    toast(`Option ${r.option_id} added`); await loadRequests(); }); });
  setupShowcase();

}

function endDemo(message = 'This demo has ended. Your previous changes are no longer available.') {
  $('#editor').close();
  $('main').hidden = true;
  $('#sidebar').hidden = true;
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
  $('#expiry').textContent = 'Fictional demo · INR · Changes expire ' + fmtTime(state.expires) + ' (local time)';
  if (session.replaced) toast('Your previous demo ended. A fresh demo is ready.');
  route();
  $('#reset').disabled = false;
  $('main').hidden = false;
}

setupDashboard();
wire();
const slowBoot=setTimeout(()=>{
  $('#session-status').textContent='Still preparing your demo. The service may be waking up…';
},4000);
boot().catch(error => {
  endDemo(error.message || 'Could not load the demo. Check your connection and allow cookies, then retry.');
  $('#retry').textContent = 'Retry';
}).finally(()=>clearTimeout(slowBoot));
