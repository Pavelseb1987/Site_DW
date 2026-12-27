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
let state,day,mode=mobile.matches?0:1,person,entry,editDay,version=0,timer
people.innerHTML=names.map((n,i)=>'<button style="'+paint(i)+'"><b>'+n[0]+'</b>'+n+'</button>').join('')
function statsView(){
 const now=state.now.slice(0,10),m=monday(now),p=period.selectedIndex
 const totals=names.map(()=>0)
 for(let [,i,d] of state.walks)if([d>=m&&d<plus(m,7),d>=plus(m,-7)&&d<m,d.slice(0,7)==now.slice(0,7),d.slice(0,4)==now.slice(0,4)][p])totals[i]++
 const top=Math.max(...totals),leaders=names.filter((_,i)=>totals[i]===top)
 stats.innerHTML=[['Всего прогулок',totals.reduce((a,b)=>a+b)],['Участников',totals.filter(Boolean).length+' из 6'],['Лидер',!top?'—':leaders.length>1?'Ничья':leaders[0]+' · '+top]].map(([k,v])=>'<div><strong>'+v+'</strong>'+k+'</div>').join('')
}
function details(){
 chosen.textContent=full(day)
 records.innerHTML=state.walks.filter(r=>r[2]===day).map(([id,i,,t,mine])=>'<button '+(mine?'':'disabled title="Создано в другом браузере"')+' class="tag" style="'+paint(i)+'" data-id="'+id+'">'+names[i]+' · '+t+(mine?' ✎':'')+'</button>').join('')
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
 function cell(d){
 const rows=state.walks.filter(r=>r[2]===d),w=(date(d).getUTCDay()+6)%7
 let tags=rows.slice(0,mobile.matches?1:2).map(([,i,,t])=>'<span class="tag" style="'+paint(i)+'">'+names[i]+' '+t+'</span>').join('')
 if(rows.length>2&&!mobile.matches)tags+='<small>+'+(rows.length-2)+'</small>'
 return '<button aria-label="'+full(d)+', прогулок '+rows.length+'" data-day="'+d+'" class="day '+(w>4?'weekend ':'')+(mode&&d.slice(0,7)!==first.slice(0,7)?'outside ':'')+(state.now.startsWith(d)?'current ':'')+(day===d?'selected':'')+'">'+(drum?'<small>'+weekdays[w]+'</small>':'')+Number(d.slice(-2))+tags+'</button>'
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
today.onclick=()=>{if(state){day=state.now.slice(0,10);render()}}
modes.onclick=e=>{if(e.target.tagName==='BUTTON'){mode=[...modes.children].indexOf(e.target);render()}}
grid.onclick=e=>{const b=e.target.closest('button');if(b){day=b.dataset.day;if(mode===2)mode=1;render()}}
period.onchange=statsView;mobile.onchange=render
function openForm(i,row){
 person=i;entry=row;editDay=day
 titleText.textContent=names[i];dateText.textContent=full(day)
 clock.value=row?row[3]:state.now.slice(11)
 remove.hidden=!row;error.textContent='';modal.showModal()
}
people.onclick=e=>{
 const b=e.target.closest('button');if(!b||!state)return
 const i=[...people.children].indexOf(b)
 send('/add',{person:i,day,clock:state.now.slice(11)})
}
records.onclick=e=>{const row=state.walks.find(r=>r[0]===Number(e.target.dataset.id));if(row?.[4])openForm(row[1],row)}
closeBtn.onclick=()=>modal.close()
form.onsubmit=e=>{e.preventDefault();send(entry?'/edit':'/add')}
remove.onclick=()=>{if(confirm('Удалить эту прогулку?'))send('/delete')}
async function send(url,body){
 if(save.disabled)return
 save.disabled=true
 try{
 const res=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{person,day:editDay,clock:clock.value,id:entry?.[0]})})
 if(!res.ok)throw Error(({403:'Изменять запись можно только в браузере, где она создана.',404:'Запись уже удалена.'})[res.status]||'Не удалось сохранить.')
 modal.close();await refresh()
 }catch(e){if(modal.open){error.textContent=e.message}else alert(e.message)}
 finally{save.disabled=false}
}
async function refresh(){
 const v=++version,s=document.getElementById('status')
 try{
 const fresh=await (await fetch('/api',{signal:AbortSignal.timeout(8000)})).json()
 if(v!==version)return
 s.textContent='Онлайн';s.className='ok'
 if(JSON.stringify(state)!==JSON.stringify(fresh)){
 state=fresh;day??=state.now.slice(0,10);render()
 }
 }catch{if(v===version){s.textContent='Нет связи';s.className=''}}
}
refresh();setInterval(()=>{if(!document.hidden)refresh()},3000);window.onfocus=refresh
