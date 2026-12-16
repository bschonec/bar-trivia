(() => {
 const form = document.getElementById('response-form');
 if (!form) return;
 let dragging = null;
 function post(action, fields) {
   const f=document.createElement('form'); f.method='post'; f.action=action;
   for(const [name,value] of Object.entries(fields)) {const i=document.createElement('input');i.type='hidden';i.name=name;i.value=value;f.append(i);}
   document.body.append(f);f.requestSubmit();
 }
 const remove=id=>post(form.action.replace(/submit-answer$/, 'remove-response'),{response_id:id});
 for(const chip of form.querySelectorAll('.team-chip[draggable="true"], .assigned-chip')) {
   chip.addEventListener('dragstart',e=>{dragging={team_id:chip.dataset.team,response_id:chip.dataset.response||''};e.dataTransfer.setData('text/plain',JSON.stringify(dragging));e.dataTransfer.effectAllowed=dragging.response_id?'move':'copy';});
   chip.addEventListener('dragend',()=>{dragging=null;});
 }
 for(const target of form.querySelectorAll('.drop-answer, #return-teams')) {
   const pool=target.id==='return-teams';
   target.addEventListener('dragover',e=>{if(dragging&&(!pool||dragging.response_id)){e.preventDefault();e.dataTransfer.dropEffect=dragging.response_id?'move':'copy';target.classList.add('drop-hover');}});
   target.addEventListener('dragleave',()=>target.classList.remove('drop-hover'));
   target.addEventListener('drop',e=>{e.preventDefault();target.classList.remove('drop-hover');if(!dragging)return;const d=dragging;dragging=null;if(pool){if(d.response_id)remove(d.response_id);}else post(form.action,{...d,answer_id:target.dataset.answer});});
 }
 for(const b of document.querySelectorAll('.remove-response')) b.addEventListener('click',()=>remove(b.dataset.response));
})();
