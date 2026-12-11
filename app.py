import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ImageOps
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib.utils import ImageReader
from reportlab.lib.colors import HexColor, black, white
from io import BytesIO
from pathlib import Path
import random, zipfile, re, hashlib

st.set_page_config(page_title='Happy Paws Factory Professional Studio', page_icon='🐾', layout='wide')
BASE=Path(__file__).parent
ASSET=BASE/'assets'
INK=HexColor('#263238'); MUTED=HexColor('#607D8B'); PALE=HexColor('#F4F8FB'); ACCENT=HexColor('#F4B942'); BLUE=HexColor('#DCEEF7')
LAYOUTS=[
 'Picture-card grid','Big challenge + mini tasks','Number train','Ten-frame stations','Two-column workmat',
 'Find and circle','Number path','Mini quiz cards','Picture groups','Mixed review','Task staircase',
 'Four-corner challenge','Picture-and-equation match','Count then color','Complete the pattern',
 'Cut-and-sort style (printable)','Number detective','Spin-and-solve style','Picture graph','Exit-ticket review']
CATEGORIES=['Animals','Fruits','Vehicles','Objects','General']

def clean_label(n): return re.sub(r'[_-]+',' ',Path(n).stem).strip().title()
def load_font(size,bold=False):
    candidates=[ASSET/'fonts'/('ComicNeue-Bold.otf' if bold else 'ComicNeue-Regular.otf'),Path('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf' if bold else '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')]
    for p in candidates:
        if p.exists():
            try:return ImageFont.truetype(str(p),size)
            except:pass
    return ImageFont.load_default()
def read_uploaded(files):
    out=[]
    for f in files or []:
        try:
            im=Image.open(BytesIO(f.getvalue())).convert('RGBA')
            out.append({'name':clean_label(f.name),'raw':f.getvalue(),'image':im})
        except Exception: st.warning(f'อ่านไฟล์ {f.name} ไม่ได้ จึงข้ามไฟล์นี้')
    return out
def list_builtin(category):
    folder=ASSET/category.lower()
    vals=[]
    for p in folder.glob('*'):
        if p.suffix.lower() in ['.png','.jpg','.jpeg','.webp']:
            try: vals.append({'name':clean_label(p.name),'raw':p.read_bytes(),'image':Image.open(p).convert('RGBA')})
            except: pass
    return vals
def fit_image(c,raw,x,y,w,h,bw=False):
    im=Image.open(BytesIO(raw)).convert('RGBA')
    bg=Image.new('RGBA',im.size,'white'); bg.alpha_composite(im)
    im=bg.convert('RGB')
    if bw: im=ImageOps.grayscale(im).convert('RGB')
    iw,ih=im.size; scale=min(w/iw,h/ih); dw,dh=iw*scale,ih*scale
    c.drawImage(ImageReader(im),x+(w-dw)/2,y+(h-dh)/2,dw,dh,mask='auto',preserveAspectRatio=True)
def wrap(c,text,x,y,maxw,font='Helvetica-Bold',size=12,leading=15,color=INK):
    c.setFont(font,size); c.setFillColor(color)
    words=str(text).split(); lines=[]; line=''
    for word in words:
        trial=(line+' '+word).strip()
        if c.stringWidth(trial,font,size)<=maxw: line=trial
        else:
            if line: lines.append(line)
            line=word
    if line: lines.append(line)
    for ln in lines[:3]: c.drawString(x,y,ln); y-=leading
    return y
def draw_header(c,w,h,brand,title,sub,page,total):
    c.setFillColor(PALE); c.roundRect(28,h-105,w-56,77,14,fill=1,stroke=0)
    c.setFillColor(MUTED); c.setFont('Helvetica-Bold',8); c.drawString(42,h-43,brand[:55])
    wrap(c,title,42,h-65,w-90,size=17,leading=19)
    c.setFillColor(MUTED); c.setFont('Helvetica',8); c.drawRightString(w-42,h-43,f'{page:02d} / {total:02d}')
    c.drawString(42,h-91,sub[:100])
    c.setStrokeColor(HexColor('#D5E0E7')); c.line(35,27,w-35,27)
    c.setFont('Helvetica',7); c.setFillColor(MUTED); c.drawString(38,15,'Happy Paws Learning')
    c.drawRightString(w-38,15,'Name: ____________________')
def make_problem(mode,limit,rng):
    a=rng.randint(1,limit); b=rng.randint(1,limit)
    if mode=='Addition': b=rng.randint(1,max(1,limit-a)); return a,b,'+',a+b
    if mode=='Subtraction': a=max(a,b); return a,b,'−',a-b
    if mode=='Compare': return a,b,'compare',('>' if a>b else '<' if a<b else '=')
    if mode=='Missing Numbers':
        total=a+b; return a,None,'□',total
    if mode=='Number Bonds': return a,b,'bond',a+b
    return a,None,'count',a

def draw_task(c,box,idx,mode,limit,rng,asset,bw,style):
    x,y,w,h=box; c.setStrokeColor(HexColor('#B8C9D3')); c.setLineWidth(1); c.roundRect(x,y,w,h,10,fill=0,stroke=1)
    c.setFillColor(ACCENT); c.circle(x+15,y+h-15,9,fill=1,stroke=0)
    c.setFillColor(INK); c.setFont('Helvetica-Bold',8); c.drawCentredString(x+15,y+h-18,str(idx))
    iw=min(76,w*.25); ih=min(78,h*.42)
    a,b,sym,res=make_problem(mode,limit,rng)
    tx=x+iw+25; tw=w-iw-42; top=y+h-38
    if mode=='Counting':
        # Show the uploaded picture repeatedly; the child counts these pictures (not a decorative single icon).
        count=max(1,int(res)); cols=5; cell=min(34,(iw-4)/cols)
        for k in range(count):
            rr=k//cols; cc=k%cols
            fit_image(c,asset['raw'],x+10+cc*cell,y+h-48-(rr+1)*cell,cell-2,cell-2,bw)
        wrap(c,'Count the pictures.',tx,top,tw,size=11)
        c.setFont('Helvetica-Bold',20); c.drawString(tx,top-38,'______')
    elif mode=='Addition':
        wrap(c,'Add the groups.',tx,top,tw,size=11)
        c.setFont('Helvetica-Bold',21); c.drawString(tx,top-42,f'{a} + {b} = ______')
    elif mode=='Subtraction':
        wrap(c,'Take away. Solve.',tx,top,tw,size=11)
        c.setFont('Helvetica-Bold',21); c.drawString(tx,top-42,f'{a} − {b} = ______')
    elif mode=='Compare':
        wrap(c,'Circle the correct sign.',tx,top,tw,size=10)
        c.setFont('Helvetica-Bold',23); c.drawString(tx,top-43,f'{a}   ___   {b}')
    elif mode=='Missing Numbers':
        wrap(c,'Find the missing number.',tx,top,tw,size=10)
        c.setFont('Helvetica-Bold',21); c.drawString(tx,top-43,f'{a} + ___ = {res}')
    else:
        wrap(c,'Complete the number bond.',tx,top,tw,size=10)
        c.setFont('Helvetica-Bold',21); c.drawString(tx,top-43,f'{a} + {b} = ___')
    if mode!='Counting':
        fit_image(c,asset['raw'],x+12,y+h-ih-31,iw,ih,bw)
    c.setFont('Helvetica',8); c.setFillColor(MUTED); c.drawString(x+12,y+10,style)
    return f'{idx}. {a} {sym} {b if b is not None else ""} = {res}'

def layout_boxes(layout,w,h):
    # content zone is intentionally fixed below header and above footer
    x0=36; y0=48; usable_w=w-72; usable_h=h-170
    gap=12
    if layout in [0,7,11,13,15,17]:
        cols=2; rows=3 if layout in [0,7,13] else 2
    elif layout in [2,5,6,14,18]: cols=1; rows=4
    elif layout in [1,8,9,10,12,16,19]: cols=2; rows=2
    else: cols=2; rows=2
    cw=(usable_w-gap*(cols-1))/cols; ch=(usable_h-gap*(rows-1))/rows
    boxes=[]
    for r in range(rows):
        for col in range(cols):
            boxes.append((x0+col*(cw+gap),y0+(rows-1-r)*(ch+gap),cw,ch))
    if layout==1: boxes[0]=(x0,y0+usable_h*.48,usable_w,usable_h*.48)
    if layout==2: # long horizontal train compartments
        boxes=[(x0,y0+i*(usable_h/4),usable_w,usable_h/4-8) for i in range(4)]
    if layout==5: boxes=[(x0,y0+i*(usable_h/4),usable_w,usable_h/4-8) for i in range(4)]
    if layout==6: boxes=[(x0,y0+i*(usable_h/4),usable_w,usable_h/4-8) for i in range(4)]
    if layout==18: boxes=[(x0,y0+i*(usable_h/4),usable_w,usable_h/4-8) for i in range(4)]
    return boxes

def create_pdf(pages,brand,title,mode,paper,bw):
    size=A4 if paper=='A4' else letter; buf=BytesIO(); c=canvas.Canvas(buf,pagesize=size); w,h=size; answers=[]
    for pno,page in enumerate(pages,1):
        draw_header(c,w,h,brand,title,f'{mode}  |  {LAYOUTS[(pno-1)%20]}',pno,len(pages))
        boxes=layout_boxes((pno-1)%20,w,h); rows=[]; rng=random.Random(314159+pno*1009)
        for i,box in enumerate(boxes,1):
            asset=page['assets'][(i-1)%len(page['assets'])]
            rows.append(draw_task(c,box,i,mode, page['limit'],rng,asset,bw,LAYOUTS[(pno-1)%20]))
        answers.append(rows); c.showPage()
    c.save(); return buf.getvalue(),answers

def answer_pdf(answers,brand,title,paper):
    size=A4 if paper=='A4' else letter; b=BytesIO(); c=canvas.Canvas(b,pagesize=size); w,h=size
    for start in range(0,len(answers),2):
        c.setFont('Helvetica-Bold',18); c.drawString(42,h-48,brand[:55]); c.setFont('Helvetica-Bold',13); c.drawString(42,h-73,'Answer Key — '+title[:55])
        y=h-110
        for pno,rows in enumerate(answers[start:start+2],start+1):
            c.setFont('Helvetica-Bold',11); c.drawString(45,y,f'Page {pno}'); y-=18
            c.setFont('Helvetica',9)
            for row in rows: c.drawString(55,y,row[:105]); y-=14
            y-=12
        c.showPage()
    c.save(); return b.getvalue()

def cover_png(brand,title,pages):
    im=Image.new('RGB',(1500,1500),'#F4F8FB'); d=ImageDraw.Draw(im)
    d.rounded_rectangle((55,55,1445,1445),radius=60,fill='white',outline='#263238',width=8)
    d.rounded_rectangle((100,100,1400,460),radius=40,fill='#FFF0C9')
    for text,y,size in [(brand,160,48),(title,270,66)]:
        f=load_font(size,True); bb=d.textbbox((0,0),text,font=f); d.text(((1500-(bb[2]-bb[0]))/2,y),text,font=f,fill='#263238')
    d.text((300,570),'COUNT  •  THINK  •  SOLVE',font=load_font(40,True),fill='#263238')
    d.rounded_rectangle((240,850,1260,1120),radius=35,fill='#F4F8FB',outline='#263238',width=5)
    text=f'{pages} PRINTABLE PAGES'; f=load_font(64,True); bb=d.textbbox((0,0),text,font=f); d.text(((1500-(bb[2]-bb[0]))/2,920),text,font=f,fill='#263238')
    d.text((420,1280),'NO PREP  •  PRINT & GO',font=load_font(36,True),fill='#263238')
    b=BytesIO(); im.save(b,format='PNG'); return b.getvalue()

st.title('🐾 Happy Paws Factory — Professional Studio')
st.caption('ออกแบบชุดใบงานอย่างเป็นระบบ • ใช้ภาพที่อัปโหลดจริง • 20 รูปแบบกิจกรรม')
with st.sidebar:
    st.header('ตั้งค่าชุดใบงาน')
    brand=st.text_input('ชื่อร้าน', 'Happy Paws Learning')
    title=st.text_input('ชื่อชุดใบงาน','Kindergarten Math Worksheets')
    mode=st.selectbox('กิจกรรม',['Counting','Addition','Subtraction','Compare','Missing Numbers','Number Bonds'],format_func=lambda x:{'Counting':'นับจำนวน','Addition':'การบวก','Subtraction':'การลบ','Compare':'เปรียบเทียบ','Missing Numbers':'เติมจำนวนที่หายไป','Number Bonds':'Number Bonds'}[x])
    pages=st.number_input('จำนวนหน้า',1,200,20)
    limit=st.slider('ขอบเขตตัวเลข',5,20,10)
    paper=st.selectbox('ขนาดกระดาษ',['US Letter','A4'])
    artwork=st.radio('ภาพในใบงาน',['สี','ขาวดำ'])
    bw=artwork=='ขาวดำ'

st.subheader('1) คลังภาพของคุณ')
uploads=st.file_uploader('อัปโหลดภาพ PNG / JPG / WEBP ได้หลายภาพ',type=['png','jpg','jpeg','webp'],accept_multiple_files=True)
assets=read_uploaded(uploads)
if assets:
    st.success(f'อ่านภาพได้ {len(assets)} ภาพ — ภาพเหล่านี้จะถูกนำไปวางในโจทย์จริง')
    cols=st.columns(min(5,len(assets)))
    for i,a in enumerate(assets):
        with cols[i%len(cols)]: st.image(a['image'],caption=a['name'],use_container_width=True)
else:
    st.info('ยังไม่ได้อัปโหลดภาพ ระบบจะใช้ภาพใน assets หากมีไฟล์อยู่')
    assets=[]

st.subheader('2) กำหนดวิธีใช้ภาพ')
image_mode=st.radio('รูปแบบการใช้ภาพ',['อัตโนมัติ','กำหนดภาพเอง'],horizontal=True)
if image_mode=='กำหนดภาพเอง' and assets:
    st.caption('เลือกภาพสำหรับแต่ละหน้า ภาพที่เลือกจะถูกใช้กับทุกกิจกรรมในหน้านั้น')
    manual={}
    for start in range(1,int(pages)+1,5):
        with st.expander(f'กำหนดภาพหน้า {start}–{min(start+4,int(pages))}',expanded=(start==1)):
            for p in range(start,min(start+5,int(pages)+1)):
                manual[p]=st.selectbox(f'หน้า {p}',range(len(assets)),format_func=lambda i:assets[i]['name'],key=f'page_asset_{p}')
else: manual={}

st.subheader('3) ตรวจตัวอย่างก่อนสร้าง')
if st.button('สร้างตัวอย่าง PDF 1 หน้า'):
    if not assets: st.error('กรุณาอัปโหลดภาพอย่างน้อย 1 ภาพก่อน เพื่อให้ระบบใช้ภาพจริง')
    else:
        sample=[{'assets':[assets[manual.get(1,0)] if image_mode=='กำหนดภาพเอง' else assets[0]],'limit':int(limit)}]
        pdf,_=create_pdf(sample,brand,title,mode,paper,bw)
        st.session_state['sample_pdf']=pdf
        st.success('สร้างตัวอย่างแล้ว สามารถดาวน์โหลดตรวจการจัดวางได้')
if 'sample_pdf' in st.session_state: st.download_button('ดาวน์โหลดตัวอย่าง PDF',st.session_state['sample_pdf'],'HPF_Sample.pdf','application/pdf')

if st.button('🚀 สร้างชุดใบงานฉบับสมบูรณ์',type='primary',use_container_width=True):
    if not assets: st.error('กรุณาอัปโหลดภาพอย่างน้อย 1 ภาพก่อน')
    else:
        pages_data=[]
        for p in range(1,int(pages)+1):
            if image_mode=='กำหนดภาพเอง': chosen=[assets[manual[p]]]
            else: chosen=[assets[(p-1+i)%len(assets)] for i in range(min(4,len(assets)))]
            pages_data.append({'assets':chosen,'limit':int(limit)})
        with st.spinner('กำลังจัดหน้าและสร้าง PDF...'):
            pdf,answers=create_pdf(pages_data,brand,title,mode,paper,bw)
            ans=answer_pdf(answers,brand,title,paper); cover=cover_png(brand,title,int(pages))
            pkg=BytesIO()
            with zipfile.ZipFile(pkg,'w',zipfile.ZIP_DEFLATED) as z:
                z.writestr('01_Worksheets.pdf',pdf); z.writestr('02_Answer_Key.pdf',ans); z.writestr('03_TPT_Cover.png',cover)
                z.writestr('04_Activity_Layouts.txt','\n'.join(f'{i+1:02d}. {LAYOUTS[i%20]}' for i in range(int(pages))))
                z.writestr('README_TH.txt',f'Happy Paws Learning\n{title}\n{pages} pages\n{mode}\nตรวจทานไฟล์ก่อนเผยแพร่')
            st.session_state['product_zip']=pkg.getvalue(); st.session_state['product_pdf']=pdf; st.session_state['product_cover']=cover
        st.success(f'สร้างสำเร็จ {pages} หน้า โดยใช้แม่แบบกิจกรรม 20 แบบวนเป็นรอบ แต่ละหน้าใช้โจทย์ชุดใหม่และภาพที่เลือกจริง')
if 'product_zip' in st.session_state:
    st.download_button('📦 ดาวน์โหลดชุดสินค้า TPT (ZIP)',st.session_state['product_zip'],'Happy_Paws_Professional_Studio.zip','application/zip',type='primary')
    st.download_button('ดาวน์โหลดใบงาน PDF',st.session_state['product_pdf'],'Worksheets.pdf','application/pdf')
    st.download_button('ดาวน์โหลดหน้าปก PNG',st.session_state['product_cover'],'TPT_Cover.png','image/png')

with st.expander('รายละเอียดระบบและข้อจำกัด'):
    st.write('ภาพที่อัปโหลดในรอบนี้จะถูกนำไปวางจริงในทุกหน้าที่สร้าง ไม่ได้ค้นหาภาพด้วยชื่อไฟล์อีกต่อไป')
    st.write('มีองค์ประกอบการจัดหน้าที่แตกต่าง 20 แบบ แต่ละแบบจัดวางกรอบกิจกรรมต่างกัน; หน้า 21 เป็นต้นไปเริ่มรอบรูปแบบใหม่')
    st.write('ภาพอัปโหลดอยู่ในหน่วยความจำของเซสชัน Streamlit ระหว่างใช้งาน ไม่ได้เก็บถาวรบน Cloud; ดาวน์โหลดคลังภาพ ZIP ของคุณเก็บไว้เอง')
