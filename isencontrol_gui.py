#!/usr/bin/env python3
"""IsenControl Qt desktop application. --preview disables all hardware output."""
import argparse
import copy
import fcntl
import os
import queue
import signal
import sys
from pathlib import Path

from PySide6 import QtCore as C, QtGui as G, QtWidgets as W, QtNetwork as N
import isengard_smart as driver
import isencontrol_core as core
from i18n import LANGUAGES, Message, UserError, get_language, set_language, tr
from isencontrol_engine import Engine
from rgb_backends import available_interfaces
from qt_ui import ASSETS, LANGUAGE_CHANGED, ClickComboBox, ClickDoubleSpinBox, ColorButton, ColorDialog, PumpPreview, Switch, label, scroll, setup_style


class Application(W.QMainWindow):
    def __init__(self, preview=False, autostart=True, start_hidden=False):
        super().__init__()
        self.preview=preview;self.exiting=False;self.pending_hidden=start_hidden
        self.events=queue.Queue();self.bindings=[];self.last_status={};self.building=True
        try:
            self.config=core.load_config();self.config_error=False
        except (OSError,ValueError,KeyError,TypeError):
            self.config=copy.deepcopy(core.DEFAULT_CONFIG)
            self.config['display']['enabled']=self.config['rgb']['enabled']=False;self.config_error=True
        set_language(self.config['language'])
        self.setWindowTitle('IsenControl');self.setWindowIcon(G.QIcon(str(ASSETS/'logo-128.png')))
        self.setMinimumSize(980,640)
        screen=W.QApplication.primaryScreen().availableGeometry()
        self.resize(min(1200,max(980,screen.width()-40)),min(880,max(640,screen.height()-50)))
        central=W.QWidget();self.setCentralWidget(central)
        root=W.QVBoxLayout(central);root.setContentsMargins(24,20,24,18);root.setSpacing(18)
        header=W.QHBoxLayout();logo=W.QLabel();logo.setPixmap(G.QPixmap(str(ASSETS/'logo-64.png')).scaled(50,50,C.Qt.AspectRatioMode.KeepAspectRatio,C.Qt.TransformationMode.SmoothTransformation));header.addWidget(logo)
        titles=W.QVBoxLayout();brand=label('IsenControl');brand.setObjectName('Brand');titles.addWidget(brand);header.addLayout(titles);header.addStretch()
        self.auto_start=Switch();self.bind(self.auto_start,'auto_start');self.auto_start.setChecked(core.autostart_path().exists());self.auto_start.toggled.connect(self.toggle_autostart);header.addWidget(self.auto_start)
        root.addLayout(header)
        splitter=W.QSplitter(C.Qt.Orientation.Horizontal);splitter.setChildrenCollapsible(False);splitter.setHandleWidth(16)
        left=W.QWidget();left_layout=W.QVBoxLayout(left);left_layout.setContentsMargins(0,0,8,0);left_layout.setSpacing(12)
        self.pump=PumpPreview();self.pump.setMinimumHeight(330);left_layout.addWidget(self.pump)
        left_layout.addWidget(self.text('readings',muted=True))
        self.readings=label('CPU — °C    FAN — RPM    PUMP — RPM');self.readings.setStyleSheet('font-weight:600;font-size:15px;');left_layout.addWidget(self.readings)
        self.status_labels={}
        for kind in ('sensor_status','display_status','rgb_status'):
            widget=label('',muted=True);widget.setMinimumWidth(0);left_layout.addWidget(widget);self.status_labels[kind]=widget
        details=self.button('show_details',lambda:self.select_page(4));left_layout.addWidget(details,0,C.Qt.AlignmentFlag.AlignLeft)
        left_layout.addStretch();splitter.addWidget(scroll(left))
        right=W.QWidget();right_layout=W.QVBoxLayout(right);right_layout.setContentsMargins(0,0,0,0);right_layout.setSpacing(14)
        navigation=W.QHBoxLayout();navigation.setSpacing(4);self.nav=[];group=W.QButtonGroup(self);group.setExclusive(True)
        for index,key in enumerate(('tab_display','tab_lighting','tab_ranges','tab_settings','tab_diagnostics')):
            button=self.button(key,lambda checked=False,i=index:self.select_page(i));button.setObjectName('Nav');button.setCheckable(True);button.setFixedHeight(42);button.setSizePolicy(W.QSizePolicy.Policy.Expanding,W.QSizePolicy.Policy.Fixed)
            group.addButton(button,index);navigation.addWidget(button,1);self.nav.append(button)
        right_layout.addLayout(navigation);self.pages=W.QStackedWidget();right_layout.addWidget(self.pages,1);splitter.addWidget(right);splitter.setSizes([475,645]);root.addWidget(splitter,1)
        self.display_page();self.lighting_page();self.ranges_page();self.settings_page();self.diagnostics_page();self.select_page(0)
        footer=W.QHBoxLayout();footer_status=W.QVBoxLayout();footer_status.setSpacing(3)
        self.running=label('',muted=True);footer_status.addWidget(self.running)
        self.credit=label('<a href="https://instagram.com/brunogamaral/" style="color:#94A6C4;text-decoration:none;"><b>Por: Bruno G. Amaral - @brunogamaral</b></a>',muted=True)
        self.credit.setTextFormat(C.Qt.TextFormat.RichText);self.credit.setTextInteractionFlags(C.Qt.TextInteractionFlag.TextBrowserInteraction);self.credit.setOpenExternalLinks(True)
        self.credit.setStyleSheet('font-size:11px;');footer_status.addWidget(self.credit)
        footer.addLayout(footer_status,1)
        footer.addWidget(self.button('permissions',self.permissions_help));self.pause_button=self.button('pause',self.toggle_running);footer.addWidget(self.pause_button)
        self.save_button=self.button('apply',self.apply_settings);self.save_button.setObjectName('Primary');footer.addWidget(self.save_button);root.addLayout(footer)
        self.engine=Engine(self.config,self.events,preview)
        self.create_tray();LANGUAGE_CHANGED.changed.connect(self.retranslate)
        self.refresh_devices();self.refresh_sensors();self.building=False;self.retranslate()
        self.poll_timer=C.QTimer(self);self.poll_timer.timeout.connect(self.poll);self.poll_timer.start(40)
        self.scan_timer=C.QTimer(self);self.scan_timer.timeout.connect(self.refresh_devices);self.scan_timer.start(5000)
        if self.config_error:self.record(Message('config_recovered'))
        if autostart:self.engine.start()
        self.update_running()
        C.QTimer.singleShot(300,self.handle_initial_visibility)

    def bind(self,widget,key,setter='setText'):
        self.bindings.append((widget,key,setter));getattr(widget,setter)(tr(key));return widget

    def text(self,key,**kwargs):return self.bind(label(**kwargs),key)

    def button(self,key,callback):
        widget=W.QPushButton();self.bind(widget,key);widget.clicked.connect(callback);return widget

    def page(self):
        content=W.QWidget();layout=W.QVBoxLayout(content);layout.setContentsMargins(0,0,0,0);layout.setSpacing(14)
        self.pages.addWidget(scroll(content));return content,layout

    def card(self,layout,title,hint=None):
        frame=W.QFrame();frame.setObjectName('Card');box=W.QVBoxLayout(frame);box.setContentsMargins(20,18,20,18);box.setSpacing(14)
        box.addWidget(self.text(title,heading=True))
        if hint:box.addWidget(self.text(hint,muted=True))
        layout.addWidget(frame);return box

    def field(self,layout,key,widget):
        box=W.QVBoxLayout();box.setSpacing(7);box.addWidget(self.text(key));box.addWidget(widget);layout.addLayout(box)

    def port_field(self,layout,key,initial,callback):
        row=W.QHBoxLayout();combo=ClickComboBox();combo.setEditable(True);combo.setMinimumWidth(100);self.set_combo(combo,[('auto',tr('automatic'))],initial);row.addWidget(combo,1);row.addWidget(self.button('refresh',callback))
        group=W.QVBoxLayout();group.addWidget(self.text(key));group.addLayout(row);layout.addLayout(group);return combo

    @staticmethod
    def combo_value(combo):
        index=combo.currentIndex()
        return combo.itemData(index) if index>=0 and combo.currentText()==combo.itemText(index) else combo.currentText().strip()

    def set_combo(self,combo,items,selected):
        blocked=combo.blockSignals(True);combo.clear()
        for value,title in items:combo.addItem(title,value)
        index=combo.findData(selected)
        if index<0:
            combo.addItem(selected,selected);index=combo.count()-1
        combo.setCurrentIndex(index);combo.blockSignals(blocked)

    def display_page(self):
        _,layout=self.page();d=self.config['display'];box=self.card(layout,'tab_display','port_hint')
        self.display_enabled=Switch();self.bind(self.display_enabled,'send_display');self.display_enabled.setChecked(d['enabled']);box.addWidget(self.display_enabled)
        self.interval=ClickDoubleSpinBox();self.interval.setRange(1,3600);self.interval.setDecimals(1);self.interval.setValue(d['interval']);self.interval.setSuffix(' s');self.field(box,'update_interval',self.interval)
        self.port=self.port_field(box,'display_port',d['port'],self.refresh_devices);self.port.activated.connect(lambda:self.apply_connection('display','port',self.port));self.port.lineEdit().editingFinished.connect(lambda:self.apply_connection('display','port',self.port))
        sensors=self.card(layout,'sensor_cpu','sensor_hint');self.sensor_boxes={}
        for role,key in (('cpu','sensor_cpu'),('fan','sensor_fan'),('pump','sensor_pump')):
            combo=ClickComboBox();combo.setEditable(True);self.set_combo(combo,[('auto',tr('automatic'))]+([('',tr('disabled_option'))] if role!='cpu' else []),d[role+'_sensor']);self.field(sensors,key,combo);self.sensor_boxes[role]=combo
            combo.activated.connect(lambda _,r=role,c=combo:self.apply_connection('display',r+'_sensor',c));combo.lineEdit().editingFinished.connect(lambda r=role,c=combo:self.apply_connection('display',r+'_sensor',c))
        sensors.addWidget(self.button('refresh',self.refresh_sensors),0,C.Qt.AlignmentFlag.AlignLeft);layout.addStretch()

    def lighting_page(self):
        _,layout=self.page();rgb=self.config['rgb'];box=self.card(layout,'tab_lighting','direct_hint')
        self.rgb_enabled=Switch();self.bind(self.rgb_enabled,'rgb_enable');self.rgb_enabled.setChecked(rgb['enabled']);box.addWidget(self.rgb_enabled)
        self.rgb_interface=self.port_field(box,'rgb_interface',rgb['interface'],self.refresh_devices);self.rgb_interface.activated.connect(lambda:self.apply_connection('rgb','interface',self.rgb_interface));self.rgb_interface.lineEdit().editingFinished.connect(lambda:self.apply_connection('rgb','interface',self.rgb_interface))
        self.channel=ClickComboBox()
        for index in range(3):self.channel.addItem(str(index+1),index)
        self.channel.setCurrentIndex(rgb['asus_channel']);self.field(box,'rgb_channel',self.channel)
        modes=W.QHBoxLayout();modes.setSpacing(5);self.mode_buttons={};group=W.QButtonGroup(self);group.setExclusive(True)
        for key,mode in (('mode_static','static'),('mode_random','random'),('mode_blink','blink'),('mode_temperature','temperature')):
            button=self.button(key,lambda checked=False,m=mode:self.change_mode(m));button.setObjectName('Nav');button.setCheckable(True);button.setFixedHeight(42);button.setSizePolicy(W.QSizePolicy.Policy.Expanding,W.QSizePolicy.Policy.Fixed);button.setChecked(mode==rgb['mode']);group.addButton(button);modes.addWidget(button,1);self.mode_buttons[mode]=button
        box.addLayout(modes)
        self.base_color_label=self.text('base_color');box.addWidget(self.base_color_label)
        self.base_color=ColorButton(rgb['color']);self.base_color.clicked.connect(lambda:self.choose_color(None));box.addWidget(self.base_color)
        self.configure_temperatures=self.button('configure_temperatures',lambda:self.select_page(2));box.addWidget(self.configure_temperatures)
        self.update_lighting_controls()
        self.color_profile=ClickComboBox();self.set_combo(self.color_profile,[('isengard',tr('profile_isengard')),('raw',tr('profile_raw'))],rgb['color_profile']);self.field(box,'color_profile',self.color_profile);box.addWidget(self.text('profile_hint',muted=True));self.color_profile.activated.connect(self.apply_settings)
        self.brightness=ClickDoubleSpinBox();self.brightness.setRange(0,100);self.brightness.setDecimals(0);self.brightness.setSuffix(' %');self.brightness.setValue(rgb['brightness']);self.field(box,'brightness',self.brightness);self.brightness.editingFinished.connect(self.apply_settings)
        self.effect_interval=ClickDoubleSpinBox();self.effect_interval.setRange(0.25,60);self.effect_interval.setDecimals(2);self.effect_interval.setSingleStep(0.25);self.effect_interval.setValue(rgb['interval']);self.effect_interval.setSuffix(' s');self.field(box,'effect_speed',self.effect_interval);box.addWidget(self.text('transition_hint',muted=True));layout.addStretch()

    def ranges_page(self):
        _,layout=self.page();box=self.card(layout,'tab_ranges','fixed_ranges_hint');self.range_labels=[];self.color_buttons=[]
        for index,color in enumerate(self.config['rgb']['colors']):
            row=W.QHBoxLayout();title=label();self.range_labels.append(title);row.addWidget(title,1);button=ColorButton(color);button.clicked.connect(lambda checked=False,i=index:self.choose_color(i));self.color_buttons.append(button);row.addWidget(button);box.addLayout(row)
        layout.addStretch()

    def settings_page(self):
        _,layout=self.page();box=self.card(layout,'tab_settings','language_hint');self.language=ClickComboBox()
        for code,title in LANGUAGES.items():self.language.addItem(title,code)
        self.language.setCurrentIndex(self.language.findData(self.config['language']));self.language.currentIndexChanged.connect(self.change_language);self.field(box,'language',self.language)
        box.addWidget(self.text('tray_unavailable',muted=True))
        box.addWidget(self.button('tray_quit',self.request_exit),0,C.Qt.AlignmentFlag.AlignLeft);layout.addStretch()

    def diagnostics_page(self):
        _,layout=self.page();box=self.card(layout,'tab_diagnostics','diagnostics_hint');self.log=W.QPlainTextEdit();self.log.setReadOnly(True);self.log.setMinimumHeight(280);box.addWidget(self.log,1);layout.addStretch()

    def create_tray(self):
        self.tray=W.QSystemTrayIcon(self.windowIcon(),self);self.tray.setToolTip('IsenControl')
        menu=W.QMenu();self.open_action=G.QAction(self);self.quit_action=G.QAction(self);self.open_action.triggered.connect(self.restore_window);self.quit_action.triggered.connect(self.request_exit);menu.addAction(self.open_action);menu.addAction(self.quit_action);self.tray_menu=menu;self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason:self.restore_window() if reason in (W.QSystemTrayIcon.ActivationReason.Trigger,W.QSystemTrayIcon.ActivationReason.DoubleClick) else None);self.tray.show()

    def select_page(self,index):
        self.pages.setCurrentIndex(index);self.nav[index].setChecked(True)

    def update_running(self):
        active=bool(self.engine.thread and self.engine.thread.is_alive())
        self.running.setText(tr('preview_label' if self.preview else 'running' if active else 'paused'))
        self.pause_button.setText(tr('pause' if active else 'resume'))

    def retranslate(self):
        for widget,key,setter in self.bindings:getattr(widget,setter)(tr(key))
        locale=C.QLocale({'pt_BR':'pt_BR','pt_PT':'pt_PT','zh_CN':'zh_CN','ja':'ja_JP'}.get(get_language(),get_language()))
        for widget in (self.interval,self.effect_interval):widget.setLocale(locale)
        self.open_action.setText(tr('tray_open'));self.quit_action.setText(tr('tray_quit'))
        for index,widget in enumerate(self.range_labels):widget.setText(core.range_label(index,get_language()))
        profile=self.combo_value(self.color_profile);self.set_combo(self.color_profile,[('isengard',tr('profile_isengard')),('raw',tr('profile_raw'))],profile)
        for kind,message in self.last_status.items():self.status_labels[kind].setText(message.render())
        self.refresh_devices();self.refresh_sensors();self.update_running()

    def refresh_devices(self):
        port=self.combo_value(self.port);rgb_port=self.combo_value(self.rgb_interface)
        ports=set(driver.available_ports())
        for pattern in ('ttyUSB*','ttyACM*','serial/by-id/*','serial/by-path/*'):ports.update(str(path) for path in Path('/dev').glob(pattern))
        self.set_combo(self.port,[('auto',tr('automatic'))]+[(path,path) for path in sorted(ports)],port)
        interfaces=available_interfaces()
        self.set_combo(self.rgb_interface,[('auto',tr('automatic'))]+[(path,path) for path in interfaces],rgb_port)

    def refresh_sensors(self):
        items={'cpu':[],'fan':[],'pump':[]};lines=[]
        for chip,name in driver.hwmon_chips():
            for sensor in sorted(chip.glob('*_input')):
                if not sensor.name.startswith(('temp','fan')):continue
                selector=f'hwmon:{name}:{sensor.name}';label_file=sensor.with_name(sensor.name.replace('_input','_label'))
                try:
                    title=label_file.read_text().strip() if label_file.is_file() else ''
                    value=int(sensor.read_text().strip());value=f'{value/1000:.1f} °C' if sensor.name.startswith('temp') else f'{value} RPM'
                except (OSError,ValueError):title='';value='—'
                caption=f'{title} · {name} {sensor.name}' if title else f'{name} {sensor.name}'
                for role in (('cpu',) if sensor.name.startswith('temp') else ('fan','pump')):items[role].append((selector,caption))
                lines.append(f'{caption}: {value}')
        for role,combo in self.sensor_boxes.items():
            selected=self.combo_value(combo);self.set_combo(combo,[('auto',tr('automatic'))]+([('',tr('disabled_option'))] if role!='cpu' else [])+items[role],selected or ('auto' if role=='cpu' else ''))
        if hasattr(self,'log') and lines:self.record('\n'.join(lines))

    def collect_config(self):
        config=copy.deepcopy(self.config)
        config['display'].update(enabled=self.display_enabled.isChecked(),port=self.combo_value(self.port),interval=self.interval.value(),**{role+'_sensor':self.combo_value(combo) for role,combo in self.sensor_boxes.items()})
        config['rgb'].update(enabled=self.rgb_enabled.isChecked(),interface=self.combo_value(self.rgb_interface),asus_channel=self.channel.currentData(),interval=self.effect_interval.value(),brightness=self.brightness.value(),color=self.base_color.color,color_profile=self.combo_value(self.color_profile),colors=[button.color for button in self.color_buttons])
        return core.validate_config(config)

    def commit(self,config):
        core.save_config(config);self.config=config;self.engine.apply(config)

    def apply_settings(self):
        try:self.commit(self.collect_config());self.record(Message('saved'))
        except (OSError,ValueError,TypeError):W.QMessageBox.warning(self,tr('error_title'),tr('invalid_config'))

    def apply_connection(self,section,key,combo):
        if self.building:return
        config=copy.deepcopy(self.config);config[section][key]=self.combo_value(combo)
        if section=='display' and key=='cpu_sensor' and not config[section][key]:
            config[section][key]='auto';self.set_combo(combo,[('auto',tr('automatic'))],'auto')
        try:self.commit(config)
        except (OSError,ValueError):W.QMessageBox.warning(self,tr('error_title'),tr('invalid_config'))

    def change_mode(self,mode):
        self.config['rgb']['mode']=mode;self.update_lighting_controls();self.apply_settings()

    def update_lighting_controls(self):
        mode=self.config['rgb']['mode']
        self.base_color_label.setVisible(mode in ('static','blink'))
        self.base_color.setVisible(mode in ('static','blink'))
        self.configure_temperatures.setVisible(mode=='temperature')

    def choose_color(self,index):
        color=self.base_color.color if index is None else self.color_buttons[index].color
        dialog=ColorDialog(color,self)
        if dialog.exec()==W.QDialog.DialogCode.Accepted:
            (self.base_color if index is None else self.color_buttons[index]).set_color(dialog.color)
            self.apply_settings()

    def change_language(self,index):
        if self.building:return
        language=self.language.itemData(index);self.config['language']=language;set_language(language)
        try:core.save_config(self.config)
        except OSError:pass
        LANGUAGE_CHANGED.changed.emit()

    def toggle_autostart(self,enabled):
        if self.building:return
        try:core.set_autostart(enabled,sys.executable,Path(__file__).resolve(),ASSETS/'logo-128.png')
        except (OSError,ValueError):W.QMessageBox.warning(self,tr('error_title'),tr('permission_denied'))

    def toggle_running(self):
        if self.engine.thread and self.engine.thread.is_alive():self.engine.stop();self.running.setText(tr('stopping'))
        else:self.engine.start();self.update_running()

    def record(self,message):
        text=message.render() if isinstance(message,Message) else str(message)
        self.log.appendPlainText(text)
        self.log.document().setMaximumBlockCount(300)

    def poll(self):
        for _ in range(250):
            try:kind,value=self.events.get_nowait()
            except queue.Empty:break
            if kind=='sample':
                self.pump.update_values(value)
                temperature='—' if value['temperature'] is None else f"{value['temperature']:.1f}"
                self.readings.setText(f"CPU {temperature} °C    FAN {value['fan'] if value['fan'] is not None else '—'} RPM    PUMP {value['pump'] if value['pump'] is not None else '—'} RPM")
            elif kind=='color':self.pump.update_color(value)
            elif kind=='brightness':self.pump.update_brightness(value)
            elif kind in self.status_labels:
                message=value if isinstance(value,Message) else Message('hardware_error')
                if self.last_status.get(kind)!=message:self.last_status[kind]=message;self.status_labels[kind].setText(message.render());self.record(message)
            elif kind=='stopped':self.update_running()
        if self.pending_hidden and W.QSystemTrayIcon.isSystemTrayAvailable():self.pending_hidden=False;self.hide()
        if not self.isVisible() and not self.exiting and not W.QSystemTrayIcon.isSystemTrayAvailable():self.show()

    def permissions_help(self):W.QMessageBox.information(self,tr('permissions'),tr('permissions_help'))

    def handle_initial_visibility(self):
        if self.pending_hidden and W.QSystemTrayIcon.isSystemTrayAvailable():self.pending_hidden=False;self.hide()

    def restore_window(self):
        self.pending_hidden=False;self.showNormal();self.raise_();self.activateWindow()

    def closeEvent(self,event):
        if self.exiting:event.accept();return
        event.ignore()
        if W.QSystemTrayIcon.isSystemTrayAvailable():self.hide()
        else:self.pending_hidden=False;self.status_labels['rgb_status'].setText(tr('tray_unavailable'));self.show()

    def request_exit(self):
        if self.exiting:return
        self.exiting=True;self.pending_hidden=False;self.setEnabled(False);self.engine.stop();self.running.setText(tr('stopping'))
        def finish():
            if self.engine.thread and self.engine.thread.is_alive():C.QTimer.singleShot(50,finish)
            else:self.tray.hide();self.close();W.QApplication.instance().quit()
        finish()

    def dispose(self):
        self.exiting=True;self.poll_timer.stop();self.scan_timer.stop();self.engine.stop()
        if self.engine.thread:self.engine.thread.join(5)
        self.tray.hide();self.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--preview',action='store_true');parser.add_argument('--start-hidden',action='store_true');parser.add_argument('--ready-fd',type=int,help=argparse.SUPPRESS);args=parser.parse_args()
    if args.ready_fd is not None and args.ready_fd<3:parser.error('Invalid startup pipe')
    app=W.QApplication(sys.argv[:1]);app.setApplicationName('IsenControl');app.setQuitOnLastWindowClosed(False);setup_style(app)
    cache=core.xdg_path('XDG_CACHE_HOME','.cache')/'isencontrol';cache.mkdir(parents=True,exist_ok=True)
    lock=os.open(cache/'app.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
    endpoint=str(cache/'window.sock')
    try:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            client=N.QLocalSocket();client.connectToServer(endpoint)
            if client.waitForConnected(1000):
                client.write(b'OPEN')
                if client.waitForBytesWritten(1000):core.notify_ready(args.ready_fd)
                client.disconnectFromServer()
            return
        window=Application(args.preview,start_hidden=args.start_hidden);window.show()
        N.QLocalServer.removeServer(endpoint);server=N.QLocalServer();server.setSocketOptions(N.QLocalServer.SocketOption.UserAccessOption);server.listen(endpoint)
        def incoming():
            connection=server.nextPendingConnection()
            if connection:
                connection.disconnected.connect(connection.deleteLater)
                connection.readyRead.connect(lambda:window.restore_window() if bytes(connection.readAll())==b'OPEN' else None)
                if connection.bytesAvailable() and bytes(connection.readAll())==b'OPEN':window.restore_window()
        server.newConnection.connect(incoming)
        for signum in (signal.SIGINT,signal.SIGTERM):signal.signal(signum,lambda *_:window.request_exit())
        C.QTimer.singleShot(0,lambda:core.notify_ready(args.ready_fd))
        try:app.exec()
        finally:window.dispose();server.close();N.QLocalServer.removeServer(endpoint)
    finally:os.close(lock)


if __name__=='__main__':main()
