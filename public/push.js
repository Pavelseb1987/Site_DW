;(()=>{
  const bell=document.querySelector('#bell'),panel=document.querySelector('#pushDialog')
  const toggle=document.querySelector('#togglePush'),test=document.querySelector('#testPush')
  const message=document.querySelector('#pushMessage')
  let registration,config,subscription
  const ios=/iPad|iPhone|iPod/.test(navigator.userAgent)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1)
  const installed=matchMedia('(display-mode: standalone)').matches||navigator.standalone
  const blocked='Уведомления заблокированы. Разрешите их в настройках сайта или устройства и откройте сайт снова.'
  function show(active){
    bell.classList.toggle('active',active)
    test.hidden=!active
    toggle.hidden=false
    toggle.textContent=active?'Отключить на этом устройстве':'Включить уведомления'
    toggle.classList.toggle('off',active)
    message.textContent=active?'Уведомления включены на этом устройстве.':'Уведомления на этом устройстве выключены.'
    if(!config.configured)message.textContent+=' Расписание ещё не подключено. Администратору нужно задать CRON_SECRET.'
  }
  async function post(action,sub){
    const res=await fetch('/push/'+action,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(sub)})
    if(res.status===429)throw Error(action==='test'?'Подождите 30 секунд перед повторным тестом.':'Достигнут лимит подписок.')
    if(!res.ok)throw Error('Не удалось выполнить запрос. Проверьте соединение или повторите подписку.')
  }
  async function init(){
    if(ios&&!installed){
      message.textContent='На iPhone и iPad с iOS 16.4 или новее откройте сайт в Safari, нажмите «Поделиться» → «На экран Домой». Откройте сайт с новой иконки и нажмите колокольчик.'
      return
    }
    if(!isSecureContext||!('serviceWorker' in navigator)||!('PushManager' in window)||!('Notification' in window)){
      message.textContent='Для уведомлений нужен браузер с поддержкой Web Push и подключение по HTTPS.'
      return
    }
    if(Notification.permission==='denied'){message.textContent=blocked;return}
    const response=await fetch('/push/config')
    config=await response.json()
    await navigator.serviceWorker.register('/sw.js')
    registration=await navigator.serviceWorker.ready
    subscription=await registration.pushManager.getSubscription()
    if(subscription){
      const key=subscription.options.applicationServerKey
      if(key&&btoa(String.fromCharCode(...new Uint8Array(key))).replaceAll('+','-').replaceAll('/','_').replace(/=+$/,'')!==config.key){
        await subscription.unsubscribe()
        subscription=null
      }else await post('subscribe',subscription)
    }
    show(Boolean(subscription))
  }
  bell.onclick=()=>panel.showModal()
  async function busy(fn){
    test.disabled=toggle.disabled=true
    try{await fn()}catch(err){
      message.textContent=err.name==='NotAllowedError'?blocked:
        err.name==='Error'?err.message:'Не удалось подключить уведомления. Проверьте доступ к сети и разрешения браузера.'
    }finally{test.disabled=toggle.disabled=false}
  }
  toggle.onclick=()=>busy(async()=>{
    if(subscription){
      await post('unsubscribe',subscription)
      await subscription.unsubscribe()
      subscription=null
      show(false)
      return
    }
    const permission=await Notification.requestPermission()
    if(permission!=='granted'){message.textContent=permission==='denied'?blocked:'Разрешение не получено.';return}
    const raw=atob(config.key.replaceAll('-','+').replaceAll('_','/')+'='.repeat((4-config.key.length%4)%4))
    const sub=await registration.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:Uint8Array.from(raw,c=>c.charCodeAt(0))})
    try{await post('subscribe',sub)}catch(e){await sub.unsubscribe();throw e}
    subscription=sub
    show(true)
  })
  test.onclick=()=>busy(async()=>{
    await post('test',subscription)
    message.textContent='Тест передан службе уведомлений. Проверьте уведомления на этом устройстве.'
  })
  busy(init)
})()
