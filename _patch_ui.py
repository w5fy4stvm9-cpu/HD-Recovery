import re
from pathlib import Path

p = Path('/tmp/hdrec/ui.html')
src = p.read_text(encoding='utf-8')

NEW_JS = r"""/* One row per verdict, and the reading behind it. The reference tool prints a tick; this page
   prints the number the tick would be based on, and says "cannot be measured" when there is
   none, which is the difference worth selling.

   The rows follow the groups the reference tool lists, in its order, so the two screens can be
   read side by side. A group with nothing measurable keeps its place and says so in one line: a
   group that is absent looks like a gap in the phone rather than a limit of this page. */
function nandTextV(k){const n=document.querySelector('[data-verdict-text] [data-k="'+k+'"]');return n?T(n.textContent.trim()):k}
function verdictReason(row){
  const id=(row&&row.reason)||'';
  if(id==='relay_deprecated')return nandTextV('k_why_deprecated');
  if(id==='key_not_reported')return nandTextV('k_why_not_reported');
  if(id==='relay_failed')return nandTextV('k_why_failed').split('{detail}').join(((row&&row.detail)||'').trim());
  if(id==='no_device')return nandTextV('k_why_no_device');
  if(id==='battery_numbers_missing'){const names=(row.missing||[]).map(m=>nandTextV('k_m_'+m)).join(', ');return nandTextV('k_why_battery_missing').split('{list}').join(names)}
  if(id==='no_cycle_count')return nandTextV('k_why_no_cycles');
  if(id==='no_user_domain')return nandTextV('k_why_user');
  if(id==='no_storage_reading')return nandTextV('k_no_storage');
  if(id==='no_battery_reading')return nandTextV('k_no_battery');
  if(id==='missing_identity')return nandTextV('k_no_identity');
  return '';
}
function renderVerdicts(s){
  const box=document.querySelector('[data-verdict-rows]');if(!box)return;
  const f=(s&&s.device_details&&s.device_details.fields)||{};
  const checks={};((s&&s.diagnostics&&s.diagnostics.checks)||[]).forEach(c=>{checks[c.id]=c});
  const chk=id=>checks[id]||{state:'not_run',reason:''};
  const val=id=>chk(id).value||{};
  const ok=id=>chk(id).state==='ok';
  const gb=n=>(Number(n||0)/1073741824).toFixed(1);
  const notMeasured=nandTextV('k_not_measured'),reported=nandTextV('k_reported'),normal=nandTextV('k_normal'),cannot=nandTextV('k_cannot');
  const row=(group,label,tone,verdict,measured,why)=>({group,label,tone,verdict,measured:measured||[],why:why||''});
  const rows=[];
  rows.push(row('',nandTextV('k_g_basic'),ok('basic')?'good':'warn',ok('basic')?normal:notMeasured,
    ok('basic')?[nandTextV('k_ios')+': '+f.version,nandTextV('k_build')+': '+f.build,nandTextV('k_model')+': '+f.product,nandTextV('k_serial')+': '+f.serial]:[],
    ok('basic')?'':verdictReason(chk('basic'))));
  rows.push(row('',nandTextV('k_g_motherboard'),'warn',notMeasured,[],nandTextV('k_mlb_elsewhere')));
  const free=f.storage_free,total=f.storage_total;
  rows.push(row(nandTextV('k_g_storage'),nandTextV('k_row_storage'),!(free&&total)?'idle':((free/total<0.1)?'warn':'good'),
    (free&&total)?((free/total<0.1)?nandTextV('k_low_space'):normal):notMeasured,
    (free&&total)?[nandTextV('k_free')+': '+gb(free)+' GB',nandTextV('k_total')+': '+gb(total)+' GB']:[],
    (free&&total)?'':verdictReason(chk('storage'))));
  const panel=val('display');
  rows.push(row(nandTextV('k_g_display'),nandTextV('k_panel_serial'),ok('display')?'good':'idle',ok('display')?reported:notMeasured,
    ok('display')?[nandTextV('k_panel_serial')+': '+panel.serial]:[],ok('display')?'':verdictReason(chk('display'))));
  const b=val('battery'),numbers=[];
  if(b.charge)numbers.push(nandTextV('k_charge')+': '+b.charge+'%');
  if(b.design_capacity)numbers.push(nandTextV('k_design_capacity')+': '+b.design_capacity+' mAh');
  if(b.full_charge_capacity)numbers.push(nandTextV('k_full_capacity')+': '+b.full_charge_capacity+' mAh');
  if(b.temperature!==null&&b.temperature!==undefined){
    numbers.push((b.temperature_celsius!==null&&b.temperature_celsius!==undefined)
      ?nandTextV('k_temperature')+': '+b.temperature_celsius+' °C ('+nandTextV('k_raw')+' '+b.temperature+')'
      :nandTextV('k_temperature')+': '+b.temperature+' ('+nandTextV('k_raw_unit')+')');
  }
  rows.push(row(nandTextV('k_g_battery'),nandTextV('k_row_battery'),ok('battery')?'good':'warn',ok('battery')?normal:notMeasured,numbers,
    ok('battery')?'':verdictReason(chk('battery'))));
  const u=val('usage_logs');
  rows.push(row(nandTextV('k_g_usage_logs'),nandTextV('k_row_usage'),ok('usage_logs')?'good':'warn',ok('usage_logs')?normal:notMeasured,
    ok('usage_logs')?[nandTextV('k_crash_reports')+': '+((u.reports===undefined||u.reports===null)?0:u.reports)]:[],
    ok('usage_logs')?'':verdictReason(chk('usage_logs'))));
  rows.push(row(nandTextV('k_g_user'),nandTextV('k_row_user'),'idle',cannot,[],verdictReason(chk('user'))));
  const st=val('statistics'),stats=[];
  if(st.cycle_count!==null&&st.cycle_count!==undefined)stats.push(nandTextV('k_cycles')+': '+st.cycle_count);
  if(st.voltage!==null&&st.voltage!==undefined)stats.push(nandTextV('k_voltage')+': '+st.voltage+' mV');
  if(st.amperage!==null&&st.amperage!==undefined)stats.push(nandTextV('k_amperage')+': '+st.amperage+' mA');
  rows.push(row(nandTextV('k_g_statistics'),nandTextV('k_row_statistics'),ok('statistics')?'good':'idle',ok('statistics')?reported:notMeasured,stats,
    ok('statistics')?'':verdictReason(chk('statistics'))));
  for(const id of ['front_camera','rear_camera']){
    const cam=val(id);
    rows.push(row(nandTextV('k_g_other'),nandTextV('k_g_'+id),ok(id)?'good':'idle',ok(id)?reported:notMeasured,
      ok(id)?[nandTextV('k_module_serial')+': '+cam.serial]:[],ok(id)?'':verdictReason(chk(id))));
  }
  rows.push(row(nandTextV('k_g_other'),'Face ID','idle',nandTextV('k_recorded'),[],nandTextV('k_face_manual')));
  rows.push(row(nandTextV('k_g_other'),nandTextV('k_g_factory'),'idle',nandTextV('k_factory_unavailable'),[],nandTextV('k_factory_why')));
  box.replaceChildren();
  let group=null;
  for(const r of rows){
    if(r.group&&r.group!==group){group=r.group;const h=document.createElement('div');h.className='verdict-group';h.textContent=group;box.append(h)}
    const el=document.createElement('div');el.className='nand-row';el.dataset.tone=r.tone==='good'?'good':(r.tone==='warn'?'warn':'bad');
    const head=document.createElement('div');head.className='nand-head';
    const name=document.createElement('span');name.className='nand-code';name.textContent=r.label;
    const arrow=document.createElement('span');arrow.dataset.arrow='1';arrow.textContent='→';
    const verdict=document.createElement('span');verdict.className='nand-cap';verdict.textContent=r.verdict;
    head.append(name,arrow,verdict);el.append(head);
    if(r.measured.length){const m=document.createElement('div');m.className='nand-line';m.textContent=r.measured.join(' · ');el.append(m)}
    if(r.why){const w=document.createElement('div');w.className='nand-why';w.textContent=r.why;el.append(w)}
    box.append(el);
  }
}"""

lines = src.split('\n')
start = next(i for i, line in enumerate(lines) if line.startswith('/* One row per verdict'))
end = next(i for i, line in enumerate(lines) if i > start and line == '</script></body></html>')
lines[start:end] = NEW_JS.split('\n') + ['']
src = '\n'.join(lines)

SPANS = [
    ('k_ios', 'Версия iOS'), ('k_build', 'Сборка'), ('k_model', 'Модель'), ('k_serial', 'Серийный номер'),
    ('k_not_measured', 'Не измерено'), ('k_normal', 'Норма'), ('k_low_space', 'Мало места'),
    ('k_reported', 'Сообщено телефоном'), ('k_cannot', 'Не измеряется'), ('k_recorded', 'Записал мастер'),
    ('k_free', 'Свободно'), ('k_total', 'Всего'), ('k_charge', 'Заряд'),
    ('k_design_capacity', 'Ёмкость по проекту'), ('k_full_capacity', 'Максимальная ёмкость'),
    ('k_temperature', 'Температура'), ('k_raw', 'сырое значение'),
    ('k_raw_unit', 'единицу телефон не называет'), ('k_crash_reports', 'Отчёты о сбоях'),
    ('k_cycles', 'Число циклов'), ('k_voltage', 'Напряжение'), ('k_amperage', 'Мгновенный ток'),
    ('k_panel_serial', 'Серийный номер панели'), ('k_module_serial', 'Серийный номер модуля'),
    ('k_g_basic', 'Основные сведения'), ('k_g_motherboard', 'Состояние платы'),
    ('k_g_storage', 'Накопитель'), ('k_g_display', 'Экран'), ('k_g_battery', 'Аккумулятор'),
    ('k_g_usage_logs', 'Журналы использования'), ('k_g_user', 'Пользователь'),
    ('k_g_statistics', 'Статистика'), ('k_g_other', 'Прочее'),
    ('k_g_front_camera', 'Фронтальная камера'), ('k_g_rear_camera', 'Основная камера'),
    ('k_g_factory', 'Заводские значения'), ('k_row_storage', 'Объём'),
    ('k_row_battery', 'Состояние аккумулятора'), ('k_row_usage', 'Журналы использования'),
    ('k_row_user', 'Данные пользователя'), ('k_row_statistics', 'Счётчики телефона'),
    ('k_why_deprecated', 'Телефон отказал во всём запросе MobileGestalt: iOS 17.4 и новее отвечает MobileGestaltDeprecated на любой ключ.'),
    ('k_why_not_reported', 'Телефон ответил и не включил этот ключ.'),
    ('k_why_failed', 'Запрос не выполнился: {detail}'),
    ('k_why_no_device', 'Телефон для этой строки не читался.'),
    ('k_why_battery_missing', 'Телефон не сообщил: {list}.'),
    ('k_why_no_cycles', 'Телефон не сообщил число циклов.'),
    ('k_why_user', 'У релея диагностики нет домена пользовательских данных. Аккаунты и контакты читаются из локальной копии в разделе «Локальная копия».'),
    ('k_no_identity', 'Телефон не сообщил свои идентификаторы.'),
    ('k_mlb_elsewhere', 'Серийный номер платы читается на странице деталей, здесь он не читается.'),
    ('k_no_storage', 'Телефон не сообщил объём накопителя.'),
    ('k_no_battery', 'Телефон не сообщил данные аккумулятора.'),
    ('k_face_manual', 'Результат записывает мастер: эта программа его не измеряет и не выводит сама.'),
    ('k_factory_unavailable', 'По кабелю недоступно'),
    ('k_factory_why', 'Заводское значение хранится на NAND (SysCfg): его читают программатором или из дампа, по кабелю оно недоступно.'),
    ('k_m_charge', 'заряд'), ('k_m_design_capacity', 'ёмкость по проекту'),
    ('k_m_full_charge_capacity', 'максимальную ёмкость'), ('k_m_temperature', 'температуру'),
]
block = '<div data-verdict-text hidden>' + ''.join(
    '<span data-k="%s">%s</span>' % (k, v) for k, v in SPANS) + '</div>'
new_src, n = re.subn(r'<div data-verdict-text hidden>.*?</div>', lambda m: block, src, count=1, flags=re.S)
assert n == 1, 'verdict-text block not replaced'
src = new_src

OLD_WATCH = ('<div class="row" style="flex-wrap:wrap"><label class="small" style="display:flex;align-items:center;gap:8px">'
             '<input type="checkbox" data-watch-toggle>Включить запись</label><span class="small" data-watch-path></span></div>')
NEW_WATCH = ('<div class="row" style="flex-wrap:wrap"><label class="switch"><input type="checkbox" data-watch-toggle>'
             '<span class="switch-track"><span class="switch-knob"></span></span>'
             '<span class="switch-text">Включить запись</span></label><span class="small" data-watch-path></span></div>')
assert OLD_WATCH in src, 'watch row not found'
src = src.replace(OLD_WATCH, NEW_WATCH, 1)

CSS = ('.verdict-group{margin:14px 0 6px;font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:#9d8bd0}\n'
       '[data-verdict-rows]>.verdict-group:first-child{margin-top:0}\n'
       '.switch{display:inline-flex;align-items:center;gap:10px;cursor:pointer}\n'
       '.switch input{position:absolute;width:1px;height:1px;opacity:0}\n'
       '.switch-track{position:relative;display:inline-block;width:46px;height:26px;border-radius:13px;'
       'background:#1b1430;border:1px solid #5b4a8f;transition:background .15s,border-color .15s}\n'
       '.switch-knob{position:absolute;top:2px;left:2px;width:20px;height:20px;border-radius:50%;'
       'background:#9b8ac9;transition:left .15s,background .15s}\n'
       '.switch input:checked+.switch-track{background:#1f6b52;border-color:#2f7f63}\n'
       '.switch input:checked+.switch-track .switch-knob{left:22px;background:#eafff7}\n'
       '.switch input:focus-visible+.switch-track{outline:2px solid #b48bff;outline-offset:2px}\n'
       '.switch-text{font-size:13px;color:#d6c9f2}\n')
assert '.verdict-group{' not in src
src = src.replace('</style>', CSS + '</style>', 1)

p.write_text(src, encoding='utf-8')
print('patched ui.html', len(src))
