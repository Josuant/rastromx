/* Pasa los archivos de datos/ a tablas para Excel, en el navegador de quien las descarga. Las columnas son las de diccionario.json.
   Lo usan datos.html y pruebas/test_datos_abiertos.py. */
(function(sale){
  var VOTO={F:'A favor',C:'En contra',A:'Abstención',S:'Solo asistencia',N:'Ausente'};
  var ASIS={A:'Asistencia',C:'Asistencia por cédula',O:'Comisión oficial',P:'Permiso de la Mesa Directiva',J:'Falta justificada',I:'Inasistencia',V:'No presente en votaciones'};
  function por(l,k){ var o={}; l.forEach(function(r){ o[r[k]]=r; }); return o; }
  function copia(r,mas){ var o={},k; for(k in r)o[k]=r[k]; for(k in mas)o[k]=mas[k]; return o; }
  // votos y asistencias vienen como {grupo:{número:letra}} por persona
  function largo(gente,sesiones,letras,num,col){
    var s=por(sesiones,'clave'), l=[];
    gente.forEach(function(p){ for(var g in p.votos)for(var n in p.votos[g]){ var v=p.votos[g][n], r={fecha:s[n].fecha,diputacion:p.clave,nombre:p.nombre,grupo:g};
      if(!letras[v])throw Error('código desconocido: '+v); r[num]=n; r[col]=letras[v]; l.push(r); } });
    return l.sort(function(a,b){ return a.fecha<b.fecha?-1:a.fecha>b.fecha?1:a[num]-b[num]||a.diputacion-b.diputacion; });
  }
  /* d: los archivos que pide el diccionario, en su orden; fijos: correcciones.json */
  var HACE={
    iniciativas:function(d,fijos){ return d[0].map(function(r){ var c=fijos[r.clave]||{}, m={}, k; for(k in c)if(k in r)m[k]=c[k]; m.corregido=Object.keys(m); return copia(r,m); }); },
    dictamenes:function(d){ var num={}; d[1].forEach(function(r){ var m=/[?&]init=(\d+)/.exec(r.dictamen_url||''); if(m)num[m[1]]=r.clave; });
      return d[0].map(function(r){ return copia(r,{iniciativas:r.iniciativas.map(function(n){ return num[n]; }).filter(Boolean)}); }); },
    minutas:function(d){ return d[0].map(function(r){ return copia(r,{proceso:r.proceso.join(' | ')}); }); },
    votaciones:function(d){ return d[0].map(function(r){ return copia(r,r.total); }); },
    votaciones_por_grupo:function(d){ var l=[]; d[0].forEach(function(r){ for(var g in r.grupos)l.push(copia(r.grupos[g],{votacion:r.clave,fecha:r.fecha,grupo:g})); }); return l; },
    votos:function(d){ return largo(d[0],d[1],VOTO,'votacion','voto'); },
    asistencias:function(d){ return largo(d[0],d[1],ASIS,'sesion','asistencia'); },
    comisiones:function(d){ var l=[]; d[0].forEach(function(c){ [['presidencia','Presidencia'],['secretarias','Secretaría'],['integrantes','Integrante']].forEach(function(x){
      c[x[0]].forEach(function(p){ l.push({comision:c.nombre,cargo:x[1],diputacion:p.id,nombre:p.nombre,grupo:p.grupo,url:c.url}); }); }); }); return l; },
    // cada tres números: de qué sección, a cuál, y su distrito
    secciones:function(d){ var l=[]; d[0].forEach(function(e){ for(var i=0;i<e.secciones.length;i+=3)for(var n=e.secciones[i];n<=e.secciones[i+1];n++)l.push({entidad:e.nombre,seccion:n,distrito:e.secciones[i+2],corte:e.corte}); }); return l; }
  };
  function celda(v){ v=v==null?'':Array.isArray(v)?v.join('; '):v===true?'sí':v===false?'no':String(v); return /[",\n\r]/.test(v)?'"'+v.replace(/"/g,'""')+'"':v; }
  sale.tablas={
    leer:function(t){ return t.split('\n').filter(Boolean).map(function(l){ return JSON.parse(l); }); },
    /* t: la tabla del diccionario. Devuelve {n: filas, csv: texto} */
    csv:function(t,d,fijos){
      var filas=(HACE[t.k]||function(x){ return x[0]; })(d,fijos||{}), col=t.col.map(function(c){ return c[0]; });
      if(filas.length)col.forEach(function(c){ if(!(c in filas[0]))throw Error(t.k+': falta la columna '+c); });
      return {n:filas.length,csv:'\ufeff'+[col.join(',')].concat(filas.map(function(r){ return col.map(function(c){ return celda(r[c]); }).join(','); })).join('\r\n')+'\r\n'};
    }
  };
})(typeof module==='object'?module.exports:window);
