const $ = selector => document.querySelector(selector);
const base = '/api/matches/demo/';
const teams = ['Mumbai Tide','Delhi Blaze'];
let session = JSON.parse(sessionStorage.getItem('session'));
let last = JSON.parse(localStorage.getItem('snapshot'));
let balls = [], messages = new Map(), connected = false, notice;
function node(tag, text, cls='') {
  const item = document.createElement(tag);
  item.textContent = text;
  item.className = cls;
  return item;
}
function warn(text) {
  $('#toast').hidden = false;
  $('#toast').textContent = text;
  clearTimeout(notice);
  notice = setTimeout(() => $('#toast').hidden=true, 4000);
}
async function api(url, data) {
  const headers = {'Content-Type':'application/json'};
  if (session) headers.Authorization = 'Bearer '+session.token;
  const response = await fetch(url, {method:data?'POST':'GET', headers,
    body:JSON.stringify(data), signal:AbortSignal.timeout(10000)});
  if (!response.ok) {
    if (response.status===401 && session) signOut();
    throw Error(await response.text());
  }
  return response.json();
}
function signOut() {
  sessionStorage.removeItem('session');
  session = null;
  account();
}
function account() {
  $('#account').textContent = session?'Sign out':'Sign in';
  if (last) prediction();
}
function signedIn() {
  if (!session) $('dialog').showModal();
  return !!session;
}
$('#account').onclick = () => session ? signOut() : signedIn();
$('#close').onclick = () => $('dialog').close();
let signup = false;
$('#toggle').onclick = () => {
  signup = !signup;
  $('#name').hidden = !signup;
  $('#name').required = signup;
  $('#heading').textContent = $('#submit').textContent = signup?'Create account':'Sign in';
  $('#toggle').textContent = signup?'Already registered? Sign in':'Create an account';
  $('#error').textContent = '';
};
$('#login').onsubmit = async e => {
  e.preventDefault();
  try {
    session = await api('/api/auth/'+(signup?'signup':'login'),{
      name:$('#name').value,email:$('#email').value,password:$('#password').value});
    sessionStorage.setItem('session',JSON.stringify(session));
    account();
    $('dialog').close();
    $('#password').value = '';
  } catch (error) { $('#error').textContent=error.message; }
};
function pickKey(m) { return ['pick',session?.user.id,m.game,m.innings,m.over].join('-'); }
function prediction() {
  const m = last.market;
  const picked = m && localStorage.getItem(pickKey(m));
  $('#pickTitle').textContent = m?(last.state.done?'Next innings · ':'Predict ')+ 'over '+m.over:'Predictions closed';
  $('#pickNote').textContent = !connected?'Waiting for live feed':!m?'Next window opens in the next innings.':
    picked?'Locked in · '+picked+' runs':'Choose a runs range before the first delivery.';
  for (const btn of document.querySelectorAll('#choices button')) {
    btn.disabled = !connected || !m || !!picked;
    btn.classList.toggle('selected',picked===btn.textContent);
    btn.onclick = async () => {
      if (!signedIn()) return;
      try {
        const key = pickKey(m);
        const result = await api(base+'predictions',{...m,bucket:btn.textContent});
        localStorage.setItem(key,result.bucket);
        prediction();
      } catch (err) { warn(err.message); }
    };
  }
}
function chip(value) {
  return node('em', value, value==='W'?'wicket':[4,6].includes(value)?'boundary':'');
}
for (const button of document.querySelectorAll('.switcher button')) {
  button.onclick = () => {
    $('main').dataset.view = button.dataset.view;
    for (const option of document.querySelectorAll('.switcher button')) {
      option.setAttribute('aria-pressed', String(option === button));
    }
    if (button.dataset.view === 'chat') $('#messages').scrollTop = $('#messages').scrollHeight;
  };
}

function tracker() {
  const recent = balls.slice(0,12).reverse();
  const runs = recent.reduce((sum,b)=>sum+b.runs,0);
  const wickets = recent.filter(b=>b.wicket).length;
  $('#period').textContent = runs+' runs · '+wickets+' wkts';
  $('#span').textContent = recent.length+' '+(recent.length===1?'delivery':'deliveries')+' incl. extras';
  const bars = $('#bars');
  bars.setAttribute('aria-label', 'Oldest to newest. '+recent.map(b=>b.commentary).join('. '));
  bars.replaceChildren(...recent.map(b=>{
    const col = node('div','',b.wicket?'lost':b.runs>=4?'big':'');
    const bar = node('div','');
    bar.style.height = (b.wicket?16:4+b.runs*7)+'px';
    col.append(node('small',b.outcome),bar);
    return col;
  }));
}
function feed() {
  if (!balls.length) return;
  const current = balls[0];
  $('#latest').replaceChildren(node('small','LAST BALL'),node('b',current.commentary));
  tracker();
  $('#feed').replaceChildren(...balls.map(b => {
    const row = node('div','','entry');
    row.append(node('small',b.state.overs),chip(b.outcome),node('div',b.commentary),
      node('b',b.state.runs+'/'+b.state.wickets));
    return row;
  }));
}
function render(b) {
  last = b;
  localStorage.setItem('snapshot',JSON.stringify(b));
  const s = b.state;
  const batting = $('#batting');
  batting.replaceChildren();
  for (const [team, stats] of [[teams[0],s.first || s],[teams[1],s.first && s]]) {
    if (!stats) continue;
    batting.append(node('h3',team+' · '+stats.runs+'/'+stats.wickets));
    let extras = stats.runs;
    for (const [name,runs] of Object.entries(stats.scores)) {
      const row = node('div','','row');
      row.append(node('span',name),node('b',runs));
      batting.append(row);
      extras -= runs;
    }
    batting.append(node('small','Extras · '+extras));
  }
  $('#team').textContent = teams[s.innings-1];
  $('#game').textContent = 'T5 • GAME '+s.game+' • INN '+s.innings;
  $('#runs').textContent = s.runs+'/'+s.wickets;
  $('#overs').textContent = s.overs;
  $('#rate').textContent = s.rate.toFixed(2);
  $('#seq').textContent = '#'+b.seq;
  let text = s.done?'Innings complete':'First innings · 5 overs per side';
  if (s.first) {
    const need = s.first.runs+1-s.runs;
    text = 'Mumbai '+s.first.runs+'/'+s.first.wickets+' · '+(s.done?
      (need<=0?'Delhi win':need===1?'Tie':'Mumbai win'):'Delhi need '+need+' off '+(30-s.legal));
  }
  if (s.first && !s.done) {
    const required = 6*(s.first.runs+1-s.runs)/(30-s.legal);
    text += ' · RRR '+required.toFixed(2);
  }
  $('#target').textContent = text;
  $('#chips').replaceChildren(...b.recent.map(chip));
  $('#total').textContent = b.overRuns+' runs';
  prediction();
  feed();
}
function board(rows) {
  $('#board').replaceChildren(...rows.map((r,i) => {
    const row = node('div','','entry');
    row.append(node('small','#'+(i+1)),node('div',r.name),node('b',r.points+' pts'));
    return row;
  }));
  if (!rows.length) $('#board').textContent='Make the first prediction to get on the board.';
}
function chat(msg) {
  messages.set(msg.id,msg);
  const rows = [...messages.values()].sort((a,b)=>a.id-b.id).slice(-50);
  messages = new Map(rows.map(m=>[m.id,m]));
  $('#messages').replaceChildren(...rows.map(m => {
    const p = node('p','');
    p.append(node('b',m.name+' '),document.createTextNode(m.text));
    return p;
  }));
  $('#messages').scrollTop = $('#messages').scrollHeight;
}
for (const action of ['ask','chat']) {
  const form = $('#'+action), input = form.querySelector('input');
  form.onsubmit = async e => {
    e.preventDefault();
    if (!signedIn()) return;
    const asking = action==='ask';
    if (asking) $('#answer').textContent='Checking the scorebook…';
    try {
      const result = await api(base+action,asking?{question:input.value}:{text:input.value});
      if (asking) $('#answer').textContent=result.answer+'  ·  #'+result.seq;
      input.value='';
    } catch (err) {
      if (asking) $('#answer').textContent=err.message;
      else warn(err.message);
    }
  };
}
for (const btn of document.querySelectorAll('.quick button')) btn.onclick=()=>{
  $('#ask input').value=btn.textContent;
  $('#ask').requestSubmit();
};
const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
if (Speech) {
  $('#voice').hidden=false;
  $('#voice').onclick=()=>{
    if (!signedIn()) return;
    const mic = new Speech();
    mic.lang='en-IN';
    mic.onresult=e=>{
      $('#ask input').value=e.results[0][0].transcript;
      $('#ask').requestSubmit();
    };
    mic.onerror=()=>warn('Voice unavailable. Type your question instead.');
    mic.start();
  };
}
let recoveryTimer;
function retry() {
  $('#recovery').hidden=true;
  connected=false;
  $('#status').textContent=last?'Saved · '+new Date(last.ts).toLocaleTimeString():'Reconnecting…';
  if (last) prediction();
  setTimeout(connect,2000);
}
async function connect() {
  try {
    const match = (await api('/api/matches')).matches[0];
    $('#mode').textContent='Simulated cricket · '+(match.aiConfigured?'AI configured · fallback available':'Practice mode · local answers and moderation');
    const head = match.latest.seq;
    summary(match.summary);
    if (!last || last.seq>head || head===last.seq && last.ts!==match.latest.ts) {
      balls=[match.latest];
      render(match.latest);
    }
    const resumeFrom = last.seq;
    const ws = new WebSocket((location.protocol==='https:'?'wss':'ws')+'://'+location.host+'/ws?matchId=demo&since='+last.seq);
    ws.onclose=retry;
    ws.onopen=()=>{
      connected=last.seq>=head;
      $('#status').textContent=connected?'● LIVE':'Catching up…';
      prediction();
      api(base+'chat').then(r=>r.messages.forEach(chat)).catch(e=>warn(e.message));
      api(base+'leaderboard').then(r=>board(r.leaderboard)).catch(e=>warn(e.message));
      api(base+'balls?since='+Math.max(0,head-15)).then(r=>{
        const map=new Map([...balls,...r.balls].map(b=>[b.seq,b]));
        balls=[...map.values()].filter(b=>b.seq<=last.seq && b.game===last.game && b.innings===last.innings)
          .sort((a,b)=>b.seq-a.seq).slice(0,15);
        feed();
      }).catch(e=>warn(e.message));
    };
    ws.onmessage=e=>{
      const b=JSON.parse(e.data);
      if (b.type==='ball') {
        if (b.seq<=last.seq) return;
        if (b.seq!==last.seq+1) return ws.close();
        if (b.game!==last.game || b.innings!==last.innings) balls=[];
        balls=[b,...balls].slice(0,15);
        connected=b.seq>=head;
        if (connected) $('#status').textContent='● LIVE';
        render(b);
        if (b.seq===head && head>resumeFrom) {
          const count = head-resumeFrom;
          const banner = $('#recovery');
          banner.textContent='Back live · Recovered '+count+(count===1?' delivery':' deliveries');
          banner.hidden=false;
          clearTimeout(recoveryTimer);
          recoveryTimer=setTimeout(()=>banner.hidden=true,6500);
        }
      } else if (b.type==='commentary') {
        const row=balls.find(x=>x.seq===b.seq);
        if (row) { row.commentary=b.commentary; feed(); }
      } else if (b.type==='chat') chat(b);
      else if (b.type==='leaderboard') board(b.leaderboard);
      else if (b.type==='summary') summary(b);
    };
  } catch { retry(); }
}
account();
if (last) { balls=[last]; render(last); }
else for (const btn of document.querySelectorAll('#choices button')) btn.disabled=true;
connect();
if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js');
function summary(data) {
  if (!data) return;
  const card = $('#summary');
  card.hidden=false;
  card.replaceChildren(node('h2','Innings recap'),node('small',data.title),
    ...data.items.map(item=>node('p',item)),
    node('small',data.generated?'AI-selected highlights':'Scorebook highlights'));
}
