(() => {
 const root=document.querySelector('[data-wizard]'); if(!root)return;
 const form=root.querySelector('[data-listing-form]');
 const value=n=>form.elements.namedItem(n)?.value??'';
 function label(n){const f=form.elements.namedItem(n);if(!f)return '';if(f.tagName==='SELECT')return f.value?f.selectedOptions[0]?.textContent.trim()||'':'';if(f instanceof RadioNodeList){const selected=[...f].find(x=>x.checked);return selected?.closest('label')?.textContent.trim()||'';}return f.value||'';}
 const text=(q,t)=>{const node=root.querySelector(q);if(node)node.textContent=t;};
 let objectURL,original=root.querySelector('[data-studio-image]').getAttribute('src');
 function update(){
  const title=[label('breed'),label('animal')].filter(Boolean).join(' ')||label('product_code')||label('equipment_code')||root.querySelector('.studio-preview-body small').textContent;
  text('[data-studio-title]',title);text('[data-studio-price]',value('price')?'₹'+Number(value('price')).toLocaleString('en-IN'):'—');
  text('[data-studio-detail]',[label('age_range'),value('milk_yield')?value('milk_yield')+' L/day':'',label('condition'),value('net_quantity')&&value('unit')&&value('product_code')?value('net_quantity')+' '+value('unit'):''].filter(Boolean).join(' · '));
  text('[data-studio-location]',['locality','district','state'].map(label).filter(Boolean).join(', '));
  text('[data-studio-completion]',(form.elements.step.value||'1')+' / 4'); const progress=root.querySelector('[data-studio-progress-bar]'); if(progress)progress.dataset.step=String(Math.max(1,Math.min(4,Number(form.elements.step.value)||1))); 
  const file=['photo_LEFT','photo_RIGHT','photo_FRONT','photo_REAR','photos'].map(n=>form.elements.namedItem(n)?.files?.[0]).find(Boolean);const image=root.querySelector('[data-studio-image]'),placeholder=root.querySelector('[data-studio-placeholder]');
  if(file&&file.type.startsWith('image/')){if(objectURL)URL.revokeObjectURL(objectURL);objectURL=URL.createObjectURL(file);image.src=objectURL;image.hidden=false;placeholder.hidden=true;}else{if(objectURL){URL.revokeObjectURL(objectURL);objectURL=null;}if(original){image.src=original;image.hidden=false;placeholder.hidden=true;}else{image.removeAttribute('src');image.hidden=true;placeholder.hidden=false;}}
 }
 form.addEventListener('input',update);form.addEventListener('change',update);root.addEventListener('studio:step',update);update();
})();
/* Save text and coordinates without re-uploading the same photographs. Explicit Save Draft persists photos. */
(() => {
 const root=document.querySelector('[data-wizard]');if(!root)return;
 const form=root.querySelector('[data-listing-form]'),status=root.querySelector('[data-draft-status]');
 const t=s=>typeof gettext==='function'?gettext(s):s;
 let version=root.dataset.version,timer,pending=null,changed=0,saved=0,blocked=false,submitting=false,queuedSubmit=null;
 const hasPhotos=()=>[...form.querySelectorAll('input[type=file]')].some(el=>el.files.length)||[...form.querySelectorAll('input[name^=remove_]')].some(el=>el.checked)||[...form.querySelectorAll('select[name^=assign_]')].some(el=>el.value);
 const statusText=()=>hasPhotos()?t('Details saved · Save Draft to keep photo changes'):t('Draft saved');
 function schedule(){if(submitting||blocked)return;changed++;clearTimeout(timer);status.textContent=t('Unsaved changes');timer=setTimeout(save,1200);}
 async function save(){if(blocked||submitting||pending||changed===saved)return;const generation=changed;const body=new URLSearchParams();for(const [key,val] of new FormData(form))if(typeof val==='string')body.append(key,val);body.set('autosave','1');body.set('version',version);status.textContent=t('Saving details…');const request=fetch(root.dataset.autosaveUrl,{method:'POST',body,credentials:'same-origin',headers:{'Accept':'application/json'}});pending=request;try{const response=await request;if(response.status===409){blocked=true;status.textContent=t('Draft changed elsewhere · Reload or save to overwrite');return;}if(!response.ok)throw Error();const data=await response.json();if(!data.version)throw Error();version=data.version;saved=generation;status.textContent=changed===saved?statusText():t('Unsaved changes');}catch{status.textContent=t('Could not autosave · Use Save Draft');}finally{pending=null;if(queuedSubmit){const button=queuedSubmit;queuedSubmit=null;form.requestSubmit(button===true?undefined:button);return;}if(changed>generation&&!submitting&&!blocked){clearTimeout(timer);timer=setTimeout(save,500);}}}
 form.addEventListener('input',event=>{if(!event.target.matches('[data-breed-filter],[data-map-query],[data-input-latitude],[data-input-longitude]'))schedule();});form.addEventListener('change',event=>{if(!event.target.matches('[data-breed-filter],[data-map-query],[data-input-latitude],[data-input-longitude]'))schedule();});root.addEventListener('studio:step',schedule);
 // Prevent the explicit submit from racing an in-flight autosave. No files are uploaded twice.
 form.addEventListener('submit',event=>{clearTimeout(timer);submitting=true;if(pending){event.preventDefault();queuedSubmit=event.submitter||true;}},true);
 window.addEventListener('online',()=>{if(changed!==saved)schedule();});
})();

(() => {const search=document.querySelector('[data-breed-filter]'),select=document.querySelector('select[name="breed"]');if(!search||!select)return;search.addEventListener('input',()=>{const term=search.value.trim().toLocaleLowerCase();for(const option of select.options){option.hidden=!!term&&!!option.value&&!option.selected&&!option.textContent.toLocaleLowerCase().includes(term);} });})();
