const $=s=>document.querySelector(s),app=$('#app'),pop=$('#pop'),kinds=['Cows','Dairy','Equipment'], imgs=k=>'/static/img/'+k.toLowerCase()+'.webp'
let S,M,R,mode=localStorage.mode||'Buyer',lang=localStorage.lang||'EN',page='',id,filter={},A={},W,step=0,sch,serial=Promise.resolve(),timer,search='',status='',tab='',args={}
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const fmt=v=>'₹'+Number(v).toLocaleString('en-IN'),item=i=>S.items.find(x=>x.id==i),me=x=>x.owner===M.id
const paths={Home:'M3 10 12 3l9 7v11h-6v-7H9v7H3z',Browse:'M20 20l-5-5M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0',Saved:'M12 21 3 12C-2 4 8 0 12 7 17 0 26 4 21 12Z',Orders:'M3 6l9-4 9 4v12l-9 4-9-4zM3 6l9 4 9-4M12 10v12',Messages:'M3 4h18v13H9l-6 5zM7 9h10M7 13h6',Listings:'M4 3h16v18H4zM8 8h8M8 12h8M8 16h5',Sales:'M4 20V10m6 10V4m6 16v-7m5 7H2',People:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21q0-12 16-6l1 6',Bell:'M4 17h16l-2-4V8a6 6 0 1 0-12 0v5zM10 21h4',Cart:'M2 3h3l3 13h11l3-10H6M9 20h1m7 0h1',Photo:'M2 6h6l2-3h4l2 3h6v14H2zM16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0'}
const icon=k=>'<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="'+(paths[k]||paths.Listings)+'"/></svg>'
const B=(text,action,cls='soft')=>`<button type="button" class="${cls}" onclick="${action}">${text}</button>`,go=(txt,p,cl='flat')=>B(txt,`nav('${p}')`,cl),link=(p,txt=p)=>`<a href="#${p}">${txt}</a>`,input=(k,l,v='',t='text',req=true)=>`<label>${l}<input name="${esc(k)}" type="${t}" value="${esc(v)}" ${req?'required':''}></label>`,sel=(k,l,list,v)=>`<label>${l}<select name="${k}">${list.map(x=>`<option ${x===v?'selected':''} value="${esc(x)}">${esc(x)}</option>`).join('')}</select></label>`,check=(k,l)=>`<label class="line"><input type="checkbox" name="${k}" required>${l}</label>`,form=(handler,body,txt)=>`<form onsubmit="event.preventDefault();${handler}">${body}<button class="primary">${txt}</button></form>`,values=f=>Object.fromEntries(new FormData(f)),blank=t=>'<p class="empty">'+t+'</p>'
function toast(t){$('#toast').textContent=t;clearTimeout(timer);timer=setTimeout(()=>$('#toast').textContent='',4300)}
function modal(h){pop.innerHTML='<div class="end">'+B('×','pop.close()','flat')+'</div>'+h+'<p id="err"></p>';pop.showModal();translate(pop)}
async function api(op,b={},file){
 let f=new FormData();f.append('body',JSON.stringify({op,...b}));if(file)f.append('file',file)
 let res=await fetch('/api/',{method:'POST',body:f,headers:{'X-CSRFToken':document.cookie.split('; ').find(v=>v.startsWith('csrftoken='))?.slice(10)||$('[name=csrfmiddlewaretoken]').value}})
 let j=await res.json();if(j.error)throw Error(j.error)
 if(j.role){S=j;R=j.role;M=j.me;mode=localStorage['mode-'+M.id]||'Buyer'}
 return j
}
window.onunhandledrejection=e=>{let t=e.reason.message||'Please retry';if(pop.open&&$('#err'))$('#err').textContent=t;else toast(t)}
async function run(op,b={},p='',file){
 if(op=='logout'){
 near=null;period={from:'',through:'',category:'All'};sessionStorage.removeItem('recent'+M.id)
 try{for(const k of await recovery('list'))if(k.startsWith(M.id+'/'))await recovery('delete',k)}catch{}
 A={};args={};W=null;filter={}
 }
 await api(op,b,file);pop.close();if(p)nav(p);else render();if(!p&&!['get','logout','cart','save','review'].includes(op))toast('Updated')}
function nav(p){pop.close();if(location.hash==='#'+p)route();else location.hash=p}
function route(){if(!S)return;$('#toast').textContent='';pop.close();[page,id]=location.hash.slice(1).split('?')[0].split('/');if(page=='Browse')restoreFilters();page=page||'Home';status=search=tab='';if(!['Browse','Detail'].includes(page))filter={};if(page=='Editor'&&['customer','reviewer'].includes(R)){start();return}render();scrollTo(0,0)}
window.onhashchange=route
const brand='<a class="logo" href="#Home"><img src="/static/img/mark.svg" alt="">Pashudhan</a>'
const menu={Buyer:['Home','Browse','Saved','Orders','Messages'],Seller:['Home','Listings','Orders','Messages','Sales'],reviewer:['Home','Queue','Assigned','History','Assist'],admin:['Overview','People','Listings','Operations','System'],applicant:['Application','Support']}
function switchMode(m){near=null;mode=localStorage['mode-'+M.id]=m;nav('Home')}
function render(){
 if(!S)return
 if(R!='guest'&&page!='Home'){
 const common=['Profile','Alerts','Support']
 const allowed={admin:['Overview','People','Listings','Operations','System','Review','Detail'],applicant:['Application'],reviewer:['Queue','Assigned','History','Assist','Review','Detail','Editor'],customer:['Application','Orders','Messages','Detail','Cart','Saved','Browse','Sales','Listings','Editor']}
 if(!common.concat(allowed[R]||[]).includes(page))page='Home'
 }
 const guest=R=='guest',cust=R=='customer',buyer=cust&&mode=='Buyer',staff=R=='admin'||R=='reviewer'
 if(guest&&['Login','Register','Apply','Reset','Staff','Verify'].includes(page)){auth();translate(app);return}
 if(guest&&!['Home','Browse','Detail'].includes(page))page='Login'
 if(guest&&page=='Login'){auth();translate(app);return}
 if(R=='applicant'&& !['Profile','Support','Alerts'].includes(page))page='Application'
 if(R=='customer'&&['Cart','Browse','Saved'].includes(page)&&mode=='Seller'&&page=='Cart')mode=localStorage['mode-'+M.id]='Buyer';if(page=='Editor'&&W){wizard();return}
 let items=menu[cust?mode:R]||[],menuhtml=items.map((p,i)=>(cust&&!buyer&&i==2?B('+ Sell','choose()','mobileSell'):'')+go(icon(paths[p]?p:['Home','Browse','Orders','Messages','Sales'][i])+p,p,(page==p||page=='Home'&&i==0)?'current':'flat')).join('')
 const language='<select aria-label="Language" class="lang" onchange="lang=localStorage.lang=this.value;render()">'+['EN','मराठी','हिन्दी'].map(l=>'<option '+(l==lang?'selected':'')+'>'+l+'</option>').join('')+'</select>'
 let head=guest?brand+'<div class="publicnav">'+(page=='Browse'?go('Home','Home'):go('Marketplace','Browse'))+'</div><div class="row">'+language+go('Sign in','Login')+go('Register','Register','primary')+'</div>':brand+(cust?'<div class="toggle">'+['Buyer','Seller'].map(m=>B(m,`switchMode('${m}')`,mode==m?'current':'flat')).join('')+'</div>':'<strong>'+esc(R)+'</strong>')+'<div class="row">'+language+(buyer?go(icon('Cart')+Object.keys(M.cart).length,'Cart','flat cart'):'')+go(icon('Bell')+(S.events.some(e=>e.to==M.id&&e.state=='Open')?'•':''),'Alerts','flat bell')+B(esc(M.name.slice(0,2).toUpperCase()),'profileMenu()','avatar')+'</div>'
 let content=body()
 app.innerHTML='<header>'+head+'</header>'+(guest?'<div class="public">'+content+'</div><footer>'+brand+link('Browse','Marketplace')+link('Staff','Staff access')+link('Apply','Apply to review')+B('Terms & privacy','terms()','flat')+'</footer>':'<div class="shell"><aside class="'+(cust&&!buyer?'selling':'')+'">'+menuhtml+'<div class="help">'+go('Help & support','Support')+'</div></aside><section class="workspace">'+content+'</section></div>')
 $('.avatar')?.setAttribute('aria-label','Profile');$('.bell')?.setAttribute('aria-label','Notifications');translate(app)
}
function terms(){modal('<h2>Terms & privacy</h2><p>Only list items you can sell. Enter accurate details, avoid publishing addresses in notes and inspect goods before paying. Sales are settled directly. Your name and area accompany listings. Staff handle applications and disputes. Delivery details are shared with the seller. Use Support for account and privacy requests.</p>')}
function profileMenu(){modal('<h2>'+esc(M.name)+'</h2><p>'+esc(M.email)+'</p><div class="stack">'+go('Profile & address','Profile')+(R=='customer'&&mode=='Seller'?go('Sales','Sales'):'')+go('Notifications','Alerts')+(R=='customer'?go('Reviewer application','Application'):'')+go('Help & support','Support')+B('Terms & privacy','terms()')+B('Sign out',`run('logout',{},'Home')`,'danger')+'</div>')}
function auth(){
 let otp=page=='Verify',reg=['Register','Apply'].includes(page),staff=page=='Staff',reset=page=='Reset'
 if(otp&&!A.email){nav('Login');return}
 let title={Verify:'Verify your email',Register:'Create account',Login:'Welcome back',Staff:'Staff sign in',Apply:'Apply to be a reviewer',Reset:'Reset password'}[page]
 let fields=otp?'<p>'+esc(A.email)+(A.local?' · Read the code in the local server terminal.':' · Check your email.')+'</p>'+input('code','Six-digit code')+(A.purpose=='reset'?input('password','New password','','password')+input('confirm','Repeat password','','password'):''):(reg?input('name','Full name')+input('phone','Mobile number','','tel'):'')+input('email','Email address','','email')+(reset?'':input('password','Password','','password',reg||staff)+B('Show / hide password',`document.querySelectorAll('[name=password]').forEach(i=>i.type=i.type=='text'?'password':'text')`,'flat small'))+(reg?input('confirm','Repeat password','','password')+check('terms','I accept the terms and privacy policy')+B('Terms & privacy','terms()','flat'):'')
 app.innerHTML='<div class="auth"><div class="art"><h1>Rooted in<br>local farms.</h1></div><section>'+brand+'<h1>'+title+'</h1>'+form('signin(this)',fields,otp?'Verify':reg||reset?'Send code':'Sign in')+(page=='Login'?B('Sign in with email code',`signin($('form'),true)`,'wide'):'')+'<div class="row">'+(otp?B('Resend code','resend()','flat'):'')+link('Login','Sign in')+link('Register','Register')+link('Reset','Forgot password?')+link('Staff','Staff access')+link('Apply','Apply to review')+'</div></section></div>'
}
async function resend(){await api('send',A);toast('Check your email')}
async function signin(f,code=false){
 let v=values(f),verify=page=='Verify'
 if(!verify)A={...v,purpose:({Register:'register',Apply:'apply',Reset:'reset'})[page]||'login'}
 let j=await api(verify?'verify':code||['Register','Apply','Reset'].includes(page)?'send':'password',{...A,...v})
 if(j.sent){A.purpose=j.purpose;A.local=j.local;nav('Verify')}
 else{let signup=A.purpose=='register';A={};nav(j.reset?'Login':R=='applicant'?'Application':signup?'Profile':'Home')}
}

const categoryCards=()=>'<div class="categories">'+kinds.map(k=>`<button onclick="browse('${k}')" style="background-image:linear-gradient(transparent 35%,#051f15c9),url(${imgs(k)})">${k} <span>→</span></button>`).join('')+'</div>'
function findBar(){return `<form class="find" onsubmit="event.preventDefault();applySearch({...filter,q:this.q.value})">${icon('Browse')}<input aria-label="Search marketplace" list="ideas" name="q" value="${esc(filter.q)}" placeholder="Search cows, dairy or equipment"><datalist id="ideas">${S.items.filter(x=>x.active).map(x=>'<option>'+esc(x.title)+'</option>').join('')}</datalist><button class="primary">Search</button></form>`}
function heading(h,action=''){return '<div class="split"><h1>'+h+'</h1>'+action+'</div>'}
function home(){
 if(R=='guest')return '<div class="hero"><div><span class="eyebrow">PASHUDHAN &nbsp; / &nbsp; FARM MARKETPLACE</span><h1>From farm<br>to community.</h1><p>Discover cattle, dairy and equipment from local sellers.</p>'+findBar()+'</div></div><h2>Shop by category</h2>'+categoryCards()+'<h2>Latest listings</h2>'+cards(S.items.filter(x=>x.active).slice(0,6))
 let buyer=mode=='Buyer',mine=S.items.filter(me),orders=S.deals.filter(o=>(buyer?o.buyer:o.seller)==M.id&&!['Completed','Cancelled'].includes(o.state)),attention=mine.filter(x=>['Changes','Draft','Rejected'].includes(x.state)||x.state=='Active'&&!x.active)
 let activity=orders.slice(0,3).map(o=>row(esc(o.data.title),o.state,go('View','Orders'))).join('')
 if(buyer)return heading('Find near you',B(esc(M.District||'Choose location'),"nav('Profile')"))+findBar()+categoryCards()+(activity?'<h2>Your activity</h2>'+activity:'')+'<h2>Latest listings</h2>'+cards(S.items.filter(x=>x.active&&!me(x)).sort((a,b)=>(b.data.District==M.District)-(a.data.District==M.District)).slice(0,6))+recentViews()
 return heading('Seller overview','<div class="row">'+go('Marketplace','Browse')+create()+'</div>')+stats({'Active listings':mine.filter(x=>x.active).length,'Open orders':orders.length,'Sales this month':go(fmt(total(true)),'Sales','textlink')})+'<h2>Needs attention</h2>'+(activity+attention.slice(0,3).map(x=>listingRow(x)).join('')||blank('You’re all caught up.'))+'<h2>Recent listings</h2>'+mine.filter(x=>!attention.includes(x)).slice(0,3).map(x=>listingRow(x)).join('')
}
function stats(obj){return '<div class="stats">'+Object.entries(obj).map(([l,v])=>'<div><small>'+l+'</small><strong>'+v+'</strong></div>').join('')+'</div>'}
function row(a,b,c='',src=''){return '<article class="line task">'+(src?'<img src="'+src+'" alt="">':'')+'<div class="grow"><b>'+a+'</b><small>'+esc(b)+'</small></div><div class="row">'+c+'</div></article>'}
function pic(x){return x.photos.Left||Object.values(x.photos)[0]||imgs(x.kind)}
function cards(xs){return xs.length?'<div class="cards">'+xs.map(x=>`<article><a href="#Detail/${x.id}"><img src="${pic(x)}" alt=""><div><b>${esc(x.title)}</b><strong>${fmt(x.price)}</strong>${Number.isFinite(km(x))?'<small class="carddistance">≈ '+km(x)+' km</small>':''}<small>${esc([x.data.Village,x.data.District].join(', '))}</small><small>${esc([x.data.age,x.data.yield&&x.data.yield+' L/day',x.data.working,x.data.delivery].filter(Boolean).join(' · '))}</small></div></a>${R=='customer'?B(M.saved.includes(x.id)?'♥':'♡',`run('save',{id:${x.id}})`,'heart'):''}</article>`).join('')+'</div>':blank('No matching listings yet. Try another category or area.')}
function details(d){return '<dl>'+Object.entries(d).filter(([k,v])=>v&&k!='stock'&&k!='areaPoint').map(([k,v])=>'<dt>'+esc(({yield:'Litres per day',calved:'Last calving',births:'Calvings',minimum:'Minimum units',size:'Unit size',price:'Price (₹)',fee:'Delivery (₹)',date:'Collected',time:'Collection time'})[k]||k)+'</dt><dd>'+esc(v)+'</dd>').join('')+'</dl>'}
function detail(x,preview=false){
 if(!x)return blank('Listing unavailable')
 let d=x.data,all=Object.values(x.photos),buy=x.active&&!me(x)&&R=='customer'&&!preview
 return '<div class="detail"><div><img id="cover" src="'+pic(x)+'" alt=""><div class="row">'+all.map(p=>B('<img src="'+p+'" alt="Photo">',`$('#cover').src='${p}'`,'thumb')).join('')+'</div><h2>'+esc(x.title)+'</h2><p>'+esc([d.Village,d.District,d.State].join(', '))+' · '+esc(x.name)+' '+(x.verified?'✓ Verified seller':'')+'</p><h2>'+fmt(d.price||0)+'</h2><p>'+previewCopy(x)+' '+esc(d.note)+'</p>'+(x.kind!='Cows'?'<p>'+x.stock+' available '+unitPrice(x)+'</p>':'')+(x.rating?'<p>★ '+esc(x.rating)+'</p>':'')+(buy?'<div class="row">'+(x.kind!='Cows'?B('Add to cart',`cartAdd(${x.id})`,'primary')+B('Buy now',`cartAdd(${x.id},true)`):'')+(d.visit&&d.visit!='Unavailable'?B('Request visit',`requestDeal('Visit')`):'')+(d.negotiable=='Yes'||x.kind=='Cows'?B(d.negotiable=='Yes'?'Make offer':'Request purchase',`requestDeal('Offer')`):'')+(['Daily','Selected days'].includes(d.supply)?B('Request regular supply',`requestDeal('Regular')`):'')+B('Message',`message(${x.id},${x.owner})`)+go('Report','Support')+'</div>':R=='guest'?go('Sign in to buy','Login','primary'):'')+'</div><article><h3>Seller details</h3>'+details(d)+'</article></div>'
}
function cartAdd(i,now){mode=localStorage['mode-'+M.id]='Buyer';run('cart',{id:i,qty:(M.cart[i]||0)+Number(item(i).data.minimum||1)},now?'Cart':'')}
function requestDeal(cmd){mode=localStorage['mode-'+M.id]='Buyer';let x=item(id);modal('<h2>'+cmd+'</h2>'+form(`run('request',{id:${x.id},cmd:'${cmd}',data:values(this)},'Orders')`,(cmd=='Offer'?(x.data.negotiable=='Yes'?input('amount','Offer (₹)',x.price):fmt(x.price)):input('when',cmd=='Visit'?'Proposed visit':'Supply schedule','',cmd=='Visit'?'datetime-local':'text'))+(cmd=='Regular'?input('qty','Units per delivery',1,'number'):''),'Send request'))}
function cart(){
 return heading('Your cart')+(Object.keys(M.cart).length?form("run('checkout',{data:values(this)},'Orders')",Object.entries(M.cart).map(([i,n])=>{
 let x=item(i);if(!x)return row('Unavailable','',B('Remove',`run('cart',{id:${i},qty:0})`))
 return row(esc(x.title),fmt(n*x.price),B('−',`run('cart',{id:${i},qty:${n-1}})`)+n+B('+',`run('cart',{id:${i},qty:${n+1}})`)+B('Remove',`run('cart',{id:${i},qty:0})`),pic(x))+sel('mode'+i,'Collection',x.data.delivery=='Both'?['Pickup','Delivery']:[x.data.delivery])+'<input type="hidden" name="price'+i+'" value="'+x.price+'"><small>Delivery fee '+fmt(x.data.fee||0)+' '+esc(x.data.area)+'</small>'}).join('')+input('address','Delivery address',M.address,'text',false)+'<h2 id="total"></h2><p>Pay the seller directly on collection or delivery. Each line is a separate order.</p>','Place order'):blank('Your cart is empty'))
}
function cartTotal(){if($('#total'))$('#total').textContent=fmt(Object.entries(M.cart).reduce((a,[i,n])=>a+Number(item(i)?.price||0)*n+($('[name=mode'+i+']')?.value=='Delivery'?+item(i).data.fee:0),0))}
document.addEventListener('change',cartTotal)
function message(i,to){modal(form(`run('message',{id:${i},to:${to},note:this.msg.value},'Messages')`,input('msg','Message'),'Send'))}
function total(month=false){return S.deals.filter(o=>o.seller==M.id&&o.state=='Completed'&&(!month||o.date.slice(0,7)==S.today.slice(0,7))).reduce((a,o)=>a+Number(o.amount),0)}
function controls(options){if(options.length>4)return '<div class="controls">'+form('search=this.q.value;status=this.filterBy.value;render()', '<label><input name="q" aria-label="Search" placeholder="Search" type="search" value="'+esc(search)+'"></label><select aria-label="Filter" name="filterBy"><option value="">All</option>'+options.map(o=>'<option '+(status===o?'selected':'')+' value="'+o+'">'+o+'</option>').join('')+'</select>','Search')+'</div>';return '<div class="controls">'+form('search=this.q.value;render()',input('q','',search,'search',false),'Search')+'<div class="row">'+['All',...options].map((v,i)=>B(v,`status='${i?v:''}';render()`,status==v||!i&&!status?'primary':'soft')).join('')+'</div></div>'}
function match(o){return (!status||[o.state,o.kind,o.role].includes(status))&&JSON.stringify(o).toLowerCase().includes(search.toLowerCase())}
function rate(i){modal('<h2>Rate this purchase</h2>'+form("run('rate',{id:"+i+",stars:this.stars.value})",sel('stars','Stars',[5,4,3,2,1]),'Save rating'))}
function create(){return B('+ Create listing','choose()','primary')}
function choose(){modal('<h2>What are you selling?</h2><div class="stack">'+kinds.map(k=>go('<img class="mini" src="'+imgs(k)+'">'+k,'Editor/'+k,'soft')).join('')+'</div>')}
function listingRow(x){
 const act=c=>B(({Active:'Resume',Paused:'Pause',Archived:'Archive',Sold:'Mark sold',Refresh:'Update stock'})[c]||c,`manage(${x.id},'${c}')`)
 return row(esc(x.title)+(x.state=='Draft'?'':' · '+fmt(x.price)),x.state+' '+(x.note||'')+(x.state=='Draft'?'':' · '+x.stock+' available'),go('View','Detail/'+x.id)+(me(x)?(['Draft','Changes','Rejected','Paused'].includes(x.state)?go('Edit','Editor/'+x.id,'soft'):'')+(x.state=='Active'?act('Paused')+(x.kind=='Cows'?act('Sold'):act('Refresh')):'')+(x.state=='Paused'?act('Active'):'')+(['Paused','Sold','Rejected','Draft'].includes(x.state)?act('Archived'):''):'')+(R=='admin'&&x.state=='Active'?act('Paused'):''),pic(x))
}
function manage(i,cmd){let stock=cmd=='Refresh'?prompt('Confirm new available units for this batch today'):null;if(confirm(cmd+' • '+item(i).title+'?'))run('manage',{id:i,cmd,stock})}
function application(){
 let a=S.applications[0]
 let h=heading('Reviewer application')+(a?row('Application #'+a.id,a.state+' '+a.note,['Pending','Changes'].includes(a.state)?B('Withdraw',`run('decision',{id:${a.id},cmd:'Withdrawn'})`):'')+details(a.data):'')
 if(a&&!['Changes','Withdrawn','Rejected'].includes(a.state))return h
 let d=a?.data||M
 return h+'<article class="narrow"><p>An administrator must approve your application. Appointment replaces marketplace access.</p>'+form('applyForm(this)',input('State','State',d.State)+input('District','District',d.District)+input('languages','Languages',d.languages)+input('qualification','Qualification',d.qualification)+sel('background','Background',['Farmer','Agriculture student','Veterinary','Dairy professional','Equipment specialist','Other'],d.background)+sel('experience','Experience',['Fresher','Under a year','1–3 years','3–5 years','5+ years'],d.experience)+'<h3>Expertise</h3>'+kinds.map(k=>'<label class="line"><input name="scope" type="checkbox" value="'+k+'" '+(d.categories?.includes(k)?'checked':'')+'>'+k+'</label>').join('')+input('file','Evidence · optional image','','file',false)+check('agree','I confirm accuracy, confidentiality and disclosure of conflicts. I accept reviewer responsibilities.')+B('Review answers','reviewAnswers(this.form)'),'Submit application')+'</article>'
}
function reviewAnswers(f){const d=values(f);delete d.file;modal(details(d))}
function applyForm(f){let d=values(f);delete d.file;d.categories=new FormData(f).getAll('scope').join(',');if(!d.categories)return toast('Choose expertise');run('apply',{data:d},'',f.file.files[0])}
function person(i,cmd){if(confirm(cmd+' account?'))run('person',{id:i,cmd,scope:cmd=='Scope'?prompt('Comma separated: Cows,Dairy,Equipment').split(','):[]})}
function people(){
 return heading('People')+'<h2>Reviewer applications</h2>'+controls(['Pending','Changes','Approved','Rejected','Withdrawn'])+S.applications.filter(match).map(a=>row(esc(a.name),a.state+' · '+a.date+' · '+a.data.categories,B('Review',`appReview(${a.id})`))).join('')+'<h2>Accounts</h2>'+S.people.filter(z=>z.role!='admin'&&z.email.includes(search)).map(z=>row(esc(z.name),z.email+' · '+z.role+' · '+z.seller,[z.enabled?'Suspend':'Restore',...(z.role=='reviewer'?['Scope','Revoke']:z.seller=='Pending'?['Verified','Declined']:[])].map(c=>B(c,`person(${z.id},'${c}')`)).join(''))).join('')
}
function appReview(i){
 let a=S.applications.find(a=>a.id==i)
 modal('<h2>'+esc(a.name)+'</h2>'+esc(a.email+' · '+a.phone)+details(a.data)+(a.proof?'<a href="/proof/'+i+'/">Download evidence</a>':'')+(a.state=='Pending'?'<h3>Assign categories</h3>'+a.data.categories.split(',').map(k=>'<label class="line"><input type="checkbox" checked value="'+esc(k)+'">'+esc(k)+'</label>').join('')+input('reason','Reason for changes or rejection')+'<div class="row">'+['Approved','Changes','Rejected'].map((c,j)=>B(['Appoint reviewer','Request changes','Reject'][j],`decide(${i},'${c}')`,j?'soft':'primary')).join('')+'</div>':''))
}
function decide(i,cmd){if(confirm('Confirm decision?'))run('decision',{id:i,cmd,scope:[...pop.querySelectorAll(':checked')].map(e=>e.value),note:pop.querySelector('[name=reason]').value})}
function pending(){return S.items.filter(x=>['Pending','Escalated'].includes(x.state)&&(R=='admin'||M.scope.includes(x.kind)&&x.state=='Pending'&&x.author!=M.id&&(!x.agent||x.agent==M.id))).reverse()}
function queue(xs){return xs.map(x=>row(esc(x.title),x.state+' · '+x.created+' · '+x.data.District,x.agent||R=='admin'?go('Review','Review/'+x.id,'primary'):B('Claim',`run('review',{id:${x.id},cmd:'Claim'},'Review/${x.id}')`),pic(x))).join('')||blank('No reviews waiting')}
function staffHome(){
 let a=R=='admin',q=pending(),mine=q.filter(x=>x.agent==M.id),dec=S.events.filter(e=>e.kind=='Decision'&&e.user==M.id)
 return heading(a?'Platform overview':'Review overview')+stats(a?{'Users':S.people.length,'Active listings':S.items.filter(x=>x.active).length,'Reviews':q.length,'Open cases':S.events.filter(e=>e.kind=='Case'&&e.state=='Open').length}:{'Waiting':q.length,'Assigned to me':mine.length,'My decisions':dec.length})+(a?'<h2>Needs attention</h2>'+row('Reviewer applications',S.applications.filter(x=>x.state=='Pending').length+' pending',go('Review','People','soft'))+row('Seller verification',S.people.filter(x=>x.seller=='Pending').length+' pending',go('View','People','soft')):'')+'<h2>Oldest submissions</h2>'+queue(q.slice(0,4))+'<h2>Recent activity</h2>'+events(a?'Audit':'Decision',4)
}
function review(x){
 if(!x)return ''
 return heading('Review #'+x.id)+detail(x,true)+(Object.keys(x.previous||{}).length?'<h2>Changed since previous review · old values</h2>'+details(x.previous):'')+'<article><h2>Decision</h2><p>Check ownership, photographs, category, condition, availability and price. Select any fields requiring correction.</p><div class="row">'+Object.keys(x.data).concat(Object.keys(x.photos).map(k=>'Photo '+k)).map(k=>'<label class="line"><input type="checkbox" name="fix" value="'+esc(k)+'">'+esc(k)+'</label>').join('')+'</div>'+input('reason','Reason for correction, escalation or rejection')+'<div class="row">'+['Active','Changes','Rejected','Escalated'].map((c,i)=>B(['Approve','Request changes','Reject','Escalate'][i],`moderate('${c}')`,i?'soft':'primary')).join('')+'</div>'+(R=='admin'?sel('agent','Assign reviewer',S.people.filter(y=>y.scope.includes(x.kind)&&y.enabled&&y.id!=x.author).map(y=>y.id+' · '+y.name))+B('Assign',`moderate('Assign')`):'')+'</article>'
}
function moderate(cmd){if(confirm('Confirm '+cmd+'?'))run('review',{id,cmd,agent:parseInt($('[name=agent]')?.value)||null,fixes:[...document.querySelectorAll('[name=fix]:checked')].map(x=>x.value),note:$('[name=reason]').value},'Home')}
function events(k,n=100){return S.events.filter(e=>!k||e.kind==k).slice(0,n).map(e=>row(esc(e.text),e.name+' · '+e.date+' · '+e.state,e.kind=='Message'&&R=='customer'?B('Reply',`message(${e.item},${e.user==M.id?e.to:e.user})`):e.kind=='Case'&&R=='admin'&&e.state=='Open'?B('Resolve',`run('resolve',{id:${e.id},note:prompt('Resolution')||''})`):'')).join('')||blank('Nothing here yet')}
function body(){
 switch(page){
 case 'Browse':return catalog()
 case 'Detail':rememberItem(item(id));return detail(item(id))
 case 'Cart':setTimeout(cartTotal);return cart()
 case 'Saved':return heading('Saved',B('Compare cows','compare()'))+cards(S.items.filter(x=>M.saved.includes(x.id)))
 case 'Orders':return orderHistory()
 case 'Support':return heading('Help & support')+form("run('case',{note:this.issue.value})",input('issue','Describe your issue with the listing or order number'),'Open case')+events('Case')+B('Terms & privacy','terms()')
 case 'Messages':return heading('Messages',B('Refresh',"run('get')"))+events('Message')
 case 'Alerts':return heading('Notifications',B('Mark read',"run('read')"))+events()
 case 'Profile':return heading('Profile & address',go('Back to home','Home'))+'<article class="narrow">'+esc(M.email)+form("run('profile',{data:values(this)})",['name','phone','Village','District','State','address'].map(k=>input(k,k,M[k],'text',false)).join(''),'Save')+(R=='customer'?row('Seller verification',M.seller,!['Verified','Pending'].includes(M.seller)?B('Request verification',"run('profile',{cmd:'verify'})"):''):'')+B('Sign out & reset password',"run('logout',{},'Reset')")+'</article>'
 case 'Listings':return heading(R=='admin'?'Manage listings':'My listings',R=='admin'?'':create())+controls(['Active','Draft','Pending','Changes','Paused','Reserved','Rejected','Sold','Archived'])+(R=='admin'?queue(pending().filter(match)):'')+S.items.filter(x=>(R=='admin'?!['Pending','Escalated'].includes(x.state):me(x))&&match(x)).map(listingRow).join('')
 case 'Sales':return salesReport()
 case 'Application':return application()
 case 'People':return people()
 case 'Operations':return '<h2>Support cases</h2>'+events('Case')+orderHistory()
 case 'System':return salesReport()+'<h2>Audit log</h2>'+events('Audit')
 case 'Review':return review(item(id))
 case 'Assigned':case 'Queue':return heading(page=='Queue'?'Review queue':'My reviews')+controls(kinds)+queue(pending().filter(x=>match(x)&&(page=='Queue'||x.agent==M.id)))
 case 'History':return heading('Review history')+events('Decision')
 case 'Assist':return heading('Assist a seller')+form("args={seller:this.email.value,consent:true};nav('Editor/'+this.kind.value)",input('email','Seller account email','','email')+sel('kind','Category',M.scope)+check('consent','Seller has given permission'),'Start')+S.items.filter(x=>x.author==M.id&&['Draft','Changes'].includes(x.state)).map(x=>go(esc(x.title),'Editor/'+x.id)).join('')
 default:return R=='admin'||R=='reviewer'?staffHome():home()
 }}
function exportOrders(){let a=document.createElement('a');a.download='orders.csv';a.href=URL.createObjectURL(new Blob(['Order,Date,Amount,State\n'+S.deals.map(o=>[o.id,o.date,o.amount,o.state].join(',')).join('\n')]));a.click()}
async function start(){
 step=0;serial=Promise.resolve();app.innerHTML='<p class="empty">Opening draft…</p>'
 let old=item(id)
 if(!old&&!kinds.includes(id))return nav('Home')
 let data=old?.data||{Village:M.Village||'',State:M.State||'',District:M.District||'',stock:'1'}
 let res;try{res=await api('draft',{id:old?.id,kind:old?.kind||id,data,...args})}catch(e){nav('Home');toast(e.message);return}
 W=res.item;sch=res.schema; S.items=[W,...S.items.filter(x=>x.id!=W.id)]
 history.replaceState(null,'','#Editor/'+W.id)
 wizard();recoverPhotos()
}
function save(change=false){
 let ref=W,send={id:ref.id,data:{...ref.data}}
 if($('#sync'))$('#sync').textContent='Saving…'
 serial=serial.catch(()=>{}).then(async()=>{
 let t=await api('draft',send)
 if(ref!==W)return
 sch=t.schema;ref.title=t.item.title
 if(change)wizard()
 if($('#sync'))$('#sync').textContent='Saved ✓'
 }).catch(e=>{if($('#sync'))$('#sync').textContent='Save failed • retry';toast(e.message);throw e})
 return serial
}
function answer(i,v,multi=false){
 let f=sch[0][i],k=f.key
 if(multi){let a=(W.data[k]||'').split(',').filter(Boolean);v=(a.includes(v)?a.filter(x=>x!=v):a.concat(v)).join(',')}
 W.data[k]=v
 save(true)
}
function field(f,i){
 let {key:k,options:o,label:l,required:req}=f,v=W.data[k]||'',multi=o.startsWith('+'),locked=W.fixes.length&&!W.fixes.includes(k)&&v
 let label=esc(l)+(req?'':' <small>Optional</small>'),opts=o.replace(/^\+/,'').split('|').filter(Boolean)
 if(o=='geo')return '<fieldset '+(locked?'disabled':'')+'><legend>Approximate location <small>Optional</small></legend>'+ (v?B('Remove area point',"W.data.areaPoint='';save(true)"):B('Use current location','listingArea()'))+'</fieldset>'
 let cards=o.includes('|')
 return `<fieldset ${locked?'disabled':''}><legend>${label}</legend>`+(cards?(k=='breed'?'<input type="search" aria-label="Find breed" placeholder="Find breed" oninput="filterBreed(this)">':'')+'<div class="choices '+(k=='breed'?'breeds':'')+'">'+opts.map((opt,j)=>{
 let on=multi?v.split(',').includes(opt):v==opt
 return `<button type="button" aria-pressed="${on}" class="choice ${on?'on':''}" onclick="answer(${i},this.value,${multi})" value="${esc(opt)}">${esc(opt)}${on?' ✓':''}</button>`}).join('')+'</div>':(k=='yield'?'<div class="row">'+[2,4,6,8,10,12,15,20].map(n=>B(n+' L',`answer(${i},'${n}')`)).join('')+'</div>':'')+`<div class="line"><input aria-label="${esc(l)}" type="${['time','date'].includes(o)?o:'text'}" ${['integer','number','estimate','fee'].includes(o)?'inputmode="decimal"':''} value="${esc(v)}" oninput="W.data[sch[0][${i}].key]=this.value;save()" maxlength="${k=='ingredients'?400:150}">${k=='note'?B('Dictate','voice()'):''}${o=='estimate'?B('Unknown',`answer(${i},'Unknown')`):''}</div>`)+'</fieldset>'
}
function filterBreed(i){i.nextElementSibling.querySelectorAll('button').forEach(b=>b.hidden=!b.innerText.toLowerCase().includes(i.value.toLowerCase()))}
function photoBox(k){
 let src=W.photos[k];if(W.fixes.length&&!W.fixes.includes('Photo '+k))return src?'<article class="upload"><img src="'+src+'"><b>'+esc(k)+' ✓</b></article>':''
 return '<article class="upload">'+(src?`<img alt="${k}" src="${src}"><b>${k} ✓</b><div class="row">${B('Replace',`picker('${k}')`)+B('Remove',`upload('${k}')`,'flat')}</div>`:`<button onclick="picker('${k}')"><b>${k}</b>${guide(k)}<small>${({Front:'Face and front legs',Rear:'Back and hind legs',Left:'Full left side',Right:'Full right side',Label:'Readable package details'})[k]||'Full, clear view'}</small><strong>＋ Add photo</strong></button>`)+'</article>'
}
function picker(k){modal('<h2>'+k+'</h2>'+['Take photo','Choose from gallery'].map((l,i)=>`<label class="primary file">${l}<input type="file" accept="image/jpeg,image/png,image/webp" ${i?'':'capture="environment"'} onchange="if(this.files.length)upload('${k}',this.files[0])"></label>`).join(''))}
async function upload(slot,file){
 pop.close();if(!file&&!confirm('Remove photo?'))return
 await serial;$('#sync').textContent='Uploading…'
 const key=M.id+'/'+W.id+'/'+slot
 if(file)await recovery('put',key,{time:Date.now(),file}).catch(()=>{})
 try{let res=await api(file?'upload':'remove',{id:W.id,slot},file);W.photos=res.item.photos;await recovery('delete',key).catch(()=>{});wizard()}
 catch(e){$('#sync').textContent='Retry';modal('<p>'+esc(e.message)+'</p><button class="primary" id="retry">Retry</button>');$('#retry').onclick=()=>upload(slot,file)}
}
function wizard(){
 let k=W.kind,steps=[k=='Cows'?'Basics':k=='Dairy'?'Product':'Equipment',k=='Cows'?'Milk & health':k=='Dairy'?'Product details':'Condition & specs','Photos','Price & location','Review']
 let views=sch[1],count=views.filter(v=>W.photos[v]).length
 let center=step==2?`<p>${count} of ${views.length} required photos added</p><progress max="${views.length}" value="${count}"></progress><div class="photos">${views.map(photoBox).join('')}</div><details><summary>Additional photos</summary><div class="photos">${['Extra','Detail'].map(photoBox).join('')}</div></details>`:step==4?detail({...W,stock:W.data.stock||1},true)+check('agree','I confirm ownership and that the details and photographs are accurate.')+(W.data.note?'':''):sch[0].map((f,i)=>f.step==step?field(f,i):'').join('')
 app.innerHTML='<header>'+brand+'<div class="row"><small id="sync">Saved ✓</small>'+B('Save & exit','exitWizard()')+(W.state=='Draft'?B('•••','draftMenu()','flat'):'')+'</div></header><div class="editor"><nav><h2>List '+k.toLowerCase()+'</h2>'+steps.map((s,i)=>B((i<step?'✓ ':i+1+' ')+s,`move(${i})`,i==step?'current':'flat')).join('')+'</nav><section><small>Step '+(step+1)+' of 5</small><h1>'+steps[step]+'</h1>'+(W.note?'<p class="warning">'+esc(W.note)+'</p>':'')+center+'<div class="split foot">'+B('← Back',step?'move(step-1)':'exitWizard()','flat')+B(step==4?'Submit for review':'Continue →','move(step+1)','primary')+'</div></section></div>'
 translate(app);app.style.setProperty('--done',((step+1)*20)+'%')
}
function draftMenu(){modal(B('Delete draft',`if(confirm('Delete permanently?'))run('delete',{id:W.id},'Home')`,'danger'))}
async function exitWizard(){await save();await run('get',{},R=='reviewer'?'Assist':'Listings')}
async function move(to){
 await save()
 if(to>step){
 let bad=sch[0].find(f=>f.step<to&&f.required&&!String(W.data[f.key]||'').trim())
 if(bad){step=bad.step;wizard();document.querySelectorAll('fieldset')[sch[0].filter(f=>f.step==step).indexOf(bad)]?.scrollIntoView({block:'center'});return toast('Required • '+bad.label)}
 if(to>2&&sch[1].some(v=>!W.photos[v])){step=2;wizard();return toast('Complete all required photos')}
 }
 if(to==5)return run('submit',{id:W.id,data:W.data,agree:$('[name=agree]').checked},'Home')
 step=to;wizard();scrollTo(0,0)
}
api('get').then(route)
