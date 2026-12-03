// The live screens need only HTML escaping from the demo utility interface.
window.ALOHA={read:()=>({sites:[]}),esc:v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))};
