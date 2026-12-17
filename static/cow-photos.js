(() => {
 const cards = [...document.querySelectorAll('.cow-photo-card')];
 const progress = document.querySelector('[data-photo-progress]');
 if (!progress || !cards.length) return;
 cards.forEach(card=>card.classList.add("photo-enhanced"));
 const refresh = () => {
  const count = cards.slice(0,4).filter(c => !c.querySelector('[data-preview]').hidden && !c.querySelector('input[type=checkbox]').checked).length;
  progress.textContent = count === 4 ? gettext('All 4 required photos added') : interpolate(gettext('%s of 4 required photos added'), [count]);
 };
 const hashes = new Map();
 cards[0].closest('form').addEventListener('submit', event => {
  if (event.submitter?.name !== 'submit') return;
  if (cards.slice(0,4).some(c => c.querySelector('[data-preview]').hidden || c.querySelector('input[type=checkbox]').checked)) {
   event.preventDefault(); progress.textContent = gettext('Add all four required photographs.'); progress.scrollIntoView({block:'center'});
  }
 });
 cards.forEach(card => {
  const removeButton=card.querySelector('[data-remove]');
  const input = card.querySelector('input[type=file]'), remove = card.querySelector('input[type=checkbox]'), preview = card.querySelector('[data-preview]'), done = card.querySelector('[data-complete]');
  card.querySelector('[data-remove]')?.addEventListener('click',()=>{remove.checked=true;remove.dispatchEvent(new Event('change',{bubbles:true}));preview.hidden=true;done.hidden=true;removeButton.hidden=true;refresh();});
  card.querySelectorAll('[data-gallery],[data-camera]').forEach(button => button.addEventListener('click', () => {
   if (button.hasAttribute('data-camera')) input.setAttribute('capture','environment'); else input.removeAttribute('capture');
   input.click();
  }));
  input.addEventListener('change', async () => {
   const file = input.files[0]; if (!file) return;
   input.setCustomValidity('');
   if (file.size > 4*1024*1024 || !['image/jpeg','image/png','image/webp'].includes(file.type)) {input.setCustomValidity('Choose a JPG, PNG or WebP photograph up to 4 MB.'); input.reportValidity(); return;}
   if (crypto.subtle) {
    const hash = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await file.arrayBuffer()))).join(',');
    if ([...hashes].some(([key,value])=>key!==input && value===hash)) {input.value='';input.setCustomValidity('Use a different photograph for each view.');input.reportValidity();return;}
    hashes.set(input,hash);
   }
   if (preview.dataset.objectUrl) URL.revokeObjectURL(preview.dataset.objectUrl);
   preview.src = preview.dataset.objectUrl = URL.createObjectURL(file); preview.hidden=false;done.hidden=false;removeButton.hidden=false;remove.checked=false;refresh();
  });
  remove.addEventListener('change',()=>{if(remove.checked){input.value='';input.setCustomValidity('');hashes.delete(input);}done.hidden=remove.checked || preview.hidden;refresh();});
 });
 refresh();
})();
