function orderHistory(){
 const list=S.deals.filter(o=>R=='admin'||(mode=='Buyer'?o.buyer:o.seller)==M.id)
 const categories=['All','Products','Cow requests']
 const shown=list.filter(o=>{
  const cow=item(o.item)?.kind=='Cows'
  return (!tab||tab=='All'||(tab=='Cow requests'?cow:!cow))&&match(o)
 })
 const tabs=categories.map(t=>B(t,`tab='${t}';status=search='';render()`,(tab||'All')==t?'current':'flat')).join('')
 return heading('Orders',B('Refresh',"run('get')"))+'<div class="row">'+tabs+'</div>'+controls(['Ordered','Offer','Visit','Scheduled','Counter','Regular','Accepted','Ready','Completed','Cancelled'])+(shown.map(orderRow).join('')||blank('No orders in this view.'))
}
function orderRow(o){
 const x=item(o.item),buyer=o.buyer==M.id,allowed=R!='admin'&&(o.turn=='buyer'?o.buyer:o.seller)==M.id
 const next={Ordered:['Accept'],Visit:['Schedule'],Scheduled:o.turn=='buyer'?['Offer','Schedule']:['Schedule'],Counter:['Accept','Counter'],Offer:x?.data.negotiable=='Yes'?['Accept','Counter']:['Accept'],Accepted:['Ready'],Regular:['Accept'],Ready:['Complete']}
 let buttons=B('Details',`orderInfo(${o.id})`,'flat')
 if(o.state=='Completed'&&!o.data.rating&&buyer)buttons+=B('Rate',`rate(${o.id})`)
 if(allowed)buttons+=(next[o.state]||[]).map(c=>B(({Offer:'Offer asking price',Ready:'Mark ready',Complete:'Confirm receipt'})[c]||c,`deal(${o.id},'${c}')`,'soft')).join('')
 if(R!='admin'&&!['Completed','Cancelled','Ready'].includes(o.state))buttons+=B('Cancel',`deal(${o.id},'Cancel')`,'flat')
 return row(esc(o.data.title)+' · '+fmt(o.amount),['#'+o.id,o.state,o.data.when,o.date,o.data.rating?o.data.rating+' stars':''].filter(Boolean).join(' · '),buttons,x&&pic(x))
}
function orderInfo(i){
 const o=S.deals.find(d=>d.id==i)
 let text=({Ordered:'Waiting for seller confirmation. Unconfirmed orders close after 24 hours or earlier if the batch expires.',Ready:'Confirm only once you have received the goods.',Accepted:'Seller prepares the handover.',Cancelled:o.data.reason||'Order cancelled.',Completed:'Handover confirmed.'})[o.state]||('Waiting for the '+o.turn+'.')
 modal('<small>Order #'+o.id+'</small><h2>'+esc(o.data.title)+'</h2><p>'+esc(text)+'</p>'+details({Status:o.state,Placed:o.placed,Buyer:o.customer,Seller:o.vendor,Units:o.quantity,Collection:o.data.method,Address:o.data.address,Schedule:o.data.when,Batch:o.data.batch,Delivery:o.data.fee&&fmt(o.data.fee),Total:fmt(o.amount)})+'<p>Payment is settled directly with the seller.</p><div class="row">'+(item(o.item)?go('View listing','Detail/'+o.item):'')+(R=='customer'?go('Help & support','Support'):'')+'</div>')
}
function deal(i,cmd){
 const o=S.deals.find(x=>x.id==i)
 let content=cmd=='Schedule'?input('when','Visit date and time','','datetime-local'):cmd=='Counter'?input('amount','Counter offer (₹)'):cmd=='Complete'?check('receipt','I received the goods and confirmed the handover.'):cmd=='Cancel'?'<p>This closes the transaction and releases any reserved stock.</p>':''
 modal('<small>Order #'+i+'</small><h2>'+esc(o.data.title)+'</h2><p>'+fmt(o.amount)+'</p>'+form(`run('deal',{id:${i},cmd:'${cmd}',...values(this)})`,content,cmd=='Cancel'?'Confirm cancellation':cmd))
}
