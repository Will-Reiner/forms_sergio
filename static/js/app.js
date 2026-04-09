// SPA de diagnóstico. Depende de window.DATA (injetado no HTML).
(function(){
  const DATA = window.DATA;
  const state = {
    screen: 1,
    qIndex: 0,
    company: {},
    personal: {},
    answers: {},     // {questionId: optionId}
    consent: false,
    result: null
  };

  const $ = s => document.querySelector(s);
  const $$ = s => document.querySelectorAll(s);

  function goScreen(n){
    state.screen = n;
    $$('.screen').forEach(el=>el.classList.toggle('active', +el.dataset.screen===n));
    document.body.classList.toggle('dark', n>=3);
    renderProgress();
    if(n===3 || n===4) renderQuestion();
  }

  function renderProgress(){
    const bar = $('#progress-top');
    bar.innerHTML='';
    if(state.screen<=2){
      for(let i=0;i<2;i++){
        const s=document.createElement('div'); s.className='seg'+(i<state.screen?' done':'');
        bar.appendChild(s);
      }
    } else if(state.screen>=3 && state.screen<=4){
      const N=DATA.questions.length;
      for(let i=0;i<N;i++){
        const s=document.createElement('div'); s.className='seg'+(i<=state.qIndex?' done':'');
        bar.appendChild(s);
      }
    } else {
      for(let i=0;i<1;i++){const s=document.createElement('div');s.className='seg done';bar.appendChild(s);}
    }
  }

  // Tela 1
  $('#form-company').addEventListener('submit', e=>{
    e.preventDefault();
    const fd = new FormData(e.target);
    state.company = Object.fromEntries(fd);
    goScreen(2);
  });

  // Tela 2
  $('#form-personal').addEventListener('submit', e=>{
    e.preventDefault();
    const fd = new FormData(e.target);
    state.personal = Object.fromEntries(fd);
    state.qIndex = 0;
    goScreen(3);
  });

  // máscara simples celular
  $('#phone').addEventListener('input', e=>{
    let v = e.target.value.replace(/\D/g,'').slice(0,11);
    if(v.length>=7) v = `(${v.slice(0,2)}) ${v.slice(2,7)}-${v.slice(7)}`;
    else if(v.length>=3) v = `(${v.slice(0,2)}) ${v.slice(2)}`;
    e.target.value = v;
  });

  // Render pergunta
  function renderQuestion(){
    const q = DATA.questions[state.qIndex];
    const N = DATA.questions.length;
    const isLast = state.qIndex === N-1;
    goScreenClass(isLast?4:3);
    $('#q-counter').textContent = `${state.qIndex+1} / ${N}`;
    $('#q-title').textContent = q.title;
    $('#q-desc').textContent = q.description||'';
    $('#q-desc').classList.remove('open');
    const wrap = $('#q-options'); wrap.innerHTML='';
    q.options.forEach(opt=>{
      const el = document.createElement('div');
      el.className = 'option'+(state.answers[q.id]===opt.id?' selected':'');
      el.innerHTML = `<div class="letter">${opt.id}</div><div class="text">${opt.label}</div>`;
      el.addEventListener('click', ()=>{
        state.answers[q.id] = opt.id;
        renderQuestion();
        // se última pergunta e respondida, abre modal gerar/revisar
        if(isLast){ setTimeout(()=>$('#modal-action').classList.add('open'), 200); }
      });
      wrap.appendChild(el);
    });
    $('#q-prev').disabled = state.qIndex===0;
    $('#q-next').disabled = !state.answers[q.id];
    renderProgress();
  }
  function goScreenClass(n){
    state.screen=n;
    $$('.screen').forEach(el=>el.classList.toggle('active', +el.dataset.screen===n));
    document.body.classList.toggle('dark', true);
  }

  $('#q-desc-toggle').addEventListener('click', ()=>$('#q-desc').classList.toggle('open'));
  $('#q-prev').addEventListener('click', ()=>{ if(state.qIndex>0){ state.qIndex--; renderQuestion(); } });
  $('#q-next').addEventListener('click', ()=>{
    const N = DATA.questions.length;
    if(state.qIndex < N-1){ state.qIndex++; renderQuestion(); }
    else { $('#modal-action').classList.add('open'); }
  });

  // Modal de ação (tela 4)
  $('#btn-revisar').addEventListener('click', ()=>{
    $('#modal-action').classList.remove('open');
    state.qIndex = 0; renderQuestion();
  });
  $('#btn-gerar').addEventListener('click', ()=>{
    $('#modal-action').classList.remove('open');
    $('#modal-consent').classList.add('open');
  });

  // Modal de consentimento
  $('#consent-check').addEventListener('change', e=>{
    state.consent = e.target.checked;
    $('#btn-consent').disabled = !state.consent;
  });
  $('#btn-consent').addEventListener('click', async ()=>{
    const payload = {
      company: state.company, personal: state.personal,
      answers: state.answers, consent: true
    };
    const r = await fetch('/api/submit',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    const data = await r.json();
    state.result = data;
    $('#modal-consent').classList.remove('open');
    renderResult();
    goScreen(6);
  });

  function renderResult(){
    const r = state.result;
    $('#r-level').textContent = r.level;
    $('#r-score').textContent = `${r.score} / 100`;
    $('#r-summary').textContent = r.summary;
    $('#btn-pdf').onclick = ()=>{ window.open(`/report/${r.id}.pdf`,'_blank'); };
    $('#btn-email').onclick = async ()=>{
      await fetch(`/api/resend/${r.id}`,{method:'POST'});
      alert('Enviado (stub). Configure SMTP em app.py.');
    };
  }

  goScreen(1);
})();
