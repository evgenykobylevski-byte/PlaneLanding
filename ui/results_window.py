from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk

from core.params import SimulationParams
from ui.compare import changed_field_labels, format_changed_fields, format_delta, run_summary
from ui.theme import (
    ACCENT,
    BG,
    BORDER,
    FONT_SECTION,
    FONT_TITLE,
    FONT_UI_SMALL,
    ORANGE,
    PURPLE,
    SURFACE,
    TEAL,
    TEXT,
    show_maximized,
)
from ui.widgets import MetricCard
from ui.output_table import build_extended_output_table
from visualization.plots import figure_catalog, build_figure, downsample_series, set_overlay_visible
from visualization.hover import attach_hover_annotations


class ResultsWindow(tk.Toplevel):
    """Таблица и графики одного расчёта. Если передан previous — можно сравнить прогоны."""

    def __init__(
        self,
        master,
        title: str,
        series: dict,
        params: SimulationParams,
        distance_m: float,
        previous: dict | None = None,
    ):
        super().__init__(master)
        self.title(title)
        self.configure(bg=BG)
        self.geometry("1320x820")
        self.minsize(1040, 640)
        show_maximized(self)
        self._init_state(series, params, distance_m, previous)
        self._build_header()
        self._build_summary()
        self._build_status()
        self._build_body()
        self._apply_compare_chrome()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._prebuild_job = self.after(30, self._prebuild_next)

    def _init_state(self, series, params, distance_m, previous) -> None:
        self.series = series
        self.plot_series = downsample_series(series)
        self.params = params
        self.distance_m = distance_m
        self.previous = previous
        self.previous_plot_series = downsample_series(previous["series"]) if previous else None
        self.catalog = figure_catalog()
        self.figure_category = {fig_title: category for category, fig_title in self.catalog}
        self.figure_cache: dict[str, object] = {}
        self.view_cache: dict[str, ttk.Frame] = {}
        self.item_kind: dict[str, tuple] = {}
        self.table_frame = None
        self.current_view = None
        self.canvases: dict[str, object] = {}
        self.metric_cards: list = []
        self._prebuild_job = None
        self._prebuild_queue = [fig_title for _category, fig_title in self.catalog]
        self._closed = False
        self.compare_var = tk.BooleanVar(value=bool(previous))
        self.graph_hint_var = tk.StringVar()
        self.diff_text_var = tk.StringVar()
        self.status_var = tk.StringVar()
        if previous:
            self.changed_text = format_changed_fields(changed_field_labels(params, previous["params"]))
        else:
            self.changed_text = ""

    def _build_header(self) -> None:
        header = ttk.Frame(self, padding=(18, 14, 18, 6))
        header.pack(fill="x")
        tk.Label(
            header,
            text="Результаты расчёта",
            bg=BG,
            fg=TEXT,
            font=FONT_TITLE,
            anchor="w",
        ).pack(side="left")
        if hasattr(self.master, "open_help"):
            ttk.Button(header, text="Справка", style="Ghost.TButton", command=self.master.open_help).pack(side="right")
        if self.previous:
            ttk.Checkbutton(
                header,
                text="Показать предыдущий прогон",
                variable=self.compare_var,
                command=self._toggle_compare,
            ).pack(side="right", padx=(0, 12))

    def _build_summary(self) -> None:
        current = run_summary(self.series, self.distance_m)
        previous_summary = (
            run_summary(self.previous["series"], self.previous["distance_m"])
            if self.previous else None
        )
        summary = ttk.Frame(self, padding=(18, 4, 18, 6))
        summary.pack(fill="x")
        cards = (
            ("Пробег", f"{current['distance_m']:.1f} м", ACCENT, "distance_m", "м", 1),
            ("Последняя точка", f"{current['stop_time_s']:.1f} с", TEAL, "stop_time_s", "с", 1),
            ("Скорость касания", f"{current['touchdown_kmh']:.1f} км/ч", ORANGE, "touchdown_kmh", "км/ч", 1),
            ("Макс. уход от оси", f"{current['max_lateral_m']:.2f} м", PURPLE, "max_lateral_m", "м", 2),
        )
        for card_title, value_text, accent, key, unit, digits in cards:
            delta = None
            if previous_summary is not None:
                delta = format_delta(current[key], previous_summary[key], unit, digits=digits)
            card = MetricCard(summary, card_title, value_text, accent=accent, delta=delta)
            card.pack(side="left", fill="x", expand=True, padx=(0, 10))
            self.metric_cards.append(card)

        end = "В конце пробега" if self.params.final_static_stop_point_enabled else "В последней строке"
        info = (
            f"{end}  Y = {current['final_y_m']:+.2f} м   ·   "
            f"При макс. |Y|  Y = {current['peak_y_m']:+.2f} м, "
            f"t = {current['peak_time_s']:.2f} с, S = {current['peak_distance_m']:.1f} м. "
            "Плюс — вправо от оси ВПП."
        ) if self.params.lateral_control_enabled else "Боковой канал отключён."
        ttk.Label(self, text=info, padding=(18, 2, 18, 6), wraplength=820).pack(fill="x")

        if self.previous:
            diff_bar = ttk.Frame(self, padding=(18, 0, 18, 8))
            diff_bar.pack(fill="x")
            ttk.Label(
                diff_bar,
                textvariable=self.diff_text_var,
                style="Muted.TLabel",
                wraplength=1200,
                justify="left",
            ).pack(anchor="w")

    def _build_status(self) -> None:
        status = ttk.Frame(self, style="Status.TFrame", padding=(16, 7, 16, 7))
        status.pack(fill="x", side="bottom")
        ttk.Label(status, textvariable=self.status_var, style="Status.TLabel").pack(anchor="w")

    def _build_body(self) -> None:
        body = ttk.PanedWindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=14, pady=(8, 8))
        left = ttk.Frame(body, padding=(0, 0, 8, 0))
        right = ttk.Frame(body)
        body.add(left, weight=0)
        body.add(right, weight=1)

        ttk.Label(left, text="Таблица и графики", style="Field.TLabel", font=FONT_SECTION).pack(
            anchor="w", padx=4, pady=(0, 8)
        )

        tree_wrap = ttk.Frame(left)
        tree_wrap.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(tree_wrap, show="tree", selectmode="browse", height=30)
        scrollbar = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.column("#0", width=300, stretch=True)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self._fill_nav_tree()

        self.content_frame = ttk.Frame(right)
        self.content_frame.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<MouseWheel>", self._wheel_tree)
        table_item = next(item for item, kind in self.item_kind.items() if kind[0] == "table")
        self.tree.selection_set(table_item)
        self._show_table()

    def _fill_nav_tree(self) -> None:
        """Слева: таблица, затем категории графиков и сами графики."""
        table_item = self.tree.insert("", "end", text="Таблица результатов", open=True)
        self.item_kind[table_item] = ("table",)
        category_nodes: dict[str, str] = {}
        for category, fig_title in self.catalog:
            if category not in category_nodes:
                category_nodes[category] = self.tree.insert("", "end", text=category, open=True)
            child = self.tree.insert(category_nodes[category], "end", text=fig_title)
            self.item_kind[child] = ("figure", fig_title)

    def _comparing(self) -> bool:
        """Сравнение включено только если есть предыдущий прогон и галочка стоит."""
        return bool(self.previous) and bool(self.compare_var.get())

    def _apply_compare_chrome(self):
        """Подписи карточек, строка отличий и статус — без перестроения графиков."""
        comparing = self._comparing()
        for card in self.metric_cards:
            card.set_delta_visible(comparing)
        self.graph_hint_var.set("Сплошная — этот расчёт, пунктир — предыдущий" if comparing else "")
        if comparing and self.changed_text:
            self.diff_text_var.set(self.changed_text)
            self.status_var.set(self.changed_text)
            return
        self.diff_text_var.set("\u00a0" if self.previous else "")
        self.status_var.set("")

    def _hide_current(self):
        """Спрятать текущую таблицу или график, не уничтожая виджет — повторный показ мгновенный."""
        if self.current_view is not None:
            try:
                if self.current_view.winfo_exists() and self.current_view.winfo_manager():
                    self.current_view.pack_forget()
            except tk.TclError:
                pass
        self.current_view = None
        if self.table_frame is not None:
            try:
                if self.table_frame.winfo_exists() and self.table_frame.winfo_manager():
                    self.table_frame.pack_forget()
            except tk.TclError:
                pass

    def _wheel_tree(self, event):
        """Колесо крутит только дерево слева, не соседнюю прокрутку главного окна."""
        self.tree.yview_scroll(int(-event.delta / 120), "units")
        return "break"

    def _on_select(self, _event=None):
        """Выбор в дереве: таблица, график или категория (тогда берём первый дочерний)."""
        selection = self.tree.selection()
        if not selection:
            return
        kind = self.item_kind.get(selection[0])
        if kind is None:
            children = self.tree.get_children(selection[0])
            if children:
                self.tree.selection_set(children[0])
            return
        if kind[0] == "table":
            self._show_table()
        else:
            self._show_figure(kind[1])

    def _show_table(self):
        """Таблица строится один раз и потом только pack/unpack."""
        self._hide_current()
        if self.table_frame is None:
            callback = getattr(self.master, "open_result_help", None)
            self.table_frame = build_extended_output_table(
                self.content_frame,
                self.series,
                help_callback=callback,
            )
        self.table_frame.pack(fill="both", expand=True)
        self.current_view = self.table_frame

    def _overlay(self):
        """Данные предыдущего прогона для пунктира. None — строить график без сравнения."""
        if self.previous_plot_series is None:
            return None
        return self.previous_plot_series, self.previous["params"]

    def _get_figure(self, title: str):
        """Фигура из кэша или новая. Если есть previous, пунктир сразу кладётся на оси."""
        fig = self.figure_cache.get(title)
        if fig is None:
            fig = build_figure(self.plot_series, self.params, title, overlay=self._overlay())
            if self.previous is not None:
                set_overlay_visible(fig, self._comparing())
            self.figure_cache[title] = fig
        return fig

    def _ensure_view(self, title: str) -> ttk.Frame:
        """Канва и панель графика: создаём при первом показе, дальше берём из view_cache."""
        view = self.view_cache.get(title)
        if view is not None:
            return view

        fig = self._get_figure(title)
        view = ttk.Frame(self.content_frame)

        graph_header = ttk.Frame(view, padding=(4, 2, 4, 6))
        graph_header.pack(side="top", fill="x")
        ttk.Label(graph_header, text=title, style="Field.TLabel", font=FONT_SECTION).pack(side="left")
        ttk.Label(
            graph_header,
            textvariable=self.graph_hint_var,
            style="Muted.TLabel",
            font=FONT_UI_SMALL,
        ).pack(side="left", padx=(12, 0))
        help_callback = getattr(self.master, "open_graph_help", None)
        if help_callback is not None:
            category = self.figure_category.get(title, "Основные")
            ttk.Button(
                graph_header,
                text="? О графике",
                style="Ghost.TButton",
                command=lambda t=title, c=category: help_callback(t, c),
            ).pack(side="right")

        canvas = FigureCanvasTkAgg(fig, master=view)
        self.canvases[title] = canvas
        toolbar = NavigationToolbar2Tk(canvas, view, pack_toolbar=False)
        toolbar.config(background=BG)
        for child in toolbar.winfo_children():
            try:
                child.config(background=BG)
            except tk.TclError:
                pass
        toolbar.update()
        toolbar.pack(side="top", fill="x")

        attach_hover_annotations(fig)
        canvas.draw()
        canvas.get_tk_widget().configure(bg=SURFACE, highlightthickness=1, highlightbackground=BORDER)
        canvas.get_tk_widget().pack(side="top", fill="both", expand=True)

        self.view_cache[title] = view
        return view

    def _show_figure(self, title: str):
        """Показать график. Если он ещё в очереди предрасчёта — строим сразу."""
        self._hide_current()
        if title in self._prebuild_queue:
            self._prebuild_queue = [item for item in self._prebuild_queue if item != title]
        view = self._ensure_view(title)
        view.pack(fill="both", expand=True)
        self.current_view = view

    def _toggle_compare(self):
        """Галочка сравнения: только видимость пунктира, без пересоздания фигур."""
        visible = self._comparing()
        for fig in self.figure_cache.values():
            set_overlay_visible(fig, visible)
        for canvas in self.canvases.values():
            try:
                canvas.draw_idle()
            except Exception:
                pass
        self._apply_compare_chrome()

    def _prebuild_next(self):
        """По одной фигуре за тик, чтобы окно не зависало после открытия."""
        self._prebuild_job = None
        if self._closed or not self.winfo_exists():
            return
        while self._prebuild_queue:
            title = self._prebuild_queue.pop(0)
            if title in self.figure_cache:
                continue
            try:
                self._get_figure(title)
            except Exception:
                self._prebuild_job = self.after(15, self._prebuild_next)
                return
            self._prebuild_job = self.after(15, self._prebuild_next)
            return

    def _on_close(self):
        """Остановить предрасчёт и отпустить фигуры matplotlib."""
        self._closed = True
        if self._prebuild_job is not None:
            try:
                self.after_cancel(self._prebuild_job)
            except Exception:
                pass
            self._prebuild_job = None
        self.view_cache.clear()
        self.figure_cache.clear()
        self.destroy()
