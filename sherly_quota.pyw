import json, sys, os, math
from pathlib import Path
from datetime import datetime
from PySide6.QtCore import Qt, QRectF, QPoint, QTimer, QProcess, QSettings, QLockFile
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap, QCursor
from PySide6.QtWidgets import QApplication, QWidget, QMenu

ROOT = Path(__file__).resolve().parent
CLI = Path(os.environ['LOCALAPPDATA'])/'Programs/magpie/magpie.com'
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
    except (KeyError,ValueError,TypeError): return '—'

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

ACORN=('.00.0.','022000','012110','000000','032210','.0210.','..00..')
WALNUT=('..00..','.0230.','032220','021320','012210','.0110.','..00..')
PALETTES=(('#532c21','#a55025','#e28a3a','#ffe298'),('#422f4a','#895453','#c58158','#ffcf86'))

def acorn_icon():
    image = QPixmap(64, 64)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    for y, line in enumerate(ACORN):
        for x, key in enumerate(line):
            if key != '.':
                painter.fillRect(8 + 8*x, 4 + 8*y, 8, 8, QColor(PALETTES[0][int(key)]))
    painter.end()
    return image


def load_frames():
    path = ROOT / 'pet.png'
    atlas = QPixmap(str(path)) if path.is_file() else QPixmap()
    if (atlas.width(), atlas.height()) == (1536, 2288):
        return [[atlas.copy(i*192, r*208, 192, 208).scaled(96, 104) for i in range(n)]
                for r, n in enumerate((6, 8, 8, 4, 5, 8, 6, 6, 6, 8, 8))]
    return [[acorn_icon()]]


class Quota(QWidget):
    def __init__(self):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle('Sherly · 订阅额度')
        self.frames=load_frames()
        self.custom_pet=len(self.frames)>1
        self.action=0; self.index=0; self.once=False; self.hover=False
        self.clock=QTimer(self,interval=170); self.clock.timeout.connect(self.animate)
        if self.custom_pet: self.clock.start()
        self.setMouseTracking(True)
        self.settings = QSettings('Sherly','QuotaPublic')
        self.rows=[]; self.open=False; self.page=0; self.drag=None
        self.note='读取中'; self.failed=False; self.setCursor(Qt.PointingHandCursor)
        self.proc=QProcess(self)
        self.proc.finished.connect(self.received)
        self.proc.errorOccurred.connect(lambda *_:self.failure())
        self.timeout=QTimer(self,singleShot=True,interval=18000)
        self.timeout.timeout.connect(self.proc.kill)
        self.timer=QTimer(self,interval=30000); self.timer.timeout.connect(self.refresh)
        self.timer.start()
        screen=QApplication.primaryScreen().availableGeometry()
        self.move(self.settings.value('pos',QPoint(screen.right()-268,screen.top()+80)))
        self.fit(); self.refresh()

    def play(self,row,once=True):
        if not self.custom_pet: return
        self.action=row; self.index=0; self.once=once
        self.clock.start(); self.update(self.width()//2-49,0,98,105)

    def animate(self):
        pt=self.mapFromGlobal(QCursor.pos())-QPoint(self.width()//2,65)
        near=abs(pt.x())<47 and -61<pt.y()<42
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
        self.update(self.width()//2-49,0,98,105)

    def moved_drag(self): return self.drag is not None and self.moved

    def refresh(self):
        if self.proc.state()!=QProcess.NotRunning: return
        if not self.moved_drag(): self.play(7)
        if not CLI.is_file():
            self.note='缺少 Magpie'; self.failure(); return
        self.stage=1; self.update(); self.timeout.start(); self.proc.start(str(CLI),['accounts','--json'])

    def failure(self):
        self.timeout.stop(); self.failed=True
        if not self.moved_drag(): self.play(5)
        if not self.rows: self.note='读取失败' if CLI.is_file() else '缺少 Magpie'
        self.update()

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

    def pages(self): return max(1,(len(self.rows)+4)//5)

    def fit(self):
        g=(QApplication.screenAt(self.pos()+QPoint(90,60)) or QApplication.primaryScreen()).availableGeometry()
        right=self.x()+self.width() if self.width() in (246,356) else self.x()+246
        self.resize(356 if self.open else 246, (304+64*min(5,len(self.rows)) if self.open else 215) - (0 if self.custom_pet else 40))
        self.move(max(g.left(),min(right,g.right()+1)-self.width()),max(g.top(),min(self.y(),g.bottom()+1-self.height())))
        self.setToolTip('单击收起 · 右键菜单' if self.open else '最近接单依据 Magpie 全局记录，非当前任务绑定。两项均有剩余才计入，≤10% 警告，≤20% 且备号不足时提醒。单击展开 · 右键菜单')

    def paintEvent(self,event):
        p=QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        def fill(x,y,w,h,color):
            p.fillRect(QRectF(x,y,w,h),QColor(color))
        def text(x,y,w,value,size=15,c=INK,bold=False,align=Qt.AlignLeft):
            value=str(value)
            f=QFont('Microsoft YaHei UI'); f.setPixelSize(size); f.setBold(bold)
            p.setFont(f); p.setPen(QColor(c))
            p.drawText(QRectF(x,y,w,24),align|Qt.AlignVCenter,p.fontMetrics().elidedText(value,Qt.ElideRight,w))
        def nuts(x,y,w,kind,step=14):
            value=percent(w)[2]*10
            art=ACORN if kind==0 else WALNUT
            for n in range(10):
                amount=max(0,min(1,value-n))
                for j,line in enumerate(art):
                    for i,key in enumerate(line):
                        if key=='.':continue
                        dx=x+n*step+i*2; dy=y+j*2
                        lit=amount>0 and j>=7-math.ceil(7*amount)
                        c=PALETTES[kind][int(key)] if lit else '#8693aa' if key=='0' else '#cbd3df'
                        fill(dx,dy,2,2,c)
        right=Qt.AlignRight; center=Qt.AlignHCenter
        a,count,title,hint,col=assess(self.rows,self.failed,datetime.now().timestamp())
        if not self.rows and not self.failed and self.note=='读取中':
            count,title,hint,col='CODEX','读取中…','',MUTED
        W=self.width()
        if self.custom_pet:
            p.drawPixmap((W-96)//2,1,self.frames[self.action][self.index])
        else:
            p.drawPixmap((W-64)//2,1,self.frames[0][0])
        top=105 if self.custom_pet else 65
        if event.rect().bottom()<top:
            p.end();return
        p.translate(0,top)
        if not self.rows and self.failed:
            title='检查 Magpie 安装' if not CLI.is_file() else '读取失败 · 请刷新'
        fill(0,0,W,self.height()-top,PAPER)
        fill(0,0,W,2,'#ffffff');fill(0,2,2,self.height()-top-4,'#ced6e1')
        fill(W-2,2,2,self.height()-top-4,'#74819b');fill(0,self.height()-top-2,W,2,'#515e79')
        fill(2,2,W-4,25,'#22506b96')
        text(9,2,137,'最近接单 '+(alias(a) if a else '—'),15,INK,True)
        text(W-101,2,92,count,15,MUTED,False,right)
        for i,(label,w) in enumerate(windows(a or {'agent':'codex'})):
            pct,color,_=percent(w);y=29+26*i
            text(10,y,32,'5h' if i==0 else '周',16,INK,True)
            nuts(39,y+5,w,i)
            text(177,y,60,pct,19,color,True,right)
            if self.open:text(239,y,106,reset(w),15,MUTED,False,right)
        if title=='余量低 · 可能中断':
            decision='可能中断，换 '+hint.split()[-1] if '建议换' in hint else '备号也偏低，可能中断' if '也偏低' in hint else '无备号，建议保存进度'
        elif title.startswith('接单号不可用'):decision='已用尽，未接续就换 '+hint.split()[-1]
        elif title.startswith('额度耗尽'):decision='已耗尽，可能中断'
        elif title=='当前用号未确认':decision='用号未确认 · '+hint
        else:decision=title
        text(9,81,W-18,decision,16,col,True,center)
        if self.open:
            served=stamp(a.get('lastServedAt'))
            detail=hint
            if title in ('余量低 · 可能中断','接单号不可用 · 可能中断','当前用号未确认') and served:
                detail='最近接单时间  '+datetime.fromtimestamp(served).strftime('%m/%d %H:%M:%S')
            text(9,107,338,detail,15,MUTED,False,center)
            fill(2,133,352,31,'#24506b96')
            text(11,136,100,'订阅账号',15,INK,True)
            text(116,136,110,'5h 剩余',15,INK,True,center)
            text(235,136,110,'周剩余',15,INK,True,center)
            for i,row in enumerate(self.rows[self.page*5:self.page*5+5]):
                y=165+i*64; ws=windows(row)
                if row is a:fill(2,y,4,62,BLUE)
                if row['agent']=='codex':
                    text(11,y+3,102,alias(row),17,INK,True)
                    state='已停用' if row.get('on') is False else '最近接单' if row is a else 'Codex'
                    text(11,y+28,102,state,15,MUTED)
                    for k,(x,(_,w)) in enumerate(zip((116,235),ws)):
                        pct,color,_=percent(w)
                        text(x,y+1,110,pct,17,color,True,center)
                        p.save();p.translate(x+4,y+24);p.scale(.75,1);nuts(0,0,w,k);p.restore()
                        text(x,y+38,110,reset(w),15,MUTED,False,center)
                else:
                    text(11,y+2,200,row['agent'].title()+'  '+alias(row),15,INK,True)
                    if not ws:text(11,y+27,300,'暂无数据')
                    for j,(name,w) in enumerate(ws[:3]):
                        pct,color,_=percent(w);x=11+j*115
                        text(x,y+27,108,name+' '+pct,15,color,True)
                    if ws:text(210,y+2,135,reset(ws[0][1]),15,MUTED,False,right)
                fill(10,y+62,336,1,'#46536a90')
            y=self.height()-top-29
            footer='滚轮翻页 %s/%s'%(self.page+1,self.pages()) if self.pages()>1 else '下排为重置时间'
            text(10,y,265,footer+'  ·  '+('旧数据' if self.failed else self.note),15,MUTED)
            text(277,y,68,'刷新',15,BLUE,True,right)
        p.end()

    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton:
            self.drag=(e.globalPosition().toPoint(),self.pos()); self.moved=False
        elif e.button()==Qt.RightButton:
            menu=QMenu(self);menu.addAction('立即刷新',self.refresh);menu.addAction('退出浮窗',QApplication.quit)
            menu.exec(e.globalPosition().toPoint());menu.deleteLater()

    def mouseMoveEvent(self,e):
        if self.drag:
            d=e.globalPosition().toPoint()-self.drag[0]
            if d.manhattanLength()>4:self.moved=True
            if self.moved:
                row=1 if d.x()>=0 else 2
                if row!=self.action:self.play(row,False)
                self.move(self.drag[1]+d)

    def mouseReleaseEvent(self,e):
        if not self.drag or e.button()!=Qt.LeftButton:return
        self.drag=None
        if self.moved:
            self.play(0,False); self.fit(); self.settings.setValue('pos',self.pos()+QPoint(self.width()-246,0))
        elif self.open and e.position().y()>self.height()-34 and e.position().x()>276:self.refresh()
        else:
            self.open=not self.open;self.page=0;self.fit();self.play(3 if self.open else 4);self.update()

    def wheelEvent(self,e):
        if self.open:self.page=max(0,min(self.pages()-1,self.page-(1 if e.angleDelta().y()>0 else -1)));self.update()

if __name__=='__main__':
    app=QApplication(sys.argv);app.setWindowIcon(QIcon(acorn_icon()))
    lock=QLockFile(str(ROOT/'sherly_quota.lock'))
    if lock.tryLock(0):
        window=Quota();window.show();app.exec();lock.unlock()
