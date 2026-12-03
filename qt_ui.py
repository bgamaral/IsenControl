"""Shared Qt design system, color palette and live pump visualization."""
import colorsys
from pathlib import Path
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
from i18n import tr
from isencontrol_core import APP_DIR, normalize_color

ASSETS = APP_DIR/"assets"
BG, SURFACE, BORDER, TEXT, MUTED, ACCENT = "#0B1020", "#141D30", "#29364F", "#EDF3FF", "#94A6C4", "#86A8FF"


class LanguageBus(C.QObject):
    changed = C.Signal()


LANGUAGE_CHANGED = LanguageBus()

STYLE = '''
QWidget { color:#EDF3FF; font-size:13px; }
QMainWindow,QDialog { background:#0B1020; }
QLabel { background:transparent; }
QLabel#Muted { color:#94A6C4; }
QLabel#Heading { font-size:17px; font-weight:600; }
QLabel#Brand { font-size:28px; font-weight:700; }
QFrame#Card { background:#141D30; border:1px solid #29364F; border-radius:16px; }
QScrollArea { border:0; background:transparent; }
QScrollArea>QWidget>QWidget { background:transparent; }
QPushButton { background:#1D2A43; border:1px solid #344560; border-radius:10px; padding:10px 15px; font-weight:500; min-height:18px; }
QPushButton:hover { background:#293B5B; border-color:#5975A3; }
QPushButton:pressed { background:#31496D; }
QPushButton:disabled { color:#64748B; background:#131D30; border-color:#263147; }
QPushButton:focus { border-color:#86A8FF; }
QPushButton#Primary { background:#86A8FF; color:#0B1020; border-color:#86A8FF; font-weight:600; }
QPushButton#Primary:hover { background:#A8C0FF; border-color:#A8C0FF; }
QPushButton#Nav { background:transparent; border:1px solid transparent; border-radius:10px; padding:8px 5px; color:#94A6C4; font-weight:500; }
QPushButton#Nav:hover { background:#172238; }
QPushButton#Nav:checked { background:#243858; color:#EDF3FF; border:1px solid #3A5279; font-weight:500; }
QLineEdit,QComboBox,QDoubleSpinBox,QSpinBox { background:#0D1628; border:1px solid #344560; border-radius:9px; padding:9px; min-height:20px; selection-background-color:#4269A7; }
QLineEdit:focus,QComboBox:focus,QDoubleSpinBox:focus,QSpinBox:focus { border-color:#86A8FF; }
QComboBox::drop-down { border:0; width:24px; }
QComboBox QAbstractItemView { background:#172238; color:#EDF3FF; selection-background-color:#304B75; border:1px solid #344560; padding:5px; outline:0; }
QPlainTextEdit { background:#0D1628; color:#B7C9E4; border:1px solid #29364F; border-radius:10px; padding:12px; }
QMenu { background:#141D30; border:1px solid #344560; padding:5px; }
QMenu::item { padding:10px 24px; border-radius:5px; }
QMenu::item:selected { background:#2C4366; }
QScrollBar:vertical { width:8px; background:transparent; margin:0; }
QScrollBar::handle:vertical { background:#344560; border-radius:4px; min-height:25px; }
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical { height:0; }
QToolTip { background:#1D2A43; color:#EDF3FF; border:1px solid #344560; padding:6px; }
'''


def setup_style(app):
    app.setStyle("Fusion")
    palette = G.QPalette()
    for role, color in ((G.QPalette.ColorRole.Window, BG),
                        (G.QPalette.ColorRole.WindowText, TEXT),
                        (G.QPalette.ColorRole.Base, "#0D1628"),
                        (G.QPalette.ColorRole.AlternateBase, SURFACE),
                        (G.QPalette.ColorRole.Text, TEXT),
                        (G.QPalette.ColorRole.Button, SURFACE),
                        (G.QPalette.ColorRole.ButtonText, TEXT),
                        (G.QPalette.ColorRole.Highlight, "#4269A7"),
                        (G.QPalette.ColorRole.HighlightedText, TEXT)):
        palette.setColor(role, G.QColor(color))
    app.setPalette(palette)
    font_path = APP_DIR/"fonts/IsenControlCJK.otf"
    if font_path.exists():
        G.QFontDatabase.addApplicationFont(str(font_path))
    font = G.QFont()
    font.setFamily("IsenControl UI CJK" if font_path.exists() else "DejaVu Sans")
    font.setPointSize(10)
    app.setFont(font)
    app.setStyleSheet(STYLE)


def label(text="", muted=False, heading=False):
    widget = W.QLabel(text)
    widget.setWordWrap(True)
    widget.setObjectName("Heading" if heading else "Muted" if muted else "")
    widget.setTextInteractionFlags(C.Qt.TextInteractionFlag.TextSelectableByMouse)
    return widget


def scroll(widget):
    area = W.QScrollArea()
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(C.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setFrameShape(W.QFrame.Shape.NoFrame)
    area.setWidget(widget)
    return area


class ClickComboBox(W.QComboBox):
    """Scroll the surrounding page instead of changing the selected value."""
    def wheelEvent(self, event):
        event.ignore()


class ClickDoubleSpinBox(W.QDoubleSpinBox):
    def wheelEvent(self, event):
        event.ignore()


class Switch(W.QCheckBox):
    """Painted switch: no platform checkbox hover or native white rectangle."""
    def sizeHint(self):
        return C.QSize(50+self.fontMetrics().horizontalAdvance(self.text()), max(28, self.fontMetrics().height()+6))

    def paintEvent(self, event):
        painter = G.QPainter(self)
        painter.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        y = (self.height()-20)/2
        active = self.isChecked()
        color = "#A8C0FF" if active and self.underMouse() else ACCENT if active else "#425675" if self.underMouse() else "#2B3B55"
        painter.setPen(C.Qt.PenStyle.NoPen)
        painter.setBrush(G.QColor(color))
        painter.drawRoundedRect(C.QRectF(0,y,36,20),10,10)
        painter.setBrush(G.QColor("#0B1020" if active else "#D3DEF0"))
        painter.drawEllipse(C.QRectF(18 if active else 2,y+2,16,16))
        painter.setPen(G.QColor(TEXT if self.isEnabled() else MUTED))
        painter.drawText(C.QRect(48,0,self.width()-48,self.height()), C.Qt.AlignmentFlag.AlignVCenter, self.text())

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update()


class ColorButton(W.QPushButton):
    def __init__(self, color, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(150)
        self.setIconSize(C.QSize(32,22))
        self.set_color(color)
        LANGUAGE_CHANGED.changed.connect(self.retranslate)
        self.retranslate()

    def set_color(self, color):
        self.color = normalize_color(color)
        pixmap = G.QPixmap(36,26)
        pixmap.fill(C.Qt.GlobalColor.transparent)
        painter = G.QPainter(pixmap)
        painter.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        painter.setPen(G.QPen(G.QColor("#8FA1BF"),1))
        painter.setBrush(G.QColor(self.color))
        painter.drawRoundedRect(C.QRectF(1,1,34,24),6,6)
        painter.end()
        self.setIcon(G.QIcon(pixmap))

    def retranslate(self):
        self.setText(tr("change_color"))


class SVPalette(W.QWidget):
    changed = C.Signal(float,float)
    def __init__(self):
        super().__init__()
        self.hue,self.saturation,self.value=0.5,1.0,1.0
        self.setMinimumSize(260,190)
        self.setSizePolicy(W.QSizePolicy.Policy.Expanding,W.QSizePolicy.Policy.Expanding)

    def paintEvent(self,event):
        painter=G.QPainter(self)
        painter.fillRect(self.rect(),G.QColor.fromHsvF(self.hue,1,1))
        white=G.QLinearGradient(0,0,self.width(),0)
        white.setColorAt(0,G.QColor("white"));white.setColorAt(1,G.QColor(255,255,255,0))
        painter.fillRect(self.rect(),white)
        black=G.QLinearGradient(0,0,0,self.height())
        black.setColorAt(0,G.QColor(0,0,0,0));black.setColorAt(1,G.QColor("black"))
        painter.fillRect(self.rect(),black)
        painter.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        painter.setPen(G.QPen(G.QColor("white"),2));painter.setBrush(C.Qt.BrushStyle.NoBrush)
        painter.drawEllipse(C.QPointF(self.saturation*(self.width()-1),(1-self.value)*(self.height()-1)),6,6)

    def select(self,event):
        self.saturation=min(1,max(0,event.position().x()/max(1,self.width()-1)))
        self.value=1-min(1,max(0,event.position().y()/max(1,self.height()-1)))
        self.changed.emit(self.saturation,self.value);self.update()

    def mousePressEvent(self,event):self.select(event)
    def mouseMoveEvent(self,event):
        if event.buttons() & C.Qt.MouseButton.LeftButton:self.select(event)


class HueBar(W.QWidget):
    changed=C.Signal(float)
    def __init__(self):
        super().__init__();self.hue=0.5;self.setFixedHeight(28)

    def paintEvent(self,event):
        painter=G.QPainter(self);painter.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        gradient=G.QLinearGradient(8,0,self.width()-8,0)
        for step in range(7):gradient.setColorAt(step/6,G.QColor.fromHsvF(min(step/6,0.99999),1,1))
        painter.setPen(C.Qt.PenStyle.NoPen);painter.setBrush(gradient)
        painter.drawRoundedRect(C.QRectF(8,10,self.width()-16,8),4,4)
        painter.setPen(G.QPen(G.QColor("white"),2));painter.setBrush(G.QColor.fromHsvF(self.hue,1,1))
        painter.drawEllipse(C.QPointF(8+self.hue*(self.width()-16),14),9,9)

    def select(self,event):
        self.hue=min(0.99999,max(0,(event.position().x()-8)/max(1,self.width()-16)))
        self.changed.emit(self.hue);self.update()

    def mousePressEvent(self,event):self.select(event)
    def mouseMoveEvent(self,event):
        if event.buttons() & C.Qt.MouseButton.LeftButton:self.select(event)


class ColorDialog(W.QDialog):
    def __init__(self,color,parent=None):
        super().__init__(parent)
        self.setMinimumSize(500,380)
        self.color=normalize_color(color)
        root=W.QVBoxLayout(self);root.setContentsMargins(22,22,22,22);root.setSpacing(16)
        row=W.QHBoxLayout();self.preview=W.QFrame();self.preview.setFixedWidth(90)
        self.palette=SVPalette();row.addWidget(self.preview);row.addWidget(self.palette,1);root.addLayout(row,1)
        self.hue=HueBar();root.addWidget(self.hue)
        hexrow=W.QHBoxLayout();hexrow.addWidget(label("HEX"))
        self.hex_input=W.QLineEdit(self.color);self.hex_input.setMaxLength(7)
        hexrow.addWidget(self.hex_input,1);self.copy_button=W.QPushButton();hexrow.addWidget(self.copy_button);root.addLayout(hexrow)
        self.error=label("",muted=True);root.addWidget(self.error)
        actions=W.QHBoxLayout();actions.addStretch();self.cancel_button=W.QPushButton();self.apply_button=W.QPushButton();self.apply_button.setObjectName("Primary")
        actions.addWidget(self.cancel_button);actions.addWidget(self.apply_button);root.addLayout(actions)
        self.palette.changed.connect(self.from_sv);self.hue.changed.connect(self.from_hue);self.hex_input.textEdited.connect(self.from_hex)
        self.copy_button.clicked.connect(lambda:W.QApplication.clipboard().setText(self.color))
        self.cancel_button.clicked.connect(self.reject);self.apply_button.clicked.connect(self.submit);self.hex_input.returnPressed.connect(self.submit)
        LANGUAGE_CHANGED.changed.connect(self.retranslate);self.retranslate();self.set_color(self.color)

    def retranslate(self):
        self.setWindowTitle(tr("choose_color"));self.copy_button.setText(tr("copy"));self.cancel_button.setText(tr("cancel"));self.apply_button.setText(tr("apply"))

    def set_color(self,color,update_hex=True):
        self.color=normalize_color(color)
        q=G.QColor(self.color);h,s,v,_=q.getHsvF();h=self.hue.hue if h<0 else h
        self.palette.hue,self.palette.saturation,self.palette.value=h,s,v;self.hue.hue=h
        self.preview.setStyleSheet(f"background:{self.color};border:1px solid #4B5E7D;border-radius:10px;")
        if update_hex:self.hex_input.setText(self.color)
        self.palette.update();self.hue.update();self.error.clear()

    def from_sv(self,s,v):self.set_color(G.QColor.fromHsvF(self.hue.hue,s,v).name())
    def from_hue(self,h):self.set_color(G.QColor.fromHsvF(h,self.palette.saturation,self.palette.value).name())
    def from_hex(self,text):
        try:self.set_color(text,False)
        except ValueError:self.error.setText(tr("invalid_color"))

    def submit(self):
        try:self.set_color(self.hex_input.text())
        except ValueError:self.error.setText(tr("invalid_color"));return
        self.accept()


class PumpPreview(W.QWidget):
    def __init__(self):
        super().__init__()
        base=G.QImage(str(ASSETS/"pump-preview.png")).convertToFormat(G.QImage.Format.Format_ARGB32)
        self.base=base.copy();self.mask=G.QImage(base.size(),G.QImage.Format.Format_ARGB32)
        self.mask.fill(C.Qt.GlobalColor.transparent)
        for y in range(base.height()):
            for x in range(base.width()):
                pixel=base.pixelColor(x,y);r,g,b=pixel.red(),pixel.green(),pixel.blue()
                if r>6 and b>6 and r>g*1.08 and b>g*1.08:
                    self.base.setPixelColor(x,y,G.QColor(0,0,0,pixel.alpha()))
                    self.mask.setPixelColor(x,y,G.QColor(255,255,255,round(max(r,b)*pixel.alpha()/255)))
        self.tint=self.mask.copy();self.last_color=None
        self.brightness=100.0
        self.sample={"temperature":None,"fan":None,"pump":None}
        self.setMinimumSize(300,300)
        self.setSizePolicy(W.QSizePolicy.Policy.Expanding,W.QSizePolicy.Policy.Expanding)

    def sizeHint(self):return C.QSize(450,450)

    def update_values(self,sample):self.sample=sample;self.update()

    def update_brightness(self,value):
        self.brightness=max(0.0,min(100.0,float(value)));self.update()

    def update_color(self,color):
        if not color or color==self.last_color:return
        self.last_color=color;self.tint=self.mask.copy()
        painter=G.QPainter(self.tint);painter.setCompositionMode(G.QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(self.tint.rect(),G.QColor(color));painter.end();self.update()

    def paintEvent(self,event):
        painter=G.QPainter(self);painter.setRenderHint(G.QPainter.RenderHint.Antialiasing);painter.setRenderHint(G.QPainter.RenderHint.SmoothPixmapTransform)
        side=min(self.width(),self.height());x=(self.width()-side)/2;y=(self.height()-side)/2;rect=C.QRectF(x,y,side,side)
        painter.drawImage(rect,self.base)
        painter.save();painter.setOpacity(self.brightness/100);painter.drawImage(rect,self.tint);painter.restore()
        painter.setPen(G.QColor("white"));scale=side/500
        for key,cx,cy,size in (("fan",149,219,22),("pump",260,219,22),("temperature",194,317,40)):
            value=self.sample.get(key);text="—" if value is None else f"{value:.1f}" if key=="temperature" else str(value)
            font=G.QFont("DejaVu Sans");font.setPixelSize(max(10,round(size*scale)));font.setBold(True);painter.setFont(font)
            box=C.QRectF(x+(cx-75)*scale,y+(cy-30)*scale,150*scale,60*scale)
            painter.drawText(box,C.Qt.AlignmentFlag.AlignCenter,text)
