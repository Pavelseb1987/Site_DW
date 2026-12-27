self.addEventListener('push',event=>{
  const message=event.data.json()
  event.waitUntil(self.registration.showNotification('Doggie Walk',{
    body:message.body,tag:message.tag,icon:'/icon-192.png?v=2',lang:'ru'
  }))
})
self.addEventListener('notificationclick',event=>{
  event.notification.close()
  event.waitUntil((async()=>{
    const windows=await clients.matchAll({type:'window',includeUncontrolled:true})
    const existing=windows.find(w=>new URL(w.url).origin===self.location.origin)
    if(existing)return existing.focus()
    return clients.openWindow('/')
  })())
})
