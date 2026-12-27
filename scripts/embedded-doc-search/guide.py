"""从已核实的 SQLite 目录生成分类速查、离线网页、可筛选表格。"""
import argparse
import os
import csv
import html
from pathlib import Path
import re
import sqlite3
from urllib.parse import quote
from collections import defaultdict
from contextlib import closing

TOPICS = {
    "MCU 与处理器":"查引脚、额定值、内核、外设寄存器与勘误。先核对料号和封装。",
    "HAL、SDK 与固件":"查 HAL、LL 或标准外设库函数。对照工程实际采用的库及版本。",
    "开发板与核心板":"查板载电源、跳线、接口和复用关系。确认评估板版本。",
    "FPGA 与可编程逻辑":"查器件系列、封装管脚、配置模式和设计规则。",
    "实时操作系统":"查 FreeRTOS 任务、队列、同步及内核 API，注意适用版本。",
    "Linux 系统与内核":"查架构、内存、调度、构建、跟踪和系统管理。",
    "Linux 驱动与外设":"查设备树、驱动模型、IIO、USB、I²C、SPI 与网络子系统。",
    "编程与构建":"查 C、C++、Lua、Shell、Make 和 CMake。",
    "电机与驱动":"查 BLDC、FOC、栅极驱动、自举、编码器、霍尔和电机接口。",
    "控制理论":"查控制系统、稳定性和调节器设计方法。",
    "电源与变换器":"查反激、Buck、LDO、PMIC 与保护。先核对电源域和工况。",
    "模拟与采样":"查运放、比较器、基准、信号调理、电流检测、ADC 和 DAC。",
    "传感器与测量":"查温湿度、气压、测距、指纹、震动等输入模块的量程和接口。",
    "光电与成像":"查激光器、光电探测器、CCD 与相机。",
    "时钟与逻辑":"查实时时钟、时钟分配和数字逻辑。",
    "接口与通信":"查 CAN、USB、串口、RS-485、网络 PHY 与电平转换。",
    "无线与射频":"查无线模块、收发器、射频接口和天线。",
    "存储器":"查 SPI Flash、EEPROM、SRAM、DDR 与 eMMC。",
    "音频电路":"查编解码器、功放、输入与输出接口。",
    "显示与触控":"查 LCD、触控控制器、显示接口和数码管。",
    "PCB 与硬件设计":"查原理图、EMC、叠层、接地、布局、供电和信号完整性。",
    "待核资料":"仅有文件名或现有证据不足以判定主题，请结合正文复核。"
}
LABEL={"ocr":"OCR 识别","partial_ocr":"部分 OCR","ok":"正文可查","partial":"部分正文","scanned":"未提取文字","error":"解析异常","title_only":"仅标题","unsupported":"格式待处理","missing":"缺少原件","invalid_path":"路径异常"}

def clean(s):
    return ' '.join(str(s or '').split())

def md(s):
    return re.sub(r'([\\`\[\]|*_<>])',r'\\\1',clean(s))

def table_value(s):
    return "'"+s if s.lstrip().startswith(('=', '+', '-', '@')) else s

def ref(doc,root,relative,out):
    if not doc["path"]:
        return ""
    try:
        f=(root/doc["path"]).resolve()
        f.relative_to(root)
        if not f.is_file() or f.suffix.lower() not in (".docx",".pdf",".md",".txt",".doc"):
            return ""
        if f.suffix.lower()==".doc":
            f=f.parent
        if relative and f.drive.casefold()==out.resolve().drive.casefold():
            return quote(Path(os.path.relpath(f,out.resolve())).as_posix(),safe='/')
        return f.as_uri()
    except (OSError,ValueError,RuntimeError):
        return ""

def create(db, root, out, relative=False):
    root=root.resolve(strict=True)
    out.mkdir(exist_ok=True,parents=True)
    with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)) as c:
        c.row_factory=sqlite3.Row
        docs=[dict(r) for r in c.execute("SELECT * FROM documents ORDER BY title COLLATE NOCASE,id")]
        demo=[]
        for key in ("HAL_GPIO_Init","ADC","FreeRTOS","SPI","I2C","FOC"):
            hit=c.execute("""SELECT d.id,d.title,p.page_no FROM pages p JOIN documents d ON p.doc_id=d.id
                           WHERE instr(lower(p.body),lower(?))>0 AND lower(d.path) LIKE '%.pdf'
                           ORDER BY p.rowid LIMIT 1""",(key,)).fetchone()
            if hit: demo.append((key,hit[0],hit[1],hit[2]))
    hashes=defaultdict(list)
    stamp=db.parent/'原件核对表.csv'
    if stamp.is_file():
        current={str(d["id"]):d for d in docs}
        with stamp.open('r',encoding='utf-8-sig',newline='') as stream:
            for line in csv.DictReader(stream):
                saved=current.get(line['编号'])
                if saved and saved['path']==line['相对路径'] and str(saved['file_size'])==line['文件字节数']:
                    hashes[line['SHA-256']].append(saved)
    same=[rows for rows in hashes.values() if len(rows)>1]
    groups=defaultdict(list)
    for d in docs:
        d['ref']=ref(d,root,relative,out)
        d['state']=LABEL.get(d['status'],d['status'])
        groups[d['category']].append(d)
    cats=sorted(groups,key=lambda s:list(TOPICS).index(s) if s in TOPICS else len(TOPICS))
    files=sum(bool(d["ref"]) for d in docs)
    full=sum(bool(d["indexed_pages"]) for d in docs)
    count=sum(d["indexed_pages"] for d in docs)
    stats=f"{len(docs)} 条记录 · {files} 份原件 · {full} 份可查正文 · {count:,} 个可检索页或文本段"
    nav=["# 嵌入式开发文档库 · 分类速查","",stats,"","## 怎么查","","1. 运行本机检索工具，输入器件型号、函数名或连续短语。可按主题筛选，双击结果打开原件。","2. 想看原文所在页时选择「仅正文」。PDF 页码从文件第一页起算，书内印刷页码可能不同。Word 和纯文本按逻辑段编号。","3. 只想找文件可开 [离线分类目录](分类速查.html)，也可在 [分类清单](分类清单.csv) 中筛选标题、型号、标签和状态。","4. 每份资料按主要用途归入一类，跨主题用标签找。编号只用于定位，选型时以完整订货号和文档版本为准。来源目录单独保留。仅标题、未提取文字或解析异常的条目不作为已验证的技术依据。","5. 分类基于资料清单，增补时核对编号和主题。","","## 试着搜索","","以下是这次实际索引首次命中的位置，可能先命中目录或索引页。","","| 搜索词 | 编号 | 命中文件 | PDF 页 |","| --- | ---: | --- | ---: |"]
    nav.extend(f"| {md(key)} | {i} | {md(title)} | {p} |" for key,i,title,p in demo)
    nav.extend(["","## 按任务选择主题","","| 主题 | 条目 | 正文可查 | 适用任务 |","| --- | ---: | ---: | --- |"])
    h=html.escape
    menu=[];sections=[]
    with (out/'分类清单.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['编号','技术主题','资料名称','标签','状态','文件页或段数','可查页或段','原件相对路径','来源'])
        for ix,cat in enumerate(cats,1):
            bucket=groups[cat]
            description=TOPICS.get(cat,'按型号或名称查阅。')
            nav.append(f"| {md(cat)} | {len(bucket)} | {sum(bool(x['indexed_pages']) for x in bucket)} | {md(description)} |")
            menu.append(f'<a href="#g{ix}">{h(cat)} <small>{len(bucket)}</small></a>')
            sections.append(f'<section id="g{ix}"><h2>{h(cat)} <small>{len(bucket)} 份</small></h2><p>{h(description)}</p>')
            for d in bucket:
                title=h(d['title'])
                link=d['ref']
                if link: title=f'<a href="{h(link,quote=True)}">{title}</a>'
                length=f'{d["indexed_pages"]}/{d["pages"]}' if d['pages'] else '—'
                sections.append(f'<article><code>{d["id"]}</code><div><strong>{title}</strong><span>{h(d["tags"].replace(",", " · "))}</span></div><aside>{h(d["state"])}<br>{length}</aside></article>')
                w.writerow([table_value(str(d[x])) for x in ('id','category','title','tags','state','pages','indexed_pages','path','source')])
            sections.append('</section>')
    if same:
        nav.extend(['','## 相同内容的不同条目','','以下按本次原件核对表的 SHA-256 比较，仅合并展示，文件均保留。后续替换文件需要重新核对。',''])
        for k,group in enumerate(same,1):
            nav.append(f"{k}. "+' · '.join(str(doc['id'])+' '+md(doc['title']) for doc in group))
    for cat in cats:
        nav.extend(['','## '+md(cat),'',TOPICS.get(cat,''),'','| 编号 | 资料 | 检索词 | 状态 |','| ---: | --- | --- | --- |'])
        for d in groups[cat]:
            title=md(d['title'])
            if d['ref']:title='['+title+']('+d["ref"]+')'
            nav.append(f'| {d["id"]} | {title} | {md(d["tags"].replace(",", " · "))} | {d["state"]} |')
    nav.extend(['','## 使用范围','','分类依据包括文档题名、可提取正文及专题标注。相同系列的不同版本分开保留。没有正文索引的资料需打开原件核对。OCR 文字仅供定位，型号、数值、引脚和公式需回看原页。旧版 DOC 只链接到所在文件夹。在线盘网页预览可能不支持本地链接，请在同步目录中使用。',''])
    (out/'分类速查.md').write_text('\n'.join(nav),encoding='utf-8')
    if same:
        tips='　｜　'.join('、'.join(str(d['id']) for d in group) for group in same)
        sections.append(f'<details><summary>内容相同的 {len(same)} 组原件编号</summary><p>同组文件的字节校验值相同，均已保留。</p><p>{h(tips)}</p></details>')
    page=HTML.replace('%%STATS%%',stats).replace('%%MENU%%',''.join(menu)).replace('%%CONTENTS%%',''.join(sections))
    if relative:
        page=re.sub(r"<script>.*?</script>", "", page, flags=re.S)
        page=re.sub(r"<form>.*?</form>\s*<p>.*?</p>", "<p>按 Ctrl+F 搜索标题和标签，正文检索在本机工具中运行。</p>", page, flags=re.S)
        page=page.replace("script-src 'unsafe-inline'", "script-src 'none'")
    (out/'分类速查.html').write_text(page,encoding='utf-8')
    print('topics',len(cats),'entries',len(docs),'linked',files,'with text',full,'units',count,'example hits',len(demo))

HTML=r"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'">
<title>嵌入式开发文档库 · 分类速查</title>
<style>
*{box-sizing:border-box}body{margin:0;font:15px/1.65 'Microsoft YaHei UI',sans-serif;color:#163248;background:#f2f5f7}main{max-width:1260px;margin:auto;padding:28px}header{background:#102f49;color:white;padding:32px 38px;border-radius:16px;border-top:5px solid #1bc6ad}h1{font-size:30px;margin:0 0 10px}header p{color:#bed4e4;margin:0}input{border:1px solid #abc1ce;padding:13px 16px;font:inherit;border-radius:8px;max-width:640px;width:100%}input:focus{outline:3px solid #39c9b0}form{display:flex;gap:18px;align-items:center;margin:24px 0 8px}output{white-space:nowrap}section{margin:20px 0;padding:24px;background:white;border-radius:12px;scroll-margin-top:14px}h2{margin:0;font-size:21px}small,aside,p,span{color:#516b80}small{float:right;font-size:13px;font-weight:400}p{margin:6px 0 17px}a{color:#056e67;text-decoration:none}a:hover{text-decoration:underline}nav{display:grid;gap:5px 22px;grid-template-columns:repeat(auto-fit,minmax(220px,1fr))}nav a{padding:6px 10px;background:white;border-radius:6px}article:not([hidden]){display:grid;grid-template-columns:52px minmax(0,1fr) 104px;gap:10px;padding:13px 0;border-top:1px solid #dfebef}article:hover{background:#f5fbfa}code{color:#667f90}strong{font-weight:600;overflow-wrap:anywhere}span{display:block;font-size:12px;overflow-wrap:anywhere}aside{text-align:right;font-size:13px}footer{position:fixed;right:18px;bottom:14px}footer a{display:block;color:white;background:#006e65;padding:8px 13px;border-radius:7px}@media(max-width:650px){main{padding:10px}header,section{padding:16px}h1{font-size:24px}article:not([hidden]){grid-template-columns:40px minmax(0,1fr)}aside{display:none}nav{grid-template-columns:1fr 1fr}nav a{font-size:13px}form{display:block}}
</style><main id="top"><header><h1>嵌入式开发文档库</h1><p>%%STATS%%</p></header>
<form><input id="q" aria-label="查找标题、型号、标签" type="search" placeholder="搜索标题、型号、标签，例如 STM32F1 HAL"><output id="hits"></output></form>
<p>空格分隔多个关键词。点击标题打开同步目录中的原件。全文和页码检索请使用本机检索工具。</p>
<nav>%%MENU%%</nav>%%CONTENTS%%</main><footer><a href="#top">回到顶部 ↑</a></footer>
<script>
const q=document.getElementById('q'),hits=document.getElementById('hits');
const groups=[...document.querySelectorAll('section')].map(s=>[s,[...s.querySelectorAll('article')].map(a=>[a,(s.querySelector('h2').textContent+' '+a.textContent).toLowerCase()])]);
function filter(){const words=q.value.toLowerCase().trim().split(/\s+/);let total=0;
for(const [s,rows] of groups){let n=0;for(const [a,txt] of rows){a.hidden=!words.every(w=>txt.includes(w));if(!a.hidden)n++}
s.hidden=!n;const x=document.querySelector('nav a[href="#'+s.id+'"]');x.hidden=!n;x.querySelector('small').textContent=n;s.querySelector('small').textContent=n+' 份';total+=n}
hits.textContent='找到 '+total+' 份'}
q.oninput=filter;document.querySelector('form').onsubmit=e=>e.preventDefault();filter()
</script></html>"""

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True,type=Path)
    p.add_argument('--root',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--relative',action='store_true')
    args=p.parse_args()
    create(args.db,args.root,args.out,args.relative)
