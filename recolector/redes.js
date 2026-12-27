// Muestra del carrusel (1080×1350) y del video corto (1080×1920). No publica nada.
//   node recolector/redes.js reportes/redes_2026-12-07.json [carpeta con los audios 0.wav … 5.wav]
// La edición la escribe una persona: temas en pocas palabras y quién votó qué. Los votos y conteos salen de los datos.
const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),{execFileSync:x}=require('child_process');
const [ed,voz]=process.argv.slice(2),R=path.resolve(__dirname,'..'),D=JSON.parse(fs.readFileSync(ed)),S=ed.replace(/\.json$/,'');
const js=f=>{const w={};new Function('window',fs.readFileSync(path.join(R,f),'utf8'))(w);return w};
const V=js('votaciones.js').VOTACIONES.v;
for(const k of ['unanime','dividida']){const v=V.find(v=>v.id===D[k].voto);Object.assign(D[k],{t:v.t,g:v.g})}
if(D.unanime.t[1])throw Error('hubo votos en contra');
for(const g in D.unanime.g)if(!D.unanime.g[g][0])throw Error(g+' no votó a favor');
D.persona.n=js('datos.js').DATOS.filter(f=>f.a===D.persona.a&&f.f===D.persona.f&&(f.ga||'').includes('/'+f.f.replace(/-/g,''))).length;
(async()=>{fs.mkdirSync(S,{recursive:true});const b=await chromium.launch(),url='file://'+path.join(__dirname,'redes.html');
  const p=await b.newPage({viewport:{width:1080,height:1350}});await p.goto(url);
  for(let i=0;i<6;i++){await p.evaluate(([D,i])=>{document.body.innerHTML=laminas(D)[i]},[D,i]);await p.evaluate(()=>document.fonts.ready);await p.waitForTimeout(150);
    const mal=await p.evaluate(()=>{const v=document.querySelector('.via').getBoundingClientRect().top;return [...document.querySelectorAll('h1,h2,p')].some(e=>{const r=e.getBoundingClientRect();return r.bottom>v||r.right>1080})});
    if(mal)console.log('no cabe la lámina',i+1);await p.screenshot({path:`${S}/lamina-${i+1}.png`})}
  if(voz){const E=[0];for(let i=0;i<6;i++)E.push(E[i]+ +x('ffprobe',['-v','error','-show_entries','format=duration','-of','csv=p=0',`${voz}/${i}.wav`])+(i==5?1.6:.45));
    const FPS=30,N=Math.ceil(E[6]*FPS),T=fs.mkdtempSync('/tmp/redes-');console.log('segundos',E.map(e=>+e.toFixed(1)).join(' '));
    await Promise.all([0,1,2,3].map(async k=>{const q=await b.newPage({viewport:{width:1080,height:1920}});await q.goto(url);await q.evaluate(([D,E])=>{cuadro(D,E,0);return document.fonts.ready},[D,E]);await q.waitForTimeout(200);
      for(let f=k;f<N;f+=4){await q.evaluate(([D,E,t])=>cuadro(D,E,t),[D,E,f/FPS]);await q.screenshot({path:`${T}/${String(f).padStart(5,'0')}.jpg`,type:'jpeg',quality:92})}}));
    const ent=[],fil=[];for(let i=0;i<6;i++){ent.push('-i',`${voz}/${i}.wav`);fil.push(`[${i+1}:a]adelay=${Math.round(E[i]*1000)+120}:all=1[a${i}]`)}
    x('ffmpeg',['-loglevel','error','-y','-framerate',''+FPS,'-i',`${T}/%05d.jpg`,...ent,'-filter_complex',fil.join(';')+';'+[0,1,2,3,4,5].map(i=>`[a${i}]`).join('')+'amix=inputs=6:normalize=0,loudnorm=I=-16:TP=-1.5[a]','-map','0:v','-map','[a]','-t',''+E[6],'-c:v','libx264','-crf','19','-pix_fmt','yuv420p','-c:a','aac','-ar','44100','-movflags','+faststart',`${S}/video.mp4`]);
    fs.rmSync(T,{recursive:true})}
  await b.close()})();
