const root=document.documentElement
function themeLabel(){
 themeBtn.title=root.dataset.theme==='dark'?'Включить светлую тему':'Включить тёмную тему'
 themeBtn.setAttribute('aria-label',themeBtn.title)
}
themeBtn.onclick=()=>{
 root.dataset.theme=root.dataset.theme==='dark'?'light':'dark'
 localStorage.setItem('theme',root.dataset.theme)
 themeLabel()
}
themeLabel()
const names=['Мама','Папа','Артем','Лизон','Макс','Влад'], colors=['ffeaf2 df5889 ad3565','e3f2ff 3799ea 166aba','e4f8ee 32bc88 19805b','f3eaff a778eb 7a47ba','fff1de f49c3b ac600b','e6edff 667de7 485dc5']
const paint=i=>colors[i].split(' ').map((v,j)=>'--'+['bg','ink','fg'][j]+':#'+v).join(';')
const mobile=matchMedia('(max-width:720px)'), weekdays=['Пн','Вт','Ср','Чт','Пт','Сб','Вс']
const date=s=>new Date(s+'T12:00Z'), iso=d=>d.toISOString().slice(0,10), plus=(s,n)=>iso(new Date(+date(s)+86400000*n)), monday=s=>plus(s,-((date(s).getUTCDay()+6)%7))
const fmt=(s,opts)=>date(s).toLocaleDateString('ru',{timeZone:'UTC',...opts}), month=s=>{let a=fmt(s,{month:'long'});return a[0].toUpperCase()+a.slice(1)}, full=s=>fmt(s,{day:'numeric',month:'long',year:'numeric'})
let state,day,mode=mobile.matches?0:1,entry,version=0,timer
people.innerHTML=names.map((n,i)=>'<button style="'+paint(i)+'"><b>'+n[0]+'</b>'+n+'</button>').join('')
const shareFormat=new Intl.NumberFormat('ru',{maximumFractionDigits:1})
function statsView(){
 const now=state.today,m=monday(now),next=plus(m,7)
 const inPeriod={
  all:()=>true,
  year:d=>d.slice(0,4)===now.slice(0,4),
  month:d=>d.slice(0,7)===now.slice(0,7),
  week:d=>d>=m&&d<next
 }[period.value]
 const totals=names.map(()=>0)
 for(const [,i,d] of state.walks)if(inPeriod(d))totals[i]++
 const total=totals.reduce((sum,count)=>sum+count,0)
 const top=totals.map((count,i)=>({count,i})).filter(row=>row.count)
  .sort((a,b)=>b.count-a.count||a.i-b.i).slice(0,4)
 const rows=top.map(({count,i})=>{
  const share=100*count/total
  const rank=top.findIndex(row=>row.count===count)+1
  return '<li style="'+paint(i)+'"><span class="rank">'+rank+'</span><span>'+names[i]+'</span>'+
   '<span class="track"><span style="width:'+share+'%"></span></span>'+
   '<span class="amount">'+count+'</span><span class="share">'+shareFormat.format(share)+'%</span></li>'
 }).join('')
 stats.innerHTML='<div class="total"><strong>'+total+'</strong>Всего прогулок</div>'+
  '<div class="ranking"><h3>Топ-4</h3>'+(total?'<ol>'+rows+'</ol>':'<span>За этот период прогулок нет</span>')+'</div>'
}
const slots=['Утро','Вечер'],hours=['03:01 – 16:00','16:01 – 03:00']
function details(){
 chosen.textContent=full(day)+' · '+slots[state.slot]
 warning.hidden=!state.warning
 warnTitle.textContent=state.slot?'Нет отметок о вечерней прогулке':'Нет отметок об утренней прогулке'
 warnTime.textContent='Отметьте прогулку до '+(state.slot?'03:00':'16:00')+' · '+full(state.today)
 const rows=state.walks.filter(r=>r[2]===day)
 ;[...people.children].forEach((b,i)=>{
   const marked=rows.some(r=>r[1]===i&&r[5]===state.slot)
   b.disabled=marked
   b.title=marked?'Уже есть отметка за этот период':'Отметить прогулку'
 })
 dayTitle.textContent=full(day)
 ownership.hidden=!rows.some(r=>!r[4])
 records.innerHTML=slots.map((name,k)=>{
   const list=rows.filter(r=>r[5]===k)
   const buttons=list.map(([id,i,,t,mine,,actual])=>
    '<button class="tag" style="'+paint(i)+'" data-id="'+id+'" '+(mine?'':'disabled')+'><b>'+names[i][0]+'</b>'+names[i]+'<span>'+(actual===day?'':fmt(actual,{day:'numeric',month:'short'})+' · ')+t+'</span>'+(mine?' ✎':'')+'</button>').join('')
   return '<div class="group"><div class="line"><h3>'+name+'</h3><small>'+hours[k]+'</small><em>'+list.length+' / 6</em></div>'+(buttons||'<p>Пока нет отметок</p>')+'</div>'
 }).join('')
 heading.textContent=(mode===2?'':month(day)+' ')+day.slice(0,4)
}
function render(){
 if(!state)return
 clearTimeout(timer)
 statsView();details()
 ;[...modes.children].forEach((b,i)=>b.classList.toggle('active',i===mode))
 const first=day.slice(0,8)+'01',start=mode?monday(first):monday(day),drum=!mode&&mobile.matches
 grid.className=mode===2?'year':drum?'drum':''
 if(mode===2){
 grid.innerHTML=Array.from({length:12},(_,i)=>{
 const d=day.slice(0,5)+String(i+1).padStart(2,'0')+'-01'
 return '<button data-day="'+d+'">'+month(d)+'<small>Прогулок · '+state.walks.filter(r=>r[2].startsWith(d.slice(0,7))).length+'</small></button>'
 }).join('');return}
 const byDay=new Map()
 for(const row of state.walks){
   if(!byDay.has(row[2]))byDay.set(row[2],[[],[]])
   byDay.get(row[2])[row[5]].push(row)
 }
 function cell(d){
   const groups=byDay.get(d)||[[],[]],w=(date(d).getUTCDay()+6)%7
   const description=[full(d)]
   const zones=groups.map((rows,k)=>{
     const overdue=d<state.today||(d===state.today&&k<state.slot)
     const status=rows.length?'walked':overdue?'missed':'pending'
     const info=slots[k]+' — '+(rows.length?rows.map(r=>names[r[1]]+' '+r[3]).join(', '):overdue?'прогулка просрочена':'пока нет отметок')
     description.push(info)
     const mark=rows.length?'M3 8l3.3 3.4L13 4.6':overdue?'M4 4l8 8M12 4l-8 8':'M5 8h6'
     return '<span class="zone '+status+'" title="'+info+'"><svg class="phase"><use href="#phase'+k+'"/></svg><svg class="mark" viewBox="0 0 16 16"><path d="'+mark+'"/></svg></span>'
   }).join('')
   const classes=['day',w>4?'weekend':'',mode&&d.slice(0,7)!==first.slice(0,7)?'outside':'',state.today===d?'current':'',day===d?'selected':'']
   return '<button aria-label="'+description.join('. ')+'" data-day="'+d+'" class="'+classes.join(' ')+'">'+(drum?'<small>'+weekdays[w]+'</small>':'')+Number(d.slice(-2))+'<span class="zones" aria-hidden="true">'+zones+'</span></button>'
 }
 const week=n=>Array.from({length:7},(_,i)=>cell(plus(start,n*7+i))).join('')
 if(drum){
 grid.innerHTML=[-2,-1,0,1,2].map(n=>'<div class="week">'+week(n)+'</div>').join('')
 grid.scrollLeft=2*grid.clientWidth
 }else{
 let html=weekdays.map(w=>'<div class="weekday">'+w+'</div>').join('')
 for(let n=0;n===0||mode&&plus(start,7*n).slice(0,7)===first.slice(0,7);n++)html+=week(n)
 grid.innerHTML=html
 }
}
grid.onscroll=()=>{
 clearTimeout(timer)
 if(grid.className==='drum')timer=setTimeout(()=>{
 const n=Math.round(grid.scrollLeft/grid.clientWidth)-2
 if(n&&grid.className==='drum')move(n)
 },140)
}
function move(n){
 if(!state)return
 if(!mode)day=plus(day,n*7)
 else{
 const d=date(day),k=d.getUTCDate()
 d.setUTCDate(1);d.setUTCMonth(d.getUTCMonth()+n*(mode===2?12:1))
 const first=iso(d)
 d.setUTCMonth(d.getUTCMonth()+1)
 day=plus(first,Math.min(k,Number(plus(iso(d),-1).slice(-2)))-1)

 }
 render()
}
prev.onclick=()=>move(-1);next.onclick=()=>move(1)
today.onclick=()=>{if(state){day=state.today;render()}}
modes.onclick=e=>{if(e.target.tagName==='BUTTON'){mode=[...modes.children].indexOf(e.target);render()}}
grid.onclick=e=>{const b=e.target.closest('button');if(b){day=b.dataset.day;if(mode===2){mode=1;render()}else{render();journal.showModal()}}}
period.onchange=statsView;mobile.onchange=render
function preview(){
 if(!actualDay.value||!clock.value||!actualDay.validity.valid){dateText.textContent='';return}
 const t=clock.value
 const d=t<='03:00'?plus(actualDay.value,-1):actualDay.value
 dateText.textContent='В календаре — '+full(d)+' · '+slots[Number(t<='03:00'||t>'16:00')]
 return d
}
clock.oninput=actualDay.oninput=preview
people.onclick=e=>{
 const b=e.target.closest('button')
 if(!b||!state)return
 const i=[...people.children].indexOf(b)
 send('/add',{person:i,selected:day===state.today?null:day})
}
walker.add(new Option('Выберите имя',''))
names.forEach((name,i)=>walker.add(new Option(name,String(i))))
function openWalk(row){
 entry=row
 whoLabel.hidden=walker.disabled=Boolean(row)
 remove.hidden=!row
 titleText.textContent=row?names[row[1]]:'Новая отметка'
 save.textContent=row?'Сохранить':'Добавить'
 walker.value=''
 actualDay.value=row?row[6]:day
 clock.value=row?row[3]:state.now.slice(11)
 error.textContent=''
 preview()
 modal.showModal()
 if(!row)walker.focus()
}
addWalk.onclick=()=>openWalk(null)
records.onclick=e=>{
 const button=e.target.closest('button')
 if(!button)return
 const row=state.walks.find(r=>r[0]===Number(button.dataset.id))
 if(!row?.[4])return
 openWalk(row)
}
closeBtn.onclick=()=>modal.close()
form.onsubmit=e=>{
 e.preventDefault()
 const data={person:entry?entry[1]:Number(walker.value),day:actualDay.value,clock:clock.value}
 if(entry)data.id=entry[0]
 send(entry?'/edit':'/add',data,preview())
}
remove.onclick=()=>{
 confirmText.textContent=names[entry[1]]+' · '+full(entry[6])+' · '+entry[3]
 confirmBox.showModal()
}
cancelDelete.onclick=()=>confirmBox.close()
yesDelete.onclick=()=>{
 confirmBox.close()
 send('/delete',{id:entry[0],person:entry[1]})
}
let noticeTimer
function notify(text){
 clearTimeout(noticeTimer)
 notice.textContent=text
 noticeTimer=setTimeout(()=>notice.textContent='',4000)
}
async function send(url,body,destination){
 if(save.disabled)return
 save.disabled=true
 try{
 const res=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
 if(!res.ok)throw Error(({403:'Изменять запись можно только в браузере, где она создана.',404:'Запись уже удалена.',409:'В этом периоде уже есть отметка за этого участника или заняты все 6 мест.'})[res.status]||'Не удалось сохранить.')
 if(destination)day=destination
 if(url==='/add'&&!journal.open)notify(names[body.person]+' · Прогулка отмечена')
 modal.close();await refresh()
 }catch(e){if(modal.open)error.textContent=e.message;else notify(e.message)}
 finally{save.disabled=false}
}
async function refresh(){
 const v=++version,s=document.getElementById('status')
 try{
 const fresh=await (await fetch('/api',{signal:AbortSignal.timeout(8000)})).json()
 if(v!==version)return
 s.textContent='Онлайн';s.className='ok'
 if(JSON.stringify(state)!==JSON.stringify(fresh)){
 if(!day||(!journal.open&&day===state?.today))day=fresh.today
 state=fresh;render()
 }
 }catch{if(v===version){s.textContent='Нет связи';s.className=''}}
}
refresh();setInterval(()=>{if(!document.hidden)refresh()},3000);window.onfocus=refresh
