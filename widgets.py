import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from statistics import correlation

from generator import save_csv, FIELDS, SOURCE


class Grid(ttk.Frame):
    size = 100

    def __init__(self, parent, filename, data=False):
        super().__init__(parent)
        self.filename, self.data = filename, data
        self.rows, self.columns = [], []
        self.page, self.order = 0, None
        self.pack(fill='both', expand=True)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(self, show='headings', height=9, selectmode='browse')
        self.tree.grid(row=0, column=0, sticky='nsew')
        for direction, row, col, sticky in [('vertical', 0, 1, 'ns'), ('horizontal', 1, 0, 'ew')]:
            vertical = direction == 'vertical'
            bar = ttk.Scrollbar(self, orient=direction,
                                command=self.tree.yview if vertical else self.tree.xview)
            bar.grid(row=row, column=col, sticky=sticky)
            self.tree.configure(**{'yscrollcommand' if vertical else 'xscrollcommand': bar.set})
        self.tree.tag_configure('alt', background='#eef4f7')
        self.tree.tag_configure('key', background='#d5efe9', foreground='#124f49')
        self.tree.bind('<Double-1>', self.detail)
        self.tree.bind('<Return>', self.detail)
        self.tree.bind('<Control-c>', self.copy)
        foot = ttk.Frame(self)
        foot.grid(row=2, column=0, columnspan=2, sticky='ew', pady=(7, 0))
        self.prev = ttk.Button(foot, text='Назад', command=lambda: self.move(-1))
        self.next = ttk.Button(foot, text='Далее', command=lambda: self.move(1))
        self.prev.pack(side='left')
        self.next.pack(side='left', padx=4)
        self.note = ttk.Label(foot)
        self.note.pack(side='left', padx=6)
        self.export = ttk.Button(foot, text='Сохранить CSV', command=self.save)
        self.export.pack(side='right')
        ttk.Button(foot, text='Копировать строку', command=self.copy).pack(side='right', padx=5)

    def set(self, columns, rows, empty='Нет подходящих строк'):
        self.columns, self.rows = columns, list(rows)
        self.empty, self.order, self.page = empty, None, 0
        self.tree.configure(columns=[str(i) for i in range(len(columns))])
        for i, name in enumerate(columns):
            width = max(95, min(320, len(name) * 10 + 35))
            if self.filename == 'metrics' and i == 0:
                width = 270
            self.tree.heading(i, text=name, command=lambda j=i: self.sort(j))
            self.tree.column(i, width=width, minwidth=width, anchor='w' if i == 0 else 'center')
        self.show()

    def move(self, delta):
        if 0 <= self.page + delta < (len(self.rows) + self.size - 1) // self.size:
            self.page += delta
            self.show()

    def sort(self, i):
        reverse = self.order == (i, False)
        self.order = (i, reverse)
        def key(row):
            x = row[i]
            return (0, x) if isinstance(x, (int, float)) else (1, str(x).casefold())
        self.rows.sort(key=key, reverse=reverse)
        for j, name in enumerate(self.columns):
            suffix = (' ▼' if reverse else ' ▲') if j == i else ''
            self.tree.heading(j, text=name + suffix)
        self.page = 0
        self.show()

    def show(self):
        self.tree.delete(*self.tree.get_children())
        start = self.page * self.size
        for i, row in enumerate(self.rows[start:start+self.size], start):
            highlight = self.filename == 'metrics' and str(row[0]).startswith(('r ·', 'От 10'))
            values = ['—' if v is None else f'{v:.4f}'.replace('.', ',') if
                      isinstance(v, float) and self.filename == 'metrics' else str(v) for v in row]
            tag = 'key' if highlight else ('alt' if i % 2 else 'plain')
            self.tree.insert('', 'end', iid=str(i), values=values, tags=(tag,))
        self.tree.yview_moveto(0)
        n = len(self.rows)
        self.note.configure(text=f'{start+1}–{min(start+self.size, n)} из {n}' if n else self.empty)
        self.prev.configure(state='normal' if start else 'disabled')
        self.next.configure(state='normal' if start+self.size < n else 'disabled')
        self.export.configure(state='normal' if n else 'disabled')

    def copy(self, event=None):
        if self.tree.selection():
            row = self.rows[int(self.tree.selection()[0])]
            self.clipboard_clear()
            self.clipboard_append('\t'.join(map(str, row)))
            self.note.configure(text='Строка скопирована')
        else:
            self.note.configure(text='Выберите строку в таблице')

    def detail(self, event):
        if self.tree.selection():
            row = self.rows[int(self.tree.selection()[0])]
            messagebox.showinfo('Данные строки', '\n'.join(f'{k}    {v}' for k, v in zip(self.columns, row)))

    def save(self):
        path = filedialog.asksaveasfilename(initialfile=self.filename+'.csv',
                   defaultextension='.csv', filetypes=[('CSV', '*.csv')])
        if not path:
            return
        try:
            if Path(path).resolve() == SOURCE.resolve():
                raise ValueError('Выберите другое имя, чтобы сохранить учебный пример.')
            if Path(path).suffix.lower() != '.csv':
                raise ValueError('Выберите файл с расширением .csv')
            if self.data:
                save_csv(Path(path), FIELDS, (row[1:] for row in self.rows))
            else:
                save_csv(Path(path), self.columns, self.rows)
            self.note.configure(text=f'Сохранено строк: {len(self.rows)}')
        except (OSError, ValueError) as error:
            messagebox.showerror('Не удалось сохранить CSV', str(error))


PAIRS = {'Путь и время': (1, 2), 'Путь и цена': (1, 3), 'Время и цена': (2, 3)}
UNITS = ['', 'Путь, км', 'Время, мин', 'Цена, руб.']


def plot(canvas, samples, pair):
    canvas.delete('all')
    width, height = canvas.winfo_width() / 3, canvas.winfo_height()
    if width < 100 or height < 140 or not samples:
        return
    x, y = PAIRS[pair]
    xmax, ymax = (max(row[k] for rows in samples.values() for row in rows) for k in (x, y))
    for j, (name, rows) in enumerate(samples.items()):
        left, right = j*width + 60, (j+1)*width - 22
        top, bottom = 73, height - 52
        center = (left+right)/2
        a, b = [row[x] for row in rows], [row[y] for row in rows]
        r = f'{correlation(a, b):.4f}' if min(a) < max(a) and min(b) < max(b) else '—'
        canvas.create_text(center, 20, text=f'{name}    r = {r}', font=('Segoe UI', 11, 'bold'), fill='#15394b')
        canvas.create_text(left, 48, text=UNITS[y], anchor='w')
        canvas.create_text(center, height-12, text=UNITS[x])
        for step in (0, .5, 1):
            xx = left+(right-left)*step
            yy = bottom-(bottom-top)*step
            canvas.create_line(left, yy, right, yy, fill='#d2dfe5')
            canvas.create_text(left-6, yy, text=f'{step*ymax:.4g}', anchor='e')
            canvas.create_text(xx, bottom+15, text=f'{step*xmax:.4g}')
        canvas.create_line(left, top, left, bottom, right, bottom, fill='#68808c')
        for row in rows[::max(1, (len(rows)+999)//1000)]:
            px = left + row[x]/xmax*(right-left)
            py = bottom - row[y]/ymax*(bottom-top)
            canvas.create_oval(px-1.6, py-1.6, px+1.6, py+1.6, outline='',
                               fill=('#355c80', '#008574', '#b46028')[j])
        if (x, y) == (1, 2) and xmax >= 10 and ymax >= 50:
            px = left + 10/xmax*(right-left)
            py = bottom - 50/ymax*(bottom-top)
            canvas.create_line(px, top, px, bottom, fill='#263b46', dash=(4, 3))
            canvas.create_line(left, py, right, py, fill='#263b46', dash=(4, 3))
