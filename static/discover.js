// The buyer's coordinates remain in memory. Listings contain only rounded area centres.
let near=null, resultPage=1
const filtersByType={
 Cows:['breed','age','milk','yield','pregnant','calf'],
 Dairy:['product','unit','pack','session','supply'],
 Equipment:['product','brand','condition','working','HP','year','visit']
}
const labels={kind:'Category',District:'District',State:'State',min:'Minimum price',max:'Maximum price',yield:'Minimum litres per day',milk:'Milk status',pregnant:'Pregnant',calf:'Calf included',product:'Product',breed:'Breed',age:'Age',unit:'Unit',pack:'Packaging',session:'Session',supply:'Supply',brand:'Brand',condition:'Condition',working:'Working status',HP:'HP',year:'Year',visit:'Inspection',delivery:'Collection',order:'Sort',q:'Search',radius:'Radius (km)'}
function restoreFilters(){
 const params=new URLSearchParams(location.hash.split('?')[1]||'')
 filter={}
 for(const [key,val] of params)if(Object.prototype.hasOwnProperty.call(labels,key)&&val&&val.length<150)filter[key]=val
 if(!near){delete filter.radius;if(filter.order=='Nearest')delete filter.order}
 resultPage=Math.max(1,parseInt(params.get('page'))||1)
}
function applySearch(data,n=1){
 const q=new URLSearchParams()
 for(const [k,v] of Object.entries(data))if(v&&v!='All'&&v!='Newest'&&Object.hasOwnProperty.call(labels,k))q.set(k,v)
 if(n>1)q.set('page',n)
 nav('Browse'+(q.toString()?'?'+q:''))
}
function browse(k){
 const {q,District,State,min,max,order,radius}=filter
 applySearch({q,District,State,min,max,order,radius,kind:k})
}
function locationRequest(done){
 if(!navigator.geolocation)return toast('Location unavailable. Select a district instead.')
 navigator.geolocation.getCurrentPosition(pos=>done([pos.coords.latitude,pos.coords.longitude]),()=>toast('Location unavailable. Select a district instead.'),{timeout:10000,maximumAge:120000})
}
function useNearby(){locationRequest(v=>{near=v;applySearch({...filter,order:'Nearest'})})}
function listingArea(){
 if(!confirm('Use your current area? An approximate map point rounded to 0.05° will be public.'))return
 locationRequest(v=>{W.data.areaPoint=v.map(n=>(Math.round(n*20)/20).toFixed(2)).join(',');save(true)})
}
function km(x){
 if(!near||!x.data.areaPoint)return Infinity
 const [a,b]=x.data.areaPoint.split(',').map(Number), rad=Math.PI/180
 const h=Math.sin((near[0]-a)*rad/2)**2+Math.cos(a*rad)*Math.cos(near[0]*rad)*Math.sin((near[1]-b)*rad/2)**2
 return Math.round(12742*Math.asin(Math.sqrt(Math.min(1,h))))
}
function searchMatches(f){
 let xs=S.items.filter(x=>x.active&&Object.entries(f).every(([k,v])=>{
 if(!v||v=='All'||k=='order')return true
 if(k=='kind')return x.kind===v
 if(k=='radius')return km(x)<=+v
 if(k=='min')return +x.price>=+v
 if(k=='max')return +x.price<=+v
 if(k=='yield')return +x.data.yield>=+v
 if(k=='q'){
 const text=[x.title,x.kind,...Object.values(x.data)].join(' ').toLowerCase()
 return v.toLowerCase().trim().split(/\s+/).every(w=>text.includes(w))
 }
 return x.data[k]===v||k=='delivery'&&x.data.delivery=='Both'&&['Delivery','Pickup'].includes(v)
 }))
 if(f.order=='Nearest')xs.sort((a,b)=>km(a)-km(b))
 if(f.order?.includes('price'))xs.sort((a,b)=>(a.price-b.price)*(f.order=='Lowest price'?1:-1))
 return xs
}
function filters(f=filter){
 const pool=S.items.filter(x=>x.active&&(!f.kind||f.kind=='All'||x.kind==f.kind))
 let fields=['State','District','min','max',...(filtersByType[f.kind]||[]),'delivery',...(near?['radius']:[])]
 let h=sel('kind','Category',['All',...kinds],f.kind)+sel('order','Sort',['Newest','Lowest price','Highest price',...(near?['Nearest']:[])],f.order)
 for(const k of fields){
 if(['min','max','yield','radius'].includes(k)){h+=input(k,labels[k],f[k],'number',false);continue}
 const choices=[...new Set(pool.map(x=>x.data[k]).filter(Boolean))].sort()
 if(choices.length)h+=sel(k,labels[k],['All',...choices],f[k])
 }
 modal('<h2>Filters</h2>'+form('applySearch(values(this))','<input type="hidden" name="q" value="'+esc(f.q)+'"><div class="facets">'+h+'</div>'+B('Clear all','applySearch({})','flat'),'Show results'))
 let el=pop.querySelector('form')
 el.oninput=()=>{el.querySelector('button.primary').textContent='Show results ('+searchMatches(values(el)).length+')'}
 el.elements.kind.onchange=()=>{let {kind,q,order,min,max}=values(el);pop.close();filters({kind,q,order,min,max})}
 el.oninput()
}
function catalog(){
 const xs=searchMatches(filter),n=Math.max(1,Math.ceil(xs.length/12))
 resultPage=Math.min(n,resultPage)
 const chips=Object.entries(filter).filter(([k,v])=>v&&k!='kind').map(([k,v])=>B(esc(labels[k]+' · '+v)+' ×',`applySearch({...filter,${k}:''})`,'chip')).join('')
 return heading('Marketplace','<div class="row">'+B(near?'Clear location':'Near me',near?"near=null;applySearch({...filter,radius:'',order:''})":"useNearby()")+B('Filters','filters()','primary')+'</div>')+findBar()+'<div class="row tabs">'+['All',...kinds].map(k=>B(k,`browse('${k}')`,(filter.kind||'All')==k?'current':'flat')).join('')+'</div><div class="row">'+chips+(chips?B('Clear all','applySearch({})','flat'):'')+'</div>'+(near?'<p>Approximate distances only. Sellers without a map point appear last or are excluded by a radius.</p>':'')+'<h2>'+xs.length+(xs.length===1?' result':' results')+'</h2>'+cards(xs.slice((resultPage-1)*12,resultPage*12))+(n>1?'<div class="split">'+(resultPage>1?B('Previous','applySearch(filter,resultPage-1)'):'')+resultPage+' / '+n+(resultPage<n?B('Next','applySearch(filter,resultPage+1)'):'')+'</div>':'')
}
function recentViews(){
 let a=JSON.parse(sessionStorage.getItem('recent'+M.id)||'[]').map(item).filter(x=>x?.active&&!me(x))
 return a.length?'<h2>Recently viewed</h2>'+cards(a.slice(0,3)):''
}
function rememberItem(x){
 if(!x?.active||me(x)||R!='customer')return
 let key='recent'+M.id
 sessionStorage.setItem(key,JSON.stringify([...new Set([x.id,...JSON.parse(sessionStorage.getItem(key)||'[]')])].slice(0,6)))
}
