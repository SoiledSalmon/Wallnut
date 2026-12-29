'use strict';

const paths = {
  grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  bag:'M4 7h16l1 14H3zM8 9V6a4 4 0 0 1 8 0v3',
  swap:'M3 7h17l-4-4M21 17H4l4 4', chart:'M3 3v18h18M6 15l5-6 4 3 6-8',
  history:'M3 5v5h5M3 10a9 9 0 1 1 1 7M12 7v5l3 2',
  code:'M7 7l-5 5 5 5M17 7l5 5-5 5M14 4l-4 16', menu:'M3 5h18M3 12h18M3 19h18',
  calendar:'M3 5h18v16H3zM7 3v4M17 3v4M3 10h18M7 14h2M13 14h2M7 17h2',
  reset:'M3 4v6h6M3 10a9 9 0 1 1 1 7', arrow:'M3 12h17m-7-7 7 7-7 7',
  expand:'M5 19 19 5M6 5h13v13', settings:'M3 7h4m4 0h10M3 17h10m4 0h4M7 5h4v4H7zm6 10h4v4h-4z',
  wallet:'M20 8H5a2 2 0 0 1 0-4h13v4M3 6v12a2 2 0 0 0 2 2h15V8m1 4h-5a2 2 0 0 0 0 4h5z',
  laptop:'M4 5h16v12H4zM4 17l-2 3h20l-2-3', pc:'M3 4h18v13H3zM12 17v4M8 21h8',
  phones:'M3 15v-3a9 9 0 0 1 18 0v3M3 14h5v7H5l-2-2zm18 0h-5v7h3l2-2z',
  salary:'M3 8l9-5 9 5H3zm3 3v7m6-7v7m6-7v7M3 21h18',
  rent:'M2 11l10-8 10 8M5 9v12h5v-7h4v7h5V9',
  bill:'M5 3l3 2 4-2 4 2 3-2v18l-3-2-4 2-4-2-3 2zM9 10h6m-6 4h4',
  wifi:'M2 8a16 16 0 0 1 20 0M5 12a11 11 0 0 1 14 0M8 16a6 6 0 0 1 8 0M12 20h.01'
};

function vector(tag, attrs) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  Object.entries(attrs).forEach(([k,v]) => node.setAttribute(k,v));
  return node;
}

function icon(name) {
  const svg = vector('svg',{viewBox:'0 0 24 24',class:'icon', 'aria-hidden':true});
  svg.append(vector('path',{d:paths[name]}));
  return svg;
}

const shortDate = d => new Date(d+'T00:00:00').toLocaleDateString('en-GB',{day:'numeric',month:'short'});
const cash = n => inr(n,state.currency).replace(/\.00$/, '');
const currentUser = path => '/users/' + state.userId + '/' + path;

function setMenu(open) {
  $('#sidebar').classList.toggle('open',open);
  $('#menu').setAttribute('aria-expanded',open);
}

function route() {
  const id = location.hash.slice(1);
  const page = document.getElementById(id)?.classList.contains('page') ? id : 'dashboard';
  document.querySelectorAll('.page').forEach(p => {p.hidden = p.id !== page;});
  document.querySelectorAll('#sidebar a').forEach(a => {
    if (a.hash === '#' + page) {
      a.setAttribute('aria-current','page');
      $('h1').textContent = page === 'profile-page' ? 'Profile' : a.textContent;
    } else a.removeAttribute('aria-current');
  });
  if(page==='technical' && state.docs) showTool(state.tool||'architecture');
  setMenu(false);
  window.scrollTo(0,0);
  $('h1').focus({preventScroll:true});
}

function setupDashboard() {
  document.querySelectorAll('[data-icon]').forEach(node => node.prepend(icon(node.dataset.icon)));
  window.addEventListener('hashchange',route);
  $('#menu').onclick = () => {
    const open = !$('#sidebar').classList.contains('open');
    setMenu(open);
    if (open) $('#sidebar nav a').focus();
  };
  $('#sidebar').addEventListener('focusout', e => {
    if (e.relatedTarget && !$('#sidebar').contains(e.relatedTarget) && e.relatedTarget !== $('#menu')) setMenu(false);
  });
  document.addEventListener('keydown',e => {
    if (e.key === 'Escape' && $('#sidebar').classList.contains('open')) {
      setMenu(false); $('#menu').focus();
    }
  });
  document.addEventListener('click',e => {
    if (!e.target.closest('#menu') && (!e.target.closest('#sidebar') || e.target.closest('a'))) setMenu(false);
  });
  $('#period').onchange = showMonth;
  $('#overlay').onchange = () => guarded(null, async () => {
    const choice = $('#overlay').value;
    if (!choice) return showForecast(null);
    if (choice === 'preview') return showForecast(state.preview);
    const a = await api('/requests/' + choice + '/preview', {});
    if ($('#overlay').value === choice) showForecast(a);
  });
  $('#goals').onsubmit = e => {
    e.preventDefault();
    guarded(e.submitter, async () => {
      const p = await api(currentUser('profile'),formData(e.target));
      setProfile(p);
      await loadEvents();
      toast('Preferences saved. Your forecast has been updated.');
    });
  };
  const form = $('#quick');
  for (const input of form.querySelectorAll('input')) input.oninput = () => {
    const match = state.samples.find(r => r.description === form.elements.namedItem('item').value &&
      +r.requested_amount === +form.elements.amount.value);
    updateSample(match);
  };
  form.onsubmit = e => {
    e.preventDefault();
    guarded(e.submitter, async () => {
      const {item,amount,category} = formData(form);
      if (!item.trim()) throw new Error('Enter a purchase name.');
      let rid = state.requests.find(r => r.description === item.trim() && +r.requested_amount === +amount &&
        r.category_id === +category && (!r.target_deadline || state.samples.some(sample => sample.request_id === r.request_id)))?.request_id;
      if (!rid) {
        const r = await api(currentUser('requests'),{description:item.trim(),requested_amount:amount,category_id:+category});
        rid = r.request_id;
      }
      await decide(rid, e.submitter);
    });
  };
}

function setProfile(p) {
  state.profile = p;
  state.currency = p.currency;
  $('#profile').textContent = p.name + ' · ' + p.currency + ' · Fictional finances only';
  for (const input of $('#goals').querySelectorAll('input')) input.value = p[input.name];
  $('#reserve').textContent = cash(p.min_balance_threshold);
  $('#sim-date').replaceChildren(icon('calendar'),shortDate(state.meta.as_of) + ' ' + state.meta.as_of.slice(0,4));
  $('#disclosure').textContent = 'Use fictional data only. Processing is local by default. Review each import before it counts.';
  $('#external').parentElement.hidden = state.meta.extractor !== 'gemini';
}

function updateSample(sample) {
  $('#quick-category').hidden = !!sample;
  $('#samples').querySelectorAll('button').forEach((button,i) =>
    button.setAttribute('aria-pressed',state.samples[i] === sample));
  if (sample) $('#quick').elements.category.value = sample.category_id;
}

function showSamples(reqs) {
  state.requests = reqs;
  if (!state.samples) {
    state.samples = [reqs[1],reqs[0],reqs[2]];
    $('#samples').replaceChildren(...state.samples.map((r,i) => el('button',{type:'button',
      onclick:() => {
        $('#quick').elements.namedItem('item').value = r.description;
        $('#quick').elements.amount.value = +r.requested_amount;
        updateSample(r);
      }},icon(['laptop','phones','pc'][i]),['Laptop','Headphones','Gaming PC'][i])));
    $('#samples button').click();
  }
  refreshOverlay();
}

function refreshOverlay() {
  $('#overlay').replaceChildren(el('option',{value:''},'Without a purchase'),
    ...(state.preview ? [el('option',{value:'preview'},'Last comparison')] : []),
    ...state.requests.map(r => el('option',{value:r.request_id},r.description + ' · ' + cash(r.requested_amount))));
  $('#overlay').value = state.preview ? 'preview' : '';
  if (state.outlook) showForecast(state.preview);
}

function showMonth() {
  const m = state.outlook.month;
  const projected = $('#period').value === 'projected';
  const income = projected ? m.projected_income : m.income;
  const spent = projected ? m.projected_spending : m.spending;
  const largest = Math.max(income,spent,1);
  const bar = (title,amount,style) => el('div',{class:'barrow'},title,
    el('progress',{max:largest,value:amount,class:style,'aria-label':title}),el('b',{},cash(amount)));
  $('#monthly').replaceChildren(bar('Income',income,'income'),bar('Spending',spent,'spent'),
    el('small',{},cash(m.pending) + ' in pending debits ' + (projected ? 'included.' : 'excluded.')));
  const goal = state.profile.target_monthly_savings;
  const gap = state.outlook.days[0].month_margin;
  $('#goal').replaceChildren(el('b',{},'Projected savings · ' + cash(m.projected_savings)),
    el('p',{},'Monthly goal ' + cash(goal) + ' · ' + (gap < 0 ? cash(-gap) + ' short' : 'On track')),
    el('progress',{max:Math.max(+goal,1),value:Math.max(+m.projected_savings,0),'aria-label':'Projected goal progress'}));
  $('#categories').replaceChildren(el('small',{},'Actual spending this month'),
    ...m.categories.map(c => el('div',{class:'category'},c.category,el('b',{},cash(c.amount)),
      el('progress',{'aria-label':c.category,value:c.amount,max:m.spending}))));
  if (!m.categories.length) $('#categories').append(el('p',{},'No completed spending this month.'));
}

function showDashboard(outlook) {
  state.outlook = outlook;
  showInsights($('#month-insights'),{});
  state.preview = null;
  $('#decision').hidden = true;
  if(!state.trace?.decision) state.trace=null;
  $('#capacity').textContent = cash(outlook.capacity);
  $('#balance').textContent = cash(outlook.current_balance);
  const days = outlook.days;
  const events = days.flatMap(d => d.events.filter(e => d.forecast_date > state.meta.as_of || e.status === 'SCHEDULED')
    .map(e => ({...e,date:d.forecast_date})));
  function entry(e) {
    const name = e.category === 'Salary' ? 'Salary' : e.category === 'Rent' ? 'Rent' : e.label;
    const mark = ({Salary:'salary',Rent:'rent',AirNet:'wifi'})[name] || 'bill';
    return el('div',{class:'upcoming-row'},el('span',{class:'stamp '+mark},icon(mark)),
      el('div',{},el('b',{},name),el('small',{},shortDate(e.date) + (e.recurrence ? ' · '+e.recurrence.toLowerCase() : ''))),
      el('strong',{class:+e.amount>0?'credit':''},(+e.amount>0?'+':'')+cash(e.amount)));
  }
  for (const [sel, list] of [['#upcoming',events.slice(0,4)],['#calendar',events]])
    $(sel).replaceChildren(...(list.length ? list.map(entry) : ['No upcoming events in the forecast.']));
  showMonth();
  projection($('#mini'),days,state.profile.min_balance_threshold,true);
  if (state.requests) refreshOverlay();
}

async function loadHistory() {
  const rows = await api(currentUser('history'));
  for (const [selector,list] of [['#recent',rows.slice(0,3)],['#versions',rows]]) {
    $(selector).replaceChildren(...list.map(r => el('button',{class:'history-row',type:'button',
      onclick:() => showDecision(r.decision_id,r.request_id)},
      el('span',{},el('b',{},r.description || 'Purchase #' + r.request_id),
        el('small',{},'Version ' + r.version + ' · ' + fmtStamp(r.created_at))),
      cash(r.requested_amount),badge(r.affordability_status),icon('arrow'))));
    if (!list.length) $(selector).append(el('p',{class:'muted'},'No decisions yet. Check a purchase to save your first result.'));
  }
}

function showForecast(a) {
  $('#forecast-note').textContent = a ? (a.description || 'Purchase') + ' · ' + cash(a.price) + ' · ' +
    fmtDate(a.proposed_date) + ' · ' + (a.winner ? a.winner.plan_type : 'Wait — showing the unsafe cash payment') +
    '. Dashed lines show the original projection.' : 'Without a new purchase. Select a purchase to see how it changes your balance and savings.';
  projection($('#full-chart'),a?.forecast || state.outlook.days,a?.minimum || state.profile.min_balance_threshold,false);
}

function projection(container,days,minimum,mini) {
  const width = 600, height = 180;
  const values = days.flatMap(d => [d.projected_balance,d.projected_savings,d.before_balance,d.before_savings].filter(v=>v!=null).map(Number));
  const max = Math.max(...values,+minimum,1);
  const min = Math.min(...values,0);
  const magnitude = 10**Math.floor(Math.log10((max-min)/4));
  const step = [1,2,2.5,5,10].find(n => n*magnitude >= (max-min)/4) * magnitude;
  const top = Math.ceil(max/step)*step, bottom = Math.floor(min/step)*step;
  const x = i => width*i/89, y = n => height*(top-n)/(top-bottom);
  const chart = el('div',{class:'plot'});
  const svg = vector('svg',{viewBox:'0 0 600 180',preserveAspectRatio:'none','aria-hidden':true});
  chart.append(svg);
  const gradient = vector('linearGradient',{id:container.id+'-shade',x2:'0%',y2:'100%'});
  for (const [offset,opacity] of [['0%',.22],['100%',.01]])
    gradient.append(vector('stop',{offset,'stop-color':'#528d69','stop-opacity':opacity}));
  svg.append(gradient);
  function line(y1,style) {
    svg.append(vector('line',{x1:0,x2:width,y1,y2:y1,class:style}));
  }
  for(let tick=bottom; tick<=top; tick+=step) {
    line(y(tick),'guide');
    const label = el('span',{class:'tick'},Math.abs(tick)>=1000?'₹'+ +(tick/1000).toFixed(2)+'k':cash(tick));
    label.style.top = y(tick)*100/height+'%';
    chart.append(label);
  }
  for(const i of [0,22,44,66,89]) {
    const date = el('span',{class:'axis'},shortDate(days[i].forecast_date));
    date.style.left = x(i)*100/width+'%';
    chart.append(date);
  }
  for(const key of ['projected_balance','projected_savings','before_balance','before_savings']) {
    if (days[0][key] == null) continue;
    const d = days.map((day,i) => (i?'H'+x(i)+'V':'M0 ')+y(day[key])).join(' ');
    if (key==='projected_balance')
      svg.append(vector('path',{d:d+'V180H0Z',fill:'url(#'+gradient.id+')'}));
    svg.append(vector('path',{d,fill:'none',class:key,'stroke-width':2.3}));
    if(key.startsWith('projected')) {
      days.forEach((day,i)=>{
        if(i && day[key]===days[i-1][key] && i!==89) return;
        const dot = el('i',{class:'point '+key});
        dot.style.left=x(i)*100/width+'%';
        dot.style.top=y(day[key])*100/height+'%';
        chart.append(dot);
      });
    }
  }
  line(y(minimum),'limit');
  const marker = el('div',{class:'cursor'});
  const range = el('input',{type:'range',min:0,max:89,value:0,'aria-label':'Inspect daily projection'});
  const detail = el('output',{class:'inspection'});
  const lowest = days.reduce((a,b)=>+a.projected_balance<=+b.projected_balance?a:b);
  const missed = days.find(d=>d.month_margin < 0);
  const note = el('div',{class:'insight'},icon('chart'),el('span',{},
    'Lowest balance ',el('b',{},cash(lowest.projected_balance)), ' on ',shortDate(lowest.forecast_date),
    lowest.events.length ? ' after '+lowest.events.map(e=>e.label).join(', ') : '',
    +lowest.headroom_above_min<0?' · '+cash(-lowest.headroom_above_min)+' below reserve.':'.',
    missed ? ' Savings shortfall of '+cash(-missed.month_margin)+' in '+missed.forecast_date.slice(0,7)+'.':''));
  function inspect(i) {
    const d=days[i];
    marker.style.left=x(i)*100/width+'%';
    range.value=i;
    range.setAttribute('aria-valuetext',fmtDate(d.forecast_date)+', balance '+cash(d.projected_balance)+', savings '+cash(d.projected_savings));
    detail.textContent=[fmtDate(d.forecast_date),'Balance '+cash(d.projected_balance),'Savings '+cash(d.projected_savings),
      !mini?'Net '+cash(d.net_flow)+' · Reserve margin '+cash(d.headroom_above_min)+' · Month to date '+cash(d.month_to_date):'',
      d.before_balance!=null?'Before purchase '+cash(d.before_balance)+' balance, '+cash(d.before_savings)+' savings · Payment '+cash(d.payment):'',
      describeEvents(d.events,cash)].filter(Boolean).join(' · ');
  }
  range.oninput=()=>inspect(+range.value);
  range.onpointermove=e=>{
    if(e.pointerType==='mouse' && !e.buttons) inspect(Math.round(89*e.offsetX/range.clientWidth));
  };
  chart.append(marker,range);
  inspect(days.indexOf(lowest));
  const legend=el('div',{class:'legend'},el('span',{},'Balance'),el('span',{},'Savings'),el('span',{},'Reserve '+cash(minimum)));
  container.replaceChildren(legend,chart,detail,note);
}


function showInsights(panel, context) {
  // Replace the whole view so a late provider reply cannot overwrite a newer result.
  const lines=el('div',{class:'brief-lines'});
  const status=el('p',{class:'muted',role:'status'},'Checking verified figures…');
  const button=el('button',{class:'secondary',type:'button'},'Ask Gemini to explain');
  const enabled=state.meta.extractor==='gemini';
  const notes={
    local:enabled?'Local explanation':'Local explanation · Gemini is offline',
    offline:'Gemini is offline', limit:'AI requests disabled', session_limit:'Demo AI limit reached',
    daily_limit:'Daily AI limit reached', provider_limit:'Gemini quota reached',
    unavailable:'Gemini unavailable or reply could not be verified',
    gemini:'Gemini selected the emphasis and wording. PostgreSQL supplied all figures.'
  };
  async function load(external) {
    button.disabled=true;
    try {
      const result=await api('/insights',{...context,external});
      lines.replaceChildren(...Object.entries(result.lines).map(([title,text])=>
        el('section',{},el('strong',{},title),el('p',{},text))));
      status.textContent=notes[result.mode]+(external && result.mode!=='gemini'?' · Showing local explanation.':'');
      button.hidden=!enabled||result.mode==='gemini'||result.mode.includes('limit');
      button.textContent='Ask Gemini to explain';
    } catch {
      status.textContent=lines.childElementCount?'Unable to refresh. Previous explanation retained.':'Insights unavailable. Retry when connected.';
      if(!lines.childElementCount) button.textContent='Retry locally';
    } finally {button.disabled=false;}
  }
  button.onclick=()=>load(enabled && !!lines.childElementCount);
  panel.replaceChildren(lines,status);
  if(enabled) panel.append(el('p',{class:'muted'},'Optional · Sends verified fictional figures and explanation choices to Gemini. Shared with extraction · '+state.meta.ai_limit+' calls per demo, '+state.meta.daily_limit+' daily across demos.'));
  panel.append(button);
  button.hidden=!enabled;
  load(false).then(()=>{if(!lines.childElementCount) button.hidden=false;});
}
