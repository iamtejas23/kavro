'use strict';
const $=(q,e=document)=>e.querySelector(q),$$=(q,e=document)=>[...e.querySelectorAll(q)];
const mix=(a,b,t)=>a+(b-a)*t,clamp=(v,a,b)=>Math.max(a,Math.min(b,v));

/* ---------- the city, drawn here: the same roofs at different hours ---------- */
const HOURS={
  night:[['#000000','#05060c','#0d1122'],['#151725','#252839'],'#ffcf70'],
  out:[['#000000','#05060c','#0d1122'],['#151725','#252839'],'#3b3e50'],
  dawn:[['#7fb4d9','#b9d3de','#f6dcc4','#ffc9a3'],['#c9b2b4','#94899c','#5d5b76'],'#ffe7ad'],
  day:[['#58b7e8','#86cdee','#b9e3f2','#eaf6f1'],['#b4d3dc','#82adbd','#3f6f87'],'#e9fbff'],
  dusk:[['#2b2a5c','#6a4480','#c9657f','#ffa873'],['#8a4a72','#54345f','#2a2044'],'#ffd57e'],
  black:[['#000000','#000000'],['#131313','#212121'],'#ffcf70'],
  blackout:[['#000000','#000000'],['#131313','#212121'],'#343434']};
const noise=n=>Number(((BigInt(n)*1103515245n+12345n)^(BigInt(n)*2654435761n))>>9n&0xFFFFn);
function city(W,H,hour,{seed=2,tall=.42,sunX=.2,sunY=.3,roof}={}){
  const[sky,layers,glow]=HOURS[hour],c=artCanvas(W,H),g=c.getContext('2d'),dot=(x,y,col,w=1,h=1)=>{g.fillStyle=col;g.fillRect(x,y,w,h)};
  const dark=sky[0]=='#000000';
  for(let y=0;y<H;y++)for(let x=0;x<W;x++){const t=Math.min(sky.length-1.001,y/(H*.8)*(sky.length-1)),i=t|0;dot(x,y,sky[i+((t-i)*16>BAYER[y%4*4+x%4]+.5?1:0)])}
  if(dark)for(let i=0;i<W*H/300;i++)dot(noise(seed+i*7+3)%W,noise(seed+i*13+5)%Math.max(1,H*.6|0),'#6a6a6a');
  else{const r=Math.max(4,H/12|0);for(let y=-r;y<=r;y++)for(let x=-r;x<=r;x++)if(x*x+y*y<=r*r+1)dot((W*sunX|0)+x,(H*sunY|0)+y,'#fff6dc')}
  layers.forEach((col,n)=>{const near=n==layers.length-1,depth=1-n/layers.length*.55;let x=0,k=seed*31+n*97;
    while(x<W){let w=7+noise(k+1)%9,top=H-(H*tall*depth*(.55+noise(k+2)%100/180)|0);
      if(near&&roof){const a=(W-roof)/2|0;if(x<a&&x+w>a)w=a-x;if(x==a){w=roof;top=H-9}}
      dot(x,top,col,w,H-top);
      if(near)for(let y=top+2;y<H-2;y+=4)for(let u=x+2;u<x+w-2;u+=4)if(noise(u*31+y+seed)%5<2)dot(u,y,glow,2,2);
      x+=w;k+=3}});
  return c}
artVar('dusk',city(300,168,'dusk',{tall:.36}));artVar('dawn',city(150,150,'dawn',{seed:8,sunX:.8,sunY:.2}));
artVar('night',city(300,168,'night',{seed:4,tall:.4}));
/* the cat's own roof is 36 wide in the closing scene */
artVar('day',city(300,168,'dusk',{seed:5,tall:.34,sunX:.14,sunY:.36}));
artVar('roof',city(75,38,'black',{seed:4,tall:.6}));artVar('roof-off',city(75,38,'blackout',{seed:4,tall:.6}));
const shots=['dusk','day','dawn','night'].flatMap((h,i)=>[0,1,2].map(j=>[h,11+i*5+j*9])).sort((a,b)=>a[1]%7-b[1]%7).map(([h,s])=>city(40,40,h,{seed:s,tall:.5,sunX:.25+s%5/9}).toDataURL());

/* ---------- the jelly: the same outline and spring as the real app ---------- */
function outline(mid,width,h,shoulder,corner,belly,soft){
  const x0=mid-width/2,x1=mid+width/2,s=Math.min(shoulder,h*.45),r=Math.min(corner,h*.55),B=9,
    reach=s+20*soft,leanIn=9*soft**4,foot=h-r*.25*soft+Math.min(belly,B),leanOut=leanIn*(foot-h+r)/(s*.6||1),
    low=h+belly,lean=Math.max(leanOut,r*.2+Math.max(0,belly-B)*4+22*soft),f=n=>n.toFixed(1);
  return`M${f(x0-reach)} 0C${f(x0-reach*.55)} 0 ${f(x0-leanIn)} ${f(s*.4)} ${f(x0)} ${f(s)}L${f(x0)} ${f(h-r)}C${f(x0+leanOut)} ${f(foot)} ${f(x0+lean)} ${f(low)} ${f(mid)} ${f(low)}C${f(x1-lean)} ${f(low)} ${f(x1-leanOut)} ${f(foot)} ${f(x1)} ${f(h-r)}L${f(x1)} ${f(s)}C${f(x1+leanIn)} ${f(s*.4)} ${f(x1+reach*.55)} 0 ${f(x1+reach)} 0Z`}

function jelly(el,{w=420,h=440,rest='hidden',content='',size}={}){
  const PAD=60;
  el.innerHTML=`<svg class="skin" aria-hidden="true"><path fill="#000"/></svg><div class="inside"><div class="tab"><i class="cat"></i><u></u><b></b><s></s></div><div class="panel">${content}</div></div>`;
  const path=$('path',el),skin=$('.skin',el),inside=$('.inside',el),tab=$('.tab',el),panel=$('.panel',el);
  let W=130,H=0,vW=0,vH=0,to,mode,frame=0,last=0,timer;
  const box=()=>{if(size)({w,h}=size());const full=w+PAD*2;skin.style.cssText=`width:${full}px;height:${h+80}px;left:${-full/2}px`;inside.style.cssText=`width:${full}px;height:${h+80}px;left:${-full/2}px;clip-path:${inside.style.clipPath||'none'}`;panel.style.width=w+'px';panel.style.height=h+'px'};
  const paint=()=>{const t=clamp((H-32)/(h-32),0,1),belly=clamp(9+vH*.012,-16,38)*clamp((H-32)/160,0,1)+2*(1-t),hh=H>h?h+(H-h)*.55:H;
    const d=hh<1?'':outline(w/2+PAD,W,hh,mix(24,26,t),mix(28,46,t),belly,1-t);
    path.setAttribute('d',d);inside.style.clipPath=d?`path("${d}")`:'inset(50%)';skin.style.visibility=d?'':'hidden';
    const seen=clamp((t-.3)/.45,0,1);panel.style.opacity=seen;panel.style.transform=`translateY(${t<1?(t-1)*70:(H-h)*.3}px)`;tab.style.opacity=t<.06?1:0;tab.style.width=Math.max(60,W-44)+'px';tab.style.height=Math.max(30,Math.min(H,42))+'px';
    el.toggleAttribute('data-shut',seen==0)};
  const tick=now=>{let dt=Math.min(.032,(now-last)/1000||.016);last=now;const open=mode=='open',K=open?230:mode=='hidden'?420:300,C=2*(mode=='hidden'?1:.58)*Math.sqrt(K);
    for(let i=0;i<4;i++){const q=dt/4;vH+=(K*(to[1]-H)-C*vH)*q;H+=vH*q;vW+=((K*1.15)*(to[0]-W)-2*Math.sqrt(K*1.15)*vW)*q;W+=vW*q}
    if(H<0){H=0;vH=0}
    if(Math.abs(to[1]-H)+Math.abs(to[0]-W)+(Math.abs(vH)+Math.abs(vW))/60<.3){[W,H]=to;vW=vH=0;frame=0;paint();return}
    paint();frame=requestAnimationFrame(tick)};
  const go=m=>{mode=m;box();to=m=='open'?[w,h]:m=='say'?[Math.min(w-20,Math.max(196,$('b',tab).scrollWidth+124)),40]:m=='notch'?[196,32]:[130,0];
    el.toggleAttribute('data-open',m=='open');if(m!='say')el.toggleAttribute('data-say',false);
    if(REDUCED){[W,H]=to;vW=vH=0;paint()}else if(!frame){last=performance.now();frame=requestAnimationFrame(tick)}};
  const me={el,panel,path,go,get mode(){return mode},rest:m=>{rest=m;if(mode!='open'&&mode!='say')go(m)},
    say(text,ms=2400){if(mode=='open')return;$('b',tab).textContent=text;el.toggleAttribute('data-say',true);go('say');clearTimeout(timer);if(ms)timer=setTimeout(()=>mode=='say'&&go(rest),ms)},
    open(){clearTimeout(timer);go('open')},close(){go(rest)},now(){[W,H]=to;vW=vH=0;cancelAnimationFrame(frame);frame=0;paint()},box(){go(mode)}};
  go(rest);me.now();return me}

/* ---------- the panel ---------- */
const TABS=[['clips','Clipboard'],['texts','Messages'],['news','Notifications'],['shots','Photos']];
const shell=(close,live)=>`<div class="head"><i class="cat"></i><span>Pixel 9 · 82%</span>${close?'<button aria-label="Close">×</button>':''}</div>
  <label class="find"><svg class="i"><use href="#search"/></svg>${live?'<input placeholder="Search" aria-label="Search" autocomplete="off">':'<span style="font-size:18px">Search</span>'}</label>
  <div class="tabs"${live?' role="tablist"':''}>${TABS.map(([k,n],i)=>live?`<button role="tab" data-tab="${k}" aria-selected="${!i}">${n}</button>`:`<button tabindex="-1" aria-selected="${!i}">${n}</button>`).join('')}</div><div class="body"></div>`;
let clips=[['Lantern Hotel, 14 Canal Street','Pixel 9'],['https://example.org/rooftop-garden','This computer'],['Dinner on Friday: Asha, Ravi, Neel and me','Pixel 9'],['ssh garden@192.168.1.20','This computer'],['Platform 4, 18:40','Pixel 9'],['#0cce6b','This computer'],['Basil, lemons, good bread','Pixel 9']];
const talks=[['Asha','2m',['Are we still on for dinner?',0],['Yes! Somewhere near the station?',1],['That noodle place on Canal Street?',0]],['Ravi','24m',['The train gets in at 18:40',0]],['Mum','1h',['Call me when you reach',0]],['City Library','5h',['Your book is ready to collect',0]]];
const alerts=[['Chat · 1m','Asha','Shall I invite Neel too?'],['Bank · 4m','Sign in','Your code is 482913. It works for 5 minutes.','482913'],['Calendar · 21m','Design review','Today, 15:00 to 15:30'],['Weather · 50m','Rain from 5 pm','Take an umbrella on the way home.']];
const make=(tag,props={},...kids)=>{const e=Object.assign(document.createElement(tag),props);e.append(...kids);return e};
const row=(text,sub,props={})=>make('button',{className:'item',type:'button',...props},make('span',{textContent:text}),make('small',{textContent:sub}));
const panels=[];
function alive(j,{onCopied}){
  const p=j.panel,body=$('.body',p),find=$('input',p),tabs=$$('[data-tab]',p);let tab='clips',talk=null;
  const copy=async t=>{let ok=true;try{await navigator.clipboard.writeText(t)}catch{ok=false}onCopied(ok?'Copied':'Your browser blocked the clipboard',t,ok)};
  const none=()=>make('div',{className:'nothing',textContent:'No matches'});
  const draw=()=>{const q=find.value.trim().toLowerCase(),has=(...t)=>t.join(' ').toLowerCase().includes(q);body.replaceChildren();
    tabs.forEach(b=>{const on=b.dataset.tab==tab;b.setAttribute('aria-selected',on);b.tabIndex=on?0:-1});
    if(talk){const lines=make('div',{className:'lines'},...talk.slice(2).map(([t,me])=>make('p',{textContent:t,className:me?'me':''}))),input=make('input',{placeholder:`Answer ${talk[0]}`,ariaLabel:`Answer ${talk[0]}`,autocomplete:'off'}),form=make('form',{},input,make('button',{textContent:'Send'}));
      form.onsubmit=e=>{e.preventDefault();const t=input.value.trim();if(!t)return;const mine=talk;mine.push([t,1]);draw();$('.chat input',p)?.focus({preventScroll:true});if(!mine.told&&mine[0]=='Asha'){mine.told=1;setTimeout(()=>{mine.push(['Perfect. See you at 8!',0]);panels.forEach(f=>f())},1300)}};
      body.append(make('div',{className:'chat'},row('‹ '+talk[0],'Back to messages',{onclick:()=>{talk=null;draw()}}),lines,form));lines.scrollTop=9e9;return}
    let kids=[];
    if(tab=='clips')kids=clips.filter(c=>has(...c)).map(c=>row(c[0],c[1],{onclick:()=>copy(c[0])}));
    if(tab=='texts')kids=talks.filter(t=>has(t[0],t.at(-1)[0])).map(t=>{const b=make('button',{className:'item two-up',type:'button',onclick:()=>{talk=t;draw()}},make('div',{},make('span',{textContent:t[0]}),make('small',{textContent:t.at(-1)[0]})),make('time',{textContent:t[1]}));return b});
    if(tab=='news')kids=alerts.filter(a=>has(...a)).map(a=>{const d=make('div',{className:'note-card'},make('small',{textContent:a[0]}),make('div',{textContent:a[1]}),make('small',{textContent:a[2]}));if(a[3])d.append(make('button',{textContent:'Copy '+a[3],onclick:()=>copy(a[3])}));return d});
    if(tab=='shots'&&!q)kids=[make('div',{className:'shots',role:'img',ariaLabel:'Twelve pixel art photos of a city'},...shots.map(s=>{const i=make('i');i.style.backgroundImage=`url(${s})`;return i}))];
    body.append(...(kids.length?kids:[none()]))};
  find.oninput=()=>{talk=null;draw()};
  find.onkeydown=e=>{if(e.key=='ArrowDown'){e.preventDefault();$('.item',body)?.focus()}if(e.key=='Enter'&&tab=='clips')$('.item',body)?.click()};
  tabs.forEach((b,i)=>{b.onclick=()=>{tab=b.dataset.tab;talk=null;body.scrollTop=0;draw()};b.onkeydown=e=>{const d={ArrowRight:1,ArrowLeft:-1}[e.key];if(d){const n=tabs[(i+d+4)%4];n.click();n.focus()}}});
  body.onkeydown=e=>{const d={ArrowDown:1,ArrowUp:-1}[e.key],all=$$('.item',body),i=all.indexOf(document.activeElement);if(d&&i>=0){e.preventDefault();(all[i+d]||(d<0?find:all[i])).focus()}};
  panels.push(draw);draw();return{find,draw}}
const addClip=(t,from='This computer')=>{clips=[[t,from],...clips.filter(c=>c[0]!=t)].slice(0,20);panels.forEach(f=>f())};

/* in the page */
const fit=()=>({w:Math.min(440,$('.screen').clientWidth-36),h:470});
const inline=jelly($('#inline'),{rest:'open',content:shell(false,true),size:fit});
/* fixed to the top of the window, like the real one */
const top_=jelly($('#page-notch'),{content:shell(true,true),size:()=>({w:Math.min(440,innerWidth-36),h:Math.min(470,innerHeight-60)})});
alive(inline,{onCopied:(m,t,ok)=>top_.say(ok?'Copied '+(t.length>24?t.slice(0,23)+'…':t):m)});
const topPanel=alive(top_,{onCopied:(m,t,ok)=>{shut();setTimeout(()=>top_.say(ok?'Copied '+(t.length>24?t.slice(0,23)+'…':t):m),420)}});
let from=null,busyUntil=0;
const drop=()=>{from=document.activeElement;top_.open();busyUntil=performance.now()+400;if(matchMedia('(hover:hover)').matches)setTimeout(()=>topPanel.find.focus({preventScroll:true}),260)};
const shut=()=>{if(top_.mode!='open')return;const inside=top_.el.contains(document.activeElement);top_.close();if(inside)from?.isConnected&&from!=document.body?from.focus({preventScroll:true}):document.activeElement.blur()};
$('#drop').onclick=drop;top_.path.addEventListener('click',()=>top_.mode!='open'&&drop());$('.head button',top_.panel).onclick=shut;
addEventListener('keydown',e=>{if(e.key=='Escape')shut()});
addEventListener('pointerdown',e=>{if(top_.mode=='open'&&performance.now()>busyUntil&&!top_.el.contains(e.target))shut()});
if(matchMedia('(hover:hover)').matches){let near=false;
  addEventListener('pointermove',e=>{const room=near?70:30,now=Math.abs(e.clientX-innerWidth/2)<98+room&&e.clientY<32+room;if(now!=near){near=now;top_.rest(now?'notch':'hidden')}},{passive:true});
  document.addEventListener('pointerleave',e=>{if(e.clientY>0){near=false;top_.rest('hidden')}})}
addEventListener('resize',()=>{for(const j of[heroJ,pairJ]){j.box();j.now()}inline.box();inline.now();if(top_.mode=='open'){top_.box();top_.now()}});
document.addEventListener('copy',e=>{const t=String(getSelection()).trim().replace(/\s+/g,' ').slice(0,200);if(t){addClip(t);top_.say('Copied '+(t.length>24?t.slice(0,23)+'…':t))}});

/* ---------- scenes ---------- */
const still_=(j,list)=>{$('.body',j.panel).replaceChildren(...list.map(([a,b],i)=>{const r=row(a,b,{tabIndex:-1});if(!i)r.dataset.fresh='';return r}))};
const mac=(extra='')=>`<div class="mac"><div class="desk"><div class="topbar">18:42</div><div class="jelly"></div>${extra}</div></div>`;
const kapp=(name,body)=>`<div class="kapp"><div class="roof"></div><i class="cat"></i><div class="in"><h3>${name}</h3><small>Connected</small><div class="pill go">Send clipboard</div><div class="pill">Send files</div></div><div class="line"><span>Trackpad<small>Move the pointer and type</small></span></div><div class="line"><span>Find<small>Play a sound on ${name}</small></span></div><div class="line"><span>Lock<small>Lock the screen</small></span></div></div>`;
const phone=body=>`<div class="phone"><div class="scr"><div class="stat"><span>18:42</span><i></i></div>${body}</div></div>`;
const rest=[['https://example.org/rooftop-garden','This computer'],['Dinner on Friday: Asha, Ravi, Neel and me','Pixel 9'],['ssh garden@192.168.1.20','This computer'],['Platform 4, 18:40','Pixel 9']],hotel='Lantern Hotel, 14 Canal Street';
const fitted=(el,w,h,sw,sh)=>()=>el.closest('.film').classList.contains('small')?{w:sw,h:sh}:{w,h};

let heroJ,tapJ;
stage($('#hero'),{w:1120,h:600,smallH:560,below:620,html:mac()+phone(kapp('my-laptop'))+TOUCH+CURSOR,
  still(s){heroJ=jelly(s.$('.jelly'),{size:fitted(s.$('.jelly'),420,430,322,238),rest:REDUCED?'open':'hidden',content:shell()});still_(heroJ,[[hotel,'Pixel 9 · now'],...rest]);s.move('.cursor',s.$('.desk'),.24,.7)},
  async loop(s){const go=s.$('.pill.go'),cat=s.$('.kapp .cat'),t=s.$('.touch');
    heroJ.close();cat.classList.remove('happy');s.on(t,false);s.move('.cursor',s.$('.desk'),.24,.7);s.move('.touch',go,.7,2);await s.wait(1100);
    s.on(t);s.move('.touch',go,.62,.6);await s.wait(620);await s.press(go);cat.classList.add('happy');s.on(t,false);
    await s.fly(hotel,go,s.$('.topbar'));heroJ.say('Copied from Pixel 9',0);await s.wait(1500);cat.classList.remove('happy');
    s.move('.cursor',s.$('.topbar'),.5,1.5);await s.wait(950);still_(heroJ,[[hotel,'Pixel 9 · now'],...rest]);heroJ.open();await s.wait(1000);
    s.move('.cursor',s.$('.item'),.55,.6);await s.wait(3000);s.move('.cursor',s.$('.desk'),.2,.8);await s.wait(800);heroJ.close();await s.wait(1400)}});

stage($('#tap'),{w:520,h:600,smallH:520,below:480,
  html:`<div class="jelly"></div>`+phone(`<div class="pick"><p>Where are we eating?</p><p class="me">Not sure yet. Any ideas?</p><p>Found one!<br><span class="mark">14 Canal Street, 8 pm</span></p><p class="me">Lovely, see you there</p></div><div class="tools"><span>Copy</span><span class="send">Send to computer</span></div>`)+TOUCH,
  still(s){tapJ=jelly(s.$('.jelly'),{w:340,h:430,rest:'notch'});if(REDUCED){s.on(s.$('.mark'));s.on(s.$('.tools'));tapJ.say('Copied from Pixel 9',0);tapJ.now()}},
  async loop(s){const m=s.$('.mark'),tools=s.$('.tools'),t=s.$('.touch'),send=s.$('.send');[m,tools,t].forEach(e=>s.on(e,false));s.move('.touch',m,.5,4);await s.wait(1100);
    s.on(t);s.move('.touch',m);await s.wait(650);s.on(m);s.on(tools);await s.wait(900);s.move('.touch',send);await s.wait(700);await s.press(send);s.on(t,false);s.on(tools,false);
    await s.fly('14 Canal Street, 8 pm',m,s.$('.jelly'));tapJ.say('Copied from Pixel 9',2300);await s.wait(900);s.on(m,false);await s.wait(2600)}});

stage($('#rules'),{w:560,h:400,smallH:520,below:480,
  html:`<div class="rules">${[['Notifications','See and answer them'],['Messages','Read and send texts'],['Photos','Browse recent photos']].map(r=>`<div class="line"><span>${r[0]}<small>${r[1]}</small></span><em>Disallow</em></div>`).join('')}</div>
  <div class="sees"><small>On your computer</small><div><b>Calendar</b><small>Design review, 15:00</small></div><div><b>Asha</b><small>Booked a table for 8!</small></div><div><b>Photos</b><span class="mini">${shots.slice(0,4).map(s=>`<i style="background-image:url(${s})"></i>`).join('')}</span></div></div>`+TOUCH,
  async loop(s){const r=s.$$('.rules .line'),d=s.$$('.sees div'),t=s.$('.touch');const set=(i,off)=>{s.on(r[i],off,'off');s.on(d[i],off,'off');$('em',r[i]).textContent=off?'Allow':'Disallow'};
    [0,1,2].forEach(i=>set(i,false));s.on(t,false);s.move('.touch',s.$('.rules'),.6,1.15);await s.wait(1300);
    for(const[i,off]of[[1,true],[2,true],[1,false],[2,false]]){const b=$('em',r[i]);s.on(t);s.move('.touch',b);await s.wait(650);await s.press(b);set(i,off);await s.wait(off?1500:900)}
    s.on(t,false);await s.wait(1300)}});

const ask=(who,yes)=>`<div class="match"><b>${who}</b><div class="num">318 205</div><div class="pairs"><span class="btn">No</span><span class="btn yes">${yes}</span></div></div>`;
const quiz=ask('Does your computer show this?','Yes, pair'),joined='<div class="match"><i class="cat happy"></i><b>Connected</b></div>';
let pairJ;
stage($('#pair'),{w:1120,h:520,smallH:580,below:620,html:mac()+phone('<div class="quiz" style="height:100%"></div>')+TOUCH+CURSOR,
  still(s){pairJ=jelly(s.$('.jelly'),{size:fitted(s.$('.jelly'),380,280,310,206),rest:'open',content:ask('Does your phone show this?','Yes, pair')});s.$('.quiz').innerHTML=quiz;s.move('.cursor',s.$('.desk'),.24,.8)},
  async loop(s){const q=s.$('.quiz'),t=s.$('.touch'),p=pairJ.panel;q.innerHTML=quiz;p.innerHTML=ask('Does your phone show this?','Yes, pair');pairJ.open();s.on(t,false);s.move('.cursor',s.$('.desk'),.24,.8);s.move('.touch',$('.yes',q),.5,3);await s.wait(1700);
    s.on(t);s.move('.touch',$('.yes',q));await s.wait(650);await s.press($('.yes',q));s.on(t,false);$('b',q).textContent='Now confirm on your computer';$('.pairs',q).style.visibility='hidden';await s.wait(700);
    s.move('.cursor',$('.yes',p));await s.wait(950);await s.press($('.yes',p));q.innerHTML=joined;p.innerHTML=joined;await s.wait(2300);pairJ.close();await s.wait(900)}});

/* the cat blinks, and wakes when you come near */
const cats=$$('.brand .cat');if(!REDUCED)setInterval(()=>{cats.forEach(c=>c.classList.add('asleep'));setTimeout(()=>cats.forEach(c=>c.classList.remove('asleep')),140)},4600);
const sleeper=$('#sleeper'),end=$('.end');
$$('.button',end).forEach(b=>{for(const[on,off]of[['pointerenter','pointerleave'],['focus','blur']]){b.addEventListener(on,()=>sleeper.classList.replace('asleep','happy'));b.addEventListener(off,()=>sleeper.classList.replace('happy','asleep'))}});

/* on an Android phone, its own download comes first */
if(/Android/.test(navigator.userAgent))$$('.buttons').forEach(b=>{const[linux,android]=b.children;b.prepend(android);android.lastChild.textContent='Download for Android';linux.lastChild.textContent='Linux'});

/* versions, dates, sizes and links come from GitHub Releases; without an answer the buttons still lead to the latest files */
(async()=>{
  const got=await fetch('https://api.github.com/repos/iamtejas23/kavro/releases?per_page=6',{headers:{Accept:'application/vnd.github+json'}});if(!got.ok)return;
  const all=(await got.json()).filter(r=>!r.draft&&!r.prerelease).map(r=>({v:r.tag_name.replace(/^v/,''),url:r.html_url,day:new Date(r.published_at).toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'}),file:n=>r.assets.find(a=>a.name==n)})).filter(r=>r.file('kavro.deb')&&r.file('kavro.apk'));
  if(!all.length)return;
  const size=n=>n<1e6?Math.round(n/1e3)+' KB':(n/1e6).toFixed(1)+' MB',[now]=all;
  $('#latest').textContent=`Version ${now.v}, ${now.day}. `;
  for(const f of['kavro.deb','kavro.apk']){const a=now.file(f);$(`[data-size="${f}"]`).textContent=size(a.size);$$(`.buttons [href$="${f}"]`).forEach(b=>{b.href=a.browser_download_url;b.title=`Kavro ${now.v}, ${size(a.size)}`})}
  const link=(r,f,name)=>make('a',{href:r.file(f).browser_download_url,ariaLabel:`Kavro ${r.v} for ${name}`},make('span',{textContent:name}),make('small',{textContent:size(r.file(f).size)}));
  $('#releases').replaceChildren(...all.map((r,i)=>make('div',{className:'release'},make('a',{href:r.url,className:'v'},make('b',{textContent:r.v}),make('small',{textContent:i?r.day:r.day+' · Latest'})),link(r,'kavro.deb','Linux'),link(r,'kavro.apk','Android'))),
    make('p',{},make('a',{className:'text',href:'https://github.com/iamtejas23/kavro/releases',textContent:'All releases on GitHub'})));
})().catch(()=>{});

$('#copy-line').onclick=async e=>{const code=$('.line-of-code code');try{await navigator.clipboard.writeText(code.textContent);e.target.textContent='Copied';top_.say('Copied the install line')}catch{getSelection().selectAllChildren(code);e.target.textContent='Press Ctrl+C'}setTimeout(()=>e.target.textContent='Copy',2600)};
