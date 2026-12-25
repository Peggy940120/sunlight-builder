'use strict';
const $=id=>document.getElementById(id),{shots,rail,poses,seq,gallery}=DATA,clamp=(n,a,b)=>Math.max(a,Math.min(b,n)),{sin,cos,hypot}=Math,canvas=$('world');
let status3='loading',visible=false,tour=false,dirty=true,auto=false,at=1,clock=0,rate=1,night=false,people=true,guide=false,sharp=1,cam,az,pitch,fov,human=1.52,bird=false,floor=0,gl,draw,tree=true;
const step=(x,y)=>Math.round((y+54)*5)*1024+Math.round((x+70)*5);
let land=new Float32Array(1024*512).fill(-999),deck=new Float32Array(land.length).fill(-999);
function makeHeight(mesh,col){
 for(let i=0;i<mesh.length;i+=15){
 let m=col[2*i+9];if(m!==1&&m!==2&&m!==3&&m!==10&&m!==7)continue;
 let x=mesh[i]/176,y=mesh[i+1]/176,z=mesh[i+2]/176,u=mesh[i+5]/176-x,v=mesh[i+6]/176-y,h=mesh[i+7]/176-z,k=mesh[i+10]/176-x,l=mesh[i+11]/176-y,r=mesh[i+12]/176-z,a=u*l-k*v;
 if(Math.abs(a)<.005||Math.hypot(v*r-h*l,h*k-u*r)>Math.abs(a)*1.08)continue;
 if(m===10&&Math.abs(a)<.12)continue;
 if(m===7&&Math.abs(a)<.30)continue;
 let target=m===1||m===2?land:deck;
 let x0=Math.max(-349,Math.ceil((x+Math.min(0,u,k))*5)),x1=Math.min(672,Math.floor((x+Math.max(0,u,k))*5)),
 y0=Math.max(-269,Math.ceil((y+Math.min(0,v,l))*5)),y1=Math.min(239,Math.floor((y+Math.max(0,v,l))*5));
 for(let Y=y0;Y<=y1;Y++)for(let X=x0;X<=x1;X++){
  let dx=X/5-x,dy=Y/5-y,A=(dx*l-dy*k)/a,B=(dy*u-dx*v)/a;if(A<-.002||B<-.002||A+B>1.002)continue;
  let ix=(Y+270)*1024+X+350;target[ix]=Math.max(target[ix],z+A*h+B*r)
 }
 }
}
function height(x,y,z){
 if(x>-16&&x<16&&y>4){let near=1.33**2,H;
 for(let k=0;k<rail.length;k++){let d=(x-rail[k][0])**2+(y+rail[k][1])**2;if(d<near){H=.6-.57*clamp((k-155)/48,0,1);near=d}}if(H!==undefined)return H}
 let p=step(x,y),g=deck[p];
 if(g>-900&&Math.abs(g-z)<1.03)return g;
 let L=land[p];if(L>-900&&Math.abs(L-z)<.64)return L;
 if(g>-900&&Math.abs(g-z)<2.3)return g;
 return z
}
const common=`#version 300 es
precision highp float;
precision highp int;
`;
function build(bytes){
 let n=SITE_COUNT,u=new Uint8Array(n*10),p=new Int16Array(u.buffer),x=0,y=0,z=0;
 if(bytes.length!==n*10)throw Error('模型資料長度不符');
 for(let i=0;i<n;i++){
 let j=i*5,k=i*10;
 p[j]=x=(x+bytes[i]+256*bytes[i+n])&65535;p[j+1]=y=(y+bytes[i+2*n]+256*bytes[i+3*n])&65535;p[j+2]=z=(z+bytes[i+4*n]+256*bytes[i+5*n])&65535;
 u[k+6]=bytes[i+6*n];u[k+7]=bytes[i+7*n];u[k+8]=bytes[i+8*n];u[k+9]=bytes[i+9*n]
 }
 makeHeight(p,u);
 const g=gl;
 function shader(v,f){
 let program=g.createProgram();
 for(let [k,src] of [[g.VERTEX_SHADER,v],[g.FRAGMENT_SHADER,f]]){
 let s=g.createShader(k);g.shaderSource(s,common+src);g.compileShader(s);
 if(!g.getShaderParameter(s,g.COMPILE_STATUS))throw Error(g.getShaderInfoLog(s));g.attachShader(program,s);g.deleteShader(s)}
 g.linkProgram(program);if(!g.getProgramParameter(program,g.LINK_STATUS))throw Error(g.getProgramInfoLog(program));return program
 }
 const light=`vec3 sun(vec3 w){return vec3((w.xy-vec2(16.,0.)-w.z*vec2(.68,-.53))/93.,-w.z*.016);}`;
 const S=Math.min(g.getParameter(g.MAX_TEXTURE_SIZE),innerWidth<800?2048:4096);
 let dep=g.createTexture();g.bindTexture(g.TEXTURE_2D,dep);
 g.texImage2D(g.TEXTURE_2D,0,g.DEPTH_COMPONENT24,S,S,0,g.DEPTH_COMPONENT,g.UNSIGNED_INT,null);
 g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MAG_FILTER,g.LINEAR);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_MIN_FILTER,g.LINEAR);
 g.texParameteri(g.TEXTURE_2D,g.TEXTURE_COMPARE_MODE,g.COMPARE_REF_TO_TEXTURE);g.texParameteri(g.TEXTURE_2D,g.TEXTURE_COMPARE_FUNC,g.LEQUAL);
 let fb=g.createFramebuffer();g.bindFramebuffer(g.FRAMEBUFFER,fb);g.framebufferTexture2D(g.FRAMEBUFFER,g.DEPTH_ATTACHMENT,g.TEXTURE_2D,dep,0);g.drawBuffers([g.NONE]);g.readBuffer(g.NONE);
 let shadowOK=g.checkFramebufferStatus(g.FRAMEBUFFER)===g.FRAMEBUFFER_COMPLETE;
 const buf=g.createBuffer();g.bindBuffer(g.ARRAY_BUFFER,buf);g.bufferData(g.ARRAY_BUFFER,u,g.STATIC_DRAW);g.enableVertexAttribArray(0);g.vertexAttribPointer(0,3,g.SHORT,false,10,0);g.enableVertexAttribArray(1);g.vertexAttribPointer(1,4,g.UNSIGNED_BYTE,false,10,6);
 g.enable(g.DEPTH_TEST);
 let sp=shader(light+`layout(location=0) in vec3 pt; layout(location=1) in vec4 rgb;void main(){gl_Position=vec4(sun(pt/176.),1.);if(rgb.w==8.||rgb.w==4.||rgb.w==5.)gl_Position=vec4(2.,2.,2.,1.);}`,`void main(){}`);
 if(shadowOK){g.useProgram(sp);g.viewport(0,0,S,S);g.clear(g.DEPTH_BUFFER_BIT);g.drawArrays(g.TRIANGLES,0,RANGES[2])}g.bindFramebuffer(g.FRAMEBUFFER,null);
 const vs=`layout(location=0) in vec3 pt;layout(location=1) in vec4 col;
 uniform vec3 eye;uniform vec4 rot;uniform vec2 lens;
 out vec3 P;out vec3 C;flat out int M;
 void main(){P=pt/176.;M=int(col.w)%128;C=col.rgb/255.;vec3 q=P-eye;
 float s=dot(q.xy,rot.xy),d=-s*rot.w-q.z*rot.z;
 gl_Position=vec4(dot(q.xy,vec2(rot.y,-rot.x))*lens.x,(q.z*rot.w-s*rot.z)*lens.y,d*1.00035-.10,d);}`;
 const fs=light+`in vec3 P;in vec3 C;flat in int M;uniform vec3 eye;
 uniform highp sampler2DShadow shade;uniform float dusk,t,sh;uniform int line;out vec4 color;
 void main(){
 vec3 a=sun(P)*.5+.5;float L=1.;
 if(sh>0.&&all(lessThan(abs(a.xy-.5),vec2(.498))))L=texture(shade,vec3(a.xy,a.z-.00088));
 vec3 n=normalize(cross(dFdx(P),dFdy(P)));vec3 v=eye-P;
 float d=length(v),f=.83+.23*abs(dot(n,normalize(vec3(.68,-.53,1.))))+.085*abs(n.z);
 vec3 c=C;bool plant=M==20||M==24||M==25;
 if(plant||M==1)c=c*.95+vec3(.05,.055,.038);
 if(M==5)c=mix(vec3(.53,.66,.67),vec3(.96,.68,.39),dusk);
 if(M==10||M==11){float j=P.y*5.4+P.z*6.1;float seam=abs(fract(j+.5)-.5);
 f*=1.+(.032*sin(j*17.+sin(P.x*2.)+sin(j*6.))-.15*(1.-smoothstep(.0,.05,seam)))*(1.-smoothstep(4.,25.,d));}
 if(M==8||M==4){float r=sin(P.x*8.+t*1.4+sin(P.y*8.)+1.2*sin(P.y*2.+P.x*3.))*cos(P.y*19.+t+2.*sin(P.x*3.+P.y*4.));
 r=.62*r+.26*(sin(P.x*3.5+P.y*1.7+t*.54)+cos(P.x*7.1-P.y*2.2+t*.83));c=mix(vec3(.26,.543,.536),vec3(.67,.80,.78),.53*pow(1.-abs(v.z/d),3.))+r*.06+.22*smoothstep(.74,1.1,r);L=.33+.67*L;}
 c*=f*mix(vec3(.76,.73,.77),vec3(1.14,1.08,1.0),L)*mix(vec3(1.),vec3(.84,.69,.64),dusk);
 if(M==12||M==23&&C.r>.81&&C.g>.54&&C.b<.43)c+=vec3(.66,.48,.19)*(.33+dusk);
 if(dusk>.0)c+=vec3(.07,.086,.14)*dusk;
 if(line==1&&M==10)c=mix(c,vec3(.94,.65,.25),.22);
 vec3 fog=mix(vec3(.847,.89,.879),vec3(.743,.59,.557),dusk);
 c=mix(c,fog,smoothstep(4.,175.,d)*(eye.z>20.?.41:.83));
 c=mix(c,vec3(dot(c,vec3(.24,.64,.12))),.095);
 color=vec4(c,1.);
 }`;
 let pg=shader(vs,fs);g.useProgram(pg);
 let loc={};for(let k of ['rot','lens','eye','t','dusk','sh','line','shade'])loc[k]=g.getUniformLocation(pg,k);
 g.uniform1i(loc.shade,0);g.uniform1f(loc.sh,Number(shadowOK));
 draw=time=>{
 let w=innerWidth,h=innerHeight;
 let maxPixels=sharp===2?8294400:sharp===1?4250000:1480000;
 let scale=Math.min(Math.max(devicePixelRatio||1,sharp===2?2:sharp===1?1.25:1),Math.sqrt(maxPixels/(w*h)),g.getParameter(g.MAX_RENDERBUFFER_SIZE)/Math.max(w,h));
 w=Math.round(w*scale);h=Math.round(h*scale);if(w!==canvas.width||h!==canvas.height){canvas.width=w;canvas.height=h;g.viewport(0,0,w,h)}
 let F=1/Math.tan(fov*Math.PI/360)*Math.min(1,w/h*1.08);
 g.uniform2f(loc.lens,F,F*w/h);g.uniform4f(loc.rot,cos(az),sin(az),sin(pitch),cos(pitch));g.uniform3fv(loc.eye,cam);g.uniform1f(loc.t,time*.001);g.uniform1f(loc.dusk,+night);g.uniform1i(loc.line,+guide);
 g.clearColor(...(night?[.75,.57,.49,1]:[.76,.855,.888,1]));g.clear(g.COLOR_BUFFER_BIT|g.DEPTH_BUFFER_BIT);
 g.drawArrays(g.TRIANGLES,0,at===4?RANGES[1]:RANGES[2]);if(people)g.drawArrays(g.TRIANGLES,RANGES[2],RANGES[3]-RANGES[2]);
 };
}
function state(s){
 $('status').textContent=s;$('pending').textContent=s;$('phase').textContent=s;
}
function failed(err){
 console.warn(err);status3='failed';state('3D 暫時無法啟動，可先瀏覽透視圖');$('retry').hidden=false;
 if(visible)$('loading').hidden=false;
}
async function load3(){
 try{
 status3='loading';$('retry').hidden=true;state('正在載入森林模型');
 gl=canvas.getContext('webgl2',{antialias:true,alpha:false,powerPreference:'high-performance',preserveDrawingBuffer:true});
 if(!gl)throw Error('WebGL 2');if(!window.SCENE_DATA)await new Promise((ok,no)=>{let s=document.createElement('script');s.src='forest.js';s.onload=ok;s.onerror=no;document.head.append(s)});
 state('正在還原樹冠與地被');
 const raw=Uint8Array.from(atob(SCENE_DATA),c=>c.charCodeAt(0));
 let b=typeof DecompressionStream==='function'?new Uint8Array(await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer()):fflate.gunzipSync(raw);
 state('正在計算林下光影');await new Promise(r=>setTimeout(r,40));build(b);draw(0);gl.finish();
 if(gl.getError()!==gl.NO_ERROR)throw Error('GPU');status3='ready';state('互動 3D 已就緒');$('loading').hidden=true;dirty=true;
 }catch(e){failed(e)}
}
canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();failed('context lost')});
canvas.addEventListener('webglcontextrestored',()=>load3());
$('retry').onclick=()=>location.reload();
