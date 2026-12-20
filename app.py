import csv
import os
import sqlite3
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from generator import ROOT, SOURCE, run
from viewer import ALL, BASES, COLUMNS, DEMO, QUERIES, conditions, overview, query, select_rows
from widgets import Grid, PAIRS, plot
from editor import Editor
from experiment import experiment


def strip(parent):
    frame = ttk.Frame(parent)
    frame.pack(fill='x', pady=(0, 8))
    return frame


def label(parent, text):
    item = ttk.Label(parent, text=text)
    item.pack(side='left', padx=(0, 6))
    return item


def button(parent, text, action, side='left', style='TButton'):
    item = ttk.Button(parent, text=text, command=action, style=style)
    item.pack(side=side, padx=(0, 5))
    return item


def choice(parent, options, action, width=17):
    box = ttk.Combobox(parent, values=list(options), state='readonly', width=width)
    box.current(0)
    box.pack(side='left', padx=(0, 8))
    box.bind('<<ComboboxSelected>>', lambda event: action())
    return box


class App:
    def __init__(self, window):
        self.window = window
        self.samples = {}
        window.title('Доставки   •   Генератор тестовых данных')
        window.geometry(f'1080x{min(745, max(600, window.winfo_screenheight()-95))}')
        window.minsize(890, 600)
        window.configure(background='#f3f6f9')
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('.', font=('Segoe UI', 10), background='#f3f6f9', foreground='#18354a')
        style.configure('Treeview', background='white', rowheight=25, fieldbackground='white')
        style.configure('Treeview.Heading', font=('Segoe UI', 10, 'bold'), background='#dae5ed')
        style.configure('TNotebook.Tab', padding=(17, 7))
        style.map('TNotebook.Tab', background=[('selected', '#ffffff')], foreground=[('selected', '#006451')])
        style.configure('Go.TButton', foreground='white', background='#006c60', padding=(14, 6))
        style.map('Go.TButton', background=[('active', '#00554c')])
        panel = ttk.Frame(window, padding=(16, 12))
        panel.pack(fill='both', expand=True)
        head = strip(panel)
        ttk.Label(head, text='Генератор доставок', font=('Segoe UI', 16, 'bold')).pack(side='left')
        button(head, 'Папка результата', self.open_folder, 'right')
        button(head, 'Открыть опыт', self.reopen, 'right')
        button(head, 'Пример', lambda: self.load(DEMO), 'right')
        controls = strip(panel)
        self.file = tk.StringVar(value=str(SOURCE))
        self.count, self.seed = tk.StringVar(value='10000'), tk.StringVar(value='42')
        button(controls, 'Выбрать CSV', self.choose)
        button(controls, 'Редактор CSV', self.edit)
        ttk.Entry(controls, textvariable=self.file, width=22).pack(side='left', fill='x', expand=True, padx=(0, 10))
        for name, var in [('Строк', self.count), ('Начальное число', self.seed)]:
            label(controls, name)
            ttk.Entry(controls, width=8, textvariable=var).pack(side='left', padx=(0, 12))
        self.start = button(controls, 'Создать базы', self.build, style='Go.TButton')
        self.status = ttk.Label(panel, text='Открываю пример…', foreground='#006154')
        self.status.pack(anchor='w', pady=(0, 8))
        self.book = ttk.Notebook(panel)
        self.book.pack(fill='both', expand=True)
        self.tabs = []
        for title in ['Сравнение', 'Доставки', 'Графики', 'SQL']:
            page = ttk.Frame(self.book, padding=10)
            self.tabs.append(page)
            self.book.add(page, text=title)
        page = self.tabs[0]
        ttk.Label(page, text='Синтез сохраняет связи между полями. В контроле те же значения перемешаны по столбцам.').pack(anchor='w')
        ttk.Label(page, text='σ — стандартное отклонение.   r — корреляция Пирсона.   Прочерк означает, что показатель не определён.').pack(anchor='w', pady=(2, 8))
        self.summary = Grid(page, 'metrics')
        self.repeat = button(self.summary.note.master, '60 опытов на примере', self.repeat_example, 'right')
        self.data_tab()
        self.graph_tab()
        self.sql_tab()
        self.book.bind('<<NotebookTabChanged>>', lambda e: self.redraw())
        if not DEMO.exists():
            run(SOURCE, 10000, 42, DEMO)
        self.load(DEMO)

    def data_tab(self):
        page = self.tabs[1]
        top = strip(page)
        self.base = choice(top, BASES, self.filter, 14)
        self.base.set('Синтез')
        self.zone = choice(top, ['Все районы'], self.filter, 18)
        button(top, 'От 10 км и 50 мин', self.example)
        button(top, 'Сбросить', self.reset)
        button(top, 'Применить', self.filter, 'right', 'Go.TButton')
        row = strip(page)
        self.limits = []
        for field in ('Путь, км', 'Время, мин', 'Цена, руб.'):
            label(row, field)
            pair = []
            for name in ('от', 'до'):
                label(row, name)
                entry = ttk.Entry(row, width=6)
                entry.pack(side='left', padx=(0, 8))
                entry.bind('<Return>', lambda e: self.filter())
                pair.append(entry)
            self.limits.append(pair)
        self.totals = ttk.Label(page, font=('Segoe UI', 10, 'bold'), foreground='#006154')
        self.totals.pack(anchor='w', pady=(0, 6))
        self.data = Grid(page, 'deliveries', data=True)

    def graph_tab(self):
        page = self.tabs[2]
        row = strip(page)
        self.pair = choice(row, PAIRS, self.redraw, 19)
        label(row, 'До 1 000 точек на график. Коэффициент r рассчитан по всем строкам.')
        self.legend = ttk.Label(page)
        self.legend.pack(anchor='w', pady=(0, 8))
        self.canvas = tk.Canvas(page, background='white', highlightthickness=0)
        self.canvas.pack(fill='both', expand=True)
        self.canvas.bind('<Configure>', lambda e: self.redraw())

    def sql_tab(self):
        page = self.tabs[3]
        row = strip(page)
        self.target = choice(row, [ALL, *BASES], self.execute, 15)
        self.preset = choice(row, QUERIES, self.preset_sql, 26)
        button(row, 'Выполнить', self.execute, style='Go.TButton')
        label(row, 'Ctrl + Enter   •   Только чтение')
        self.editor = tk.Text(page, font=('Consolas', 10), height=6, wrap='word', undo=True,
                              relief='solid', borderwidth=1, padx=8, pady=5)
        self.editor.pack(fill='x')
        self.editor.bind('<Control-Return>', lambda e: self.execute() or 'break')
        ttk.Label(page, text='deliveries (id, zone_id, km, minutes, cost)      zones (id, name)      Двойной щелчок открывает строку.').pack(anchor='w', pady=6)
        self.results = Grid(page, 'query')

    def repeat_example(self):
        old = self.status.cget('text')
        self.status.configure(text='Выполняю 60 опытов на учебном файле source.csv…')
        self.repeat.configure(state='disabled')
        self.window.update_idletasks()
        try:
            rows = experiment()
            win = tk.Toplevel(self.window)
            win.title('60 опытов на учебном примере')
            win.geometry('770x325')
            win.minsize(720, 280)
            frame = ttk.Frame(win, padding=12)
            frame.pack(fill='both', expand=True)
            ttk.Label(frame, text='Для каждого объёма выполнено 20 запусков. Допуски: ошибка r меньше 0,05, средних — меньше 3 %.').pack(anchor='w')
            ttk.Label(frame, text='Все 60 результатов сохранены в runs/series.csv. Текущий набор остался без изменений.').pack(anchor='w', pady=(3, 10))
            table = Grid(frame, 'summary')
            table.set(['Строк', 'Макс. ошибка r', 'Макс. ошибка средних, %', 'Прошли'], rows)
        except (ValueError, OSError, TypeError) as error:
            messagebox.showerror('Проверьте учебный файл source.csv', str(error))
        finally:
            self.repeat.configure(state='normal')
            self.status.configure(text=old)

    def choose(self):
        name = filedialog.askopenfilename(filetypes=[('Таблица доставок', '*.csv')])
        if name:
            self.file.set(name)

    def edit(self):
        try:
            self.editor_csv = Editor(self.window, self.file)
        except (csv.Error, ValueError, OSError) as error:
            messagebox.showerror('Проверьте исходный CSV', str(error))

    def open_folder(self):
        if hasattr(self, 'folder'):
            os.startfile(self.folder)

    def reopen(self):
        path = filedialog.askdirectory(title='Выберите папку опыта с тремя базами',
                                       initialdir=ROOT / 'runs' if (ROOT / 'runs').exists() else ROOT)
        if path:
            self.load(Path(path))

    def load(self, folder):
        try:
            samples, table, zones = overview(folder)
        except (OSError, sqlite3.Error, ValueError, TypeError):
            messagebox.showerror('Не удалось открыть опыт', 'Выберите папку с файлами source.db, synthetic.db и control.db.')
            return
        self.folder, self.samples = folder, samples
        self.summary.set(('Показатель', *BASES), table)
        self.zone.configure(values=['Все районы', *zones])
        self.reset()
        self.target.current(0)
        self.preset.current(0)
        self.preset_sql()
        self.book.select(0)
        if folder == DEMO:
            self.file.set(str(SOURCE))
            self.count.set('10000')
            self.seed.set('42')
        title = 'Учебный пример' if folder == DEMO else 'Открыт опыт ' + folder.name
        self.status.configure(text=f'{title}    •    Исходных строк: {len(samples["Исходные"])}    •    В каждой новой базе: {len(samples["Синтез"])}')

    def build(self):
        old = self.status.cget('text')
        self.start.configure(state='disabled')
        self.status.configure(text='Создаю базы и проверяю записи…')
        self.window.update_idletasks()
        try:
            try:
                n, seed = int(self.count.get()), int(self.seed.get())
            except ValueError:
                raise ValueError('Укажите целое число строк и целое начальное число.') from None
            folder = ROOT / 'runs' / datetime.now().strftime('%Y%m%d_%H%M%S_%f')
            run(self.file.get(), n, seed, folder)
            self.load(folder)
        except (csv.Error, ValueError, OSError, sqlite3.Error) as error:
            self.status.configure(text=old)
            messagebox.showerror('Не удалось создать базы', str(error))
        finally:
            self.start.configure(state='normal')

    def reset(self, apply=True):
        self.zone.current(0)
        for pair in self.limits:
            for entry in pair:
                entry.delete(0, 'end')
        if apply:
            self.filter()

    def example(self):
        self.reset(apply=False)
        self.limits[0][0].insert(0, '10')
        self.limits[1][0].insert(0, '50')
        self.filter()

    def filter(self):
        if not self.samples:
            return
        try:
            zone = self.zone.get() if self.zone.current() > 0 else ''
            clause, values = conditions(zone, [[e.get() for e in pair] for pair in self.limits])
            answers = []
            for name in BASES:
                rows = select_rows(self.folder, name, clause, values)
                percent = 100 * len(rows) / len(self.samples[name])
                answers.append(f'{name}: {len(rows)} ({percent:.2f} %)'.replace('.', ','))
                if name == self.base.get():
                    self.data.set(COLUMNS, rows)
            self.totals.configure(text='      •      '.join(answers))
        except (ValueError, sqlite3.Error) as error:
            self.totals.configure(text='Проверьте границы отбора.')
            self.data.set(COLUMNS, [])
            messagebox.showerror('Фильтр', str(error))

    def redraw(self):
        if self.book.index('current') == 2:
            pair = self.pair.get()
            self.legend.configure(text='Пунктир отмечает 10 км и 50 минут, когда обе границы попадают в шкалу.'
                                  if pair == 'Путь и время' else 'У всех трёх графиков одинаковый масштаб.')
            plot(self.canvas, self.samples, pair)

    def preset_sql(self):
        self.editor.delete('1.0', 'end')
        self.editor.insert('1.0', QUERIES[self.preset.get()])
        self.execute()

    def execute(self):
        try:
            sql = self.editor.get('1.0', 'end').strip()
            header, rows = query(self.folder, self.target.get(), sql)
            empty = 'Нарушений нет' if sql.lower().rstrip(';') == 'pragma foreign_key_check' else 'Нет строк'
            self.results.set(header, rows, empty)
        except (ValueError, sqlite3.Error) as error:
            self.results.set(['Результат'], [], 'Запрос не выполнен')
            messagebox.showerror('Запрос', str(error))


if __name__ == '__main__':
    root = tk.Tk()
    App(root)
    root.mainloop()
