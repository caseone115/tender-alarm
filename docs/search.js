
const q=document.getElementById('q'),list=document.getElementById('list');
if(q&&list){const items=[...list.querySelectorAll('li')];
q.addEventListener('input',()=>{const v=q.value.toLowerCase().trim();
for(const it of items){it.style.display=(!v||it.textContent.toLowerCase().includes(v))?'':'none';}});}
