/* Cuenta visitas sin cookies y sin identificar a nadie. Qué se manda y qué no: metodologia.html#privacidad
   CUENTA es el nombre de la cuenta en goatcounter.com. Vacía, no se manda nada. */
(function(){
  var CUENTA='rastromx', SITIO='rastromx.com', NO='rastromx-no-contar', MINIMO=5000, ya={};
  function guardado(){ try{ return localStorage.getItem(NO)==='1'; }catch(e){ return false; } }
  // También se respeta a quien pide en su navegador que no lo rastreen
  function apagado(){ return !CUENTA||location.hostname!==SITIO||window!==window.top||navigator.webdriver||navigator.globalPrivacyControl||navigator.doNotTrack==='1'||guardado(); }
  // De dónde llega: ?de=instagram en un enlace propio, o solo el sitio anterior, sin su página
  function origen(){
    var de=/[?&]de=([a-z0-9-]{1,30})(?:&|$)/.exec(entrada); if(de)return de[1];
    try{ var u=new URL(document.referrer); return u.hostname!==SITIO?u.protocol+'//'+u.hostname:/^\/([ivdelm]|exhortos)\//.test(u.pathname)?'enlace-compartido':''; }catch(e){ return ''; }
  }
  var entrada=location.search, desde=origen();
  function manda(ruta,titulo,evento){
    if(ya[ruta]||apagado())return; ya[ruta]=1;          // cada cosa, una vez por visita a la página
    var q='p='+encodeURIComponent(ruta)+'&t='+encodeURIComponent(titulo||ruta)+(evento?'&e=true':'')+(desde?'&r='+encodeURIComponent(desde):'')+'&rnd='+Math.random().toString(36).slice(2,7);
    if(!evento)desde='';                                // el origen cuenta solo en la primera página
    try{ navigator.sendBeacon('https://'+CUENTA+'.goatcounter.com/count?'+q); }catch(e){}
  }
  // GoatCounter cuenta «visita» una vez por persona cada pocas horas; su total general suma páginas y descargas, y no sirve para esto
  manda('visita','Visitas al sitio',true);
  // El total se muestra desde MINIMO, y solo si la cuenta permite consultarlo
  function visitas(listo){
    if(apagado())return;
    fetch('https://'+CUENTA+'.goatcounter.com/counter/visita.json').then(function(r){ return r.ok?r.json():{}; }).then(function(d){
      var n=+String(d.count||'').replace(/\D/g,''); if(n>=MINIMO)listo(n); }).catch(function(){});
  }
  window.medir={visitas:visitas,activa:!!CUENTA,pagina:function(r,t){ manda(r,t,false); },accion:function(n){ manda(n,'',true); },
    deja:function(no){ try{ no?localStorage.setItem(NO,'1'):localStorage.removeItem(NO); }catch(e){} return guardado(); },fuera:guardado};
  if(document.currentScript.hasAttribute('data-pagina'))manda(location.pathname,document.title,false);
})();
