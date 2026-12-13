import time
import copy
import pyautogui
import sys
import os
import json
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
from platformdirs import PlatformDirs
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QSizePolicy, QVBoxLayout, QHBoxLayout,
    QTabWidget, QPushButton, QCheckBox, QLineEdit, QComboBox, QSpinBox,
    QLabel, QLineEdit
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QShortcut, QAction, QKeySequence
from pynput import keyboard
from functools import partial
from watch_state import *
from settings import *

class Monitor:
    def __init__(self, program):
        self.watch_inputs = []
        self.program = program

    def on_press(self, key):
        watch_input = self.program.key_to_input(key)
        if watch_input != WatchInput.NONE:
            self.watch_inputs.append(watch_input)

    def collapse_input_queue(self):
        watch_input = WatchInput.NONE
        for test in self.watch_inputs:
            if test.value < watch_input.value:
                watch_input = test
        self.watch_inputs = []
        return watch_input

    def start(self):
        self.listener = keyboard.Listener(on_press=self.on_press)
        self.listener.start()
    def stop(self):
        self.listener.stop()

def key_to_str(key):
    key_str = ''
    try:
        key_str = key.char
    except AttributeError:
        key_str = str(key)[4:]
    return key_str


def time_spin_box(label, on_changed):
    time_layout = QHBoxLayout()
    time_min = QSpinBox()
    time_min.setMaximum(600)
    time_min.valueChanged.connect(on_changed)
    time_sec = QSpinBox()
    time_sec.setMaximum(59)
    time_sec.setSingleStep(5)
    time_sec.valueChanged.connect(on_changed)
    time_layout.addWidget(QLabel(label))
    time_layout.addWidget(time_min)
    time_layout.addWidget(time_sec)
    return time_layout, time_min, time_sec

def set_checked(check_box, checked):
    if checked:
        check_box.setCheckState(Qt.CheckState.Checked)
    else:
        check_box.setCheckState(Qt.CheckState.Unchecked)

def is_checked(check_box):
    checked_state = check_box.checkState()
    checked = True
    if checked_state == Qt.CheckState.Unchecked:
        checked = False
    return checked

def init_key_option(key_name):
    key_layout = QHBoxLayout()
    key_line_edit = QLineEdit()
    key_valid_label = QLabel('valid')
    key_line_edit.editingFinished.connect(partial(update_key, key_line_edit, key_valid_label))
    key_valid_label.setToolTip(f'Valid keys: {pyautogui.KEYBOARD_KEYS}')
    key_line_edit.setToolTip(f'Valid keys: {pyautogui.KEYBOARD_KEYS}')
    key_layout.addWidget(QLabel(f'{key_name} key:'))
    key_layout.addWidget(key_line_edit)
    key_layout.addWidget(key_valid_label)
    return key_layout, key_line_edit, key_valid_label

def update_key(line_edit, valid_label):
    if line_edit.text() in pyautogui.KEYBOARD_KEYS:
        valid_label.setText('valid')
    else:
        valid_label.setText('invalid')

def save_key(current_key, line_edit):
    if line_edit.text() in pyautogui.KEYBOARD_KEYS:
        return line_edit.text()
    else:
        return current_key

def load_program(program_path):
    program = None
    with open(program_path, 'r') as file:
        data = json.load(file)
        program = Program(**data)
    return program

def save_program(program_path, program):
    with open(program_path, 'w') as file:
        json.dump(asdict(program), file)

class GUI(QMainWindow):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.app.aboutToQuit.connect(self.save_program)
        self.min_font_size = 6
        self.max_font_size = 36
        self.default_font_size = self.font_size
        program_list = ['vlc', 'youtube', 'natcol']
        self.programs = {}
        for program_name in program_list:
            self.programs[program_name] = Program(program_name)
        self.programs['vlc'].captions_key='v'
        self.programs['vlc'].play_after_breath_key='x'
        self.programs['vlc'].playing_time=300
        self.programs['vlc'].iterations=6
        self.programs['vlc'].start_breathing=True
        self.programs['vlc'].captions_options_type = CaptionsOptionsType.Multiple.value
        self.programs['natcol'].captions_count = 0
        self.programs['natcol'].captions_position = 0
        self.programs['natcol'].playing_time = 80
        self.programs['natcol'].breathing_time = 20
        self.programs['natcol'].play_key = 'k'
        self.resume_i = 0
        self.dirs = PlatformDirs('media_consumer', appauthor=False, ensure_exists=True)
        self.data_dir = self.dirs.user_data_path
        for program_name in program_list:
            profile_path = f'{self.data_dir}/{program_name}.json'
            if os.path.exists(profile_path):
                try:
                    self.programs[program_name] = load_program(profile_path)
                    print(f'Found {program_name}.json')
                except Exception as e:
                    print(e)
                    print(f'Error: failed to load {program_name} from {profile_path}')
                    print(f'Saving default config for {program_name}')
                    save_program(profile_path, self.programs[program_name])
            else:
                save_program(profile_path, self.programs[program_name])

        self.program = self.programs['vlc']

        self.init_gui()

    def init_watch_tab(self):
        tab_widget = QWidget()
        tab = QVBoxLayout()

        iterations_layout = QHBoxLayout()
        self.iterations_spin_box = QSpinBox()
        self.iterations_spin_box.setMaximum(600)
        self.iterations_spin_box.setMinimum(1)
        self.iterations_spin_box.valueChanged.connect(self.update_stats)
        iterations_layout.addWidget(QLabel('Iterations'))
        iterations_layout.addWidget(self.iterations_spin_box)

        playing_time_layout, self.playing_time_min, self.playing_time_sec = time_spin_box('Playing Time', self.update_stats)
        breathing_time_layout, self.breathing_time_min, self.breathing_time_sec = time_spin_box('Breathing Time', self.update_stats)

        breathing_layout = QHBoxLayout()
        self.start_breathing_check_box = QCheckBox('Start Breathing')
        self.end_breathing_check_box = QCheckBox('End Breathing')
        self.start_breathing_check_box.checkStateChanged.connect(self.update_stats)
        self.end_breathing_check_box.checkStateChanged.connect(self.update_stats)
        self.start_breathing_check_box.setToolTip('Add a pause at the start of playback')
        self.end_breathing_check_box.setToolTip('Add a pause at the end of playback')
        breathing_layout.addWidget(self.start_breathing_check_box)
        breathing_layout.addWidget(self.end_breathing_check_box)

        self.watch_time_label = QLabel()
        self.total_time_label = QLabel()
        self.end_time_label = QLabel()
        self.update_stats()

        time_stats_layout = QHBoxLayout()
        time_stats_layout.addWidget(self.watch_time_label)
        time_stats_layout.addWidget(self.total_time_label)
        time_stats_layout.addWidget(self.end_time_label)

        captions_layout = QHBoxLayout()
        self.manage_captions_label = QLabel('Manage captions')
        self.manage_captions_check_box = QCheckBox()
        self.manage_captions_check_box.checkStateChanged.connect(self.update_manage_captions)
        self.captions_count_label = QLabel('Count')
        self.captions_count_spin_box = QSpinBox()
        self.captions_count_spin_box.setMaximum(99)
        self.captions_count_spin_box.valueChanged.connect(self.update_captions_count)
        self.captions_position_label = QLabel('Position')
        self.captions_position_spin_box = QSpinBox()
        self.captions_position_spin_box.setMaximum(99)
        captions_layout.addWidget(self.manage_captions_label)
        captions_layout.addWidget(self.manage_captions_check_box)
        captions_layout.addWidget(self.captions_count_label)
        captions_layout.addWidget(self.captions_count_spin_box)
        captions_layout.addWidget(self.captions_position_label)
        captions_layout.addWidget(self.captions_position_spin_box)

        default_layout = QHBoxLayout()
        self.set_as_default_button = QPushButton('Set as default')
        self.set_as_default_button.clicked.connect(self.save_program_watch_params)
        self.restore_default_button = QPushButton('Restore default')
        self.restore_default_button.clicked.connect(self.load_default_watch_params)
        default_layout.addWidget(self.set_as_default_button)
        default_layout.addWidget(self.restore_default_button)

        watch_layout = QHBoxLayout()
        self.watch_button = QPushButton('Watch')
        self.watch_button.clicked.connect(self.watch)
        self.resume_button = QPushButton('Resume')
        self.resume_button.clicked.connect(self.resume)
        self.resume_button.hide()
        watch_layout.addWidget(self.watch_button)
        watch_layout.addWidget(self.resume_button)

        tab.addLayout(iterations_layout)
        tab.addLayout(playing_time_layout)
        tab.addLayout(breathing_time_layout)
        tab.addLayout(breathing_layout)
        tab.addLayout(time_stats_layout)
        tab.addLayout(captions_layout)
        tab.addLayout(default_layout)
        tab.addLayout(watch_layout)

        tab_widget.setLayout(tab)
        return tab_widget

    def init_profile_tab(self):
        tab_widget = QWidget()
        tab = QVBoxLayout()

        name_layout = QHBoxLayout()
        self.name_line_edit = QLineEdit()
        self.name_line_edit.editingFinished.connect(self.update_programs)
        self.new_program_button = QPushButton('New clone')
        self.new_program_button.clicked.connect(self.new_program)
        name_layout.addWidget(QLabel('Name'))
        name_layout.addWidget(self.name_line_edit)
        name_layout.addWidget(self.new_program_button)

        key_widgets = init_key_option('Fullscreen')
        fullscreen_key_layout, self.fullscreen_key_line_edit, self.fullscreen_key_valid_label = key_widgets
        key_widgets = init_key_option('Play')
        play_key_layout, self.play_key_line_edit, self.play_key_valid_label = key_widgets
        key_widgets = init_key_option('Captions')
        captions_key_layout, self.captions_key_line_edit, self.captions_key_valid_label = key_widgets
        key_widgets = init_key_option('Quit when over')
        quit_key_layout, self.quit_key_line_edit, self.quit_key_valid_label = key_widgets
        key_widgets = init_key_option('Keep awake')
        keep_awake_key_layout, self.keep_awake_key_line_edit, self.keep_awake_key_valid_label = key_widgets
        key_widgets = init_key_option('Play after breath')
        play_after_breath_key_layout, self.play_after_breath_key_line_edit, self.play_after_breath_key_valid_label = key_widgets

        captions_options_type_layout = QHBoxLayout()
        self.captions_options_type_combo_box = QComboBox()
        captions_options_types = []
        for enum in list(CaptionsOptionsType):
            captions_options_types.append(enum.name)
        self.captions_options_type_combo_box.addItems(captions_options_types)
        self.captions_options_type_combo_box.currentIndexChanged.connect(self.update_captions_options_type)
        captions_options_type_layout.addWidget(QLabel('Captions options'))
        captions_options_type_layout.addWidget(self.captions_options_type_combo_box)

        captions_time_layout = QHBoxLayout()
        self.captions_time_spin_box = QSpinBox()
        self.captions_time_spin_box.setMaximum(600)
        captions_time_layout.addWidget(QLabel('Show captions while playing for'))
        captions_time_layout.addWidget(self.captions_time_spin_box)
        captions_time_layout.addWidget(QLabel('seconds'))
        self.lingering_captions_check_box = QCheckBox()
        self.pre_captions_check_box = QCheckBox()
        captions_ling_pre_layout = QHBoxLayout()
        captions_ling_pre_layout.addWidget(QLabel('Show before breath'))
        captions_ling_pre_layout.addWidget(self.pre_captions_check_box)
        captions_ling_pre_layout.addWidget(QLabel('Linger after breath'))
        captions_ling_pre_layout.addWidget(self.lingering_captions_check_box)

        tab.addLayout(name_layout)
        tab.addLayout(fullscreen_key_layout)
        tab.addLayout(play_key_layout)
        tab.addLayout(captions_key_layout)
        tab.addLayout(quit_key_layout)
        tab.addLayout(keep_awake_key_layout)
        tab.addLayout(play_after_breath_key_layout)
        tab.addLayout(captions_time_layout)
        tab.addLayout(captions_options_type_layout)
        tab.addLayout(captions_ling_pre_layout)

        tab_widget.setLayout(tab)
        return tab_widget 

    def init_gui(self):
        self.setWindowTitle('Media Consumer')
        self.setGeometry(2000, 200, 400, 600)

        zoom_in_action = QAction('Zoom in', self)
        zoom_in_action.setShortcut(QKeySequence.StandardKey.ZoomIn)
        zoom_in_action.triggered.connect(self.zoom_in)
        zoom_out_action = QAction('Zoom out', self)
        zoom_out_action.setShortcut(QKeySequence.StandardKey.ZoomOut)
        zoom_out_action.triggered.connect(self.zoom_out)
        zoom_reset_action = QAction('Zoom reset', self)
        zoom_reset_action.setShortcut(QKeySequence('Ctrl+0'))
        zoom_reset_action.triggered.connect(self.zoom_reset)
        self.addActions([zoom_in_action, zoom_out_action, zoom_reset_action])

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout()
        tabs = QTabWidget()

        program_layout = QHBoxLayout()
        self.program_combo_box = QComboBox()
        self.program_combo_box.addItems(self.program_names())
        self.program_combo_box.setCurrentIndex(self.program_names().index(self.program.name))
        self.program_combo_box.currentTextChanged.connect(self.load_program_name)
        program_layout.addWidget(QLabel('Program'))
        program_layout.addWidget(self.program_combo_box)

        watch_tab = self.init_watch_tab()
        profile_tab = self.init_profile_tab()

        self.load_program(self.program)
        tabs.addTab(watch_tab, 'Watch')
        tabs.addTab(profile_tab, 'Profile')
        main_layout.addLayout(program_layout)
        main_layout.addWidget(tabs)

        central_widget.setLayout(main_layout)

        self.watch_shortcut = QShortcut(QKeySequence("Ctrl+Space"), self)
        self.watch_shortcut.activated.connect(self.pause_then_watch)

    @property
    def iterations(self):
        return self.iterations_spin_box.value()
    @property
    def playing_time(self):
        return self.playing_time_min.value() * 60 + self.playing_time_sec.value()
    @property
    def breathing_time(self):
        return self.breathing_time_min.value() * 60 + self.breathing_time_sec.value()
    @property
    def start_breathing(self):
        return is_checked(self.start_breathing_check_box)
    @property
    def end_breathing(self):
        return is_checked(self.end_breathing_check_box)
    @property
    def font(self):
        return self.app.font()
    @property
    def font_size(self):
        return self.font.pointSize()

    def set_font_size(self, pt):
        new_pt = max(self.min_font_size, min(pt, self.max_font_size))
        font = self.app.font()
        font.setPointSize(new_pt)
        self.app.setFont(font)

    def zoom_in(self):
        delta = 1
        if self.font_size >= 14:
            delta = 2
        elif self.font_size >= 20:
            delta = 4
        self.set_font_size(self.font_size+delta)
    def zoom_out(self):
        delta = 4
        if self.font_size <= 20:
            delta = 2
        if self.font_size <= 14:
            delta = 1
        self.set_font_size(self.font_size-delta)
    def zoom_reset(self):
        self.set_font_size(self.default_font_size)

    def update_stats(self):
        watch_time = self.playing_time * self.iterations
        watch_time_min = watch_time//60
        watch_time_sec = watch_time%60
        self.watch_time_label.setText(f'Watch Time {watch_time_min: 2d}m {watch_time_sec:02d}s')
        n_breaths = self.iterations
        if self.start_breathing:
            n_breaths += 1
        if not self.end_breathing:
            n_breaths -= 1
        total_time = watch_time + self.breathing_time * n_breaths
        total_time_min = total_time//60
        total_time_sec = total_time%60
        self.total_time_label.setText(f'Total Time {total_time_min: 2d}m {total_time_sec:02d}s')
        end_time = datetime.now() + timedelta(seconds=total_time)
        self.end_time_label.setText(f'End Time {end_time.hour: 2d}:{end_time.minute:02d}')

    def program_names(self):
        names = list(self.programs.keys())
        names.sort()
        return names

    def update_programs(self):
        self.program_combo_box.currentTextChanged.disconnect()
        self.program_combo_box.clear()
        self.save_program()
        self.program_combo_box.addItems(self.program_names())
        self.program_combo_box.setCurrentIndex(self.program_names().index(self.program.name))
        self.program_combo_box.currentTextChanged.connect(self.load_program_name)

    def update_manage_captions(self):
        manage = is_checked(self.manage_captions_check_box)
        if manage:
            self.captions_count_spin_box.setValue(1)
            self.captions_position_spin_box.setValue(1)
        else:
            self.captions_count_spin_box.setValue(0)
            self.captions_position_spin_box.setMaximum(0)

    def update_captions_count(self):
        if self.captions_count_spin_box.value() > 0:
            self.captions_position_spin_box.setMaximum(self.captions_count_spin_box.value())
            set_checked(self.manage_captions_check_box, True)
        else:
            set_checked(self.manage_captions_check_box, False)

    def update_captions_options_type(self, index):
        options_type = CaptionsOptionsType(index)
        if options_type == CaptionsOptionsType.Disable:
            set_checked(self.manage_captions_check_box, False)
            self.manage_captions_label.hide()
            self.manage_captions_check_box.hide()
            self.captions_count_label.hide()
            self.captions_count_spin_box.hide()
            self.captions_position_label.hide()
            self.captions_position_spin_box.hide()
        elif options_type == CaptionsOptionsType.Single:
            self.captions_count_spin_box.setValue(1)
            self.manage_captions_label.show()
            self.manage_captions_check_box.show()
            self.captions_count_label.hide()
            self.captions_count_spin_box.hide()
            self.captions_position_label.hide()
            self.captions_position_spin_box.hide()
        elif options_type == CaptionsOptionsType.Multiple:
            self.manage_captions_label.show()
            self.manage_captions_check_box.show()
            self.captions_count_label.show()
            self.captions_count_spin_box.show()
            self.captions_position_label.show()
            self.captions_position_spin_box.show()


    def new_program(self):
        self.save_program()
        clone = copy.deepcopy(self.program)
        clone.name = f'{self.program.name} - clone'
        self.name_line_edit.setText(clone.name)
        self.program = clone
        self.programs[clone.name] = clone
        self.update_programs()

    def load_program_name(self, name):
        self.save_program()
        self.load_program(self.programs[name])

    def load_program(self, program):
        self.program = program
        self.iterations_spin_box.setValue(program.iterations)
        self.playing_time_min.setValue(program.playing_time//60)
        self.playing_time_sec.setValue(program.playing_time%60)
        self.breathing_time_min.setValue(program.breathing_time//60)
        self.breathing_time_sec.setValue(program.breathing_time%60)
        set_checked(self.start_breathing_check_box, program.start_breathing)
        set_checked(self.end_breathing_check_box, program.end_breathing)
        self.captions_count_spin_box.setValue(program.captions_count)
        self.captions_position_spin_box.setValue(program.captions_position)

        self.name_line_edit.setText(program.name)
        self.fullscreen_key_line_edit.setText(program.fullscreen_key)
        self.play_key_line_edit.setText(program.play_key)
        self.captions_key_line_edit.setText(program.captions_key)
        self.quit_key_line_edit.setText(program.quit_key)
        self.keep_awake_key_line_edit.setText(program.keep_awake_key)
        self.play_after_breath_key_line_edit.setText(program.play_after_breath_key)
        self.captions_options_type_combo_box.setCurrentIndex(program.captions_options_type)
        self.captions_time_spin_box.setValue(program.playing_captions_time)
        set_checked(self.lingering_captions_check_box, program.lingering_captions)
        set_checked(self.pre_captions_check_box, program.pre_captions)

    def load_default_watch_params(self):
        program_path = f'{self.data_dir}/{self.program.name}.json'
        old_program = load_program(program_path)
        self.program.load_watch_params(old_program)
        self.load_program(self.program)

    def save_program_watch_params(self):
        self.save_program(True)

    def save_program(self, save_watch_params=False):
        self.program.iterations = self.iterations
        self.program.playing_time = self.playing_time
        self.program.breathing_time = self.breathing_time
        self.program.start_breathing = self.start_breathing
        self.program.end_breathing = self.end_breathing
        self.program.captions_count = self.captions_count_spin_box.value()
        self.program.captions_position = self.captions_position_spin_box.value()

        old_name = self.program.name
        self.program.name = self.name_line_edit.text()
        if old_name != self.program.name:
            self.programs[self.program.name] = self.program
            self.programs.pop(old_name)
        self.program.fullscreen_key = save_key(self.program.fullscreen_key, self.fullscreen_key_line_edit)
        self.program.play_key = save_key(self.program.play_key, self.play_key_line_edit)
        self.program.captions_key = save_key(self.program.captions_key, self.captions_key_line_edit)
        self.program.quit_key = save_key(self.program.quit_key, self.quit_key_line_edit)
        self.program.keep_awake_key = save_key(self.program.keep_awake_key, self.keep_awake_key_line_edit)
        self.program.play_after_breath_key = save_key(self.program.play_after_breath_key, self.play_after_breath_key_line_edit)
        self.program.caption_options_type = CaptionsOptionsType(self.captions_options_type_combo_box.currentIndex())
        self.program.playing_captions_time = self.captions_time_spin_box.value()
        self.program.lingering_captions = is_checked(self.lingering_captions_check_box)
        self.program.pre_captions = is_checked(self.pre_captions_check_box)
        program_path = f'{self.data_dir}/{self.program.name}.json'
        new_program = copy.deepcopy(self.program)
        if not save_watch_params:
            old_program = load_program(program_path)
            new_program.load_watch_params(old_program)
        save_program(program_path, new_program)

    def update_resume_button(self):
        if self.resume_i != 0 and self.resume_i != self.program.iterations:
            self.resume_button.setText(f'Resume: {self.resume_i}')
            self.resume_button.show()
        else:
            self.resume_button.hide()

    def new_consumer(self):
        self.save_program()
        self.consumer = Consumer(self.program)

    def watch(self):
        self.new_consumer()
        self.resume_i = self.consumer.watch()
        self.update_resume_button()
        self.update_stats()

    def resume(self):
        self.new_consumer()
        self.resume_i = self.consumer.watch(i = self.resume_i)
        self.update_resume_button()
        self.update_stats()

    def pause_then_watch(self):
        time.sleep(0.5)
        self.watch()


@dataclass
class Program:
    name: str
    play_key: str = 'space'
    captions_key: str = 'c'
    fullscreen_key: str = 'f'
    keep_awake_key: str = "'"
    quit_key: str = 'q'
    play_after_breath_key: str = 'b'
    
    iterations: int = 3
    playing_time: int = 90
    breathing_time: int = 25
    playing_captions_time: int = 5
    lingering_captions: bool = False
    pre_captions: bool = True
    start_breathing: bool = False
    end_breathing: bool = True
    captions_count: int = 1
    captions_position: int = 1
    captions_options_type: int = CaptionsOptionsType.Single.value
    additional_captions_time: float = 0.1
    idle_time: int = 250

    def press(self, action):
        if action == WatchAction.ENABLE_CAPTIONS or action == WatchAction.DISABLE_CAPTIONS:
            time.sleep(0.1)
            pyautogui.press(self.captions_key)
        elif action == WatchAction.FOCUS_PLAYER:
            time.sleep(0.6)
            pyautogui.hotkey('alt', 'tab')
        elif action == WatchAction.FOCUS_SELF:
            time.sleep(0.6)
            pyautogui.hotkey('alt', 'tab')
        elif action == WatchAction.FULLSCREEN:
            time.sleep(0.3)
            pyautogui.press(self.fullscreen_key)
        elif action == WatchAction.PLAY:
            time.sleep(0.1)
            pyautogui.press(self.play_key)
        elif action == WatchAction.KEEP_AWAKE:
            time.sleep(0.1)
            pyautogui.press(self.keep_awake_key)
        elif action == WatchAction.PLAY_AFTER_BREATH:
            time.sleep(0.1)
            pyautogui.press(self.play_after_breath_key)
        elif action == WatchAction.QUIT:
            time.sleep(0.1)
            pyautogui.press(self.quit_key)

    def key_to_input(self, key):
        key = key_to_str(key)
        watch_input = WatchInput.NONE
        if key == self.fullscreen_key or key == 'esc':
            watch_input = WatchInput.FULLSCREEN
        elif key == self.play_key:
            watch_input = WatchInput.PLAY
        elif key == 'q':
            watch_input = WatchInput.QUIT
        elif key == 'b':
            watch_input = WatchInput.PLAY_AFTER_BREATH
        return watch_input

    def press_pyautogui(self, action):
        if action == WatchAction.ENABLE_CAPTIONS:
            for i in range(self.captions_position):
                self.press(action)
        elif action == WatchAction.DISABLE_CAPTIONS:
            if self.captions_count > 0:
                for i in range(1+self.captions_count-self.captions_position):
                    self.press(action)
        else:
            self.press(action)

    def load_watch_params(self, program):
        self.iterations = program.iterations
        self.playing_time = program.playing_time
        self.breathing_time = program.breathing_time
        self.start_breathing = program.start_breathing
        self.end_breathing = program.end_breathing
        self.captions_count = program.captions_count
        self.captions_position = program.captions_position



# interactive style watch :)
def watch(playing_time, breathing_time, iterations, program_name, captions_count=1, captions_position=1):
    program = Program(program_name)
    if program_name == 'vlc':
        program = Program(program_name)
        program.captions_key = 'v'
    if program_name == 'tnc':
        program.play_key = 'k'
        captions_count = 0
        captions_position = 0
    consumer = Consumer(iterations, breathing_time, playing_time, program, 5, True, True, False, True, captions_count, captions_position, 0.1)
    consumer.watch()

# the cheeky edge cases are what happens when the user pressed a button during transition
class Consumer:
    def __init__(self, program, state_history=None):
#        self.press_key = press_key
#        self.watch_wait = watch_wait # returns elapsed_time, keys_pressed
        self.program = program
        if self.program.lingering_captions:
            self.lingering_captions_time = self.program.playing_captions_time
        else:
            self.lingering_captions_time = self.program.additional_captions_time
        self.pre_captions_time = self.program.captions_position * self.program.additional_captions_time
        if self.program.pre_captions:
            self.pre_captions_time += self.program.playing_captions_time
        self.state_i = 0
        self.transitioning = False # True when inbetween states
        self.start_time = 0
        self.state = WatchState.START
        self.monitor = Monitor(program)
        if state_history:
            self.state_history = state_history
        else:
            self.state_history = [] # (state, time)

    def get_state_time(self, state):
        state_time = 0
        if state == WatchState.BREATHING:
            state_time = self.program.breathing_time
        elif state == WatchState.PLAY:
            state_time = self.program.playing_time - self.lingering_captions_time - self.pre_captions_time
        elif state == WatchState.LINGERING_CAPTIONS:
            state_time = self.lingering_captions_time
        elif state == WatchState.PRE_CAPTIONS:
            state_time = self.pre_captions_time
        elif state == WatchState.MANUAL_PAUSED:
            state_time = 10
        return state_time

    def sleep_eye_open(self, duration):
        tick_time = 0.01
        watch_input = WatchInput.NONE
        idle_time = self.program.idle_time
        i = 0
        for i in range(int(duration/tick_time)):
            time.sleep(tick_time)
            watch_input = self.monitor.collapse_input_queue()
            if watch_input != WatchInput.NONE:
                break
            if tick_time * i > idle_time:
                self.monitor.stop()
                self.program.press_pyautogui(WatchAction.KEEP_AWAKE)
                idle_time += self.program.idle_time
                self.monitor.start()
        time_elapsed = i * tick_time
        return watch_input, time_elapsed
    
    def watch(self, i=0):
        self.state = WatchState.START
        self.monitor.start()
        while self.state != WatchState.ESCAPED:
            watch_input, time_elapsed = self.sleep_eye_open(self.get_state_time(self.state))
            next_state, i = get_next_state(self.state, self.program.iterations, i, watch_input, self.program.start_breathing, self.program.end_breathing, False)
            print(next_state, i)
            action_sequence = change_state(self.state, next_state, watch_input)
            print(action_sequence)
            self.monitor.stop()
            for action in action_sequence:
                self.program.press_pyautogui(action)
            self.state = next_state
            self.monitor.start()
        time.sleep(0.1)
        self.monitor.stop()
        return i

def start_gui():
    app = QApplication(sys.argv)
    gui = GUI(app)
    gui.show()
    sys.exit(app.exec())

if not sys.flags.interactive:
    start_gui()

