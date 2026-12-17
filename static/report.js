let period={from:'',through:'',category:'All'}
function metrics(){
 const rows=S.deals.filter(o=>(R=='admin'||o.seller==M.id)&&(!period.from||period.from<=o.date)&&(!period.through||o.date<=period.through)&&(period.category=='All'||item(o.item)?.kind==period.category))
 return rows
}
function salesReport(){
 const rows=metrics(),done=rows.filter(o=>o.state=='Completed')
 const amount=xs=>xs.reduce((a,o)=>a+Math.round(+o.amount*100),0)/100
 const bars=kinds.map(k=>[k,amount(done.filter(o=>item(o.item)?.kind==k))])
 const max=Math.max(...bars.map(r=>r[1]),1)
 return heading(R=='admin'?'Marketplace reports':'Sales',B('Export CSV','reportCSV()'))+
 '<p>By last order update. Totals include completed transactions and delivery fees. Payment is settled directly.</p>'+
 form("period=values(this);render()",'<div class="period">'+input('from','From',period.from,'date',false)+input('through','Through',period.through,'date',false)+sel('category','Category',['All',...kinds],period.category)+'</div>','Apply filters')+
 stats({'Completed sales':fmt(amount(done)),'Completed':done.length,'Cancelled':rows.filter(o=>o.state=='Cancelled').length,'Open':rows.filter(o=>!['Completed','Cancelled'].includes(o.state)).length})+
 '<article><h3>Completed sales by category</h3>'+bars.map(([k,v])=>'<div class="split"><span>'+k+'</span><b>'+fmt(v)+'</b></div><progress max="'+max+'" value="'+v+'"></progress>').join('')+'</article><h2>Order history</h2>'+(rows.map(o=>row('#'+o.id+' · '+esc(o.data.title),o.date+' · '+o.state,fmt(o.amount))).join('')||blank('No orders in this period.'))
}
function reportCSV(){
 let a=document.createElement('a')
 a.download='Pashudhan-orders-'+S.today+'.csv'
 a.href=URL.createObjectURL(new Blob(['Order,Updated,Category,Units,Amount INR,Status\r\n'+metrics().map(o=>[o.id,o.date,item(o.item)?.kind||'',o.quantity,o.amount,o.state].join(',')).join('\r\n')],{type:'text/csv'}))
 a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
