import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox, filedialog

from generator import SOURCE, FIELDS, parse_row, read_source, save_csv
from viewer import COLUMNS
from widgets import Grid


class Editor:
    def __init__(self, parent, filename):
        self.filename = filename
        self.original = Path(filename.get()).resolve()
        self.rows = read_source(self.original)
        self.changed = False
        self.win = tk.Toplevel(parent)
        self.win.title('Редактор CSV   •   ' + self.original.name)
        self.win.geometry('900x540')
        self.win.minsize(800, 420)
        self.win.transient(parent)
        self.win.protocol('WM_DELETE_WINDOW', self.close)
        panel = ttk.Frame(self.win, padding=12)
        panel.pack(fill='both', expand=True)
        ttk.Label(panel, text='Выберите строку и измените поля. Для новой доставки заполните поля и нажмите «Добавить».').pack(anchor='w')
        bar = ttk.Frame(panel)
        bar.pack(fill='x', pady=8)
        self.fields = []
        for name in COLUMNS[1:]:
            ttk.Label(bar, text=name).pack(side='left')
            item = ttk.Entry(bar, width=19 if not self.fields else 9)
            item.pack(side='left', padx=(5, 14))
            self.fields.append(item)
        actions = ttk.Frame(panel)
        actions.pack(fill='x', pady=(0, 8))
        for title, action in [('Добавить', self.add), ('Изменить строку', self.modify),
                              ('Удалить строку', self.remove)]:
            ttk.Button(actions, text=title, command=action).pack(side='left', padx=(0, 5))
        ttk.Button(actions, text='Сохранить копию и выбрать', style='Go.TButton',
                   command=self.save).pack(side='right')
        self.grid = Grid(panel, 'source', data=True)
        self.grid.export.pack_forget()
        self.grid.tree.bind('<<TreeviewSelect>>', self.fill)
        self.refresh(0)
        self.win.grab_set()

    def refresh(self, index):
        self.grid.set(COLUMNS, [(i, *r) for i, r in enumerate(self.rows, 1)])
        self.grid.page = index // self.grid.size
        self.grid.show()
        self.grid.tree.selection_set(str(index))
        self.grid.tree.see(str(index))
        self.fill()

    def selected(self):
        selected = self.grid.tree.selection()
        if selected:
            return self.grid.rows[int(selected[0])][0] - 1
        return None

    def fill(self, event=None):
        i = self.selected()
        if i is not None:
            for field, value in zip(self.fields, self.rows[i]):
                field.delete(0, 'end')
                field.insert(0, str(value))

    def values(self):
        values = [field.get() for field in self.fields]
        values[1] = values[1].replace(',', '.')
        try:
            return parse_row(values)
        except ValueError:
            messagebox.showerror('Проверьте поля', 'Укажите район, путь от 0,1 до 10 000 км, целые минуты от 1 до 100 000 и цену от 1 до 10 000 000 руб.', parent=self.win)

    def add(self):
        row = self.values()
        if row:
            self.rows.append(row)
            self.changed = True
            self.refresh(len(self.rows)-1)

    def modify(self):
        i = self.selected()
        if i is None:
            return messagebox.showinfo('Редактор', 'Выберите строку в таблице.', parent=self.win)
        row = self.values()
        if row:
            self.rows[i] = row
            self.changed = True
            self.refresh(i)

    def remove(self):
        i = self.selected()
        if i is None or len(self.rows) <= 2:
            return messagebox.showinfo('Редактор', 'Выберите строку. В файле должны остаться хотя бы две доставки.', parent=self.win)
        if messagebox.askyesno('Удалить строку?', f'Убрать доставку № {i+1} из копии?', parent=self.win):
            self.rows.pop(i)
            self.changed = True
            self.refresh(min(i, len(self.rows)-1))

    def save(self):
        name = filedialog.asksaveasfilename(parent=self.win, initialfile='deliveries_edit.csv',
                    defaultextension='.csv', filetypes=[('CSV', '*.csv')])
        if not name:
            return
        path = Path(name).resolve()
        if path in (SOURCE.resolve(), self.original) or path.suffix.lower() != '.csv':
            return messagebox.showerror('Выберите другое имя', 'Укажите новый CSV. Исходный файл сохраняется без изменений.', parent=self.win)
        try:
            save_csv(path, FIELDS, self.rows)
        except OSError as error:
            return messagebox.showerror('Ошибка сохранения', str(error), parent=self.win)
        self.filename.set(str(path))
        self.win.destroy()

    def close(self):
        if not self.changed or messagebox.askyesno('Закрыть редактор?', 'Закрыть без сохранения изменений?', parent=self.win):
            self.win.destroy()
