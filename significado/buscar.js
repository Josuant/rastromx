/* Relacionadas por significado. Se descarga solo cuando alguien lo pide y corre en su navegador:
   la comparación no pasa por ningún servidor. Compara dos cosas y las suma:
   - la dirección de cada palabra (palabras.bin): temas parecidos apuntan hacia el mismo lado;
   - qué palabras comparten la búsqueda y la iniciativa (título, resumen y texto oficiales).
   coloquial.txt traduce el habla común a los términos de las iniciativas.
   Las cuentas son las mismas de recolector/significado.py. */
window.SIGNIFICADO=(function(){
"use strict";
var DIM=128, PESO_PALABRAS=5, YA_TRADUCIDA=.4;
var VACIAS=new Set('a al ante con contra de del desde el ella en entre es la las lo los me mi mis no o para pero por que se si sin sobre su sus un una y ya le les ha han hay como mas muy este esta esto ser son fue nos'.split(' '));
var lista, indice, sinAcento, peso, nib, dic, N, dirs, ini, terms, veces, largos, medio, en;
function llano(s){ return s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-z0-9]+/g,' ').trim(); }
function raiz(w){
  if(w.length>4&&/[^aeiou]es$/.test(w))w=w.slice(0,-2); else if(w.length>3&&w.slice(-1)==='s')w=w.slice(0,-1);
  return w.length>4&&/[aoe]$/.test(w)?w.slice(0,-1):w;
}
function huella(w){ var h=2166136261; for(var i=0;i<w.length;i++)h=Math.imul(h^w.charCodeAt(i),16777619)>>>0; return h&0xFFFFFF; }
function palabras(t){ return llano(t).split(' ').filter(function(w){ return w.length>1&&!VACIAS.has(w)&&!/^\d+$/.test(w); }); }

function prepara(txt,bin,col,docs){
  lista=txt.split('\n'); indice=new Map(); sinAcento=new Map();
  lista.forEach(function(w,i){ indice.set(w,i); });
  peso=new Uint16Array(bin,0,lista.length); nib=new Uint8Array(bin,2*lista.length);
  // «pension» sin acento: vale por la forma escrita con acento
  lista.forEach(function(w,i){ var l=llano(w); if(l!==w&&!indice.has(l)&&l.indexOf(' ')<0)sinAcento.set(l,i); });
  dic=[];
  col.split('\n').forEach(function(l){
    if(!l||l[0]==='#'||l.indexOf(' = ')<0)return; var p=l.split(' = ');
    p[0].split('|').forEach(function(g){ dic.push([g.split('+').map(function(k){ k=k.trim(); return llano(k)+(k.slice(-1)==='*'?'*':''); }),p[1].trim()]); });
  });
  var b=new Uint8Array(docs), s=new Int8Array(docs), i=0, d=0, t=0;
  N=0; while(i<b.length){ N++; t+=b[i+DIM]; i+=DIM+1+4*b[i+DIM]; }
  dirs=new Int8Array(N*DIM); ini=new Uint32Array(N+1); terms=new Uint32Array(t); veces=new Uint8Array(t); largos=new Uint16Array(N); en=new Map();
  for(i=0,t=0;d<N;d++){
    dirs.set(s.subarray(i,i+DIM),d*DIM); i+=DIM; var n=b[i++]; ini[d]=t;
    for(;n--;t++,i+=4){ var h=b[i]|b[i+1]<<8|b[i+2]<<16; terms[t]=h; veces[t]=b[i+3]; largos[d]+=b[i+3]; en.set(h,(en.get(h)||0)+1); }
  }
  ini[N]=t; medio=largos.reduce(function(a,x){ return a+x; },0)/N;
}
function casa(k,w){ return k.slice(-1)==='*'?w.indexOf(k.slice(0,-1))===0:w===k||w===k+'s'||w===k+'es'; }
// Reglas del habla común que cumple la búsqueda; si una más precisa usa las mismas palabras, sobra la general
function traduce(q){
  var w=llano(q).split(' '), usadas=new Set(), dichas=[];
  var h=dic.filter(function(r){ return r[0].every(function(k){ return w.some(function(x){ return casa(k,x); }); }); });
  h.forEach(function(r){
    if(h.some(function(o){ return o[0].length>r[0].length&&r[0].every(function(k){ return o[0].indexOf(k)>=0; }); }))return;
    if(dichas.indexOf(r[1])<0)dichas.push(r[1]);
    r[0].forEach(function(k){ w.forEach(function(x){ if(casa(k,x))usadas.add(x); }); });
  });
  return {dichas:dichas,usadas:usadas};
}
function direccion(t,usadas){
  var v=new Float64Array(DIM), n=0, m=DIM/2;
  new Set(t.toLowerCase().match(/[a-záéíóúüñ]+/g)||[]).forEach(function(w){
    var i=indice.has(w)?indice.get(w):sinAcento.get(w); if(i===undefined)return;
    var p=peso[i]*(usadas&&usadas.has(llano(w))?YA_TRADUCIDA:1); n++;
    for(var j=0;j<m;j++){ var x=nib[i*m+j]; v[2*j]+=p*((x&15)-8); v[2*j+1]+=p*((x>>4)-8); }
  });
  return n&&une(v);
}
function une(v){ var s=0,i; for(i=0;i<DIM;i++)s+=v[i]*v[i]; s=Math.sqrt(s)||1; for(i=0;i<DIM;i++)v[i]/=s; return v; }

// {orden: posiciones de la más a la menos parecida, terminos: lo que añadió el diccionario}; null si no conoce ninguna palabra
function busca(q){
  var tr=traduce(q), extra=tr.dichas.join(', '), a=direccion(q,tr.usadas), b=extra&&direccion(extra), v=a||b, d,i,j;
  if(a&&b){ v=a; for(i=0;i<DIM;i++)v[i]+=b[i]; une(v); }
  var pide=new Map();
  palabras(q).forEach(function(w){ pide.set(huella(raiz(w)),tr.usadas.has(w)?YA_TRADUCIDA:1); });
  palabras(extra).forEach(function(w){ pide.set(huella(raiz(w)),1); });
  pide.forEach(function(p,h){ var n=en.get(h); if(n)pide.set(h,p*Math.log(1+(N-n+.5)/(n+.5))); else pide.delete(h); });
  if(!v&&!pide.size)return null;
  var A=new Float64Array(N), B=new Float64Array(N), tope=0, suma=0, suma2=0;
  for(d=0;d<N;d++){
    var s=0; if(v)for(i=0,j=d*DIM;i<DIM;i++)s+=v[i]*dirs[j+i];
    A[d]=s; suma+=s; suma2+=s*s; s=0;
    for(i=ini[d];i<ini[d+1];i++){ var p=pide.get(terms[i]); if(p)s+=p*veces[i]*2.2/(veces[i]+1.2*(.4+.6*largos[d]/medio)); }
    B[d]=s; if(s>tope)tope=s;
  }
  var med=suma/N, des=Math.sqrt(suma2/N-med*med)||1, orden=[];
  for(d=0;d<N;d++){ A[d]=(A[d]-med)/des+(tope?PESO_PALABRAS*B[d]/tope:0); orden.push(d); }
  orden.sort(function(x,y){ return A[y]-A[x]||x-y; });
  return {orden:orden,terminos:tr.dichas};
}
return {prepara:prepara,busca:busca,total:function(){ return N; }};
})();
