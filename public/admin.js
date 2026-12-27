'use strict'
document.documentElement.dataset.theme=localStorage.getItem('theme')||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light')
const el=id=>document.getElementById(id)
let token='',revision='',chosenFile=null
async function call(action, body, name){
 const headers={'X-Backup-Token':token}
 if(name)headers['X-Backup-Name']=name
 if(action==='restore')headers['X-Confirm-Revision']=revision
 const r=await fetch('/backup/'+action,{method:'POST',headers,body,redirect:'error',cache:'no-store'})
 if(!r.ok)throw Error(({400:'Не удалось проверить копию. Проверьте файл и исходный BACKUP_KEY.',403:'Неверный ключ администратора.',409:'История изменилась. Выберите файл повторно и проверьте количество прогулок.',413:'Допустимый размер файла до 32 МБ.',503:'Проверьте переменные резервного копирования на сервере.'})[r.status]||'Ошибка сервера. Проверьте доступность базы.')
 return ['export','local'].includes(action)?r.blob():r.json()
}
function status(count){el('statusText').textContent='Прогулок в базе — '+count}
el('login').onsubmit=async e=>{
 e.preventDefault()
 token=el('secret').value.trim()
 el('secret').value=''
 try{
  const info=await call('status')
  el('login').hidden=true
  el('controls').hidden=el('exit').hidden=false
  status(info.count)
  el('localFiles').textContent=info.files.length?'':'Ежедневных копий пока нет.'
  for(const name of info.files){
   const b=document.createElement('button')
   b.textContent=name.slice(0,10)
   b.onclick=()=>downloadFile(name)
   el('localFiles').append(b)
  }
 }catch(err){token='';el('statusText').textContent=err.message}
}
el('exit').onclick=()=>location.reload()
addEventListener('pagehide',()=>{token='';el('controls').hidden=true})
addEventListener('pageshow',e=>{if(e.persisted)location.reload()})
el('download').onclick=()=>downloadFile()
async function downloadFile(name){
 el('download').disabled=true
 try{
  const blob=await call(name?'local':'export',null,name)
  const a=document.createElement('a')
  a.download=name||'Doggie-Walk-'+new Date().toISOString().replace(/[:.]/g,'-')+'.dw'
  a.href=URL.createObjectURL(blob)
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),60000)
 }catch(err){el('statusText').textContent=err.message}
 finally{el('download').disabled=false}
}
el('file').onchange=async ()=>{
 const file=el('file').files[0]
 el('preview').hidden=el('restore').disabled=true
 el('confirmText').value=el('feedback').textContent=revision=''
 chosenFile=null
 if(!file)return
 el('file').disabled=true
 try{
  if(file.size>32*1024*1024)throw Error('Файл больше 32 МБ.')
  const info=await call('preview',file)
  status(info.current)
  if(!info.count)throw Error('В копии 0 прогулок. Замена отключена.')
  revision=info.revision
  chosenFile=file
  el('summary').textContent='Копия от '+new Date(info.created).toLocaleString('ru')+'. Прогулок в копии — '+info.count+', на сайте — '+info.current+'.'
  el('preview').hidden=false
 }catch(err){el('feedback').textContent=err.message}
 finally{el('file').disabled=false;el('file').value=''}
}
el('confirmText').oninput=()=>{el('restore').disabled=el('confirmText').value.trim()!=='ЗАМЕНИТЬ'||!revision}
el('restore').onclick=async ()=>{
 if(!revision||!chosenFile)return
 el('restore').disabled=el('file').disabled=el('confirmText').disabled=true
 try{
  const info=await call('restore',chosenFile)
  status(info.restored)
  el('feedback').textContent='Восстановлено прогулок — '+info.restored+'. Предыдущая версия сохранена на сервере в before-restore/'+info.previous
 }catch(err){el('feedback').textContent=err.message}
 finally{
  revision='';chosenFile=null
  el('preview').hidden=true
  el('file').disabled=el('confirmText').disabled=false
 }
}
