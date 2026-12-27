"""为嵌入式资料清单建立本地 SQLite 索引。清单应是全量快照。

python indexer.py --root ROOT --manifest JSON --db DB [--rebuild] [--no-fts]

PDF 需要 pypdfium2。PDF 使用从 1 开始的物理页码，DOCX 使用逻辑段号。
重复运行按 id、路径、大小及修改时间跳过已完成项。--rebuild 强制重读。
--no-fts 保留正文，省略或撤下 FTS5 索引。再次使用默认模式可恢复。
"""

import argparse
from collections import Counter
from contextlib import closing
import importlib.util
import json
from pathlib import Path, PureWindowsPath
import re
import sqlite3
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

# 细分用途优先于 MCU 型号。分类只依据标题和开头几页，来源字段原样保留。
_RULES = [
    ("电机控制", r"电机|马达|伺服|永磁同步|无刷|无感控制|\b(?:motor|FOC|BLDC|PMSM|SVPWM|VESC|DRV8\d\w*)\b"),
    ("RTOS与Linux", r"实时操作系统|操作系统原理|内核移植|嵌入式系统移植|Free.?RTOS|RT.?Thread|Zephyr|Linux|Ubuntu|u-?boot|[uµμ]C/?OS|ThreadX|\b(?:RTOS|OpenWrt|POSIX|VxWorks)\b"),
    ("HAL/LL与SDK", r"固件库|标准(?:外设)?库|库函数|函数库|驱动库|外设库|开发套件|STM32Cube(?:[A-Z]\d|FW)|ESP-IDF|HAL库|\b(?:HAL|LL|SDK|SPL|CMSIS|DriverLib)\b|low.layer drivers?|hardware abstraction layer"),
    ("控制理论", r"控制理论|自动控制|控制工程|控制系统设计|现代控制|控制算法|控制器设计|系统辨识|卡尔曼|状态空间|最优控制|滑模|自适应控制|模糊控制|control theory|control systems?|\b(?:PID|LQR|MPC|Kalman)\b"),
    ("光学与光电", r"光学|光电|光谱|光纤|激光|光耦|光敏|光子|光源|光路|光照|红外|镜头|optical|optics|laser|photodiode|optoelectronic|optocoupler"),
    ("传感器", r"传感|陀螺|加速度计|惯性测量|编码器|霍尔|温湿度|测距|磁力计|sensor|encoder|gyroscope|accelerometer|\b(?:IMU|MEMS|MPU-?[69]\d{3}|ICM-?\d{5}|BMI\d{3}|AS5\d{3})\b"),
    ("电源", r"电源|供电|开关稳压|稳压器|稳压芯片|电池|充电|降压|升压|逆变器|变换器|功率电子|整流|电压调节器|功率器件|power (?:supply|management|converter)|regulator|battery|charger|DC[-/ ]?DC|AC[-/ ]DC|\b(?:buck|boost|flyback|LDO|PMIC|PFC|BMS|MOSFET|IGBT|TPS[567]\d\w*)\b"),
    ("模拟与采样", r"模拟电[路子]|模电|模数|数模|放大器|运放|比较器|采样|信号调理|数据采集|滤波器|电压基准|运算放大|analog.to.digital|digital.to.analog|amplifier|op.amp|comparator|\b(?:ADC|DAC|AFE|SAR|ADS\d\w*|INA\d\w*)\b"),
    ("射频与无线", r"射频|无线|蓝牙|天线|微波|雷达|卫星定位|蜂窝|物联网|无线电|Wi-?Fi|ZigBee|Bluetooth|LoRa|NFC|antenna|wireless|radio frequency|\b(?:RF|RFID|BLE|GPS|GNSS|[45]G|LTE|NB-IoT|UWB)\b"),
    ("存储", r"存储|闪存|内存|硬盘|文件系统|SD卡|存贮|memory chip|flash memory|fatfs|\b(?:EEPROM|FRAM|[NSD]?RAM|SDRAM|DDR\d?|NAND|NOR|Flash|eMMC|SDHC|W25Q\d\w*)\b"),
    ("显示", r"显示|液晶|数码管|触摸屏|触控屏|屏幕|人机界面|图形界面|display|LVGL|TouchGFX|emWin|\b(?:LCD|OLED|TFT|HMI|GUI|HDMI|SSD1306|ST77\d\w*|ILI9\d\w*)\b"),
    ("PCB与硬件设计", r"原理图|布线|印制板|电路板|硬件设计|硬件开发|信号完整性|电磁兼容|封装设计|焊接|接地设计|电路设计|高速数字|Layout|Altium|Cadence|Allegro|OrCAD|KiCad|PADS|EasyEDA|立创EDA|PCB|hardware design|\b(?:EMI|EMC|SIwave|ESD)\b"),
    ("接口与通信", r"通信|通讯|总线|串口|串行|接口|以太网|协议|收发器|网络编程|CAN总线|Modbus|Ethernet|EtherCAT|CANopen|TCP/IP|RS[- ]?(?:232|485|422)|I[²2]C|\b(?:UART|USART|SPI|IIC|CAN-?FD|USB|PHY|TCP|UDP|MQTT|PROFINET|LIN|JTAG|SWD)\b|(?-i:\bCAN\b)"),
    ("编程语言与通用开发", r"编程|程序设计|开发语言|C语言|数据结构|算法导论|设计模式|面向对象|软件工程|软件架构|代码大全|程序员|汇编语言|计算机基础|计算机组成|深度学习|机器学习|人工智能|数据库|操作系统概念|源码分析|C\+\+|C#|Python|JavaScript|programming|software engineering|\b(?:Java|Rust|Go|Git|CMake|SQL|MATLAB|Simulink|Lua|C99|C11)\b"),
    ("MCU/SoC与工具链", r"单片机|微控制器|处理器|开发板|片上系统|开发环境|工具链|编译器|仿真器|调试器|烧录|下载器|嵌入式开发|汇编指令|microcontroller|microprocessor|reference manual|datasheet|programmer|toolchain|Cortex|STM[38]|GD32|CH32|AT32|ESP[38]|MSP430|TMS320|LPC\d|PIC\d|ATmega|RISC-?V|Keil|CubeMX|CubeIDE|J-?Link|ST-?Link|OpenOCD|PlatformIO|Arduino|Raspberry Pi|\b(?:MCU|SoC|ARM|FPGA|DSP|AVR|IAR|GCC|MDK|IDE|uVision)\b"),
]


# re.ASCII 允许汉字与相邻英文缩写之间匹配单词边界。
TOPICS = [(name, re.compile(regex, re.I | re.ASCII)) for name, regex in _RULES]
MODEL = re.compile(
    r"\b(?:[A-Z]{1,9}-?\d{2,}[A-Z0-9]*|[A-Z]{2,8}\d[A-Z]\w{1,10}|"
    r"(?:ESP|NRF|STM|GD|CH|AT|RA|RX|MAX|SN|TPS|DRV|AD|ISO|UM|RM|AN|DS|SL[AU])\d[A-Z0-9]+)"
    r"(?:-[A-Z0-9]{1,10}){0,3}\b", re.I | re.ASCII
)
FEATURE = re.compile(
    r"\b(?:MCU|SoC|DSP|FPGA|ARM|Cortex-[AMR]\d+\w*|RISC-V|HAL|LL|SDK|CMSIS|SPL|"
    r"FreeRTOS|RT-Thread|Linux|Zephyr|Keil|IAR|GCC|Python|MATLAB|Simulink|"
    r"ADC|DAC|DMA|PWM|GPIO|I2C|IIC|SPI|UART|USART|CAN-?FD|USB|Ethernet|Modbus|"
    r"RS-?(?:232|485)|FOC|BLDC|PMSM|SVPWM|PID|LDO|DC-?DC|MOSFET|IGBT|"
    r"IMU|MEMS|BLE|Wi-?Fi|RF|LoRa|EEPROM|Flash|LCD|OLED|LVGL|PCB|EMC|EMI)\b|"
    r"(?-i:\bCAN\b)|C\+\+|电机|运放|电源|传感器|蓝牙|光电|控制理论|采样|滤波|显示|串口",
    re.I | re.ASCII
)


def classify(title, lead=""):
    """返回主分类及逗号分隔的主题词和型号。"""
    title = unicodedata.normalize("NFKC", title).replace("_", " ")
    lead = lead.replace("_", " ")
    category = next((name for name, rx in TOPICS if rx.search(title)), "")
    if not category:
        # 正文按关键词出现频次分类，避免只因目录里偶然提到某个外设就归入该类。
        scores = [(sum(1 for _ in rx.finditer(lead)), name) for name, rx in TOPICS]
        count, name = max(scores, key=lambda pair: pair[0])
        category = name if count else "其他"
    tags = {}
    for text in (title, lead):
        for rx in (MODEL, FEATURE):
            added = 0
            for match in rx.finditer(text):
                value = match[0]
                key = value.upper()
                if key in tags or len(key) > 36:
                    continue
                tags[key] = key if rx is MODEL else value
                added += 1
                if added == 6:
                    break
    return category, ",".join(tags.values())


CJK_GAP = re.compile(r"(?<=[\u3400-\u9fff]) (?=[\u3400-\u9fff])")
PAGE_NUMBER = re.compile(r"[-—\s]*(?:(?:page|第)\s*)?\d+(?:\s*(?:of|/|共)\s*\d+)?\s*页?[-—\s]*", re.I)


def normalize(text):
    text = " ".join(text.replace("\x00", "").split())
    return CJK_GAP.sub("", text)


def pdf_pages(path):
    import pypdfium2 as pdfium

    with closing(pdfium.PdfDocument(path)) as pdf:
        for index in range(len(pdf)):
            try:
                with closing(pdf[index]) as page, closing(page.get_textpage()) as chars:
                    body = normalize(chars.get_text_bounded())
                    if PAGE_NUMBER.fullmatch(body) or not any(c.isalnum() for c in body):
                        body = ""
            except Exception:
                body = None
            yield body


def legacy_parts(path):
    """Word 97–2003 主文流，只读无加密文档，按约 4000 字划段。"""
    import olefile
    import struct

    with olefile.OleFileIO(str(path)) as word:
        if word.get_size('WordDocument') > 128 * 1024**2:
            raise ValueError("主文过大")
        data = word.openstream('WordDocument').read()
        flags = struct.unpack_from("<H", data, 10)[0]
        if data[:2] != b"\xec\xa5" or flags & 0x8100:
            raise ValueError("无法读取此 Word 文档")
        which = "1Table" if flags & 512 else "0Table"
        if word.get_size(which) > 64 * 1024**2:
            raise ValueError("表过大")
        table = word.openstream(which).read()
        end = struct.unpack_from("<I", data, 76)[0]
        offset, length = struct.unpack_from("<II", data, 418)
        clx = table[offset:offset+length]
        j = 0
        while j < len(clx) and clx[j] == 1:
            j += 3 + struct.unpack_from("<H", clx, j+1)[0]
        if j >= len(clx) or clx[j] != 2 or end > 8_000_000:
            raise ValueError("表格式不支持")
        nbytes = struct.unpack_from("<I", clx, j+1)[0]
        parts = clx[j+5:j+5+nbytes]
        n, remainder = divmod(nbytes-4, 12)
        if nbytes != len(parts) or n < 1 or n > 150000 or remainder:
            raise ValueError("分段表无效")
        cp = struct.unpack_from(f"<{n+1}I", parts)
        if cp[0] or cp[-1] < end or any(a>b for a,b in zip(cp, cp[1:])):
            raise ValueError("位置表无效")
        text = []
        for i in range(n):
            if cp[i] >= end:
                break
            count = min(end,cp[i+1])-cp[i]
            packed = struct.unpack_from("<I", parts, 4*(n+1)+8*i+2)[0]
            narrow = packed & 0x40000000
            start = (packed & 0x3fffffff)//(2 if narrow else 1)
            stop = start+count*(1 if narrow else 2)
            if stop > len(data):
                raise ValueError("分段越界")
            text.append(data[start:stop].decode("cp1252" if narrow else "utf-16le",errors="replace"))
        full = re.sub(r"[\x00-\x1f]", " ", "".join(text))
        for start in range(0,len(full),4000):
            yield normalize(full[start:start+4000])



def docx_parts(path):
    # 只读正文 XML，不解包到磁盘，不跟随文档中的外部链接。
    with zipfile.ZipFile(path) as doc, doc.open("word/document.xml") as stream:
        if doc.getinfo("word/document.xml").file_size > 96 * 1024 * 1024:
            raise ValueError("文档过大")
        part, paragraph = "", []
        for _, element in ET.iterparse(stream, events=("end",)):
            tag = element.tag.rsplit("}", 1)[-1]
            if tag == "t":
                paragraph.append(element.text or "")
            elif tag in ("tab", "br", "cr"):
                paragraph.append(" ")
            elif tag == "p":
                line = normalize("".join(paragraph))
                paragraph.clear()
                if line:
                    if part and len(part) + len(line) > 4000:
                        yield part
                        part = ""
                    part = (part + "\n" + line).strip()
            element.clear()
        if part:
            yield part


SCHEMA = """
CREATE TABLE documents(
    id INTEGER PRIMARY KEY, title TEXT, source TEXT, path TEXT,
    category TEXT, tags TEXT, status TEXT, pages INTEGER, indexed_pages INTEGER,
    file_size INTEGER, mtime_ns INTEGER
);
CREATE TABLE pages(
    doc_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page_no INTEGER NOT NULL, body TEXT NOT NULL, rowid INTEGER PRIMARY KEY,
    UNIQUE(doc_id,page_no)
);
"""
FTS = """
CREATE VIRTUAL TABLE pages_fts USING fts5(
    body, content='pages', content_rowid='rowid', tokenize='trigram', columnsize=0
);
CREATE TRIGGER pages_ai AFTER INSERT ON pages BEGIN
    INSERT INTO pages_fts(rowid,body) VALUES(new.rowid,new.body);
END;
CREATE TRIGGER pages_ad AFTER DELETE ON pages BEGIN
    INSERT INTO pages_fts(pages_fts,rowid,body) VALUES('delete',old.rowid,old.body);
END;
INSERT INTO pages_fts(pages_fts) VALUES('rebuild');
"""
NO_FTS = """
DROP TRIGGER pages_ai;
DROP TRIGGER pages_ad;
DROP TABLE pages_fts;
"""


def configure(db, use_fts):
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA temp_store=MEMORY")
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if not tables:
        db.executescript("BEGIN;\n" + SCHEMA + "PRAGMA user_version=1;\nCOMMIT;")
    elif version != 1 or not {"documents", "pages"} <= tables:
        raise ValueError("目标不是可用的资料索引库，请指定新数据库。")
    if use_fts and "pages_fts" not in tables:
        db.executescript("BEGIN;\n" + FTS + "COMMIT;")
    elif not use_fts and "pages_fts" in tables:
        db.executescript("BEGIN;\n" + NO_FTS + "COMMIT;")
        db.execute("VACUUM")


def read_manifest(path):
    with path.open(encoding="utf-8-sig") as file:
        rows = json.load(file)
    if not isinstance(rows, list):
        raise ValueError("清单应为 JSON 数组。")
    seen = set()
    for n, row in enumerate(rows, 1):
        if (not isinstance(row, dict) or type(row.get("id")) is not int
                or not 0 < row["id"] < 2**63 or row["id"] in seen
                or any(not isinstance(row.get(key), str) or "\x00" in row[key]
                       for key in ("title", "source", "path"))):
            raise ValueError(f"清单第 {n} 项无效或 id 重复。")
        seen.add(row["id"])
    return rows


def locate(root, relative):
    """返回合法文件路径、状态、体积、修改时间。不扫描 ROOT 目录。"""
    if not relative:
        return None, "title_only", None, None
    winpath = PureWindowsPath(relative)
    if (winpath.anchor or ":" in relative or ".." in winpath.parts
            or any(part.endswith((" ", ".")) for part in winpath.parts)
            or winpath.is_reserved()):
        return None, "invalid_path", None, None
    try:
        path = root.joinpath(*winpath.parts).resolve()
        if not path.is_relative_to(root) or path == root:
            return None, "invalid_path", None, None
        stat = path.stat()
        if not path.is_file():
            return None, "invalid_path", None, None
        status = "" if path.suffix.lower() in (".pdf", ".docx", ".txt", ".md", ".doc") else "unsupported"
        return path, status, stat.st_size, stat.st_mtime_ns
    except FileNotFoundError:
        return None, "missing", None, None
    except (OSError, ValueError, RuntimeError):
        return None, "error", None, None


def extract(db, doc_id, path):
    is_pdf = path.suffix.lower() == ".pdf"
    count = indexed = failed = 0
    lead = []
    try:
        if path.suffix.lower() in (".txt", ".md"):
            raw = path.read_text("utf-8-sig")
            pages = (normalize(raw[i:i+4000]) for i in range(0,len(raw),4000))
        elif path.suffix.lower() == ".doc":
            pages = legacy_parts(path)
        else:
            pages = pdf_pages(path) if is_pdf else docx_parts(path)
        with closing(pages):
            for count, body in enumerate(pages, 1):
                if body is None:
                    failed += 1
                elif body:
                    db.execute("INSERT INTO pages(doc_id,page_no,body) VALUES(?,?,?)",
                               (doc_id, count, body))
                    indexed += 1
                    if indexed <= 4:
                        lead.append(body[:3000])
    except sqlite3.Error:
        raise
    except Exception:
        failed += 1
    if failed:
        status = "partial" if indexed else "error"
    elif indexed:
        status = "ok"
    else:
        status = "scanned" if is_pdf and count else "title_only"
    return status, count, indexed, "\n".join(lead)


def index_one(db, root, row, rebuild):
    doc_id, title, source, relative = (row[key] for key in ("id", "title", "source", "path"))
    path, status, size, mtime = locate(root, relative)
    stored_path = "" if status == "invalid_path" else relative
    previous = db.execute(
        "SELECT title,source,path,file_size,mtime_ns,status FROM documents WHERE id=?",
        (doc_id,)
    ).fetchone()
    reusable = {status} if status else {"ok", "scanned", "title_only", "ocr", "partial_ocr"}
    if (not rebuild and previous and previous[:5] == (title, source, stored_path, size, mtime)
            and previous[5] in reusable and previous[5] != "error"):
        return previous[5], True

    # 每份文档各自提交。中断只会回滚正在处理的一份，重跑时可继续。
    with db:
        db.execute("DELETE FROM documents WHERE id=?", (doc_id,))
        db.execute("INSERT INTO documents(id,title,source,path,file_size,mtime_ns) VALUES(?,?,?,?,?,?)",
                   (doc_id, title, source, stored_path, size, mtime))
        lead = ""
        count = indexed = 0
        if not status:
            status, count, indexed, lead = extract(db, doc_id, path)
        category, tags = classify(title, lead)
        db.execute("""UPDATE documents SET category=?,tags=?,status=?,pages=?,indexed_pages=?
                      WHERE id=?""", (category, tags, status, count, indexed, doc_id))
    return status, False


def build(root, manifest, db_path, *, rebuild=False, use_fts=True):
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("根目录无效。")
    rows = read_manifest(manifest)
    if not rows:
        raise ValueError("清单为空，已有索引保持不变。")
    labelled = manifest.parent / "主题标注.json"
    topics = json.loads(labelled.read_text(encoding="utf-8-sig")) if labelled.exists() else {}
    if (any(r["path"].lower().endswith(".pdf") for r in rows)
            and importlib.util.find_spec("pypdfium2") is None):
        print("缺少 pypdfium2，当前无法提取 PDF 正文。", file=sys.stderr)
    if db_path.resolve() == manifest.resolve():
        raise ValueError("数据库路径与清单重复。")
    stats = Counter()
    skipped = 0
    with closing(sqlite3.connect(db_path)) as db:
        configure(db, use_fts)
        ids = {row["id"] for row in rows}
        for n, row in enumerate(rows, 1):
            status, cached = index_one(db, root, row, rebuild)
            stats[status] += 1
            skipped += cached
            if n % 100 == 0:
                print(f"[{n}/{len(rows)}] 已复用 {skipped} 份", file=sys.stderr, flush=True)
        # 仅在成功读完整份清单后处理已移除的条目。
        removed = [(i,) for i, in db.execute("SELECT id FROM documents") if i not in ids]
        with db:
            db.executemany("DELETE FROM documents WHERE id=?", removed)
        with db:
            for row in rows:
                item = topics.get(str(row["id"]))
                if not item or item["title"] != row["title"]:
                    continue
                old = db.execute("SELECT tags,category FROM documents WHERE id=?", (row["id"],)).fetchone()
                terms = [t for t in (item["tags"]+","+old[0]).split(",") if t]
                aliases = ",".join(dict.fromkeys(terms))
                if old[0] != aliases or old[1] != item["category"]:
                    db.execute("UPDATE documents SET category=?,tags=? WHERE id=?",
                               (item["category"],aliases,row["id"]))
        pages = db.execute("SELECT coalesce(sum(indexed_pages),0) FROM documents").fetchone()[0]
    return {"total": len(rows), "skipped": skipped, "removed": len(removed),
            "indexed_pages": pages, "fts": use_fts, "status": dict(stats)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--rebuild", action="store_true", help="强制重读清单中文件")
    parser.add_argument("--no-fts", action="store_true", help="停用 FTS5，保留页正文")
    args = parser.parse_args()
    try:
        result = build(args.root, args.manifest, args.db, rebuild=args.rebuild, use_fts=not args.no_fts)
    except (json.JSONDecodeError, UnicodeError):
        print("请检查清单 JSON 格式和 UTF-8 编码。", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except (OSError, sqlite3.Error) as exc:
        print(f"无法完成索引，{type(exc).__name__}", file=sys.stderr)
        if isinstance(exc, sqlite3.Error):
            print("请检查数据库、磁盘空间和 FTS5 trigram 支持，可用 --no-fts。", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
