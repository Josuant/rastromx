/* Lo que cada quien sigue y guarda. Vive en su navegador; con cuenta, cuenta.js lo lleva a sus otros aparatos.
   Lo usan index.html y mi-rastro.html.
   Seguido: t tipo, k clave, n nombre, d día de la última visita, h avisos que había entonces; p y a, lo mismo de la visita anterior.
   Guardada: k clave de la iniciativa, t título, s estatus al guardarla, d día, n nota, c carpeta. */
var Rastro=(function(){
  var SIGO='rastromx-sigo', GUARDO='rastromx-guardadas', CUENTA='rastromx-cuenta', TIPOS={ley:1,tema:1,diputado:1}, TOPE={sigo:100,guardo:300}, espera;
  function lee(k,bien){ try{ var l=JSON.parse(localStorage.getItem(k)); return Array.isArray(l)?l.filter(bien):[]; }catch(e){ return []; } }
  function escribe(k,v){ try{ localStorage.setItem(k,JSON.stringify(v)); return true; }catch(e){ return false; } }
  function esSigo(x){ return !!x&&TIPOS[x.t]===1&&/^[\w-]{1,80}$/.test(x.k)&&typeof x.n==='string'; }
  function esGuardada(x){ return !!x&&typeof x.k==='string'&&/^[\w\/-]{3,40}$/.test(x.k)&&typeof x.t==='string'; }
  function sigo(){ return lee(SIGO,esSigo); }
  function guardadas(){ return lee(GUARDO,esGuardada); }
  function hoy(){ var d=new Date(), z=function(n){ return (n<10?'0':'')+n; }; return d.getFullYear()+'-'+z(d.getMonth()+1)+'-'+z(d.getDate()); }
  // Con sesión abierta, un cambio se manda a la cuenta poco después
  function avisa(){
    var hay; try{ hay=localStorage.getItem(CUENTA); }catch(e){}
    if(!hay)return; clearTimeout(espera);
    espera=setTimeout(function(){ import('./cuenta.js').then(function(c){ return c.sincroniza(); }).catch(function(){}); },1200);
  }
  function guardada(k){ return guardadas().some(function(x){ return x.k===k; }); }
  function cambiaGuardada(x,si){
    var l=guardadas().filter(function(y){ return y.k!==x.k; });
    if(si){ if(l.length>=TOPE.guardo)return false; l.unshift({k:x.k,t:String(x.t).slice(0,300),s:x.s||'Pendiente',d:hoy(),n:'',c:''}); }
    var ok=escribe(GUARDO,l); if(ok)avisa(); return ok;
  }
  function anota(k,cambio){
    var l=guardadas(); l.forEach(function(x){ if(x.k===k)for(var c in cambio)x[c]=cambio[c]; });
    var ok=escribe(GUARDO,l); if(ok)avisa(); return ok;
  }
  // Pasa a la visita de hoy y dice qué avisos no estaban en la anterior, que es la de otro día
  function visita(x,l,dia){
    if(x.d!==dia){ x.p=x.d; x.a=x.h; x.d=dia; }
    x.h=l.map(function(i){ return i.id; });
    return !x.p?[]:l.filter(function(i){ return x.a?x.a.indexOf(i.id)<0:i.f>x.p; });
  }
  function avisosDe(s){
    var x=new DOMParser().parseFromString(s,'text/xml'); if(x.querySelector('parsererror'))throw 0;
    return [].map.call(x.querySelectorAll('item'),function(i){ var g=function(n){ return (i.querySelector(n)||{}).textContent||''; };
      return {id:g('guid'),t:g('title'),u:g('link'),d:g('description'),f:new Date(g('pubDate')).toISOString().slice(0,10)}; });
  }
  /* Une lo de este aparato con lo de la cuenta. base es cómo quedaron la última vez que se igualaron:
     así se distingue lo que se quitó aquí de lo que se agregó en otro lado. Si ambos cambiaron lo mismo, gana lo no borrado y, si no, este aparato. */
  function une(base,aqui,alla){
    var r={}, ids={}; [aqui,alla].forEach(function(m){ for(var i in m)ids[i]=1; });
    for(var i in ids){ var b=base[i], a=aqui[i], c=alla[i], v=a===c?a:a===b?c:c===b?a:a===undefined?c:a; if(v!==undefined)r[i]=v; }
    return r;
  }
  return {SIGO:SIGO,GUARDO:GUARDO,CUENTA:CUENTA,TOPE:TOPE,sigo:sigo,guardadas:guardadas,escribe:escribe,esSigo:esSigo,esGuardada:esGuardada,hoy:hoy,avisa:avisa,guardada:guardada,cambiaGuardada:cambiaGuardada,anota:anota,visita:visita,avisosDe:avisosDe,une:une};
})();
