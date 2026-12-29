/* Lo que cada quien sigue y guarda. Lo usan index.html y mi-rastro.html; cuenta.js lo lleva a la cuenta.
   CONFIG es la del proyecto de Firebase. No es secreta: lo que protege los datos son las reglas (cuentas/firestore.rules).
   Con ENCENDIDAS en false no hay cuentas ni Google Analytics: se sigue en el navegador, como siempre, y no se ofrecen Guardar ni Mi Rastro.
   Para probarlas antes, en un solo navegador: mi-rastro.html?probar=si (y ?probar=no para dejarlo como estaba).
   Encendidas, seguir, guardar, Mi Rastro y bajar CSV piden cuenta. Lo que alguien ya seguía se queda y pasa a su cuenta al entrar.
   Seguido: t tipo, k clave, n nombre, d día de la última visita, h avisos que había entonces; p y a, lo mismo de la visita anterior.
   Guardada: k clave de la iniciativa, t título, s estatus al guardarla, d día, n nota, c carpeta. */
var Rastro=(function(){
  var ENCENDIDAS=true, CONFIG={apiKey:'AIzaSyA4TuZEZPQTneATf12mtRWBwUMyrQYBMFo',authDomain:'rastromx.firebaseapp.com',projectId:'rastromx',
    messagingSenderId:'489803060681',appId:'1:489803060681:web:77c14469fa24145a984418'}, MEDICION='G-4NYLZD5M4T', ENVIO='https://rastromx-envio.rastromx.workers.dev/';   // ENVIO: dirección de cuentas/envio; vacía, solo se entra con Google
  var PEND='rastromx-pendiente', PROBAR='rastromx-probar', PRUEBA=false, probando=false;
  try{ PRUEBA=/^(localhost|127\.0\.0\.1)$/.test(location.hostname)&&localStorage.getItem('rastromx-simulador')==='1'; if(PRUEBA)ENVIO=localStorage.getItem('rastromx-envio')||''; }catch(e){}
  try{ var pr=/[?&]probar=(si|no)\b/.exec(location.search); if(pr)pr[1]==='si'?localStorage.setItem(PROBAR,'1'):localStorage.removeItem(PROBAR); probando=localStorage.getItem(PROBAR)==='1'; }catch(e){}
  var HAY=ENCENDIDAS||probando||PRUEBA;
  var SIGO='rastromx-sigo', GUARDO='rastromx-guardadas', CUENTA='rastromx-cuenta', INICIAL='rastromx-inicial', PORSEGUIR='rastromx-porseguir', PORCORREO='rastromx-porcorreo', TIPOS={ley:1,tema:1,diputado:1}, TOPE={sigo:100,guardo:300}, espera;
  function lee(k,bien){ try{ var l=JSON.parse(localStorage.getItem(k)); return Array.isArray(l)?l.filter(bien):[]; }catch(e){ return []; } }
  function escribe(k,v){ try{ localStorage.setItem(k,JSON.stringify(v)); return true; }catch(e){ return false; } }
  function esSigo(x){ return !!x&&TIPOS[x.t]===1&&/^[\w-]{1,80}$/.test(x.k)&&typeof x.n==='string'; }
  function esGuardada(x){ return !!x&&typeof x.k==='string'&&/^[\w\/-]{3,40}$/.test(x.k)&&typeof x.t==='string'; }
  function sigo(){ return lee(SIGO,esSigo); }
  function guardadas(){ return lee(GUARDO,esGuardada); }
  function hoy(){ var d=new Date(), z=function(n){ return (n<10?'0':'')+n; }; return d.getFullYear()+'-'+z(d.getMonth()+1)+'-'+z(d.getDate()); }
  function dentro(){ try{ return HAY&&localStorage.getItem(CUENTA)==='1'; }catch(e){ return false; } }
  function inicial(){ try{ return dentro()&&localStorage.getItem(INICIAL)||''; }catch(e){ return ''; } }   // la letra del botón de arriba
  function puede(){ return !HAY||dentro(); }
  // Lo que alguien quiso seguir, guardar o bajar ({csv: página}) sin cuenta: se hace en cuanto entra, si es el mismo día
  function pendiente(x){ return escribe(PEND,{x:x,d:hoy()}); }
  function quiso(){ try{ var p=JSON.parse(localStorage.getItem(PEND)); return p&&p.d===hoy()&&p.x||null; }catch(e){ return null; } }
  function pideCSV(){ if(puede())return true; pendiente({csv:location.href}); location.href='mi-rastro.html'; return false; }
  function cumple(){
    var x=quiso(), l=sigo(); try{ localStorage.removeItem(PEND); }catch(e){}
    if(!x)return null;
    if(x.csv){ try{ var u=new URL(x.csv); if(u.origin===location.origin)return {csv:1,u:u.pathname+u.search+u.hash}; }catch(e){} return null; }
    if(esSigo(x)){ if(!l.some(function(y){ return y.t===x.t&&y.k===x.k; })){ if(l.length>=TOPE.sigo)return null; l.push({t:x.t,k:x.k,n:x.n,d:hoy()}); if(!escribe(SIGO,l))return null; } return {que:'sigues',n:x.n,u:'./?'+x.t+'='+encodeURIComponent(x.k)}; }
    if(esGuardada(x)&&(guardada(x.k)||cambiaGuardada(x,true)))return {que:'guardaste',n:x.t,u:'./?ficha='+encodeURIComponent(x.k)};
    return null;
  }
  // Con sesión abierta, un cambio se manda a la cuenta poco después
  // sigue: es algo nuevo que seguir, y eso activa el resumen por correo (cuenta.js), salvo a quien ya decidió
  function avisa(sigue){
    if(!dentro())return; clearTimeout(espera); if(sigue)try{ localStorage.setItem(PORSEGUIR,'1'); }catch(e){}
    espera=setTimeout(function(){ manda().catch(function(){}); },1200);
  }
  function manda(correo){ clearTimeout(espera); return import('./cuenta.js').then(function(c){ return c.sincroniza(correo); }); }
  // Lo último que se supo de la cuenta: true, false o null
  function porCorreo(){ try{ var v=localStorage.getItem(PORCORREO); return v===null?null:v==='1'; }catch(e){ return null; } }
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
  if(HAY&&window===window.top)import('./analitica.js').then(function(m){ m.arranca(MEDICION); }).catch(function(){});
  return {CONFIG:CONFIG,ENVIO:ENVIO,CORREO:!!ENVIO||PRUEBA,PRUEBA:PRUEBA,HAY:HAY,dentro:dentro,puede:puede,pendiente:pendiente,quiso:quiso,pideCSV:pideCSV,cumple:cumple,SIGO:SIGO,GUARDO:GUARDO,CUENTA:CUENTA,INICIAL:INICIAL,inicial:inicial,TOPE:TOPE,sigo:sigo,guardadas:guardadas,escribe:escribe,esSigo:esSigo,esGuardada:esGuardada,hoy:hoy,avisa:avisa,manda:manda,PORSEGUIR:PORSEGUIR,PORCORREO:PORCORREO,porCorreo:porCorreo,guardada:guardada,cambiaGuardada:cambiaGuardada,anota:anota,visita:visita,avisosDe:avisosDe,une:une};
})();
