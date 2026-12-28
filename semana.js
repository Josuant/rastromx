// Compartir la semana: el menú del teléfono o, en computadora, copiar el enlace
(function(){
  var b=document.getElementById('comparte'), dice=document.getElementById('dice'), u=document.querySelector('link[rel=canonical]').href+'?de=enlace-compartido';
  if(!b)return;
  var cel=navigator.share&&matchMedia('(pointer:coarse)').matches; if(!cel)b.textContent='Copiar enlace';
  b.onclick=function(){
    if(window.medir)medir.accion('comparte-semana');
    if(cel){ navigator.share({title:document.title,url:u}).catch(function(){}); return; }
    navigator.clipboard.writeText(u).then(function(){ b.textContent=dice.textContent='Enlace copiado'; setTimeout(function(){ b.textContent='Copiar enlace'; },2500); },function(){ prompt('Copia el enlace:',u); });
  };
})();
