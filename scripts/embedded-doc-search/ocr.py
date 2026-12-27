"""离线补录扫描 PDF。Windows PowerShell 5.1、pypdfium2、Pillow。

python ocr.py --root ROOT --db DB --scratch DIR [--max-pages 1000] [--jobs 1]
优先使用中文识别引擎，无结果时尝试英文。图像仅通过内存传输。
"""
import argparse
import base64
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import closing, contextmanager, ExitStack
import io
import json
from pathlib import Path, PureWindowsPath
import re
import sqlite3
import subprocess
import sys

import pypdfium2 as pdfium


@contextmanager
def worker(scratch):
    script = Path(__file__).resolve().with_suffix(".ps1")
    proc = subprocess.Popen(
        ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-File", str(script)],
        cwd=scratch, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW
    )
    try:
        if proc.stdout.readline().strip() != b"READY":
            raise RuntimeError("Windows OCR initialization failed")
        yield proc
    finally:
        try:
            proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        proc.stdout.close()


def render_page(pdf, page_no):
    image = io.BytesIO()
    with closing(pdf[page_no - 1]) as page:
        scale = min(3, 2300 / max(page.get_size()))
        with closing(page.render(scale=scale, grayscale=True)) as bitmap:
            with bitmap.to_pil() as pil:
                pil.save(image, "PNG", compress_level=1)
    return image.getvalue()


def recognize(proc, png):
    proc.stdin.write(base64.b64encode(png) + b"\n")
    proc.stdin.flush()
    reply = proc.stdout.readline()
    if not reply:
        raise BrokenPipeError
    if not reply.startswith(b"OK "):
        raise ValueError("Windows OCR failed")
    text = base64.b64decode(reply[3:]).decode("utf-8")
    text = " ".join(text.replace("\x00", "").split())
    return re.sub(r"(?<=[\u3400-\u9fff]) (?=[\u3400-\u9fff])", "", text)


def locate(root, relative):
    part = PureWindowsPath(relative)
    if (part.anchor or ":" in relative or ".." in part.parts or part.is_reserved()
            or any(x.endswith((" ", ".")) for x in part.parts)):
        raise ValueError("Unsafe path")
    path = root.joinpath(*part.parts).resolve()
    if not path.is_relative_to(root) or path.suffix.lower() != ".pdf" or not path.is_file():
        raise ValueError("Invalid PDF")
    return path


SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS ocr_pages(
    doc_id INTEGER REFERENCES documents(id) ON DELETE CASCADE,
    page_no INTEGER, PRIMARY KEY(doc_id,page_no)
);
CREATE TABLE IF NOT EXISTS ocr_blank(
    doc_id INTEGER REFERENCES documents(id) ON DELETE CASCADE,
    page_no INTEGER, PRIMARY KEY(doc_id,page_no)
);
"""


def save_page(db, doc_id, page_no, text):
    with db:
        if not text:
            db.execute("INSERT OR IGNORE INTO ocr_blank VALUES(?,?)", (doc_id, page_no))
            return False
        changed = db.execute("""INSERT INTO pages(doc_id,page_no,body)
                                SELECT ?,?,? WHERE NOT EXISTS (
                                SELECT 1 FROM pages WHERE doc_id=? AND page_no=?)""",
                             (doc_id, page_no, text, doc_id, page_no)).rowcount
        if changed:
            # pages_ai 触发器负责 FTS5，同步不可重复写入。
            db.execute("INSERT OR IGNORE INTO ocr_pages VALUES(?,?)", (doc_id, page_no))
            db.execute("""UPDATE documents SET status='partial_ocr',
                          indexed_pages=(SELECT COUNT(*) FROM pages WHERE doc_id=?) WHERE id=?""",
                       (doc_id, doc_id))
    return bool(changed)


def process_document(db, workers, pdf, doc_id, todo, stats, limit):
    # 进程仅在前一次请求收到了回应后才归还。每个在途任务独占一对管道。
    idle = list(workers)
    pending = {}
    complete = True
    with ThreadPoolExecutor(max_workers=len(workers)) as pool:
        while todo or pending:
            while idle and todo:
                if limit is not None and stats["attempted"] >= limit:
                    complete = False
                    todo.clear()
                    break
                page_no = todo.popleft()
                stats["attempted"] += 1
                try:
                    # PDFium、Pillow 和 SQLite 始终在主线程。先腾出进程再生成页图。
                    png = render_page(pdf, page_no)
                except Exception:
                    stats["page_errors"] += 1
                    complete = False
                    continue
                proc = idle.pop()
                pending[pool.submit(recognize, proc, png)] = (proc, page_no)
                del png
            if not pending:
                break
            ready, _ = wait(pending, return_when=FIRST_COMPLETED)
            for future in ready:
                proc, page_no = pending.pop(future)
                idle.append(proc)
                try:
                    text = future.result()
                except BrokenPipeError:
                    raise
                except Exception:
                    stats["page_errors"] += 1
                    complete = False
                    continue
                stats["added"] += save_page(db, doc_id, page_no, text)
                stats["blank"] += not text
                processed = stats["attempted"] - len(pending)
                if processed % 50 == 0:
                    print(f"已处理 {processed} 页，补录 {stats['added']} 页",
                          file=sys.stderr, flush=True)
    return complete


def supplement(db, workers, root, limit):
    db.executescript(SCHEMA)
    docs = db.execute("""SELECT id,path FROM documents WHERE status IN ('scanned','partial_ocr')
                         ORDER BY id""").fetchall()
    stats = dict(attempted=0, added=0, blank=0, page_errors=0, doc_errors=0, completed=0)
    for doc_id, relative in docs:
        if limit is not None and stats["attempted"] >= limit:
            break
        done = {n for n, in db.execute("""SELECT page_no FROM pages WHERE doc_id=?
                   UNION SELECT page_no FROM ocr_blank WHERE doc_id=?""", (doc_id, doc_id))}
        try:
            with closing(pdfium.PdfDocument(locate(root, relative))) as pdf:
                count = len(pdf)
                todo = deque(n for n in range(1, count + 1) if n not in done)
                complete = process_document(db, workers, pdf, doc_id, todo, stats, limit)
        except (sqlite3.Error, BrokenPipeError):
            raise
        except Exception:
            stats["doc_errors"] += 1
            continue
        with db:
            num = db.execute("SELECT COUNT(*) FROM pages WHERE doc_id=?", (doc_id,)).fetchone()[0]
            added = db.execute("SELECT 1 FROM ocr_pages WHERE doc_id=? LIMIT 1", (doc_id,)).fetchone()
            status = ("ocr" if complete else "partial_ocr") if added else "scanned"
            db.execute("UPDATE documents SET status=?,pages=?,indexed_pages=? WHERE id=?",
                       (status, count, num, doc_id))
            stats["completed"] += status == "ocr"
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("--root", "--db", "--scratch"):
        parser.add_argument(option, type=Path, required=True)
    parser.add_argument("--max-pages", type=int)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=1,
                        help="并行识别进程数，默认 1")
    args = parser.parse_args()
    if args.max_pages is not None and args.max_pages <= 0:
        parser.error("--max-pages 应为正整数")
    if not args.root.is_dir() or not args.db.is_file():
        parser.error("资料根目录或索引数据库不存在")
    try:
        args.scratch.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(args.db)) as db, ExitStack() as stack:
            workers = [stack.enter_context(worker(args.scratch)) for _ in range(args.jobs)]
            stats = supplement(db, workers, args.root.resolve(), args.max_pages)
        print(json.dumps(stats))
    except (sqlite3.Error, OSError, RuntimeError) as exc:
        print(f"离线 OCR 中断，{type(exc).__name__}。请检查数据库及 Windows OCR 语言包。",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
