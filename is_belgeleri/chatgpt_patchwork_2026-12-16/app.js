const $=id=>document.getElementById(id),paths={
folder:'M2 19V5H9L12 8H22V19Z',saveIcon:'M5 3H19V21L12 16L5 21Z',upload:'M12 16V3M7 8L12 3L17 8M3 15V21H21V15',undo:'M3 10L9 4M3 10L9 16M3 10H14Q21 10 21 20',redo:'M21 10L15 4M21 10L15 16M21 10H10Q3 10 3 20',plus:'M5 12H19M12 5V19',minus:'M5 12H19',fit:'M3 9V3H9M15 3H21V9M21 15V21H15M9 21H3V15',grid:'M3 3H21V21H3ZM3 12H21M12 3V21',refresh:'M20 10A8 8 0 1 0 20 16M20 4V10H14',ok:'M21 12A9 9 0 1 1 3 12A9 9 0 1 1 21 12M8 12L11 15L16 9',warn:'M12 3L22 21H2ZM12 10V14M12 17V17.2',info:'M21 12A9 9 0 1 1 3 12A9 9 0 1 1 21 12M12 11V16M12 8V8.2',ruler:'M2 15L15 2L22 9L9 22ZM6 11L9 14M10 7L13 10M14 3L17 6'}
const icon=k=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[k]+'"/></svg>'
for(let k of ['folder','saveIcon','upload'])$(k).outerHTML=icon(k)
$('more').innerHTML=icon('refresh')+'Yeni öneriler'
let s={w:180,h:120,type:2,model:0,seed:0,edge:1,material:'İnek derisi',colors:['#37251f','#815035','#bf895b','#e8d5b7','#fcf5e8'],pics:[],edits:{}},past=[],future=[],zoom=1,grid=false,pick=-1,current=[],timer
const types=['Kare','Dikdörtgen','Eşkenar dörtgen','Üçgen'],names=['Anadolu','Çerçeve','Zikzak','Mozaik'],dims=['10 × 10','10 × 15','20 × 20','10 × 10'],forms=['M4 4H20V20H4Z','M2 5H22V19H2Z','M12 1L23 12L12 23L1 12Z','M12 3L23 21H1Z']
function toast(t){$('msg').textContent=t;clearTimeout(timer);timer=setTimeout(()=>$('msg').textContent='',3500)}
function change(obj){past.push(s);if(past.length>40)past.shift();future=[];s={...s,...obj};render()}
function back(a,b){if(a.length){b.push(s);s=a.pop();render()}}
function resizeRug(){let v=k=>Math.max(30,Math.min(600,Math.round(+$(k).value)));change({w:v('w'),h:v('h'),edits:{}})}
const abs=Math.abs,min=Math.min,max=Math.max
function layout(a){
let {w,h,type:t,edge:e,model:m,seed,colors}=a,n=colors.length,out=[],dx=t===1?15:10,dy=10,r=3+seed%4
function tile(x,y,points){
let cut=false
for(let [axis,b,sign] of [[0,0,1],[1,0,1],[0,w,-1],[1,h,-1]]){
let next=[]
points.forEach((p,i)=>{let q=points[(i+1)%points.length],v=(p[axis]-b)*sign,u=(q[axis]-b)*sign;if(v>=0)next.push(p);else cut=true;if(v*u<0)next.push(p.map((c,j)=>c+(q[j]-c)*v/(v-u)))})
points=next}
let area=abs(points.reduce((sum,p,i)=>{let q=points[(i+1)%points.length];return sum+p[0]*q[1]-q[0]*p[1]},0))/2
if(area<0.00001)return
let X=abs(x-w/2)/dx,Y=abs(y-h/2)/dy,d=min((w/2-X*dx)/dx,(h/2-Y*dy)/dy)
let z=[Math.round(X+Y),Math.floor(d),Math.round(Y+abs(X%(2*r)-r)),Math.floor(X)+2*Math.floor(Y)][m]
let f=m===0?Math.round(abs((X%(2*r))-r)+Y):z
let palette=[[4,0,2,4,3,1,0,3],[0,2,4,3,1,4],[1,3,4,2,0,3],[4,2,0,3,1]][m]
let c=d<e&&e?(d<1?0:n-2):palette[(abs(f)+seed)%palette.length]%n
if(m===0&&(d>=e||!e))c=[0,4,2,1,4,3,0,2][(Math.round((X+Y)/(t===2?2:1))+seed)%8]%n
if(n>5&&d>=e&&z%5===0)c=5+abs(z+seed)%(n-5);let i=out.length;out.push({points,area,cut,c:a.edits[i]??c,x,y,i})
}
if(t===2){for(let y=0;y<h+10;y+=10)for(let x=y%20;x<w+10;x+=20)tile(x,y,[[x,y-10],[x+10,y],[x,y+10],[x-10,y]])}
else for(let y=0;y<h;y+=dy)for(let x=0;x<w;x+=dx){let A=[x,y],B=[x+dx,y],C=[x+dx,y+dy],D=[x,y+dy];if(t===3){tile(x+3,y+3,[A,B,D]);tile(x+7,y+7,[C,B,D])}else tile(x+dx/2,y+dy/2,[A,B,C,D])}
return out}
const tex=[],imgs={}
function texture(i){
if(tex[i])return tex[i]
let c=document.createElement('canvas');c.width=c.height=180;let g=c.getContext('2d')
let seed=i+123;function rand(){return (seed=seed*16807%2147483647)/2147483647}
for(let j=0;j<16000;j++){let x=rand()*205-12,y=rand()*215-30;g.strokeStyle=rand()>.49?'#fff2':'#180b0525';g.lineWidth=rand()*1.25;g.beginPath();g.moveTo(x,y);g.lineTo(x+Math.sin(x/46+i)*7+rand()*4,y+rand()*27);g.stroke()}
return tex[i]=c}
function draw(canvas,a,big=false){
let list=layout(a),scale=min((big?1900:480)/max(a.w,a.h),15)
canvas.width=Math.round(a.w*scale);canvas.height=Math.round(a.h*scale)
let g=canvas.getContext('2d');g.scale(canvas.width/a.w,canvas.height/a.h);g.fillStyle='#483325';g.fillRect(0,0,a.w,a.h)
for(let {i,points,c,x,y} of list){
g.save();g.beginPath();points.forEach(p=>g.lineTo(...p));g.closePath();g.fillStyle=a.colors[c];g.fill()
g.strokeStyle=big&&grid?'#1467ff':'#33190955';g.lineWidth=big&&grid?.22:.075;g.stroke()
g.clip();g.translate(x,y);g.rotate((i*13%7-3)*.24)
let im=imgs[a.pics[c]]
if(im?.naturalWidth){g.globalAlpha=.78;g.drawImage(im,-11,-11,22,22)}
if(big||list.length<500){g.globalAlpha=a.material==='Deniz aslanı derisi'?.32:.66;g.drawImage(texture(i%5),-11,-11,22,22)}
g.globalAlpha=1;g.fillStyle=i%3?'rgba(255,240,212,'+(i*17%11)/130+')':'rgba(35,14,4,'+(i*13%17)/100+')';g.fillRect(-15,-15,30,30);g.restore()
}
if(big){current=list;if(list[pick]){g.beginPath();list[pick].points.forEach(p=>g.lineTo(...p));g.closePath();g.strokeStyle='#2365ff';g.lineWidth=.5;g.stroke()}}
}
function fit(){let k=min(($('view').clientWidth-64)/s.w,($('view').clientHeight-58)/s.h)*zoom;Object.assign($('rug').style,{width:s.w*k+'px',height:s.h*k+'px'})}
function toolbar(){
let btn=(k,t,action,cl='')=>'<button title="'+t+'" aria-label="'+t+'" onclick="'+action+'" '+cl+'>'+icon(k)+'</button>',sep='<div class=sep></div>'
$('tools').innerHTML=btn('undo','Geri al','back(past,future)',past.length?'':'disabled')+btn('redo','Yinele','back(future,past)',future.length?'':'disabled')+sep+btn('minus','Küçült','scaleBy(-1)')+'<span onclick="scaleBy(0)">'+Math.round(zoom*100)+'%</span>'+btn('plus','Büyüt','scaleBy(1)')+sep+btn('grid','Dikiş çizgileri','grid=!grid;paint()',grid?'class=active':'')+btn('fit','Tam ekran','expand()')
}
function expand(){$('board').classList.toggle('full');fit()}
function scaleBy(i){zoom=i?min(4,max(.5,zoom+i*.25)):1;fit();toolbar()}
function paint(){draw($('rug'),s,true);fit();toolbar();$('foot').innerHTML=pick<0?icon('ruler')+s.w+' × '+s.h+' cm　·　'+(s.w*s.h/10000).toLocaleString('tr-TR')+' m²　·　'+current.length+' parça':'İkinci parçaya dokunarak yer değiştirin. <button onclick="pick=-1;paint()">İptal</button>'}
$('rug').onclick=e=>{
let rect=e.target.getBoundingClientRect(),x=(e.clientX-rect.left)*s.w/rect.width,y=(e.clientY-rect.top)*s.h/rect.height
let p=current.find(({points})=>points.every(([u,v],j)=>{let [a,b]=points[(j+1)%points.length];return (a-u)*(y-v)>=(b-v)*(x-u)-.0001}))
if(!p)return
if(pick<0){pick=p.i;paint()}else change({edits:{...s.edits,[pick]:p.c,[p.i]:current[pick].c}})}
function render(){
pick=-1
for(let k of ['w','h','edge'])$(k).value=s[k]
$('mat').value=s.material
$('shapes').innerHTML=types.map((t,i)=>'<button class="shape '+(s.type===i?'active':'')+'" onclick="change({type:'+i+',edits:{}})"><svg viewBox="0 0 24 24"><path d="'+forms[i]+'" stroke="currentColor" fill="currentColor" fill-opacity=".10"/></svg>'+t+'<small>'+dims[i]+' cm</small></button>').join('')
$('colors').innerHTML=s.colors.map((c,i)=>'<label class=sw style="background:'+c+'"><input type=color aria-label="Renk '+(i+1)+'" value="'+c+'" onchange="recolor('+i+',this.value)"></label>').join('')+'<button class=sw title="Palet düzenle" onclick="palette()">+</button>'
$('images').innerHTML=s.pics.map((p,i)=>p?'<button class=wide onclick="removePic('+i+')"><img width=27 height=27 src="'+p+'">Renk '+(i+1)+' · Kaldır ×</button>':'').join('')
paint();report()
$('models').innerHTML=names.map((n,i)=>'<button class="'+(s.model===i?'active':'')+'" onclick="change({model:'+i+',edits:{}})"><canvas></canvas>'+n+'</button>').join('')
document.querySelectorAll('#models canvas').forEach((c,i)=>draw(c,i===s.model?s:{...s,model:i,edits:{}}))}
function recolor(i,c){let colors=s.colors.slice();colors[i]=c;change({colors})}
function report(){
let {type:t,model:m,edge:e,w,h,seed}=s,n=current.length,k=current.filter(p=>p.cut).length,manual=Object.keys(s.edits).length,total=w*h
let sums=s.colors.map((c,i)=>current.filter(p=>p.c===i).reduce((v,p)=>v+p.area,0)/total*100)
let line=(a,b)=>'<div class=line><span>'+a+'</span><b>'+b+'</b></div>',note=(i,a,b)=>'<div class=note><div class=row>'+icon(i)+a+'</div><p>'+b+'</p></div>'
let index=new Map(current.map(p=>[p.x+','+p.y,p.c])),sym=current.every(p=>index.get((w-p.x)+','+p.y)===p.c&&index.get(p.x+','+(h-p.y))===p.c)
let hard=t>=2||k>n*.2,rep=[t===2?16:8,6,2*(3+seed%4),5][m]
$('report').innerHTML='<h2>Model analizi</h2><section style="padding-top:0"><div class=row><b>'+names[m]+'</b><span class="badge end">'+(manual?'Düzenlendi':'Öneri '+(s.seed+1))+'</span></div>'+line('Parça türü',types[t])+line('Parça sayısı',n+' adet')+line('Tekrar düzeni',['Çapraz','İç içe','Dalgalı','Kademeli'][m]+' · '+rep+' birim'+(manual?' (temel)':''))+line('Simetri',sym?'Çift eksenli':'Çift eksen yok')+line('Bordür',e?e+' sıra':'Yok')+line('Merkez desen',['Baklava','Dikdörtgen','Şevron','Mozaik'][m])+'</section><section><h3>Renk dağılımı</h3><div class=bar>'+sums.map((v,i)=>'<div style="width:'+v+'%;background:'+s.colors[i]+'"></div>').join('')+'</div><div style="display:flex;flex-wrap:wrap;gap:12px;font-size:14px">'+sums.map((v,i)=>'<span title="'+s.colors[i]+'"><i class=dot style="background:'+s.colors[i]+'"></i>%'+(+v.toFixed(1)).toLocaleString('tr-TR')+'</span>').join('')+'</div></section><section><h3>Üretim değerlendirmesi</h3>'+line('Makinede dikim',hard?'Hassas işçilik':'Standart sıra dikişi')+note('ok','Güçlü yönler',['Merkezden dışa doğru renk sıraları takip edilebilir.','Bordür ve iç sıralar ayrı gruplarda hazırlanabilir.','Zikzak şeritler aynı şablonla tekrarlanabilir.','Parçalar renklerine göre önceden ayrılabilir.'][m]+' '+(n-k)+' tam parça kullanılır.')+note('warn','Olası zorluklar',(k?k+' kenar parçası kesim gerektirir. ':'')+(t===2?'Baklava uçlarında dikişlerin kaymasına dikkat edin.':t===3?'Önce üçgen çiftlerini kareye tamamlayın.':'Sıra birleşimlerinde kalınlık artabilir.'))+note('info','Uygulama notu',(s.material==='Karışık deri'?'Deri kalınlıklarını eşleştirin. ':'Tüy yönünü kesimden önce işaretleyin. ')+(manual?'Değiştirilen renk konumlarını işaretleyin. ':'')+'Ölçüler dikiş payı içermez. Numune dikerek doğrulayın.')+'<p>Yer değiştirmek için halıdaki iki parçaya sırayla dokunun. Farklı biçimlerde renk ve doku aktarılır.</p></section>'}
function popup(title,content){$('modal').innerHTML='<div class=row><h2>'+title+'</h2><button class="end plain" onclick="closeBox()">✕</button></div>'+content;$('modal').showModal()}
function closeBox(){$('modal').close()}
function palette(){popup('Renk paleti','<p>Her renk bir doku yuvasıdır. 2–7 renk kullanabilirsiniz. Renk sayısı değiştiğinde desen yeniden kurulur.</p>'+s.colors.map((c,i)=>'<div class=row><input type=color style="height:46px" value="'+c+'" onchange="recolor('+i+',this.value)"><button '+(s.colors.length<=2?'disabled':'')+' onclick="dropColor('+i+')">Kaldır</button></div>').join('')+'<button class=wide '+(s.colors.length>=7?'disabled':'')+' onclick="change({colors:[...s.colors,\x27#967765\x27],edits:{}});palette()">Renk ekle</button><button class="wide blue" onclick="closeBox()">Tamam</button>')}
function dropColor(i){let colors=s.colors.slice(),pics=s.pics.slice();colors.splice(i,1);pics.splice(i,1);change({colors,pics,edits:{}});palette()}
function compare(){
let c=s.colors,arr=[c,c.slice().reverse(),[...c.slice(1),c[0]]]
popup('Renkleri karşılaştır','<p>Uygulamak için bir görünüm seçin.</p><nav>'+arr.map((v,i)=>'<button><canvas></canvas>'+['Mevcut','Ters sıra','Kaydırılmış'][i]+'</button>').join('')+'</nav>')
document.querySelectorAll('dialog canvas').forEach((el,i)=>{draw(el,{...s,colors:arr[i]});el.parentNode.onclick=()=>{change({colors:arr[i]});closeBox()}})}
function removePic(i){let pics=s.pics.slice();pics[i]=null;change({pics})}
async function load(src){let img=new Image;img.src=src;await img.decode();imgs[src]=img;return img}
$('files').onchange=async e=>{
let files=[...e.target.files];e.target.value='';if(!files.length)return
if(files.length>7)return toast('En fazla 7 görsel seçin.')
try{let res=[]
for(let f of files){let url=URL.createObjectURL(f),im=await load(url),c=document.createElement('canvas');c.width=c.height=200;let g=c.getContext('2d');g.drawImage(im,0,0,200,200);URL.revokeObjectURL(url);delete imgs[url];let src=c.toDataURL('image/jpeg',.82);await load(src);g.drawImage(c,0,0,1,1);let color='#'+[...g.getImageData(0,0,1,1).data.slice(0,3)].map(v=>v.toString(16).padStart(2,'0')).join('');res.push({src,color})}
popup('Parça dokularını eşleştir','<p>Seçilen parça biçimine kırpılır. Her görsel için farklı bir renk seçin.</p>'+res.map(({src},i)=>'<div class=row><img width=52 height=52 src="'+src+'"><select>'+Array.from({length:max(res.length,s.colors.length)},(_,j)=>'<option value="'+j+'" '+(i===j?'selected':'')+'>'+(j+1)+' · '+(s.colors[j]||'Yeni renk')+'</option>').join('')+'</select></div>').join('')+'<label><input style="width:auto" type=checkbox checked id=sample> Görsellerden renk al</label><p id=error></p><button class="blue wide" id=apply>Uygula</button>')
$('apply').onclick=()=>{let colors=s.colors.slice(),pics=s.pics.slice(),slots=[...document.querySelectorAll('dialog select')].map(x=>+x.value);if(new Set(slots).size<slots.length){$('error').textContent='Aynı renk iki kez seçildi.';return}
res.forEach(({src,color},i)=>{let j=slots[i];pics[j]=src;if($('sample').checked||!colors[j])colors[j]=color});change({pics,colors,edits:colors.length===s.colors.length?s.edits:{}});closeBox()}
}catch{toast('Görsel okunamadı. JPG veya PNG deneyin.')}}
const records=()=>JSON.parse(localStorage.getItem('bienna1')||'[]')
function save(){popup('Modeli kaydet','<input maxlength=60 id=titleBox aria-label="Model adı"><p>Bu tarayıcıda görsellerle birlikte saklanır.</p><button class="blue wide" id=confirmSave>Kaydet</button>');$('titleBox').value=names[s.model]+' '+s.w+' × '+s.h;$('confirmSave').onclick=()=>{try{localStorage.setItem('bienna1',JSON.stringify([{name:$('titleBox').value.trim()||names[s.model],s},...records()]));closeBox();toast('Model kaydedildi')}catch{closeBox();toast('Kayıt alanı dolu veya kullanılamıyor.')}}}
async function saved(){let arr=records();popup('Modellerim','<p>'+(arr.length?'Bu tarayıcıdaki kayıtlar':'Henüz kayıtlı model yok.')+'</p><div id=items></div>')
for(let [i,a] of arr.entries()){await Promise.all(a.s.pics.filter(Boolean).map(load));let row=document.createElement('section');row.className='row';row.innerHTML='<canvas style="width:22%"></canvas><b style="overflow-wrap:anywhere"></b><button class=end>Aç</button><button>Sil</button>';draw(row.firstChild,a.s);row.children[1].textContent=a.name;row.children[2].onclick=()=>{change(a.s);closeBox()};row.lastChild.onclick=()=>{if(confirm('Bu model silinsin mi?')){arr.splice(i,1);localStorage.setItem('bienna1',JSON.stringify(arr));saved()}};$('items').append(row)}}
window.onresize=fit;document.addEventListener('keydown',e=>{if(e.key==='Escape'&&$('board').classList.contains('full'))expand()});render()
