// Same-origin, account-specific temporary recovery for an interrupted upload.
function recovery(method,key,value){
 return new Promise((resolve,reject)=>{
 const req=indexedDB.open('PashudhanTemporary',1)
 req.onupgradeneeded=()=>req.result.createObjectStore('photos')
 req.onerror=()=>reject(req.error)
 req.onsuccess=()=>{
 const db=req.result, tx=db.transaction('photos','readwrite'),store=tx.objectStore('photos')
 let r=method=='put'?store.put(value,key):method=='list'?store.getAllKeys():store[method](key)
 tx.oncomplete=()=>{resolve(r.result);db.close()}
 tx.onerror=()=>reject(tx.error)
 }})
}
async function recoverPhotos(){
 try{
 let prefix=M.id+'/'+W.id+'/'
 for(let key of await recovery('list')){
 let f=await recovery('get',key)
 if(!f||Date.now()-f.time>86400000){await recovery('delete',key);continue}
 if(key.startsWith(prefix)){
 let slot=key.slice(prefix.length)
 if(confirm('Resume interrupted photo upload for '+slot+'?'))await upload(slot,f.file)
 else await recovery('delete',key)
 }
 }
 }catch{}
}
function guide(k){
 if(!['Front','Left','Right','Rear'].includes(k))return icon('Photo')
 let side='<path d="M21 29Q30 20 61 25L75 17 88 22 96 35 90 42 78 38 66 53 64 73H58L56 52Q44 58 32 52L29 74H23L22 49Q16 41 21 29ZM78 18Q73 15 76 8L81 17M84 20L90 11 89 23M76 22Q62 16 67 24L75 29M20 32Q13 34 14 60L11 68"/><circle cx="85" cy="27" r="1.6"/><path d="M39 55L34 72H31M68 50L73 72H67"/>'
 let body='<path d="M31 33Q31 19 52 19Q73 19 73 33L69 54 68 74H60L58 54H46L44 74H36L35 54Z"/>'
 let front='<path d="M40 22Q21 20 35 6Q33 16 46 16M64 22Q83 20 69 6Q71 16 58 16M39 23Q14 14 22 26L38 33M65 23Q90 14 82 26L66 33M37 23Q52 8 67 23L62 44H42Z"/><ellipse cx="52" cy="43" rx="11" ry="7"/><path d="M45 29h1M59 29h1M48 43h1M55 43h1"/>'
 return '<svg class="guide" viewBox="0 0 104 80" aria-hidden="true">'+(k=='Left'?side:k=='Right'?'<g transform="translate(104 0) scale(-1 1)">'+side+'</g>':body+(k=='Front'?front:'<path d="M52 20Q50 40 55 60L53 68 50 59M43 54Q51 63 61 54M33 27L25 21M71 27L79 21"/>'))+'</svg>'
}
function voice(){
 let Speech=window.SpeechRecognition||window.webkitSpeechRecognition
 if(!Speech)return toast('Use the keyboard microphone to dictate')
 let rec=new Speech()
 rec.lang=lang=='EN'?'en-IN':lang=='मराठी'?'mr-IN':'hi-IN'
 rec.onresult=e=>{let v=e.results[0][0].transcript;if(confirm('Use this text? '+v)){W.data.note=v.slice(0,150);save(true)}}
 rec.onerror=()=>toast('Voice unavailable. Type your note instead.')
 rec.start()
}
function previewCopy(x){
 let d=x.data,location=esc(d.Village||''),t=esc(x.title)
 let yieldText=d.yield&&d.yield!='Unknown'?esc(d.yield):''
 if(lang=='मराठी')return location+' येथे '+t+' विक्रीसाठी उपलब्ध.'+(yieldText?' विक्रेत्यानुसार दररोज '+yieldText+' लिटर दूध.':'')
 if(lang=='हिन्दी')return location+' में '+t+' बिक्री के लिए उपलब्ध है।'+(yieldText?' विक्रेता के अनुसार प्रतिदिन '+yieldText+' लीटर दूध।':'')
 return t+' available in '+location+'. '+(yieldText?'Seller reports '+yieldText+' litres per day. ':'')+(d.negotiable=='Yes'?'Offers welcome. ':'')
}
function compare(){
 let xs=S.items.filter(x=>M.saved.includes(x.id)&&x.kind=='Cows')
 modal('<h2>Compare cows</h2>'+(xs.length?xs.map(x=>row(esc(x.title),fmt(x.price)+' · '+x.data.District,go('View','Detail/'+x.id),pic(x))+details(Object.fromEntries(['age','yield','health','pregnant','calf'].map(k=>[k,x.data[k]||'—'])))).join(''):blank('Save cows first')))
}
function unitPrice(x){
 let d=x.data
 if(!+d.size||!['L','mL','g','kg'].includes(d.unit))return ''
 return ' · '+fmt((+d.price/+d.size)*(['g','mL'].includes(d.unit)?1000:1))+' / '+(['g','kg'].includes(d.unit)?'kg':'L')
}
