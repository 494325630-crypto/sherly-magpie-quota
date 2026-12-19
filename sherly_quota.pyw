import argparse
import _winapi as win
import json, sys, os, math
from pathlib import Path
from datetime import datetime
from PySide6.QtCore import QEvent, Qt, QRectF, QPoint, QTimer, QProcess, QProcessEnvironment, QSettings, QLockFile
from PySide6.QtGui import QColor, QFontDatabase, QFont, QIcon, QPainter, QPixmap, QCursor
from PySide6.QtWidgets import QApplication, QWidget, QMenu, QToolTip, QWidgetAction, QSlider, QLabel, QHBoxLayout

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / 'assets'
APP_DIR = Path(sys.executable).parent if getattr(sys, 'frozen', False) else ROOT
LOCAL = Path(os.environ['LOCALAPPDATA'])

def absolute_path(key, default):
    path = Path(os.environ.get(key, ''))
    return path if path.is_absolute() else default

STATE = absolute_path('TOKEN_GRANARY_STATE', LOCAL / 'TokenGranary')
CLI = absolute_path('TOKEN_GRANARY_CLI', LOCAL / 'Programs/magpie/magpie.com')

def load_atlas():
    for path in (APP_DIR / 'pet.png', STATE / 'pet.png', ASSETS / 'squirrel.png'):
        if path.is_file():
            atlas = QPixmap(str(path))
            if (atlas.width(), atlas.height()) == (1536, 2288):
                return atlas
    raise RuntimeError('Missing squirrel atlas')

INK, MUTED, PAPER = '#202b40', '#47556d', '#e0f2f4f9'
BLUE, ORANGE, RED = '#375780', '#904524', '#9c3543'

def percent(w):
    v = w.get('remaining')
    if not isinstance(v,(int,float)) or not math.isfinite(v): return '—', MUTED, 0
    v = min(100,max(0,v))
    label = '<1%' if 0<v<1 else f'{math.floor(v)}%'
    return label, RED if v<=10 else ORANGE if v<=25 else BLUE, v/100

def reset(w):
    try:
        dt = datetime.fromisoformat(w['resetsAt']).astimezone()
        return dt.strftime('%H:%M' if dt.date()==datetime.now().date() else '%m/%d %H:%M')
    except (KeyError,ValueError,TypeError,OverflowError,OSError): return '—'

def reset_label(w):
    try:
        dt = datetime.fromisoformat(w['resetsAt']).astimezone()
    except (KeyError, ValueError, TypeError, OverflowError, OSError):
        return '—'
    days = (dt.date() - datetime.now().date()).days
    day = {0: '今天', 1: '明天'}.get(days, dt.strftime('%m/%d'))
    return day + dt.strftime(' %H:%M')

def account_state(row, recent):
    if row.get('on') is False: return '已停用'
    empty = [label for label, w in windows(row) if w.get('remaining') == 0]
    if empty: return '/'.join(empty) + ' 已耗尽'
    if not row.get('on') or room(row) is None: return '待更新'
    return '最近消耗' if row is recent else '可用'

def windows(a):
    ws = a.get('windows') or []
    if a.get('agent')=='codex':
        by_name = {w['name']:w for w in ws}
        return [('5h',by_name.get('5 hours',{})),('7d',by_name.get('7 days',{}))]
    return [({'Credits':'基础','Extra credits':'额外','Total credits':'合计'}.get(w['name'],w['name']),w) for w in ws]

def stamp(value):
    try: return datetime.fromisoformat(value).timestamp()
    except (ValueError,TypeError,OverflowError,OSError): return 0

def alias(a): return str(a.get('user') or '?').split('@')[0][:3]+'…'

def room(a):
    vals=[percent(w) for _,w in windows(a)]
    if any(s=='—' for s,_,_ in vals):return None
    return min(v for _,_,v in vals) if vals else None

def assess(rows,failed,now):
    accounts=[a for a in rows if a['agent']=='codex']
    last=max(accounts,key=lambda a:stamp(a.get('lastServedAt')),default={})
    served=stamp(last.get('lastServedAt'))
    if not served:last={}
    fresh=[a for a in accounts if a.get('on') and -30<=now-stamp(a.get('readAt'))<=150 and room(a) is not None]
    free=sorted([a for a in fresh if room(a)>0],key=room,reverse=True)
    backup=next((a for a in free if a is not last),None)
    count=f'{len(free)}/{len(accounts)} 有余量'
    if failed or len(fresh)!=sum(bool(a.get('on')) for a in accounts) or any(a.get('on') is None for a in accounts):
        return last,'数据待更新','风险未知 · 请刷新','暂停换号建议',ORANGE
    if not accounts:return {},'未读到 Codex','暂无额度数据','请检查 Magpie',MUTED
    if not fresh:return last,count,'没有启用的账号','请检查 Magpie',RED
    if not free:
        times=[max(stamp(w.get('resetsAt')) for _,w in windows(a) if percent(w)[2]==0) for a in fresh]
        next_time=min((t for t in times if t>now),default=0)
        when=datetime.fromtimestamp(next_time).strftime('%m/%d %H:%M') if next_time else '待确认'
        return last,count,'额度耗尽 · 可能中断','最早重置 '+when,RED
    if not last or not -30<=now-served<=180:
        return last,count,'当前用号未确认','余量最多 '+alias(free[0]),MUTED
    if last not in fresh or room(last)==0:
        return last,count,'接单号不可用 · 可能中断','若未接续，换 '+alias(free[0]),RED
    if room(last)<=.10:
        if backup and room(backup)>room(last):hint='长任务建议换 '+alias(backup)
        elif backup:hint='备号也偏低，留意中断'
        else:hint='无备号，建议保存进度'
        return last,count,'余量低 · 可能中断',hint,RED
    hint='没有可用备号'
    if backup:
        name,w=min(windows(backup),key=lambda pair:pair[1]['remaining'])
        hint='备号 '+alias(backup)+('  周剩 ' if name=='7d' else '  5h 剩 ')+percent(w)[0]
    if room(last)<=.20 and (not backup or room(backup)<=.10):
        return last,count,'长任务有风险 · 暂不换',hint,ORANGE
    return last,count,'有额度 · 暂不用换',hint,BLUE

ACORN=('...0..',
       '.0010.',
       '012320',
       '122110',
       '014540',
       '.1340.',
       '.0130.',
       '..00..')
WALNUT=('.0..0.',
        '040030',
        '034250',
        '013454',
        '012344',
        '012230',
        '.0110.',
        '..000.')
PALETTES=(('#401805','#6d2b08','#8e400d','#bc5b12','#ef8e25','#ffcc65'),('#56200a','#963b09','#b66105','#ec9005','#ffca28','#fff4a1'))

PIXEL = 'Fusion Pixel 12px Mono zh_hans'

PET_SIZES=range(50,201)
PANEL_SIZES=range(75,151)
DEFAULT_PANEL=75

OUTLINE=((-1,-1),(0,-1),(1,-1),(-1,0),(1,0),(-1,1),(0,1),(1,1),(0,2))

class Details(QWidget):
    def panel_height(self, count):
        rows = self.owner.rows
        short_last = len(rows) == count and rows[-1]['agent'] != 'codex'
        return self.rows_top + 104 * count + 42 - (28 if short_last else 0)

    def __init__(self, owner):
        super().__init__(owner, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        self.owner=owner
        self.pressed=False
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle('Token 粮仓 · 额度详情')

    def position(self):
        q=self.owner
        g=(QApplication.screenAt(q.pos()+QPoint(q.width()//2,q.pet_height//2)) or q.screen()).availableGeometry()
        self.rows_top = q.summary_height + 2
        available = g.height() - q.pet_height
        self.scale_factor = min(q.panel_scale, g.width()/330, available/self.panel_height(1))
        q.per_page = min(5, max(1, len(q.rows)))
        while q.per_page > 1 and round(self.panel_height(q.per_page)*self.scale_factor) > available:
            q.per_page -= 1
        q.page=min(q.page,q.pages()-1)
        self.logical_height = self.panel_height(q.per_page)
        self.resize(round(330*self.scale_factor), round(self.logical_height*self.scale_factor))
        x=q.x()+(q.width()-self.width())//2
        preferred=q.restore_pos or q.pos()
        y=min(preferred.y(),g.bottom()+1-self.height()-q.pet_height)
        if not q.moved_drag():
            if y<preferred.y():q.restore_pos=preferred
            else:q.restore_pos=None
            q.move(q.x(),max(g.top(),y))
        self.move(max(g.left(),min(x,g.right()+1-self.width())),q.y()+q.pet_height)
        self.update()

    def paintEvent(self,event):self.owner.draw(self,event,True)
    def wheelEvent(self,event):self.owner.wheelEvent(event)
    def mousePressEvent(self,e):
        self.pressed=e.button()==Qt.LeftButton
        if e.button()==Qt.RightButton:self.owner.show_menu(e.globalPosition().toPoint())

    def mouseReleaseEvent(self,e):
        if not self.pressed or e.button()!=Qt.LeftButton:return
        self.pressed=False
        if e.position().y()>self.height()-42*self.scale_factor and e.position().x()>233*self.scale_factor:self.owner.refresh()
        elif e.position().y()<self.rows_top*self.scale_factor:self.owner.toggle_details()

    def event(self,e):
        if e.type()==QEvent.ToolTip:
            q=self.owner
            i=int((e.pos().y()/self.scale_factor-self.rows_top)//104)
            page=q.rows[q.page*q.per_page:(q.page+1)*q.per_page]
            if 0<=i<len(page):
                row=page[i]
                lines=[alias(row)]+[name+' 重置 '+reset(w) for name,w in windows(row)]
                QToolTip.showText(e.globalPos(),'\n'.join(lines),self)
            else:QToolTip.showText(e.globalPos(),assess(q.rows,q.failed,datetime.now().timestamp())[3],self)
            return True
        return super().event(e)

class Quota(QWidget):
    def __init__(self):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle('Token 粮仓')
        atlas=load_atlas()
        self.frames=[[atlas.copy(i*192,r*208,192,208) for i in range(n)]
                     for r,n in enumerate((6,8,8,4,5,8,6,6,6,8,8))]
        self.action=0; self.index=0; self.once=False; self.hover=False
        self.clock=QTimer(self,interval=170); self.clock.timeout.connect(self.animate); self.clock.start()
        self.setMouseTracking(True)
        self.nut_icons={}
        self.settings = QSettings(str(STATE / 'TokenGranary.ini'), QSettings.IniFormat)
        self.pet_scale=self.read_size('petScale',PET_SIZES)
        self.panel_scale=self.read_size('panelScale',PANEL_SIZES,DEFAULT_PANEL)
        self.restore_pos=None; self.per_page=5
        self.rows=[]; self.open=False; self.page=0; self.drag=None
        self.note='读取中'; self.failed=False; self.setCursor(Qt.PointingHandCursor)
        self.proc=QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert('TOKEN_GRANARY_CHILD', '1')
        self.proc.setProcessEnvironment(env)
        self.proc.finished.connect(self.received)
        self.proc.errorOccurred.connect(lambda *_:self.failure())
        self.timeout=QTimer(self,singleShot=True,interval=18000)
        self.timeout.timeout.connect(self.proc.kill)
        self.timer=QTimer(self,interval=30000); self.timer.timeout.connect(self.refresh)
        self.timer.start()
        screen=QApplication.primaryScreen().availableGeometry()
        self.move(self.settings.value('pos',QPoint(screen.right()-268,screen.top()+80)))
        self.details=Details(self)
        self.fit()
        self.apply_scale_request()
        self.scale_timer = QTimer(self, interval=1000)
        self.scale_timer.timeout.connect(self.apply_scale_request)
        self.scale_timer.start()
        self.refresh()

    def closeEvent(self, event):
        event.accept()
        QApplication.quit()

    def apply_scale_request(self):
        try:
            request = json.loads((STATE / 'scale.json').read_text(encoding='utf-8-sig'))
        except (OSError, ValueError, RecursionError):
            return
        if not isinstance(request, dict):
            return
        revision = request.get('revision')
        if not isinstance(revision, str) or not revision.strip():
            return
        if revision == self.settings.value('appliedScaleRevision'):
            return
        pet, panel = request.get('pet'), request.get('panel')
        if type(pet) is not int or pet not in PET_SIZES:
            return
        if type(panel) is not int or panel not in PANEL_SIZES:
            return
        self.set_sizes(pet, panel, save=False)
        self.settings.setValue('appliedScaleRevision', revision)
        self.save_sizes()

    def play(self,row,once=True):
        self.action=row; self.index=0; self.once=once
        self.clock.start(); self.update(0,0,self.width(),self.pet_height)

    def animate(self):
        pt=self.mapFromGlobal(QCursor.pos())-QPoint(self.width()//2,round(65*self.pet_scale))
        near=abs(pt.x())<47*self.pet_scale and -61*self.pet_scale<pt.y()<42*self.pet_scale
        if self.moved_drag():
            self.index=(self.index+1)%len(self.frames[self.action])
        elif self.once and self.index+1<len(self.frames[self.action]):
            self.index+=1
        elif near and not self.hover:
            self.play(4)
        elif not near and pt.x()**2+pt.y()**2<200**2:
            k=round(math.atan2(pt.x(),-pt.y())*8/math.pi)%16
            self.action=9+k//8; self.index=k%8; self.once=False
        else:
            row=7 if self.proc.state()!=QProcess.NotRunning else 6 if self.open else 0
            self.index=(self.index+1)%len(self.frames[row]) if self.action==row else 0
            self.action=row; self.once=False
        self.hover=near
        self.update(0,0,self.width(),self.pet_height)

    def moved_drag(self): return self.drag is not None and self.moved

    def refresh(self):
        if self.proc.state()!=QProcess.NotRunning: return
        if not self.moved_drag(): self.play(7)
        if not CLI.is_file():
            self.failure(); return
        self.stage=1; self.update(); self.timeout.start(); self.proc.start(str(CLI),['accounts','--json'])

    def failure(self):
        self.timeout.stop(); self.failed=True
        if not self.moved_drag(): self.play(5)
        if not self.rows: self.note='读取失败' if CLI.is_file() else '缺少 Magpie'
        self.fit(); self.update()

    def received(self,code,*args):
        self.timeout.stop()
        raw=bytes(self.proc.readAllStandardOutput()); self.proc.readAllStandardError()
        try:
            if code: raise ValueError
            data=json.loads(raw)
            if not isinstance(data,list): raise ValueError
            for a in data:
                if not isinstance(a.get('agent' if self.stage==1 else 'provider'),str): raise ValueError
                for label,w in windows(a): percent(w)
            if self.stage==1:
                self.accounts=data; self.stage=2; self.timeout.start()
                self.proc.start(str(CLI),['quota','--json']);return
            meta={(a['agent'],a['user']):a for a in self.accounts}
            data=[dict(a,agent=a['provider'],on=meta.get((a['provider'],a['user']),{}).get('on')) for a in data if a.get('kind')=='subscription']
            keys={(a['agent'],a['user']) for a in data}
            if any(k not in keys for k in meta if k[0]=='codex'):raise ValueError
            data.sort(key=lambda a:(a['agent']!='codex',-stamp(a.get('lastServedAt'))))
            self.rows=data; self.failed=False
            if self.open and not self.moved_drag():self.play(8)
            self.note=datetime.now().strftime('%H:%M') if data else '暂无订阅'
            self.page=min(self.page,self.pages()-1); self.fit(); self.update()
        except (ValueError,TypeError,KeyError,AttributeError): self.failure()

    def pages(self): return max(1,(len(self.rows)+self.per_page-1)//self.per_page)

    def read_size(self,key,choices,default=100):
        value=self.settings.value(key,default,type=int)
        return value/100 if value in choices else default/100

    def set_sizes(self,pet,panel,save=True):
        anchor=(self.restore_pos or self.pos())+QPoint(self.width()//2,self.pet_height)
        self.restore_pos=None
        if panel!=round(self.panel_scale*100):self.nut_icons.clear()
        self.pet_scale=pet/100; self.panel_scale=panel/100
        self.move(anchor-QPoint(max(round(268*self.panel_scale),round(96*self.pet_scale))//2,1+round(104*self.pet_scale)))
        self.fit()
        self.update()
        if save:self.save_sizes()

    def save_sizes(self):
        self.settings.setValue('petScale',round(self.pet_scale*100))
        self.settings.setValue('panelScale',round(self.panel_scale*100))
        self.settings.setValue('pos',self.restore_pos or self.pos())
        self.settings.sync()

    def fit(self):
        g=(QApplication.screenAt(self.pos()+QPoint(90,60)) or QApplication.primaryScreen()).availableGeometry()
        self.summary = assess(self.rows, self.failed, datetime.now().timestamp())
        self.warning = self.summary[4] != BLUE and (self.failed or bool(self.rows))
        self.summary_height = 164 + (28 if self.warning else 0)
        self.pet_height=1+round(104*self.pet_scale)
        self.resize(max(round(268*self.panel_scale),round(96*self.pet_scale)),self.pet_height+round(self.summary_height*self.panel_scale))
        self.move(max(g.left(),min(self.x(),g.right()+1-self.width())),max(g.top(),min(self.y(),g.bottom()+1-self.height())))
        if self.open:self.details.position()
        self.setToolTip('单击打开或关闭详情 · 拖动定位 · 右键菜单')

    def paintEvent(self,event):self.draw(self,event,False)

    def draw(self,target,event,detail_view):
        p=QPainter(target)
        def fill(x,y,w,h,color):
            p.fillRect(QRectF(x,y,w,h),QColor(color))
        ink,pale,gold,night=('#43261e','#43261e','#793811','#141729') if detail_view else ('#fff5dc','#c4cfe8','#ffce77','#141729')
        right=Qt.AlignRight; center=Qt.AlignHCenter
        font=QFont(PIXEL)
        scale=target.scale_factor if detail_view else self.panel_scale
        font.setPixelSize(round(24*scale))
        font.setStyleStrategy(QFont.NoAntialias if font.pixelSize()%12==0 else QFont.PreferAntialias)
        font.setHintingPreference(QFont.PreferNoHinting)
        p.setFont(font)
        def text(x,y,w,value,color=ink,align=Qt.AlignLeft,outline=False):
            p.save()
            area=p.transform().mapRect(QRectF(x,y,w,26)).toRect()
            p.resetTransform()
            rect=QRectF(area);flags=align|Qt.AlignVCenter
            w=area.width()
            value=str(value)
            fitted = p.font()
            while p.fontMetrics().horizontalAdvance(value) > w and fitted.pixelSize() > round(16*scale):
                fitted.setPixelSize(fitted.pixelSize()-1)
                p.setFont(fitted)
            value=p.fontMetrics().elidedText(value,Qt.ElideRight,w)
            p.setPen(QColor(night))
            for dx,dy in (OUTLINE if outline and not detail_view else ()):
                p.drawText(rect.translated(dx,dy),flags,value)
            p.setPen(QColor(color));p.drawText(rect,flags,value)
            p.restore()
        def panel(x,y,w,h,bg,edge,shade):
            fill(x,y,w,h,shade);fill(x,y,w-2,h-2,edge);fill(x+2,y+2,w-4,h-4,bg)
        def bar(x,y,w,kind,step=33):
            remaining=percent(w)[2]*5
            art=ACORN if kind==0 else WALNUT
            tr=p.transform();size=round(19*scale);height=round(23*scale)
            p.save();p.resetTransform()
            for n in range(5):
                levels=max(0,min(height,math.ceil(height*(remaining-n))))
                key=(kind,levels,detail_view,size,height)
                if key not in self.nut_icons:
                    sprite=QPixmap(size,height);sprite.fill(Qt.transparent);brush=QPainter(sprite)
                    empty=('#996233','#b47e44','#b47e44','#d5a66b','#d5a66b','#eabe80') if detail_view else ('#17172c','#404159','#404159','#686d84','#686d84','#83889f')
                    for py in range(height):
                        line=art[int((py+0.5)*len(art)/height)]
                        palette=PALETTES[kind] if py>=height-levels else empty
                        for px in range(size):
                            ch=line[int((px+0.5)*len(line)/size)]
                            if ch!='.':brush.fillRect(px,py,1,1,QColor(palette[int(ch)]))
                    brush.end()
                    self.nut_icons[key]=sprite
                p.drawPixmap(tr.map(QPoint(x+n*step,y)),self.nut_icons[key])
            p.restore()
        def quota_lines(row,x,y):
            for k,(label,w) in enumerate(windows(row)[:3]):
                top=y+k*28
                pct,color,_=percent(w)
                text(x,top,51,label,pale,outline=True)
                bar(x+43,top+1,w,k%2)
                text(x+207,top,59,pct,colors.get(color,ink),right,True)
        colors={RED:'#a4271a',ORANGE:'#914010',BLUE:gold} if detail_view else {RED:'#ff9999',ORANGE:'#ffbe73',BLUE:'#aadaff'}
        a,count,title,hint,col=self.summary
        if not self.rows and not self.failed and self.note=='读取中':
            count,title,hint,col='CODEX','读取中…','',MUTED
        if title=='余量低 · 可能中断':
            decision='可能中断 换 '+hint.split()[-1] if '建议换' in hint else '备号也偏低，可能中断' if '也偏低' in hint else '无备号，建议保存进度'
        elif title.startswith('接单号不可用'):decision='已耗尽 可换 '+hint.split()[-1]
        elif title.startswith('额度耗尽'):decision='已耗尽，可能中断'
        elif title=='当前用号未确认':decision='未确认 '+hint.replace('余量最多','优选')
        else:decision=title
        if detail_view:
            p.save();p.scale(target.scale_factor,target.scale_factor)
            H=target.logical_height
            panel(0,0,330,H,'#a45525','#f3a542','#5b2c21')
            panel(8,8,314,H-16,'#f7d99c','#623119','#ffcd77')
            for px in (3,321):
                for py in (5,target.rows_top-7,H-43,H-11):
                    fill(px,py,6,6,'#512b1f');fill(px,py,4,3,'#ffe299')
            p.restore()
        else:
            width=round(96*self.pet_scale)
            p.setRenderHint(QPainter.SmoothPixmapTransform,self.pet_scale not in (0.5,1,2))
            p.drawPixmap((self.width()-width)//2,1,width,self.pet_height-1,self.frames[self.action][self.index])
            if self.open or event.rect().bottom()<self.pet_height:
                p.end();return
        p.save()
        x=(self.width()-round(268*self.panel_scale))//2
        if detail_view:
            margin=round(12*target.scale_factor)
            x=max(margin,min(x+self.x()-target.x(),target.width()-round(268*scale)-margin))
        p.translate(x,round(12*scale)+(0 if detail_view else self.pet_height));p.scale(scale,scale)
        fill(0,0,268,self.summary_height-12,'#01000000')
        text(2,5,157,'最近消耗 '+(alias(a) if a else '—'),gold,outline=True)
        text(167,5,99,count.replace('有余量','可用'),ink,right,True)
        current=a or {'agent':'codex'}
        quota_lines(current,0,34)
        for k,(label,w) in enumerate(windows(current) if a else []):
            text(12,94+28*k,90,label+' 重置',gold,outline=True)
            text(104,94+28*k,151,reset_label(w),gold,right,True)
        if self.warning:
            text(1,150,266,decision,colors.get(col,ink),center,True)
        elif not a:
            text(1,94,266,decision,gold,center,True)
        p.restore()
        if detail_view:
            p.scale(target.scale_factor,target.scale_factor)
            rows=self.rows[self.page*self.per_page:(self.page+1)*self.per_page]
            if not rows:text(15,target.rows_top+36,300,self.note,gold,center)
            for i,row in enumerate(rows):
                y=target.rows_top+i*104;ws=windows(row)
                if row['agent']=='codex':
                    panel(17,y,296,100,'#ffe9b7' if row is a else '#f1c986','#af693a','#ffebaa')
                    fill(20,y+3,290,29,'#e7af64')
                    text(27,y+4,92,alias(row))
                    state=account_state(row,a)
                    text(116,y+4,185,state,'#a4271a' if '耗尽' in state else gold,right)
                    for k,(label,w) in enumerate(ws):
                        top=y+35+30*k
                        pct,color,_=percent(w)
                        text(23,top,28,label,ink)
                        bar(50,top+1,w,k,20)
                        text(154,top,46,pct,colors.get(color,ink),right)
                        p.save()
                        small=p.font();small.setPixelSize(round(18*scale));p.setFont(small)
                        text(202,top,104,reset_label(w),gold,right)
                        p.restore()
                else:
                    fill(18,y+1,294,3,'#b17140')
                    text(21,y+11,151,row['agent'].title(),gold)
                    for j,(label,w) in enumerate(sorted(ws,key=lambda item:item[0]!='合计')[:3]):
                        pct,c,_=percent(w)
                        text(174 if j!=1 else 21,y+(11 if j==0 else 41),135,label+' '+pct,colors.get(c,ink),right if j!=1 else Qt.AlignLeft)
                    if not ws:text(21,y+41,282,'暂无数据',gold)
            footer='滚轮 %s/%s'%(self.page+1,self.pages()) if self.pages()>1 else '更新 '+self.note
            text(21,H-38,210,'数据待更新' if self.failed else footer,gold)
            text(241,H-38,68,'刷新',gold,right)
        p.end()

    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton:
            self.drag=(e.globalPosition().toPoint(),self.pos()); self.moved=False
        elif e.button()==Qt.RightButton:
            self.show_menu(e.globalPosition().toPoint())

    def show_menu(self,pos):
        menu=QMenu(self)
        menu.addAction('收起额度详情' if self.open else '查看额度详情',self.toggle_details)
        menu.addAction('立即刷新',self.refresh)
        menu.addSeparator()
        def add_scale(label,choices,current,is_pet):
            action=QWidgetAction(menu)
            row=QWidget(menu);layout=QHBoxLayout(row)
            layout.setContentsMargins(12,5,12,5)
            layout.addWidget(QLabel(label,row))
            slider=QSlider(Qt.Horizontal,row)
            slider.setAccessibleName(label)
            slider.setRange(choices.start,choices.stop-1)
            slider.setSingleStep(1);slider.setPageStep(5)
            slider.setValue(round(current*100));slider.setFixedWidth(156)
            slider.setStyleSheet('QSlider::groove:horizontal{height:6px;background:#d8b17a;border:1px solid #966139} QSlider::sub-page:horizontal{background:#ac5d28} QSlider::handle:horizontal{width:12px;margin:-6px 0;background:#ffda91;border:2px solid #703b1d}')
            number=QLabel(f'{slider.value()}%',row);number.setAlignment(Qt.AlignRight|Qt.AlignVCenter)
            number.setFixedWidth(number.fontMetrics().horizontalAdvance('200%')+6)
            layout.addWidget(slider);layout.addWidget(number)
            def preview(value):
                number.setText(f'{value}%')
                pet=value if is_pet else round(self.pet_scale*100)
                panel=round(self.panel_scale*100) if is_pet else value
                self.set_sizes(pet,panel,save=False)
            slider.valueChanged.connect(preview)
            slider.sliderReleased.connect(self.save_sizes)
            action.setDefaultWidget(row);menu.addAction(action)
        add_scale('松鼠大小',PET_SIZES,self.pet_scale,True)
        add_scale('面板大小',PANEL_SIZES,self.panel_scale,False)
        menu.addAction('恢复默认大小',lambda:self.set_sizes(100,DEFAULT_PANEL))
        menu.addSeparator();menu.addAction('退出浮窗',QApplication.quit)
        menu.exec(pos)
        self.save_sizes()
        menu.deleteLater()

    def mouseMoveEvent(self,e):
        if self.drag:
            d=e.globalPosition().toPoint()-self.drag[0]
            if d.manhattanLength()>4:self.moved=True
            if self.moved:
                row=1 if d.x()>=0 else 2
                if row!=self.action:self.play(row,False)
                self.restore_pos=None
                self.move(self.drag[1]+d)
                if self.open:self.details.position()

    def mouseReleaseEvent(self,e):
        if not self.drag or e.button()!=Qt.LeftButton:return
        self.drag=None
        if self.moved:
            self.play(0,False); self.fit(); self.settings.setValue('pos',self.restore_pos if self.restore_pos is not None else self.pos())
        else:self.toggle_details()

    def toggle_details(self):
        self.open=not self.open
        self.page=0
        if self.open:self.details.position()
        self.details.setVisible(self.open)
        if not self.open and self.restore_pos is not None:
            self.move(self.restore_pos)
            self.restore_pos=None
            self.fit()
        self.play(3 if self.open else 4)
        self.update()

    def wheelEvent(self,e):
        if self.open:self.page=max(0,min(self.pages()-1,self.page-(1 if e.angleDelta().y()>0 else -1)));self.details.update()


def watch_launcher(app, args):
    if not args.stdin_eof_exit and args.parent_pid is None:
        return True
    parent = None
    try:
        if args.parent_pid is not None:
            if not 0 < args.parent_pid <= 0xffffffff:
                return False
            parent = win.OpenProcess(win.SYNCHRONIZE, False, args.parent_pid)
            app.aboutToQuit.connect(lambda: win.CloseHandle(parent))
        pipe = win.GetStdHandle(win.STD_INPUT_HANDLE) if args.stdin_eof_exit else None
    except OSError:
        return False

    def check():
        try:
            if parent and win.WaitForSingleObject(parent, 0) != win.WAIT_TIMEOUT:
                app.quit()
                return
            if args.stdin_eof_exit:
                win.PeekNamedPipe(pipe, 0)
        except (OSError, TypeError):
            app.quit()

    timer = QTimer(app, interval=250)
    timer.timeout.connect(check)
    timer.start()
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--parent-pid', type=int)
    parser.add_argument('--stdin-eof-exit', action='store_true')
    args = parser.parse_args()
    STATE.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(STATE / 'TokenGranary.lock'))
    if not lock.tryLock(0):
        return 0
    try:
        app = QApplication([sys.argv[0]])
        app.setApplicationName('TokenGranary')
        if not watch_launcher(app, args):
            return 0
        app.setWindowIcon(QIcon(str(ASSETS / 'granary.ico')))
        QFontDatabase.addApplicationFont(str(ASSETS / 'pixel.ttf'))
        window = Quota()
        window.show()
        return app.exec()
    finally:
        lock.unlock()


if __name__ == '__main__':
    sys.exit(main())
