"""Add the RAM disk route card to the RAM disk page, and the script that drives it.

The page is one file and it is large, so the change is made by anchor rather than by rewriting it:
the markup goes inside the RAM disk section, and the script goes beside the two buttons that
already live there. Running this twice is a no-op, which is what the earlier patch scripts in
this tree do as well.
"""
from pathlib import Path

BASE = Path(__file__).resolve().parent
PAGE = BASE / 'ui.html'

MARKUP = (
    '<div class="card big"><h2 data-key="Маршрут: pwn, загрузка, сборка">Маршрут: pwn, загрузка, сборка</h2>'
    '<div class="data-label" data-key="A7–A11 с компьютера, без платы. A12/A13 — отдельное решение.">A7–A11 с компьютера, без платы. A12/A13 — отдельное решение.</div>'
    '<div class="row" style="flex-wrap:wrap;align-items:flex-end">'
    '<label class="small"><span data-key="Папка с цепочкой">Папка с цепочкой</span><br>'
    '<input class="error-input" data-route-folder style="min-width:260px" '
    'data-placeholder="iBSS.img4, iBEC.img4, ramdisk.img4, devicetree.img4, kernelcache.img4" '
    'autocomplete="off" spellcheck="false"></label>'
    '<button class="primary" data-route-plan data-key="Показать шаги">Показать шаги</button>'
    '<button data-route-boot data-key="Загрузить рамдиск">Загрузить рамдиск</button>'
    '</div><div data-route-steps></div><p class="small" data-route-note></p>'
    '<div class="row" style="flex-wrap:wrap;align-items:flex-end;margin-top:12px">'
    '<label class="small"><span data-key="Билет (shsh или IM4M)">Билет (shsh или IM4M)</span><br>'
    '<input class="error-input" data-route-ticket style="min-width:220px" data-placeholder="0x8010.shsh" '
    'autocomplete="off" spellcheck="false"></label>'
    '<button data-route-build data-key="Собрать цепочку из IPSW">Собрать цепочку из IPSW</button>'
    '</div><p class="small" data-route-build-note></p>'
    '<div class="row" style="flex-wrap:wrap;align-items:flex-end;margin-top:12px">'
    '<label class="small"><span data-key="Папка с полезной нагрузкой">Папка с полезной нагрузкой</span><br>'
    '<input class="error-input" data-route-payload style="min-width:240px" '
    'data-placeholder="свои утилиты, sshd, dropbear" autocomplete="off" spellcheck="false"></label>'
    '<label class="small"><span data-key="Базовый образ">Базовый образ</span><br>'
    '<input class="error-input" data-route-base style="min-width:220px" '
    'data-placeholder="RestoreRamDisk.dmg" autocomplete="off" spellcheck="false"></label>'
    '<button data-route-make data-key="Собрать рамдиск">Собрать рамдиск</button>'
    '</div><p class="small" data-route-make-note></p></div>'
)

SCRIPT = r'''
function routeFill(text,fields){
  /* A refusal is a catalogue key and the values to put in it; the sentence is assembled here so
     the same answer reads correctly in every language. */
  let out=T(text||'');
  Object.keys(fields||{}).forEach(key=>{out=out.split('{'+key+'}').join(String(fields[key]))});
  return out;
}
function renderRoute(r){
  const steps=document.querySelector('[data-route-steps]');
  const note=document.querySelector('[data-route-note]');
  if(!steps)return;
  steps.replaceChildren();
  const plan=(r&&r.plan)||null;
  if(note){
    if(r&&r.error)note.textContent=String(r.error);
    else if(!plan)note.textContent='';
    else if(!plan.ok)note.textContent=routeFill(plan.message_key||plan.message,plan.message_fields);
    else note.textContent=routeFill('Шагов: {n}',{n:(plan.steps||[]).length});
  }
  if(!plan||!plan.ok)return;
  (plan.steps||[]).forEach(step=>{
    const el=document.createElement('div');el.className='rd-line';
    const n=document.createElement('span');n.textContent=step.n+'.';
    const label=document.createElement('bdi');label.dir='auto';label.textContent=T(step.label||'');
    const detail=document.createElement('span');detail.className='small';detail.dir='ltr';
    detail.textContent=step.detail?(' '+step.detail):'';
    el.append(n,label,detail);steps.append(el)})}
document.querySelectorAll('[data-route-plan]').forEach(b=>b.onclick=async()=>{
  if(!api()||working)return;
  const folder=document.querySelector('[data-route-folder]');
  working=true;updateButtons();
  try{const r=await api().ramdisk_route(folder?folder.value:'');renderRoute(r)}
  catch(e){log({text:String(e),level:'warn'})}
  finally{working=false;updateButtons()}});
document.querySelectorAll('[data-route-boot]').forEach(b=>b.onclick=async()=>{
  if(!api()||working)return;
  const folder=document.querySelector('[data-route-folder]');
  const note=document.querySelector('[data-route-note]');
  working=true;updateButtons();
  try{
    const r=await api().ramdisk_boot(folder?folder.value:'');
    renderRoute(r);
    const done=(r&&r.result)||null;
    if(note&&done){
      const failed=done.ok?null:(done.message_key?routeFill(done.message_key,done.message_fields):done.message);
      note.textContent=failed||routeFill('Выполнено шагов: {n}',{n:(done.steps||[]).length});
    }
  }
  catch(e){if(note)note.textContent=String(e)}
  finally{working=false;updateButtons()}});
document.querySelectorAll('[data-route-build]').forEach(b=>b.onclick=async()=>{
  if(!api()||working)return;
  const ticket=document.querySelector('[data-route-ticket]');
  const note=document.querySelector('[data-route-build-note]');
  working=true;updateButtons();
  try{
    const r=await api().ramdisk_build(ticket?ticket.value:'');
    if(note)note.textContent=r&&r.ok
      ?routeFill('Собрано: {n} файлов в {dir}',{n:Object.keys((r.files)||{}).length,dir:r.dir||''})
      :(r&&(r.message_key?routeFill(r.message_key,r.message_fields):(r.message||r.error))||'');
  }
  catch(e){if(note)note.textContent=String(e)}
  finally{working=false;updateButtons()}});
document.querySelectorAll('[data-route-make]').forEach(b=>b.onclick=async()=>{
  if(!api()||working)return;
  const payload=document.querySelector('[data-route-payload]');
  const base=document.querySelector('[data-route-base]');
  const ticket=document.querySelector('[data-route-ticket]');
  const note=document.querySelector('[data-route-make-note]');
  working=true;updateButtons();
  try{
    const r=await api().ramdisk_make(payload?payload.value:'',base?base.value:'',ticket?ticket.value:'');
    if(note){
      if(r&&r.ok){
        const saved=(r.saved&&r.saved.files)||{};
        note.textContent=routeFill('Образ собран: {bytes} байт, файлов в нём {entries}',{bytes:r.bytes,entries:r.entries})
          +(r.notes&&r.notes.length?(' · '+r.notes.map(T).join(' · ')):'')
          +(saved.dmg?(' · '+saved.dmg.path):'');
      }else{
        note.textContent=(r&&(r.message_key?routeFill(r.message_key,r.message_fields):(r.message||r.error)))||'';
      }
    }
  }
  catch(e){if(note)note.textContent=String(e)}
  finally{working=false;updateButtons()}});
'''

ANCHOR_JS = "document.querySelectorAll('[data-ioreg-dump]')"


def main():
    page = PAGE.read_text(encoding='utf-8')
    if 'data-route-plan' in page:
        print('already patched')
        return
    section = page.index('<section class="page" data-view="ramdisk"')
    end = page.index('</section>', section)
    page = page[:end] + MARKUP + page[end:]
    at = page.index(ANCHOR_JS)
    page = page[:at] + SCRIPT.strip() + '\n' + page[at:]
    PAGE.write_text(page, encoding='utf-8')
    print('patched ui.html')


if __name__ == '__main__':
    main()
