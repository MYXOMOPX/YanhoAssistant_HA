'use strict';
for (const card of document.querySelectorAll('.controls')) {
  const entity=card.dataset.id, editor=card.querySelector('.editor');
  const msg=document.createElement('p');
  msg.setAttribute('role','status');
  card.append(msg);
  async function call(action,value={}) {
    const response=await fetch('./manage',{method:'POST',headers:{'Content-Type':'application/json','X-Yanho':'panel'},body:JSON.stringify({entity,action,value,code:action==='pair'?value:undefined})});
    const result=await response.json();
    if(!response.ok) throw Error(result.error||'Ошибка запроса');
    return result;
  }
  async function run(fn){
    if(card.dataset.busy)return;
    card.dataset.busy='1';msg.textContent='Подождите…';
    try{await fn();if(msg.textContent==='Подождите…')msg.textContent=''}
    catch(error){msg.textContent=error.message}
    finally{delete card.dataset.busy}
  }
  function el(type,text,parent=editor){
    const x=document.createElement(type);x.textContent=text;parent.append(x);return x;
  }
  function button(text,fn){el('button',text).onclick=()=>run(fn)}
  function field(text,val='',choices){
    const label=el('label',text),x=el(choices?'select':'input','',label);
    if(choices)for(const [v,t] of choices)el('option',t,x).value=v;
    x.value=String(val??'');x.autocomplete='off';return x;
  }
  function clear(){editor.replaceChildren();button('Закрыть',()=>editor.replaceChildren())}
  function profile(){
    clear();
    const saved=JSON.parse(card.dataset.profile);
    el('p','Эти подписи хранятся в HA. Учётная запись меняется в управлении Bridge.');
    if(entity!=='defaults')el('small','Оставьте поле пустым для наследования.');
    const ai=field('Название профиля ИИ',saved.ai_profile);
    const word=field('Обращение',saved.wakeword);
    button('Сохранить профиль',async()=>{
      await call('profile',{...saved,ai_profile:ai.value,wakeword:word.value});location.reload()
    });
  }
  const styles=[['normal','Обычный'],['short','Кратко'],['simple','Простыми словами'],['detail','Подробно']];
  async function access(){
    const view=await call('access'), saved=view.access;
    clear();
    el('h3','Возможности ИИ');
    el('p','Запросы доступны всем рядом с колонкой. Названия покупок и событий могут попасть в ChatGPT.');
    const labels={shopping_list:'Читать покупки',shopping_add:'Добавлять покупки',shopping_done:'Отмечать купленное',
      calendar_read:'Читать семейные события',calendar_draft:'Готовить события для подтверждения',confirm_event:'Событие подтверждено'};
    if(view.draft){
      const d=view.draft;
      el('h3','Подтвердите событие');
      el('p',d.summary+' · '+(view.choices[d.target]||d.target));
      el('p',d.start_date_time+' — '+d.end_date_time);
      for(const [a,t] of [['confirm_event','Добавить в календарь'],['reject_event','Отклонить']])
        button(t,async()=>{await call(a,{id:d.id});await access();msg.textContent=a==='confirm_event'?'Добавлено':'Отклонено'});
    }
    const inherit=entity==='defaults'?null:field('Источник настроек',String(view.inherit),[['true','Общие настройки'],['false','Для этой колонки']]);
    function select(k,title){
      const rows=Object.entries(view.choices).filter(([id])=>id.startsWith(k+'.')).map(([id,n])=>[id,n+' · '+id]);
      return field(title,saved[k]||'',[['','Нет доступа'],...rows]);
    }
    const todo=select('todo','Список покупок'), calendar=select('calendar','Календарь');
    const boxes={};
    for(const [op,title] of Object.entries(labels)){
      if(op==='confirm_event')continue;
      const label=el('label','');
      const box=el('input','',label);box.type='checkbox';box.style.width='auto';
      box.checked=(saved.ops||[]).includes(op);boxes[op]=box;label.append(' '+title);
    }
    function sync(){for(const x of [todo,calendar,...Object.values(boxes)])x.disabled=inherit?.value==='true'}
    if(inherit)inherit.onchange=sync;
    sync();
    button('Сохранить доступ',async()=>{
      await call('permissions',{inherit:inherit?.value==='true',todo:todo.value,calendar:calendar.value,
        ops:Object.keys(boxes).filter(k=>boxes[k].checked)});
      await access();msg.textContent='Доступ сохранён'
    });
    if(inherit){
      button('Подключить инструменты HA',async()=>{await call('grant');msg.textContent='Подключено'});
      button('Обновить черновик',access);
      if(view.audit.length)el('h3','Последние обращения');
      for(const a of view.audit)el('p',new Date(a.at*1000).toLocaleString()+' · '+labels[a.op]);
    }
  }
  async function people(){
    const saved=(await call('people')).people;
    clear();el('h3','Пользователи');
    el('p','Имя и стиль хранятся в HA. Выберите профиль в управлении Bridge нужной колонки. Запись голоса не требуется.');
    const name=field('Имя');name.maxLength=40;
    const style=field('Стиль ответа','normal',styles);
    button('Сохранить',async()=>{
      await call('save_person',{name:name.value,style:style.value});await people()
    });
    for(const [who,value] of Object.entries(saved)){
      el('p',who+' · '+styles.find(s=>s[0]===value)[1]);
      button('Редактировать',()=>{name.value=who;style.value=value});
      button('Удалить',async()=>{
        if(!confirm('Удалить профиль '+who+'? Уже начатый сеанс продолжится до истечения 15 минут.'))return;
        await call('delete_person',{name:who});await people()
      });
    }
  }
  async function pair(){
    clear();
    const id=await (await fetch('./identity')).json();
    el('p','Отпечаток приложения для установщика колонки');
    el('small',id.fingerprint).style.userSelect='all';
    const code=field('Код привязки от установщика');
    button('Подключить',async()=>{await call('pair',code.value);location.reload()});
  }
  async function info(){
    clear();
    el('h3','Голосовой канал');
    const states={
      online:'Bridge подключён к голосовой службе',
      starting:'Запуск Bridge', connecting:'Подключение голосовой службы',
      bridge_down:'Bridge недоступен. Включена штатная Алиса',
      route_failed:'Маршрут не установлен. Повтор через 90 секунд',
      disconnected:'Голосовой канал потерян. Повтор через 90 секунд',
      unmount_failed:'Не удалось вернуть штатный маршрут. Проверьте колонку',
      stopped:'Автовосстановление выключено'
    };
    let health={};
    try {
      health=await call('health');
      el('p',states[health.route]||'Нет свежих данных о маршруте');
    } catch {el('p','Статус недоступен. Проверьте связь и версию приложения колонки.')}
    button('Обновить состояние',info);
    if(health.limit)el('p','Последний запрос достиг лимита ChatGPT. Время сброса неизвестно.');
    if('person' in health){
      el('h3','Кто говорит');
      el('p',health.person?health.person+' · до '+new Date(health.until*1000).toLocaleTimeString():'Общий режим');
      el('small','Ручной выбор на 15 минут для всех рядом с колонкой. Имя и стиль передаются ИИ. Голос автоматически не определяется.');
      const saved=(await call('people')).people;
      const names=Object.keys(saved);
      if(names.length){
        const who=field('Профиль',health.person||names[0],names.map(n=>[n,n]));
        button('Включить на 15 минут',async()=>{if(who.value){await call('person',{name:who.value});await info()}});
      }else el('p','Добавьте профиль в разделе «Пользователи».');
      if(health.person)button('Завершить сеанс',async()=>{await call('person',{name:''});await info()});
      el('small',health.signal?'Обнаружены поля голосового профиля. Личность не подтверждена.':'Данных голосового профиля пока нет.');
    }
    const {account,config}=await call('info');
    el('h3','ChatGPT');
    el('p',account.signed_in?'Выполнен вход · '+(account.email||'ChatGPT'):'Вход не выполнен');
    if(!account.uses_chatgpt)el('p','В Bridge выбран другой провайдер.');
    async function loginAs(replace){
      const login=await call('chatgpt/start',replace?{replace_account:true}:{});
      const url=new URL(login.authorization_url);
      if(url.protocol!=='https:'||!['auth.openai.com','auth0.openai.com','chatgpt.com'].includes(url.hostname))throw Error('Неизвестный адрес входа');
      clear();
      const started=Date.now();
      el('h3',replace?'Вход в другой аккаунт':'Вход в ChatGPT');
      el('p','Ссылка действует 10 минут. Откройте её один раз. До завершения входа текущий аккаунт сохранится.');
      const a=el('a','Открыть вход в ChatGPT ↗');a.href=url.href;a.rel='noopener noreferrer';a.target='_blank';
      if(replace){
        el('p','Если браузер выбирает прежний аккаунт, скопируйте ссылку и откройте её в новом приватном окне. Не пересылайте ссылку.');
        button('Скопировать ссылку для входа',async()=>{
          try{await navigator.clipboard.writeText(url.href);msg.textContent='Ссылка скопирована'}
          catch{msg.textContent='Удерживайте ссылку «Открыть вход в ChatGPT» и выберите копирование адреса.'}
        });
      }
      el('p','После входа браузер перейдёт на локальный адрес. Даже если страница не открылась, скопируйте весь адрес из адресной строки и вставьте ниже. Не отправляйте его в чат.');
      const callback=field('Адрес возврата');callback.type='password';callback.autocomplete='off';
      button('Завершить вход',async()=>{
        if(Date.now()-started>=600000)throw Error('Ссылка устарела. Начните заново.');
        const value=callback.value.trim();
        let returned;
        try{returned=new URL(value)}catch{throw Error('Вставьте полный адрес возврата из браузера.')}
        if(returned.origin+returned.pathname!==url.searchParams.get('redirect_uri')||
           !returned.searchParams.get('state')||returned.searchParams.get('state')!==url.searchParams.get('state'))
          throw Error('Адрес не соответствует текущей попытке входа.');
        callback.value='';
        await call('chatgpt/complete',{callback:value});await info()
      });
      button('Начать заново',()=>loginAs(replace));
      button('Вернуться без изменений',info);
    }
    button(account.signed_in?'Сменить аккаунт':'Войти в другой аккаунт',()=>loginAs(true));
    button(account.signed_in?'Повторный вход в текущий аккаунт':'Войти в ChatGPT',()=>loginAs(false));
    if(account.signed_in){
      button('Выбрать модель',async()=>{
        const result=await call('chatgpt/models');
        if(!result.models?.length)throw Error('Нет доступных моделей');
        const m=field('Модель ChatGPT',result.saved,result.models.map(x=>[x.id,x.name||x.id]));
        button('Сохранить модель',async()=>{
          if(!m.value)return;
          await call('chatgpt/model',{model:m.value,expected_model:result.saved});
          await info()
        });
      });
      button('Выйти',async()=>{if(confirm('Выйти из ChatGPT на этой колонке?')){await call('chatgpt/logout');await info()}});
    }
    el('h3','Настройки Bridge');
    const edits=[];
    const bool=[['true','Включено'],['false','Выключено']];
    for(const s of config.settings){
      const def={
        mode:['Режим',[['hybrid','Гибридный'],['observe','Только Яндекс']]],
        'routing.default_route':['Остальные запросы',[['llm','ИИ'],['yandex','Яндекс'],['classify','Классификатор']]],
        listen_after_reply:['Слушать после ответа',bool],
        'dialogue_context.enabled':['Память диалога',bool],
        'dialogue_context.ttl_seconds':['Память, секунд'],
        'dialogue_context.max_turns':['Число реплик'],
        'local_progress.enabled':['Сигнал ожидания ответа',bool],
        llm_max_output_tokens:['Лимит токенов ответа']
      }[s.path];
      if(s.path==='llm_model')el('p','Текущая модель · '+s.active+(s.pending?' → '+s.saved:''));
      if(!def||!s.writable)continue;
      const initial=s.saved??s.active;
      const x=field(def[0],initial,def[1]);
      if(typeof initial==='number'){x.type='number';x.min='1'}
      if(s.pending)el('small','Ожидает применения');
      edits.push([x,s,initial]);
    }
    button('Сохранить на колонке',async()=>{
      const changes={};
      for(const [x,s,initial] of edits){
        if(!x.value||x.value===String(initial))continue;
        changes[s.path]=typeof initial==='number'?Number(x.value):typeof initial==='boolean'?x.value==='true':x.value;
      }
      if(!Object.keys(changes).length)throw Error('Нет изменений');
      await call('config',{changes});await info();msg.textContent='Сохранено. Проверьте ожидающие изменения.';
    });
    if(config.pending?.length||config.restart_required){
      const restart=config.restart_required;
      button(restart?'Применить с перезапуском Bridge':'Применить настройки',async()=>{
        if(restart&&!confirm('Голосовой сервис может временно прерваться. Продолжить?'))return;
        await call('apply',{action:restart?'restart':'reload'});
        msg.textContent='Запрошено применение. Обновите состояние через несколько секунд.';
      });
    }
  }
  for(const b of card.querySelectorAll('[data-action]'))b.onclick=()=>run(({profile,pair,info,people,access})[b.dataset.action]);
}
