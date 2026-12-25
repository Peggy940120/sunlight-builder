'use strict';
const film=$('film'),song=$('song'),btn=(id,fn)=>$(id).onclick=fn,hide=(id,b)=>$(id).hidden=b,fmt=i=>String(i).padStart(2,'0');
const plans=[['全區配置','Masterplan'],['森林五境','D01'],['林蔭足湯','D05'],['溪畔坐席','D07'],['入林之廊','A1'],['分層湯池','B1'],['全區剖面','D'],['迎賓水庭','arrival'],['溪畔庭園','creek']];
let items=plans.map(([name,file])=>({name,url:'views/'+file+'.webp'})),current=0,plate=0;
const focusView=(id)=>{['tour','cinema','light'].forEach(name=>hide(name,name!==id));document.body.style.overflow=id?'hidden':''};
function openImage(n){
 current=(n+items.length)%items.length;let im=items[current];focusView('light');$('big').src=$('orig').href=im.url;$('big').alt=$('caption').textContent=im.name;hide('goto',im.i===undefined);$('frame').classList.remove('zoom');$('larger').textContent='放大';
}
plans.forEach(([name,file],i)=>{let b=document.createElement('button');b.textContent=name;b.onclick=()=>{plate=i;$('map').src=items[i].url;$('map').alt=name;for(let c of $('tabs').children)c.classList.toggle('sel',c===b)};$('tabs').append(b);if(!i)b.className='sel'});
gallery.forEach((i,j)=>{
 let url='views/p'+fmt(j)+'.jpg',name=shots[i].name;items.push({i,name,url});
 const b=document.createElement('button');b.innerHTML='<img loading="lazy" src="'+url+'" alt="'+name+'"><small>'+fmt(j+1)+'</small>'+name;b.onclick=()=>openImage(plans.length+j);$('grid').append(b)
});
btn('plan',()=>openImage(plate));btn('prev',()=>openImage(current-1));btn('next',()=>openImage(current+1));btn('close',()=>focusView(null));btn('goto',()=>enterScene(items[current].i));
btn('big',()=>{let z=$('frame').classList.toggle('zoom');$('larger').textContent=z?'適合視窗':'放大';if(z){let f=$('frame');f.scrollLeft=(f.scrollWidth-f.clientWidth)/2;f.scrollTop=(f.scrollHeight-f.clientHeight)/2}});btn('larger',$('big').onclick);
function full(){if(document.fullscreenElement)document.exitFullscreen();else if(document.documentElement.requestFullscreen)document.documentElement.requestFullscreen().catch(()=>{});else if(document.documentElement.webkitRequestFullscreen)document.documentElement.webkitRequestFullscreen()}
btn('wide',full);btn('full',full);
let moving=[0,0],looking=[0,0],keys=new Set,track=0,tips,prev=0,activeMusic=false,pausedT=0;
function audio(){song.volume=.26;if(visible&&activeMusic){song.play().catch(()=>{activeMusic=false;$('music').textContent='音樂・關'})}else song.pause();$('music').textContent=activeMusic?'音樂・'+['聖誕','林間','晨光'][track]:'音樂・關'}
btn('music',()=>{if(activeMusic){track++;if(track>2){track=0;activeMusic=false}}else activeMusic=true;
 song.src=['xmas.mp3','0.mp3','1.mp3'][track];audio()});
function clearInput(){keys.clear();moving.fill(0);looking.fill(0);document.querySelectorAll('.base span').forEach(b=>b.style.transform='')}
function stop(){auto=false;$('auto').textContent='自動走覽'}
function home(){stop();clearInput();visible=false;film.pause();song.pause();focusView(null);hide('side',true)}
btn('home',home);btn('leave',home);btn('exitwait',home);
function playFilm(){focusView('cinema');film.pause();film.currentTime=0;film.volume=.76;hide('again',true);film.play().catch(()=>hide('again',false))}
btn('again',()=>{if(film.error)location.href=film.src;else film.play().catch(()=>location.href=film.src)});
film.onplaying=()=>hide('again',true);
film.onerror=()=>{$('again').textContent='直接開啟 MP4';hide('again',false)};
film.ontimeupdate=()=>{let i=0;for(let [t,k] of seq)if(t<=film.currentTime)i=k;$('cap').textContent=shots[i].name};
btn('start',playFilm);btn('cover',playFilm);btn('skip',()=>enterScene(10));btn('enter',()=>enterScene(10));
film.onended=()=>{if(!$('cinema').hidden){if(document.webkitDisplayingFullscreen||film.webkitDisplayingFullscreen)film.webkitExitFullscreen?.();enterScene(10)}};
function eyeText(){$('eye').textContent=bird?'回平視':human.toFixed(2)+' m'}
function eyeHeight(v){if(bird){pick(10);return}human=clamp(v,.82,2.2);cam[2]=floor+human;eyeText();dirty=true}
function pick(k,exact=false){
 at=+k;clock=0;$('lens').value=at;let q=poses[at];cam=q.slice(0,3);az=q[3];pitch=q[4];fov=q[5];bird=[0,4,12,20].includes(at);
 human=at===7||at===18?1.1:1.52;floor=shots[at].cam[2];
 if(!bird&&!exact)cam[2]=floor+human;
 eyeText();dirty=true
}
function enterScene(i=10){film.pause();focusView('tour');stop();pick(i);clearInput();visible=true;hide('loading',status3==='ready');hide('tips',false);clearTimeout(tips);tips=setTimeout(()=>hide('tips',true),4500);audio();prev=performance.now();dirty=true}
shots.forEach((q,i)=>$('lens').add(new Option(fmt(i+1)+'　'+q.name,i)));$('lens').onchange=()=>{stop();pick($('lens').value)};
btn('more',()=>hide('side',!$('side').hidden));btn('reset',()=>{stop();pick(at);hide('side',true)});btn('back',$('reset').onclick);
btn('low',()=>{stop();eyeHeight(human-.1)});btn('high',()=>{stop();eyeHeight(human+.1)});btn('eye',()=>{stop();eyeHeight(1.52);pitch=.06});
btn('day',()=>{night=!night;$('day').textContent=night?'切換白天':'切換暮色';dirty=true});
btn('people',()=>{people=!people;$('people').textContent=people?'隱藏人物':'顯示人物';dirty=true});
btn('guide',()=>{guide=!guide;$('guide').textContent=guide?'還原木廊':'標亮木廊';dirty=true});
btn('quality',()=>{sharp=(sharp+1)%3;$('quality').textContent='畫質・'+['流暢','高','極高'][sharp];dirty=true});
btn('speed',()=>{rate=({1:1.5,1.5:2,2:.5,.5:1})[rate];$('speed').textContent='速度 '+rate+'×'});
btn('capture',()=>{if(!draw)return;draw(performance.now());canvas.toBlob(b=>{if(!b)return;let a=document.createElement('a');a.download=shots[at].name+'.png';a.href=URL.createObjectURL(b);a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)})});
btn('auto',()=>{if(auto){stop();return}pick(at,true);auto=true;$('auto').textContent='暫停走覽';hide('tips',true);hide('side',true)});
function trackAt(k){
 if(k<0)return[-13.852+k*.032,-5.62-k*.18];let i=Math.min(241,Math.floor(k));return rail[i].map((v,j)=>v+(rail[i+1][j]-v)*(k-i))
}
function advance(dt){
 clock+=dt*rate;let t=clock/shots[at].dur;if(t>=1){pick((at+1)%shots.length,true);t=0}
 if(at>=9&&at<=11){
 let k=[238,95,30][at-9]-[143,65,30][at-9]*t,[x,y]=trackAt(k),[X,Y]=trackAt(k-24);floor=.6-.57*clamp((k-155)/48,0,1);cam=[x,-y,floor+human];az=Math.atan2(Y-y,x-X);pitch=.121-.05*sin(k*.013)
 }else{
 let p=poses[at],v=t*t*(3-2*t)-.5,w=bird?12:.92,d=bird?8:1.12;
 cam=[p[0]+v*(w*sin(p[3])-d*cos(p[3])),p[1]-v*(w*cos(p[3])+d*sin(p[3])),bird?p[2]:floor+human];az=p[3]-v*.11;pitch=p[4]+.012*sin(t*Math.PI)
 }
}
function bindStick(id,v){
 const b=$(id),dot=b.querySelector('span');let pid=null;
 function move(e){if(pid!==e.pointerId)return;let q=b.getBoundingClientRect(),x=e.clientX-q.x-q.width*.5,y=e.clientY-q.y-q.height*.5,r=q.width*.32,h=Math.max(r,hypot(x,y));v[0]=x/h;v[1]=y/h;dot.style.transform='translate('+v[0]*r+'px,'+v[1]*r+'px)'}
 b.onpointerdown=e=>{if(pid!==null)return;stop();hide('side',true);hide('tips',true);pid=e.pointerId;b.setPointerCapture(pid);move(e)};b.onpointermove=move;
 b.onpointerup=b.onpointercancel=b.onlostpointercapture=e=>{if(e.pointerId!==pid)return;pid=null;v.fill(0);dot.style.transform=''}
}
bindStick('padMove',moving);bindStick('padLook',looking);
let pointers=new Map();canvas.onpointerdown=e=>{stop();hide('side',true);hide('tips',true);canvas.setPointerCapture(e.pointerId);pointers.set(e.pointerId,e)};
canvas.onpointerup=canvas.onpointercancel=canvas.onlostpointercapture=e=>pointers.delete(e.pointerId);
canvas.onpointermove=e=>{let b=pointers.get(e.pointerId);if(!b)return;
 if(pointers.size===2){let other=Array.from(pointers.values()).find(q=>q.pointerId!==e.pointerId),len=p=>hypot(p.clientX-other.clientX,p.clientY-other.clientY);fov=clamp(fov*len(b)/Math.max(1,len(e)),35,105)}
 else{az+=(e.clientX-b.clientX)*.004;pitch=clamp(pitch+(e.clientY-b.clientY)*.0035,-1.21,1.49)}
 pointers.set(e.pointerId,e);dirty=true};
canvas.onwheel=e=>{e.preventDefault();stop();fov=clamp(fov+e.deltaY*.04,35,105);dirty=true};
window.addEventListener('keydown',e=>{
 if(e.key==='Escape'){home();return}
 if(!$('light').hidden){if(e.key==='ArrowLeft')openImage(current-1);if(e.key==='ArrowRight')openImage(current+1);return}
 if(!visible||e.target.tagName==='SELECT'&&e.key.startsWith('Arrow'))return;
 let k=e.key.toLowerCase();if(['w','s','a','d','arrowleft','arrowright','arrowup','arrowdown','q','e'].includes(k)){e.preventDefault();stop();keys.add(k)}
 if(k==='r')$('reset').click()
});window.addEventListener('keyup',e=>keys.delete(e.key.toLowerCase()));window.addEventListener('blur',clearInput);window.addEventListener('resize',()=>dirty=true);
let lastPaint=0;
function frame(now){
 requestAnimationFrame(frame);if(!visible||status3!=='ready'||document.hidden)return;
 let dt=clamp((now-prev)*.001,0,.13);prev=now;
 const key=k=>+keys.has(k);let x=moving[0]+key('d')-key('a'),y=-moving[1]+key('w')-key('s'),r=looking[0]+key('e')-key('q')+key('arrowright')-key('arrowleft'),t=looking[1]+key('arrowdown')-key('arrowup');
 if(auto)advance(dt);
 else if(x||y||r||t){
 az+=1.52*dt*r;pitch=clamp(pitch+1.07*dt*t,-1.21,1.49);
 if(x||y){let delta=dt*rate*(bird?10:2.15)/Math.max(1,hypot(x,y));
 cam[0]=clamp(cam[0]+delta*(x*sin(az)-y*cos(az)),-65,127);cam[1]=clamp(cam[1]-delta*(x*cos(az)+y*sin(az)),-46,43);
 if(!bird){floor+=(height(cam[0],cam[1],floor)-floor)*(1-Math.exp(-dt*13));cam[2]=floor+human}}
 }else if(!dirty&&now-lastPaint<115)return;
 draw(now);dirty=false;lastPaint=now
}
pick(10);requestAnimationFrame(frame);setTimeout(load3,150);if(location.hash==='#3d')enterScene(10);
