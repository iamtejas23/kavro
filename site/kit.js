/* Pixel demo kit. Plain script, no dependencies. Load it before your page script.

   pixelScene('day', {...})         sets CSS variable --day to a 300x168 landscape
   sprite('mascot', half, colours)  sets --mascot, and makes it blink
   stage(el, {w,h,smallW,smallH,below,html,still,loop})  scaled demo with a looping script

   stage(document.querySelector('#hero'), {
     w:1120, h:600, smallH:560, below:620,
     html:'<div class="mac">...</div><div class="phone">...</div>' + CURSOR,
     still(s){ ...state shown at first and when motion is off },
     async loop(s){ s.move('.cursor', s.$('.btn')); await s.wait(900); s.on(s.$('.btn')); await s.wait(2000); }
   });
   loop() must reset the scene itself at the start of each run. */
const CURSOR='<svg class="cursor" viewBox="0 0 18 22"><path d="M2 1v16l4-4 3 7 3-1-3-7h6z" fill="#111" stroke="#fff" stroke-width="1.4"/></svg>';
const TOUCH='<i class="touch"></i>';
const REDUCED=matchMedia('(prefers-reduced-motion:reduce)').matches;
const artCanvas=(w,h)=>{const c=document.createElement('canvas');c.width=w;c.height=h;return c};
const artVar=(name,c)=>document.documentElement.style.setProperty('--'+name,`url(${c.toDataURL()})`);
const BAYER=[0,8,2,10,12,4,14,6,3,11,1,9,15,7,13,5];

/* p: sky[] top to bottom, sun, sunX, sunY, stars, far, cap, mid, midCap, wood, near, ground, shade, frost,
   plant: 'pine' | 'cactus' | 'palm' | 'round' | 'none', rough: 0 (dunes) to 1 (peaks), seed */
function pixelScene(name,p){
  p={sunX:228,sunY:44,stars:0,plant:'pine',rough:1,seed:7,...p};
  const W=300,H=168,c=artCanvas(W,H),g=c.getContext('2d');
  let s=p.seed;const rnd=()=>(s=s*16807%2147483647)/2147483647;
  const dot=(x,y,col,w=1,h=1)=>{g.fillStyle=col;g.fillRect(x|0,y|0,w,h)};
  const dither=(x,y)=>(BAYER[y%4*4+x%4]+.5)/16;
  for(let y=0;y<H;y++)for(let x=0;x<W;x++){const t=Math.min(y/112,.999)*(p.sky.length-1),i=t|0;dot(x,y,p.sky[i+(t-i>dither(x,y)?1:0)])}
  for(let i=0;i<p.stars;i++)dot(rnd()*W,rnd()*70,'#fff');
  for(let y=-9;y<=9;y++)for(let x=-9;x<=9;x++)if(x*x+y*y<88)dot(p.sunX+x,p.sunY+y,p.sun);
  const ridge=(base,amp,f,ph)=>x=>base-amp*(.6*Math.sin(x*f+ph)+p.rough*(.28*Math.sin(x*f*2.7+ph*2)+.14*Math.sin(x*f*6.1+ph)));
  const land=(r,col,cap,depth)=>{for(let x=0;x<W;x++){const y=(r(x)+rnd()*2*p.rough)|0;dot(x,y,col,1,H-y);if(cap)dot(x,y,cap,1,Math.max(1,depth*(p.rough?.5+rnd():.25)))}};
  land(ridge(100,17,.022,.6+p.seed),p.far,p.cap,9);
  land(ridge(114,8,.034,2.4+p.seed),p.mid,p.midCap||p.cap,4);
  const plants={
    pine(x,y,h,col,big){for(let i=0;i<h;i++){const w=1+((i%5)/5+i/h*2.2)*h/9|0;dot(x-w,y-h+i,col,w*2+1);if(big&&p.frost&&i%5==4){dot(x-w,y-h+i,p.frost,2);dot(x+w/2,y-h+i,p.frost)}}dot(x,y,col,2,3)},
    round(x,y,h,col){const r=Math.max(2,h*.34);for(let j=-r;j<=r;j++){const w=Math.sqrt(r*r-j*j)+rnd()|0;dot(x-w,y-h+r+j,col,w*2+1)}dot(x-1,y-h+r,col,Math.max(2,h/14|0),h-r+2)},
    cactus(x,y,h,col){const w=Math.max(2,h/8|0);dot(x,y-h,col,w,h+2);dot(x-w*2,y-h*.6,col,w*2,w);dot(x-w*2,y-h*.85,col,w,h*.27);dot(x+w,y-h*.42,col,w*2,w);dot(x+w*2,y-h*.7,col,w,h*.3)},
    palm(x,y,h,col){for(let i=0;i<h;i++)dot(x+Math.sin(i/h*1.4)*h*.12,y-i,col,Math.max(1,h/18|0));const tx=x+Math.sin(1.4)*h*.12;for(const d of[-1,1])for(const u of[.15,.5,.9])for(let i=0;i<h*.36;i++)dot(tx+d*i,y-h+i*i*u/(h*.3)-i*.35*(1-u),col,2,2)},
    none(){}
  };
  const plant=plants[p.plant],sparse=p.plant=='cactus'||p.plant=='palm';
  for(let x=-4;x<W+4;x+=sparse?22+rnd()*30:4+rnd()*4)plant(x|0,143,(sparse?9:12)+rnd()*(sparse?7:13)|0,p.wood);
  const hill=x=>139-7*Math.sin(x/W*Math.PI)+2*Math.sin(x*.05);
  for(let x=0;x<W;x++){const y=hill(x)|0;dot(x,y,p.ground,1,H-y);for(let k=y+7;k<H;k++)if(dither(x,k)<.42*Math.max(0,Math.sin(x*.035+k*.09)))dot(x,k,p.shade)}
  for(const[x,y,h]of[[14,163,46],[38,167,32],[264,166,34],[287,164,50]])plant(x,y,h,p.near,true);
  artVar(name,c);
}

/* half: rows for the LEFT half, one character per pixel, '.' is empty; it is mirrored.
   colours: {k:'#222',...}. eye: characters that form the eye, lid: character drawn over them in a blink. */
function sprite(name,half,colours,{eye='',lid='',every=4600}={}){
  const paint=shut=>{const c=artCanvas(half[0].length*2,half.length),g=c.getContext('2d');
    half.forEach((r,y)=>[...r,...[...r].reverse()].forEach((q,x)=>{if(q=='.')return;if(shut&&eye.includes(q))q=lid;g.fillStyle=colours[q];g.fillRect(x,y,1,1)}));return c};
  const open=paint(false);artVar(name,open);
  if(eye&&!REDUCED){const shut=paint(true);setInterval(()=>{artVar(name,shut);setTimeout(()=>artVar(name,open),140)},every)}
}

function stage(el,o){
  o={smallW:358,smallH:o.h,below:480,...o};
  el.classList.add('film');el.innerHTML=`<div class="stage">${o.html}</div>`;
  const box=el.firstChild;let k=1,seen=false;
  const fit=()=>{const cw=el.clientWidth;if(!cw)return;const small=cw<o.below,W=small?o.smallW:o.w,H=small?o.smallH:o.h;k=small?Math.min(cw/W,1.4):cw/W;
    el.classList.toggle('small',small);el.style.height=H*k+'px';box.style.cssText=`width:${W}px;height:${H}px;transform:translateX(${(cw-W*k)/2}px) scale(${k})`};
  new ResizeObserver(fit).observe(el);fit();
  new IntersectionObserver(e=>seen=e.at(-1).isIntersecting,{threshold:.15}).observe(el);
  const s={
    $:q=>box.querySelector(q),$$:q=>[...box.querySelectorAll(q)],
    on:(e,v=true,key='on')=>e.toggleAttribute('data-'+key,v),
    wait:ms=>new Promise(r=>{const go=()=>seen&&!document.hidden?setTimeout(r,ms):setTimeout(go,250);go()}),
    at:(e,fx=.5,fy=.5)=>{const a=box.getBoundingClientRect(),b=e.getBoundingClientRect();return[(b.left-a.left+b.width*fx)/k,(b.top-a.top+b.height*fy)/k]},
    move:(q,e,fx,fy)=>{const[x,y]=s.at(e,fx,fy);s.$(q).style.transform=`translate(${x}px,${y}px)`},
    press:async e=>{s.on(e,true,'press');await s.wait(160);s.on(e,false,'press')},
    /* send a small black label from one element to another */
    fly:(text,from,to)=>{const f=document.createElement('span');f.className='fly';f.textContent=text;box.append(f);const a=s.at(from),b=s.at(to),t=(x,y,z)=>`translate(${x}px,${y}px) translate(-50%,-50%) scale(${z})`;
      return f.animate([{transform:t(...a,.4),opacity:0},{transform:t((a[0]+b[0])/2,Math.min(a[1],b[1])+50,1),opacity:1,offset:.5},{transform:t(...b,.3),opacity:0}],{duration:850,easing:'cubic-bezier(.5,0,.3,1)'}).finished.then(()=>f.remove())},
    /* a .notch must contain NEWS */
    tell:(n,a,b)=>{n.querySelector('.news b').textContent=a;n.querySelector('.news small').textContent=b;s.on(n)}
  };
  o.still?.(s);
  if(REDUCED)s.$$('.cursor,.touch').forEach(e=>e.remove());
  else if(o.loop)(async()=>{for(;;)await o.loop(s)})();
  return s;
}
const NEWS='<div><span class="news"><i class="mascot"></i><span><b></b><small></small></span></span></div>';
