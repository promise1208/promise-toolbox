"""本地嵌入式开发文档库。仅依赖 Python 标准库，索引以只读方式打开。"""

import argparse
from contextlib import closing
import json
import os
from pathlib import Path, PureWindowsPath
import queue
import re
import sqlite3
import threading
import time


OPEN_TYPES = {".pdf", ".txt", ".md", ".docx", ".pptx", ".xlsx"}
LOCATE_TYPES = OPEN_TYPES | {".doc", ".ppt", ".xls"}
SCOPES = {"全部字段": "all", "标题 / 型号 / 标签": "meta", "仅正文": "body"}
STATUS = {
    "ocr": "OCR 识别", "partial_ocr": "部分 OCR",
    "ok": "已索引", "partial": "部分页面已索引", "scanned": "扫描件",
    "title_only": "只有目录信息", "missing": "原件缺失", "unsupported": "暂不支持正文",
    "invalid_path": "路径无效", "error": "索引失败",
}
MAX_DOCS, MAX_HITS, MAX_PREVIEWS = 1500, 5000, 3
TIMEOUT = 10
FIELDS = ("d.id,d.title,d.source,d.path,d.category,d.tags,d.status,"
          "d.pages,d.indexed_pages")


def checked_target(root, relative, folder=False):
    """仅允许资料根目录内的普通文档。解析链接后再次检查路径与扩展名。"""
    if not relative or re.search(r'[\x00-\x1f<>:"|?*]', relative):
        raise ValueError
    rel = PureWindowsPath(relative)
    allowed = LOCATE_TYPES if folder else OPEN_TYPES
    if rel.anchor or rel.suffix.lower() not in allowed or any(
        part == ".." or part.endswith((" ", ".")) or PureWindowsPath(part).is_reserved()
        for part in rel.parts
    ):
        raise ValueError
    base = root.resolve(strict=True)
    target = base.joinpath(*rel.parts).resolve(strict=True)
    target.relative_to(base)
    if target.suffix.lower() not in allowed or not target.is_file():
        raise ValueError
    return target.parent if folder else target


def connect(db):
    conn = sqlite3.connect(db.resolve(strict=True).as_uri() + "?mode=ro",
                           uri=True, timeout=0.5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only=ON")
    return conn


def search(db, query="", category="", scope="all", cancel=None):
    """普通文本查询。保留首批结果，限制高频词的扫描量与预览数。"""
    word = query.strip()
    if len(word) > 200 or "\x00" in word or scope not in SCOPES.values():
        raise ValueError
    deadline = time.monotonic() + TIMEOUT
    docs = {}
    limited = False
    timed_out = False

    def stopped():
        return (cancel is not None and cancel.is_set()) or time.monotonic() >= deadline

    def add(row, meta):
        nonlocal limited
        if row["id"] not in docs:
            if len(docs) >= MAX_DOCS:
                limited = True
                return None
            doc = dict(row)
            doc.pop("rid", None)
            doc.pop("page_no", None)
            docs[row["id"]] = dict(doc, matched_metadata=meta, hits=[])
        return docs[row["id"]]

    # 对 LIKE 和 FTS5 分别转义，用户输入永远作为字面文本传入。
    like = "%" + re.sub(r"([\\%_])", r"\\\1", word) + "%"
    cat = " AND d.category = ?" if category else ""
    cats = [category] if category else []
    with closing(connect(db)) as conn:
        conn.set_progress_handler(stopped, 1000)
        try:
            if not word or scope != "body":
                fields = ("title", "category", "tags")
                where = " OR ".join(f"d.{col} LIKE ? ESCAPE '\\'" for col in fields)
                sql = f"SELECT {FIELDS} FROM documents d WHERE 1" + cat
                args = cats.copy()
                if word:
                    sql += f" AND ({where})"
                    args += [like] * len(fields)
                sql += " ORDER BY d.title COLLATE NOCASE, d.id LIMIT ?"
                for row in conn.execute(sql, args + [MAX_DOCS + 1]):
                    if add(row, bool(word)) is None:
                        break
            if word and scope != "meta" and not stopped():
                if len(word) >= 3 and conn.execute(
                    "SELECT 1 FROM sqlite_schema WHERE name='pages_fts'").fetchone():
                    tables = "pages_fts JOIN pages p ON p.rowid=pages_fts.rowid"
                    match = "pages_fts MATCH ?"
                    key = '"' + word.replace('"', '""') + '"'
                else:
                    tables, match, key = "pages p", "p.body LIKE ? ESCAPE '\\'", like
                sql = (f"SELECT {FIELDS}, p.rowid rid, p.page_no FROM {tables} "
                       f"JOIN documents d ON d.id=p.doc_id WHERE {match}" + cat + " LIMIT ?")
                rows = conn.execute(sql, [key] + cats + [MAX_HITS + 1])
                for n, row in enumerate(rows):
                    if stopped() or n == MAX_HITS:
                        limited = True
                        break
                    doc = add(row, False)
                    if not doc or len(doc["hits"]) >= MAX_PREVIEWS:
                        continue
                    # 正文只读取命中点附近的一小段，避免大页面占用过多内存。
                    excerpt = conn.execute(
                        "SELECT substr(body, max(1,instr(lower(body),lower(?))-95),360)"
                        " FROM pages WHERE rowid=?", (word, row["rid"])
                    ).fetchone()[0]
                    doc["hits"].append({"page": row["page_no"], "excerpt": excerpt.strip()})
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode != sqlite3.SQLITE_INTERRUPT:
                raise
            limited = True
        if stopped():
            limited = timed_out = True
    return dict(documents=list(docs.values()), truncated=limited, timed_out=timed_out)


def run_gui(root, db, initial_category, initial_scope):
    import tkinter as tk
    from tkinter import messagebox, ttk

    app = tk.Tk()
    app.title("嵌入式开发文档库  ·  本机检索")
    app.geometry("1140x720")
    app.minsize(880, 520)
    bg, ink, muted, accent = "#f1f5f8", "#19324a", "#526b80", "#006d69"
    family = "Microsoft YaHei UI"
    app.configure(bg=bg)
    app.option_add("*Font", (family, 10))
    style = ttk.Style(app)
    style.theme_use("clam")
    style.configure(".", font=(family, 10), background=bg, foreground=ink)
    style.configure("TButton", padding=(12, 7))
    style.configure("Go.TButton", background=accent, foreground="white")
    style.map("Go.TButton", background=[("active", "#005857"), ("disabled", "#8ea5b5")])
    style.configure("Treeview", rowheight=34, background="white", fieldbackground="white")
    style.configure("Treeview.Heading", padding=7, font=(family, 10, "bold"))
    style.map("Treeview", background=[("selected", "#d6eeef")],
              foreground=[("selected", "#06494e")])
    try:
        with closing(connect(db)) as conn:
            categories = [r[0] for r in conn.execute(
                "SELECT DISTINCT category FROM documents WHERE category<>'' ORDER BY category"
            )]
            count, pages = conn.execute(
                "SELECT count(*),coalesce(sum(indexed_pages),0) FROM documents"
            ).fetchone()
    except (sqlite3.Error, OSError):
        messagebox.showerror("索引不可用", "无法读取文档索引，请检查索引文件。", parent=app)
        app.destroy()
        return 1

    top = ttk.Frame(app, padding=(20, 16, 20, 10))
    top.pack(fill="x")
    ttk.Label(top, text="嵌入式开发文档库", font=(family, 18, "bold")).pack(side="left")
    ttk.Label(top, text=f"{count:,} 份资料   ·   {pages:,} 条正文索引",
              foreground=muted).pack(side="right")
    bar = ttk.Frame(app, padding=(20, 0, 20, 0))
    bar.pack(fill="x")
    bar.columnconfigure(0, weight=1)
    query = tk.StringVar()
    entry = ttk.Entry(bar, textvariable=query, font=(family, 12))
    entry.grid(row=0, column=0, sticky="ew", ipady=5)
    scope = ttk.Combobox(bar, state="readonly", values=list(SCOPES), width=17)
    scope.current(list(SCOPES.values()).index(initial_scope))
    scope.grid(row=0, column=1, padx=(8, 0), ipady=5)
    category = ttk.Combobox(bar, state="readonly", values=["全部分类"] + categories, width=21)
    category.current(categories.index(initial_category) + 1 if initial_category in categories else 0)
    category.grid(row=0, column=2, padx=8, ipady=5)
    status = ttk.Label(app, foreground=muted, padding=(20, 9))
    status.pack(fill="x")
    split = ttk.Panedwindow(app, orient="horizontal")
    split.pack(fill="both", expand=True, padx=20)
    left, right = ttk.Frame(split), ttk.Frame(split, padding=(10, 0, 0, 0))
    split.add(left, weight=3)
    split.add(right, weight=2)
    table = ttk.Treeview(left, columns=("title", "category", "page"),
                         show="headings", selectmode="browse")
    for key, label, width in (("title", "文档 / 型号", 350), ("category", "技术主题", 155),
                              ("page", "命中页或段", 118)):
        table.heading(key, text=label, anchor="w")
        table.column(key, width=width, minwidth=65, stretch=key == "title")
    yscroll = ttk.Scrollbar(left, command=table.yview)
    table.configure(yscrollcommand=yscroll.set)
    yscroll.pack(side="right", fill="y")
    table.pack(fill="both", expand=True)
    buttons = ttk.Frame(right, padding=(0, 10, 0, 0))
    buttons.pack(side="bottom", fill="x")
    preview = tk.Text(right, width=37, wrap="char", relief="flat", bg="white",
                      fg=ink, padx=16, pady=14, spacing2=4, state="disabled")
    pscroll = ttk.Scrollbar(right, command=preview.yview)
    preview.configure(yscrollcommand=pscroll.set)
    pscroll.pack(side="right", fill="y")
    preview.pack(fill="both", expand=True)
    preview.tag_configure("title", font=(family, 13, "bold"), spacing3=8)
    preview.tag_configure("meta", foreground=muted, spacing3=4)
    preview.tag_configure("page", foreground=accent, font=(family, 10, "bold"), spacing1=12)
    preview.tag_configure("hit", background="#ffe294", foreground="#462d00")
    ttk.Label(app, text="输入型号、标签或连续词组   ·   Enter 搜索   ·   Ctrl+F 定位搜索框"
              "   ·   Esc 重置   ·   双击打开原件", foreground=muted,
              padding=(20, 10)).pack(anchor="w")

    docs = {}
    active = None
    current_word = ""
    inbox = queue.SimpleQueue()

    def selected():
        sel = table.selection()
        return docs.get(sel[0]) if sel else None

    def launch(folder=False):
        doc = selected()
        if doc:
            try:
                dest = checked_target(root, doc["path"], folder)
                os.startfile(str(dest))
            except (OSError, ValueError, RuntimeError, AttributeError):
                messagebox.showwarning("无法打开", "原件不存在、路径不安全或系统没有关联应用。",
                                       parent=app)

    open_btn = ttk.Button(buttons, text="打开原件", style="Go.TButton", command=launch)
    open_btn.pack(side="left")
    locate_btn = ttk.Button(buttons, text="所在文件夹", command=lambda: launch(True))
    locate_btn.pack(side="left", padx=8)

    def show(event=None):
        doc = selected()
        preview.configure(state="normal")
        preview.delete("1.0", "end")
        ext = PureWindowsPath(doc["path"] or "").suffix.lower() if doc else ""
        open_btn.configure(state="normal" if ext in OPEN_TYPES else "disabled")
        locate_btn.configure(state="normal" if ext in LOCATE_TYPES else "disabled")
        if not doc:
            preview.insert("end", "选择一份资料查看详情。", "meta")
        else:
            preview.insert("end", (doc["title"] or "无标题") + "\n", "title")
            state = STATUS.get(doc["status"], doc["status"] or "未知")
            preview.insert("end", f"{doc['category'] or '未分类'}   ·   {state}\n", "meta")
            unit = "段" if ext in (".doc", ".docx", ".txt", ".md") else "页"
            preview.insert("end", f"已索引 {doc['indexed_pages'] or 0} / {doc['pages'] or '未知'} {unit}\n", "meta")
            for field, label in (("tags", "标签"), ("source", "来源"), ("path", "原件")):
                if doc[field]:
                    preview.insert("end", f"{label}   {doc[field]}\n", "meta")
            if doc["status"] in ("ocr","partial_ocr"):
                preview.insert("end", "OCR 识别文字仅供定位，数值和引脚请核对原图。\n", "meta")
            if ext in LOCATE_TYPES - OPEN_TYPES:
                preview.insert("end", "旧版格式仅可定位到所在文件夹。\n", "meta")
            for hit in doc["hits"]:
                unit = "段" if ext in (".doc",".docx",".txt",".md") else "页"
                preview.insert("end", f"第 {hit['page']} {unit}\n", "page")
                body = hit["excerpt"]
                start = 0
                for match in re.finditer(re.escape(current_word), body, re.IGNORECASE):
                    preview.insert("end", body[start:match.start()])
                    preview.insert("end", match.group(), "hit")
                    start = match.end()
                preview.insert("end", body[start:] + "\n")
            if not doc["hits"] and doc["matched_metadata"]:
                preview.insert("end", "\n目录信息命中，暂无正文片段。", "meta")
        preview.configure(state="disabled")
        preview.yview_moveto(0)

    def worker(ticket, word, cat, mode):
        try:
            data = search(db, word, cat, mode, ticket)
        except (sqlite3.Error, OSError, ValueError):
            data = None
        inbox.put((ticket, data))

    def submit(event=None):
        nonlocal active, current_word
        if active:
            active.set()
        active = threading.Event()
        current_word = query.get().strip()
        docs.clear()
        table.delete(*table.get_children())
        show()
        if len(current_word) > 200:
            status.configure(text="检索词请限制在 200 字以内。")
            return
        status.configure(text="正在检索…   短词需要逐页查找，可随时重新搜索。")
        cat = category.get() if category.current() > 0 else ""
        threading.Thread(target=worker, args=(active, current_word, cat, SCOPES[scope.get()]),
                         daemon=True).start()

    def poll():
        while not inbox.empty():
            ticket, data = inbox.get()
            if ticket is not active:
                continue
            if data is None:
                status.configure(text="检索失败，请检查索引文件和 SQLite 版本。")
                continue
            for doc in data["documents"]:
                pages = ", ".join(str(h["page"]) for h in doc["hits"])
                item = table.insert("", "end", values=(doc["title"], doc["category"], pages))
                docs[item] = doc
            note = "每份最多预览 3 个命中位置"
            if data["timed_out"]:
                note = "检索超时，仅显示已找到的结果，请增加关键词或缩小分类范围"
            elif data["truncated"]:
                note = "仅展示部分结果，请输入更具体的词组或选择分类"
            elif not docs:
                note = "请尝试更短的型号或切换至全部字段"
            status.configure(text=f"显示 {len(docs)} 份   ·   {note}")
            if docs:
                first = next(iter(docs))
                table.selection_set(first)
                table.focus(first)
        app.after(80, poll)

    def reset(event=None):
        query.set("")
        category.current(0)
        scope.current(0)
        entry.focus_set()
        submit()

    def focus(event):
        entry.focus_set()
        entry.selection_range(0, "end")
        return "break"

    ttk.Button(bar, text="搜索", command=submit, style="Go.TButton").grid(row=0, column=3)
    ttk.Button(bar, text="重置", command=reset).grid(row=0, column=4, padx=(8, 0))
    table.bind("<<TreeviewSelect>>", show)
    table.bind("<Double-1>", lambda e: open_btn.invoke() if table.identify_row(e.y) else None)
    table.bind("<Return>", lambda e: open_btn.invoke())
    entry.bind("<Return>", submit)
    scope.bind("<<ComboboxSelected>>", submit)
    category.bind("<<ComboboxSelected>>", submit)
    app.bind("<Control-f>", focus)
    app.bind("<Escape>", reset)
    entry.focus_set()
    submit()
    poll()
    app.mainloop()
    if active:
        active.set()
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    setting = os.environ.get("EMBEDDED_DOC_ROOT", "").strip()
    default_root = Path(setting) if setting else None
    parser.add_argument("--root", type=Path, default=default_root, help="文档原件和检索与分类的共同父目录")
    parser.add_argument("--db", type=Path, help="SQLite 索引，默认使用资料根目录内的检索与分类/资料索引.sqlite3")
    parser.add_argument("--query", help="以 JSON 输出检索结果，不启动界面")
    parser.add_argument("--scope", choices=SCOPES.values(), default="all")
    parser.add_argument("--category", default="", help="仅检索指定分类")
    args = parser.parse_args()
    if args.root is None:
        if args.query is not None:
            parser.error("请指定 --root 或 EMBEDDED_DOC_ROOT")
        import tkinter as tk
        from tkinter import filedialog
        dialog = tk.Tk()
        dialog.withdraw()
        folder = filedialog.askdirectory(parent=dialog, title="选择包含「文档原件」与「检索与分类」的目录")
        dialog.destroy()
        if not folder:
            return 0
        args.root = Path(folder)
    if args.db is None:
        args.db = args.root / "检索与分类" / "资料索引.sqlite3"
    if args.query is None:
        return run_gui(args.root, args.db, args.category, args.scope)
    try:
        result = search(args.db, args.query, args.category, args.scope)
    except (sqlite3.Error, OSError, ValueError):
        parser.error("无法查询，请检查索引文件、SQLite 版本及检索词长度（最多 200 字）。")
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
