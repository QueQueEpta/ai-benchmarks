// Standalone typeset charts. Rebuild source/stats.json with stats.ps1 first.
const { Resvg } = require('@resvg/resvg-js')
const fs = require('node:fs')
const path = require('node:path')
const values=JSON.parse(fs.readFileSync(path.join(__dirname,'stats.json'),'utf8').replace(/^\uFEFF/,''))
const output=path.join(__dirname,'..')
const tt=process.env.INTER_DIR||path.join(process.env.LOCALAPPDATA,'Microsoft','Windows','Fonts')
const sys=path.join(process.env.WINDIR,'Fonts')
const fonts=['Regular','Medium','SemiBold','Bold','ExtraBold'].map(w=>path.join(tt,'Inter_28pt-'+w+'.ttf')).concat(['consola.ttf','consolab.ttf'].map(f=>path.join(sys,f)))
const font={fontFiles:fonts,loadSystemFonts:false,defaultFontFamily:'Inter 28pt'}
const W=1080,H=1350
const bg='#10171E', fg='#F0F5F7', grey='#AFBFCA', dim='#829BAA', light='#CAD4DC', grid='#344550'
const cyan='#5FE6D5', orange='#FFAF68', cool='#92B6DA'
const t=(x,y,n,w,c,txt,a='start',ls=0,f='Inter 28pt')=>'<text x="'+x+'" y="'+y+'" font-size="'+n+'" font-weight="'+w+'" fill="'+c+'" font-family="'+f+'" text-anchor="'+a+'" letter-spacing="'+ls+'">'+txt+'</text>'
const m=(x,y,n,c,txt,a='start',w=400)=>t(x,y,n,w,c,txt,a,-.25,'Consolas')
const rect=(x,y,w,h,c,r=0)=>'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="'+r+'" fill="'+c+'"/>'
const line=(x,y,xx,yy,c=grid,w=2,dash='')=>'<path d="M'+x+' '+y+' L'+xx+' '+yy+'" fill="none" stroke="'+c+'" stroke-width="'+w+'" stroke-dasharray="'+(dash||'none')+'"/>'
const dot=(x,y,r,c)=>'<circle cx="'+x+'" cy="'+y+'" r="'+r+'" fill="'+c+'"/>'
const pathEl=(d,c,w=0,fill='none')=>'<path d="'+d+'" stroke="'+c+'" stroke-width="'+w+'" fill="'+fill+'" stroke-linejoin="round" stroke-linecap="round"/>'
const num=n=>n.toFixed(1).replace('.',',')
const total=a=>a.reduce((x,y)=>x+y,0)
const seconds=Object.values(values.durations).map(total)
const delta=num((1-seconds[1]/seconds[0])*100)
if(delta!=='41,7'||seconds.map(num).join('/')!=='292,8/170,7/163,8'||values.series.map(p=>p.dialog).join('/')!=='45/11/12/14/11') throw Error('Review data labels')
function header(page,tag,accent) {
 let s=rect(0,0,W,H,bg)
 s+=pathEl('M65 85L87 50V85L109 50V85L131 50',accent,6)
 s+=t(155,84,38,800,fg,'HERMES','start',-1)+line(335,53,335,87,'#506571')
 s+=m(361,82,32,grey,tag)+m(887,82,36,accent,'@pleasurequant','end',700)
 s+=m(1015,83,32,grey,'0'+page+'/02','end')
 return s+line(64,123,1016,123)
}
function footer(){
 return line(64,1207,1016,1207)+m(64,1261,33,light,'Qwen4-35B-A3B  /  HT4  /  KV8  /  Halogen 0.22.4')+
        m(64,1306,32,grey,'Ryzen AI Max+ 395  /  128 ГБ  /  окно 262 144')
}
function page1(){
 let s=header(1,'COMPRESSION',cyan)
 s+=t(59,228,86,700,fg,'Время на сжатие','start',-2.9)
 s+=t(64,292,40,500,grey,'Один журнал на 541 264 токена, три порога','start',-.65)
 s+=t(53,472,157,700,cyan,'−'+delta+'%','start',-7.5)
 s+=t(600,397,43,500,fg,'при переходе','start',-.65)
 s+=t(600,459,52,600,fg,'с 72k на 128k','start',-1.1)
 s+=line(64,534,1016,534)
 s+=t(64,598,33,500,grey,'Порог')+t(238,598,33,500,grey,'1 сегмент = 1 сжатие')+t(1016,598,33,500,grey,'Всего','end')
 const x0=238, scale=1.84
 for(let sec=0;sec<=300;sec+=60){
  let x=x0+scale*sec
  s+=line(x,633,x,1012,grid,2,sec?'5 7':'')
  s+=m(x,1057,32,grey,sec.toString(),'middle')
 }
 s+=m(824,1057,31,grey,'с')
 for(let i=0;i<3;i++){
  const level=[72,128,192][i],d=values.durations[level],y=667+i*131
  let c=i===1?cyan:cool
  s+=t(62,y+47,51,600,i===1?cyan:fg,level+'k','start',-1.2)
  let x=x0
  for(const [j,v] of d.entries()){
    let ww=v*scale
    s+=rect(x,y,ww-4,56,c,3)
    s+=m(x+ww*.5-2,y+38,30,bg,String(j+1),'middle',700)
    x+=ww
  }
  s+=t(1016,y+45,48,600,i===1?cyan:fg,num(seconds[i])+' с','end',-1.4)
 }
 s+=t(64,1150,38,500,fg,'За 17 сжатий модель сохранила все 50 кодов.','start',-.6)
 return s+footer()
}
function page2(){
 let s=header(2,'RECALL',orange)
 s+=t(59,226,84,700,fg,'Память после сжатия','start',-2.6)
 s+=t(64,294,40,500,grey,'Порог 128k  ·  Верные ответы из 50','start',-.5)
 s+=line(65,369,121,369,cyan,6)+rect(84,359,20,20,cyan,1)
 s+=t(146,381,36,500,fg,'Коды с просьбой запомнить','start',-.4)
 s+=line(65,430,121,430,orange,6)+dot(94,430,11,orange)
 s+=t(146,442,36,500,fg,'Детали диалогов без такой просьбы','start',-.4)
 const x=[171,363,555,747,939],y=z=>946-z*8.15
 for(let z=0;z<=50;z+=10){
    s+=m(108,y(z)+11,32,grey,z.toString(),'end')
    s+=line(137,y(z),1004,y(z),grid,2,z===0?'':'5 7')
 }
 for(let i=0;i<5;i++){
    s+=line(x[i],y(50),x[i],y(0),grid,1.3,'4 7')
    s+=m(x[i],999,35,i===4?fg:light,i===4?'Финал':('№'+(i+1)),'middle')
 }
 for(let key of ['code','dialog']){
    const c=key==='code'?cyan:orange
    const points=values.series.map((p,i)=>[x[i],y(p[key])])
    const d='M'+points.map(p=>p.join(' ')).join('L')
    s+=pathEl(d,c,7)
    for(let i=0;i<5;i++){
        const [xx,yy]=points[i],z=values.series[i][key]
        s+=key==='code'?rect(xx-11,yy-11,22,22,c,1):dot(xx,yy,12,c)
        if(key==='code' && i!==4)continue
        s+=t(xx+(i===0?-14:0),yy+(key==='code'?-25:i===0?67:-29),47,700,c,z.toString(),'middle',-1)
    }
 }
 s+=line(64,1041,1016,1041)
 s+=t(66,1103,34,500,grey,'Тест с заказами  ·  Одно резюме после 4 сжатий','start',-.35)
 s+=t(64,1168,44,600,fg,'Без цитат  '+values.pair[0]+'/50','start',-.85)
 s+=pathEl('M485 1151H573M552 1131L573 1151L552 1171',dim,5)
 s+=t(1016,1168,44,600,orange,'С цитатами  '+values.pair[1]+'/50','end',-.85)
 return s+footer()
}
const wrap=(body,w=W)=>'<svg xmlns="http://www.w3.org/2000/svg" width="'+w+'" height="'+H+'" viewBox="0 0 '+w+' '+H+'">'+body+'</svg>'
const render=(svg,file,w)=>fs.writeFileSync(file,new Resvg(svg,{font,fitTo:{mode:'width',value:w}}).render().asPng())
const sheets=[page1(),page2()]
for(const [i,name] of ['01-compression','02-recall'].entries()){
 const svg=wrap(sheets[i])
 fs.writeFileSync(path.join(__dirname,name+'.svg'),svg)
 render(svg,path.join(output,name+'.png'),1440)
 render(svg,path.join(__dirname,name+'-small.png'),380)
}
render(wrap(rect(0,0,2192,1350,'#D6DEE3')+sheets[0]+'<g transform="translate(1112 0)">'+sheets[1]+'</g>',2192),path.join(output,'preview.png'),1096)
