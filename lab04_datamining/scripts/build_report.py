#!/usr/bin/env python3
"""Build the Lab 04 Word (.docx) and PDF report using the official course table template."""

import json
from pathlib import Path

import docx
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
import pypdf
import win32com.client


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = Path(r"C:\Users\lrmwy\Desktop\大数据实验2\202400390065-侯亚琳-实验二.docx")
OUTPUT_DOCX = ROOT / "202400390065-侯亚琳-实验四.docx"
OUTPUT_PDF = ROOT / "202400390065-侯亚琳-实验四.pdf"


def set_run_font(run, font_name="SimSun", font_size=12, bold=False, italic=False, color=None, underline=False):
    run.bold = bold
    run.italic = italic
    run.underline = underline
    run.font.name = font_name
    run.font.size = Pt(font_size)
    if color is not None:
        run.font.color.rgb = color
    if run._element.rPr is None:
        run._element.get_or_add_rPr()
    rfonts = run._element.rPr.rFonts
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        run._element.rPr.insert(0, rfonts)
    rfonts.set(qn("w:eastAsia"), font_name)


def add_hyperlink(paragraph, url: str, text: str, font_size=12):
    """Insert a clickable external hyperlink formatted in SimSun."""
    part = paragraph.part
    r_id = part.relate_to(url, RT.HYPERLINK, is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)

    new_run = OxmlElement("w:r")
    r_pr = OxmlElement("w:rPr")
    r_fonts = OxmlElement("w:rFonts")
    r_fonts.set(qn("w:ascii"), "SimSun")
    r_fonts.set(qn("w:hAnsi"), "SimSun")
    r_fonts.set(qn("w:eastAsia"), "SimSun")
    r_pr.append(r_fonts)

    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), str(int(font_size * 2)))
    sz_cs = OxmlElement("w:szCs")
    sz_cs.set(qn("w:val"), str(int(font_size * 2)))
    r_pr.append(sz)
    r_pr.append(sz_cs)

    color = OxmlElement("w:color")
    color.set(qn("w:val"), "0563C1")
    r_pr.append(color)

    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")
    r_pr.append(u)

    new_run.append(r_pr)
    t = OxmlElement("w:t")
    t.text = text
    new_run.append(t)
    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)
    return hyperlink


def clear_cell_completely(cell):
    """Remove all paragraphs and nested tables from a cell while preserving cell properties."""
    tc = cell._tc
    tc_pr = tc.find(qn("w:tcPr"))
    for child in list(tc):
        if child is not tc_pr:
            tc.remove(child)
    p = OxmlElement("w:p")
    tc.append(p)
    return cell.paragraphs[0]


def set_cell_text(cell, label, value="", bold_label=True, font_size=12, newline_after_label=False):
    p = clear_cell_completely(cell)
    p.paragraph_format.line_spacing = 1.25
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(1)
    r1 = p.add_run(label + ("\n" if newline_after_label and value else ""))
    set_run_font(r1, "SimSun", font_size, bold=bold_label)
    if value:
        r2 = p.add_run(value)
        set_run_font(r2, "SimSun", font_size, bold=False)
    return p


def add_p(cell, text="", font_size=12, bold=False, align=WD_ALIGN_PARAGRAPH.LEFT,
          space_before=1, space_after=1, line_spacing=1.25):
    p = cell.add_paragraph()
    p.alignment = align
    p.paragraph_format.line_spacing = line_spacing
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    if text:
        run = p.add_run(text)
        set_run_font(run, "SimSun", font_size, bold=bold)
    return p


def add_code_p(cell, text, font_size=8.8):
    p = cell.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.line_spacing = 1.08
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run(text)
    run.font.name = "Consolas"
    run.font.size = Pt(font_size)
    if run._element.rPr is None:
        run._element.get_or_add_rPr()
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "SimSun")
    return p


def add_img(cell, img_path: Path, caption="", width=Inches(4.35)):
    if not img_path.exists():
        raise FileNotFoundError(f"Missing screenshot/figure: {img_path}")
    p_img = cell.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(2)
    p_img.paragraph_format.space_after = Pt(1)
    p_img.add_run().add_picture(str(img_path), width=width)
    if caption:
        p_cap = cell.add_paragraph()
        p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cap.paragraph_format.line_spacing = 1.25
        p_cap.paragraph_format.space_before = Pt(0)
        p_cap.paragraph_format.space_after = Pt(3)
        run_cap = p_cap.add_run(caption)
        set_run_font(run_cap, "SimSun", 9.5, bold=True)


def set_table_borders(tbl):
    tbl_pr = tbl._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "888888")
        borders.append(el)
    tbl_pr.append(borders)


def add_inner_table(cell, headers, rows, col_widths=None, font_size=9.0, center_cols=()):
    tbl = cell.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)
    for j, h in enumerate(headers):
        c = tbl.rows[0].cells[j]
        c.text = ""
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.line_spacing = 1.15
        p.paragraph_format.space_before = Pt(1)
        p.paragraph_format.space_after = Pt(1)
        r = p.add_run(str(h))
        set_run_font(r, "SimSun", font_size, bold=True)
        if col_widths:
            c.width = Inches(col_widths[j])

    for i, row_data in enumerate(rows):
        row = tbl.rows[i + 1]
        tr_pr = row._tr.get_or_add_trPr()
        tr_pr.append(OxmlElement("w:cantSplit"))
        row_cells = row.cells
        for j, val in enumerate(row_data):
            c = row_cells[j]
            c.text = ""
            p = c.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if j in center_cols else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.line_spacing = 1.15
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1)
            r = p.add_run(str(val))
            set_run_font(r, "SimSun", font_size, bold=False)
            if col_widths:
                c.width = Inches(col_widths[j])

    hdr_tr_pr = tbl.rows[0]._tr.get_or_add_trPr()
    hdr_tr_pr.append(OxmlElement("w:cantSplit"))
    hdr_tr_pr.append(OxmlElement("w:tblHeader"))


def generate_report():
    local_metrics = json.loads((ROOT / "results" / "local" / "metrics.json").read_text(encoding="utf-8"))
    spark_metrics = json.loads((ROOT / "results" / "spark" / "metrics.json").read_text(encoding="utf-8"))
    ver = json.loads((ROOT / "results" / "verification.json").read_text(encoding="utf-8"))
    assert ver["passed"] and ver["frequent_itemsets_byte_identical"] and ver["association_rules_byte_identical"]

    freq_rows = [
        line.split("\t")
        for line in (ROOT / "results" / "local" / "frequent_itemsets.tsv").read_text(encoding="utf-8").splitlines()[1:]
        if line.strip()
    ]
    rule_rows = [
        line.split("\t")
        for line in (ROOT / "results" / "local" / "association_rules.tsv").read_text(encoding="utf-8").splitlines()[1:]
        if line.strip()
    ]

    doc = Document(str(TEMPLATE_PATH))
    for section in doc.sections:
        section.top_margin = Inches(0.64)
        section.bottom_margin = Inches(0.64)
        section.left_margin = Inches(0.85)
        section.right_margin = Inches(0.85)

    title_p = doc.paragraphs[0]
    title_p.text = ""
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_p.paragraph_format.space_before = Pt(0)
    title_p.paragraph_format.space_after = Pt(4)
    run_title = title_p.add_run("计算机科学与技术学院 大数据管理与分析 课程实验报告")
    set_run_font(run_title, "SimSun", 15, bold=True)

    table = doc.tables[0]

    # Header metadata rows
    set_cell_text(table.rows[0].cells[0], "实验题目：", "实验四 并行化数据挖掘算法设计")
    set_cell_text(table.rows[0].cells[2], "学号：", "202400390065")
    set_cell_text(table.rows[1].cells[0], "日期：", "2026.12.08")
    set_cell_text(table.rows[1].cells[1], "班级：", "人工智能2班")
    set_cell_text(table.rows[1].cells[2], "姓名：", "侯亚琳")
    p_email = set_cell_text(table.rows[2].cells[0], "Email：", "2070575920@qq.com")
    p_repo = add_p(table.rows[2].cells[0], "", space_before=0, space_after=1)
    r_repo_lbl = p_repo.add_run("GitHub 公开仓库：")
    set_run_font(r_repo_lbl, "SimSun", 12, bold=True)
    add_hyperlink(
        p_repo,
        "https://github.com/lkylkyhyl/lkylkyhyl.git.io/tree/main/lab04_datamining",
        "https://github.com/lkylkyhyl/lkylkyhyl.git.io/tree/main/lab04_datamining",
        font_size=11,
    )

    # Row 3: 实验目的
    set_cell_text(
        table.rows[3].cells[0],
        "实验目的：",
        "面向大规模事务数据挖掘的实际需求，掌握并行化数据挖掘算法的拆分思想与分布式编程模型。"
        "本实验基于公开零售购物篮事务数据集，设计频繁项集与关联规则挖掘方案，"
        "分别在单机环境下实现非并行化 Apriori 算法，在 Linux 伪分布式 YARN 集群下实现基于 Apache Spark RDD 的两阶段并行化 SON 算法，"
        "对比两者的运行性能与挖掘指标，并严格校验并行与非并行输出结果的 100% 完全一致性。",
        newline_after_label=True,
    )

    # Row 4: 实验软件和硬件环境
    set_cell_text(
        table.rows[4].cells[0],
        "实验软件和硬件环境：",
        "1. 宿主机环境：Windows 11 64 位，Intel Core i7-14700HX 处理器，16 GB 内存；\n"
        "2. 虚拟机与操作系统：Oracle VM VirtualBox 7.1.8，Ubuntu 22.04.5 LTS 64 位（Linux 6.8.0-138-generic，主机名 sasuke-VirtualBox，分配内存 3.8 GiB，Swap 3.8 GiB，根分区 51 GB）；\n"
        "3. 基础软件环境：OpenJDK 1.8.0_504，Python 3.10.12，Apache Hadoop 3.3.6（伪分布式启动 NameNode、DataNode、SecondaryNameNode、ResourceManager、NodeManager）；\n"
        "4. 并行计算平台：Apache Spark 3.5.3（YARN Client 模式，Driver/Executor/AM 均配置 512 MB 内存，RDD 分区数 4）；\n"
        "5. 数据集与 HDFS 路径：零售购物篮数据集 groceries.csv（9,835 条交易记录，169 种商品），HDFS 输入目录 /user/sasuke/lab4/input/，输出结果目录 /user/sasuke/lab4/output_20261208101737/。",
        newline_after_label=True,
    )

    # Row 5: 实验原理和方法
    set_cell_text(
        table.rows[5].cells[0],
        "实验原理和方法：",
        "1. 数据集特征与挖掘定义：\n"
        "选用经典零售购物篮数据集 groceries.csv（共 N = 9,835 条有效购物篮交易、169 种独立商品、43,367 次购买项，平均每篮 4.41 件商品）。"
        "设定最小支持度阈值 s = 0.005（对应最小绝对频数 ceil(0.005 × 9835) = 50）、最小置信度阈值 min_confidence = 0.30，"
        "提取所有全局频繁 k-项集及强关联规则 X -> Y，计算支持度 Sup(X∪Y) = cnt(X∪Y)/N、置信度 Conf(X->Y) = cnt(X∪Y)/cnt(X) 与提升度 Lift = Conf(X->Y)/Sup(Y)。\n"
        "2. 非并行单机 Apriori 算法：\n"
        "依据向下闭合（先验）性质，从频繁 1-项集 L1 起逐层自连接并剪枝生成候选 k-项集 Ck，构建首项哈希索引加速单机交易扫描，依次精确计数过滤至不再产生候选集为止。\n"
        "3. 并行化 Spark RDD SON（Savasere-Omiecinski-Navathe）算法：\n"
        "传统 Apriori 需对全数据集执行 K 轮全局扫描与调度；SON 算法利用分布式分区特性，仅需两阶段即可完成全部阶数的频繁项集精确挖掘：\n"
        "• 阶段一（分区局部挖掘与全局候选归并）：将交易 RDD 均匀切分为 P = 4 个分区，利用 mapPartitions 在各分区本地独立执行 Apriori，"
        "局部阈值取 max(1, floor(s × n_i))。根据鸽巢原理，任意全局频繁项集必至少在一个分区中局部频繁，故经 distinct() 去重合并后可得到无漏检的全局候选超集（共 1,840 个）；\n"
        "• 阶段二（广播索引与分布式精确计数）：Driver 将候选集按长度与首项组织为索引后通过 sc.broadcast 广播至 Executor，mapPartitions 统计各分区命中频数，经 reduceByKey(add) 汇总全局精确整数频数并筛选 cnt >= 50，最终写入 HDFS 并生成关联规则。\n"
        "4. 结果 100% 一致性设计：\n"
        "两端统一执行首尾去空格、篮内去重与字典序规范化；全流程基于精确整数累加统计频数，规则指标统一基于整数频数计算并格式化至 10 位小数，规避分布式浮点树形规约误差，结合固定多键排序确保输出字节级完全一致。",
        newline_after_label=True,
    )

    # Row 6: 实验步骤
    c_steps = table.rows[6].cells[0]
    set_cell_text(c_steps, "实验步骤：（不要求罗列完整源代码）", "", newline_after_label=False)

    add_p(c_steps, "1. 数据集上传与分布式环境准备：", bold=True, space_before=2)
    add_p(
        c_steps,
        "启动 HDFS 与 YARN 全部 5 个守护进程并等待退出安全模式，将 groceries.csv（500,843 字节）上传至 HDFS /user/sasuke/lab4/input/；"
        "单机端直接读取本地副本执行顺序 Apriori，并行端通过 spark-submit --master yarn --deploy-mode client 提交至 YARN 集群执行。",
    )

    add_p(c_steps, "2. 核心算法伪代码设计：", bold=True, space_before=2)
    pseudo = (
        "// 阶段一：Spark RDD 分区局部 Apriori 挖掘候选超集\n"
        "candidates = baskets_rdd.mapPartitions(part -> Apriori(part, max(1, floor(s * len(part))))).distinct().collect()\n"
        "// 阶段二：广播全局候选集并在各分区计数后全局规约过滤\n"
        "bc_cands = sc.broadcast(index_by_length_and_first_item(candidates))\n"
        "frequent = baskets_rdd.mapPartitions(part -> count_hits(part, bc_cands.value))\n"
        "                      .reduceByKey(add).filter(cnt >= ceil(s * N)).collect()\n"
        "// 后处理：与单机版采用完全一致的整数比值计算 Sup/Conf/Lift 并写入 HDFS 与本地 TSV"
    )
    add_code_p(c_steps, pseudo, font_size=8.6)

    add_p(c_steps, "3. 伪分布式运行监控与一致性验证截图：", bold=True, space_before=2)
    add_img(
        c_steps,
        ROOT / "screenshots" / "yarn_app_detail.png",
        "图 1：YARN Web 界面监控 Spark SON 作业执行状态（application_1796696230181_0001, SUCCEEDED）",
        width=Inches(3.75),
    )
    add_img(
        c_steps,
        ROOT / "screenshots" / "hdfs_explorer.png",
        "图 2：HDFS Web 目录浏览器查看实验输入与分布式输出目录（/user/sasuke/lab4）",
        width=Inches(3.75),
    )
    add_img(
        c_steps,
        ROOT / "screenshots" / "terminal_consistency.png",
        "图 3：Linux 终端 diff -s、sha256sum 及脚本校验并行与单机结果字节级完全一致",
        width=Inches(3.75),
    )

    add_p(c_steps, "4. 并行化与非并行化挖掘结果对比分析：", bold=True, space_before=2)
    add_p(
        c_steps,
        f"单机 Apriori 与 Spark SON 均精确挖掘出 {ver['independent_oracle_verified_itemsets']} 个频繁项集与 "
        f"{ver['independent_oracle_verified_rules']} 条关联规则（{ver['min_confidence']*100:.0f}% 以上置信度）。"
        "两者本地输出及 HDFS 分布式输出文件的 SHA-256 校验码完全重合（频繁项集 0d5b235a...、关联规则 af3d2cd1...）。",
    )

    cmp_rows = [
        ("算法范式", "单机顺序逐层 Apriori（K=4 轮扫描）", "Spark RDD 两阶段 SON（仅 2 轮分布式扫描）"),
        ("运行环境", "Ubuntu 22.04 单机 Python 3.10", "YARN Client 模式（application_1796696230181_0001）"),
        ("全局候选数", f"{sum(local_metrics['candidate_counts_by_k'].values())} 个（全库逐层连接）", f"{spark_metrics['son_global_candidates_total']} 个（4 分区局部归并）"),
        ("频繁项集数", "1,001 个（1/2/3/4 阶：120 / 605 / 264 / 12）", "1,001 个（1/2/3/4 阶：120 / 605 / 264 / 12）"),
        ("关联规则数", "487 条（min_conf = 0.30）", "487 条（min_conf = 0.30）"),
        ("执行耗时", f"{local_metrics['elapsed_seconds']} s（无集群启动开销）", f"总计 {spark_metrics['elapsed_seconds']} s（核心阶段 1/2：{spark_metrics['phase1_seconds']} s / {spark_metrics['phase2_seconds']} s）"),
        ("结果一致性", "基准真值（独立暴力扫描 100% 校验通过）", "与单机字节级 100% 完全一致（diff 无差异）"),
    ]
    add_inner_table(
        c_steps,
        ["对比维度", "单机非并行实现 (Apriori)", "伪分布式并行实现 (Spark RDD SON)"],
        cmp_rows,
        col_widths=[1.15, 2.30, 2.40],
        font_size=8.6,
        center_cols=(0,),
    )

    add_p(c_steps, "各阶典型频繁项集与高价值关联规则代表性挖掘结果如下两表所示：", space_before=3)
    sample_freq = []
    for k in ("1", "2", "3", "4"):
        sub = [r for r in freq_rows if r[0] == k][:2]
        for r in sub:
            sample_freq.append((f"{r[0]}-项集", r[1], r[2], f"{float(r[3])*100:.2f}%"))
    add_inner_table(
        c_steps,
        ["阶数", "频繁项集", "频数", "支持度"],
        sample_freq,
        col_widths=[0.65, 3.85, 0.65, 0.70],
        font_size=8.4,
        center_cols=(0, 2, 3),
    )

    add_p(c_steps, "", space_before=1, space_after=1)
    top_conf = rule_rows[:3]
    top_lift = sorted(rule_rows, key=lambda r: (-float(r[5]), -float(r[4])))[:3]
    seen_rules = set()
    sample_rules = []
    for tag, r in [("高置信", x) for x in top_conf] + [("高提升", x) for x in top_lift]:
        key = (r[0], r[1])
        if key in seen_rules:
            continue
        seen_rules.add(key)
        sample_rules.append((tag, f"{{{r[0]}}} -> {{{r[1]}}}", r[2], f"{float(r[4])*100:.2f}%", f"{float(r[5]):.2f}"))
    add_inner_table(
        c_steps,
        ["特征", "关联规则 (前件 -> 后件)", "频数", "置信度", "提升度"],
        sample_rules,
        col_widths=[0.62, 3.38, 0.55, 0.68, 0.62],
        font_size=8.2,
        center_cols=(0, 2, 3, 4),
    )

    add_img(
        c_steps,
        ROOT / "screenshots" / "fig_itemsets_summary.png",
        "图 4：各阶频繁项集数量分布及 Top 12 高频商品支持度统计",
        width=Inches(4.15),
    )
    add_img(
        c_steps,
        ROOT / "screenshots" / "fig_association_rules.png",
        "图 5：487 条关联规则支持度-置信度散点分布与高提升度规则 Top 10",
        width=Inches(4.20),
    )

    add_p(c_steps, "5. GitHub 代码仓库说明：", bold=True, space_before=2)
    p_git1 = add_p(c_steps, "实验全部源码、数据集、运行脚本、原始日志及验证报告已上传至公开 GitHub 仓库：", space_before=1, space_after=1)
    p_git2 = add_p(c_steps, "", space_before=0, space_after=1)
    set_run_font(p_git2.add_run("• 仓库主页："), "SimSun", 12)
    add_hyperlink(p_git2, "https://github.com/lkylkyhyl/lkylkyhyl.git.io", "https://github.com/lkylkyhyl/lkylkyhyl.git.io", font_size=12)
    p_git3 = add_p(c_steps, "", space_before=0, space_after=1)
    set_run_font(p_git3.add_run("• 实验四目录："), "SimSun", 12)
    add_hyperlink(
        p_git3,
        "https://github.com/lkylkyhyl/lkylkyhyl.git.io/tree/main/lab04_datamining",
        "https://github.com/lkylkyhyl/lkylkyhyl.git.io/tree/main/lab04_datamining",
        font_size=11.5,
    )
    add_p(
        c_steps,
        "• 目录清单：src/apriori_local.py（单机版）、src/son_apriori_spark.py（Spark 并行版）、"
        "data/groceries.csv、scripts/run_spark_son.sh、scripts/verify_consistency.py 及实验报告 PDF。",
    )

    # Row 7: 结论分析与体会
    set_cell_text(
        table.rows[7].cells[0],
        "结论分析与体会：",
        "1. 信息提取与商业洞察：从 9,835 条超市购物篮交易中挖掘出 1,001 个频繁项集与 487 条有效关联规则。"
        "全脂牛奶（whole milk，25.55%）与蔬菜（other vegetables，19.35%）处于零售篮核心枢纽位置；"
        "购买“根茎类蔬菜+热带水果+酸奶”同时购买全脂牛奶的置信度达 70.00%（提升度 2.74），"
        "而“仁果+根茎类蔬菜 -> 蔬菜+全脂牛奶”提升度高达 4.72，直观揭示了生鲜与乳制品的高协同消费规律，可用于超市货架陈列与捆绑推荐。\n"
        "2. 算法与架构对比体会：单机版执行 4 轮顺序扫描共产生 10,919 个候选集，耗时 2.08s；Spark SON 通过分区局部挖掘仅产生 1,840 个候选并只需 2 轮分布式扫描（核心计算阶段耗时 22.63s + 16.37s），"
        "而由于测试数据量仅 489 KB，YARN 依赖上传与容器启停使端到端总耗时达到 308.03s。"
        "这印证了大数据平台存在固定调度开销，在单机可容纳的小数据集上单机版本更快，而在 TB 级海量事务流场景下，两阶段 SON 能通过大幅压缩 Shuffle 次数与网络通信体现出显著的水平扩展优势。\n"
        "3. 严谨的一致性保障：通过统一的文本清洗排序、精确整数计数与独立暴力扫描校验，验证了并行化与非并行化实现 100% 字节级一致。",
        newline_after_label=True,
    )

    # Row 8: 问答题
    set_cell_text(
        table.rows[8].cells[0],
        "就实验过程中遇到和出现的问题，你是如何解决和处理的，自拟1－3道问答题：",
        "问题一：SON 算法为何仅需两轮分布式扫描即可挖掘任意阶数频繁项集？如何从理论上证明局部阈值 floor(s × n_i) 不会遗漏全局频繁项集？\n"
        "回答：传统 Apriori 每增加一阶都要触发一次全局扫描和 Shuffle，而 SON 将多阶迭代压缩到各自独立的 Partition 内存阶段内部完成。"
        "证明（反证法）：假设项集 X 在全数据集 D（大小 N）上全局频繁，即 count(X, D) >= ceil(s × N) >= s × N = sum_i (s × n_i)。"
        "若 X 在所有 P 个分区内都不局部频繁，则每个分区均满足 count(X, D_i) <= floor(s × n_i) - 1 < s × n_i（或当 floor(s × n_i)=0 时因局部阈值至少取 1 而 count(X, D_i)=0），"
        "于是 sum_i count(X, D_i) < sum_i (s × n_i) = s × N，与 X 全局频繁矛盾！因此任何全局频繁项集必然至少在一个分区内被第一阶段选中，再经第二阶段精确汇总即可保证零漏检与零误报。\n\n"
        "问题二：并行化与非并行化挖掘结果在工程实现中最容易在哪些环节产生微弱不一致？本实验是如何解决的？\n"
        "回答：常见差异源有三点：① 数据预处理差异（例如部分记录存在 'cream cheese ' 等尾随空格或同篮重复项）；② 支持度/置信度边界浮点比较及分布式树形规约导致的 1e-15 级舍入误差；③ 排序稳定性差异。"
        "本实验的解决策略：两端复用统一的 strip+set+sorted 清洗规约，SON 阶段二全量采用精确整数计数并在过滤临界值采用 ceil(s×N - 1e-12) 对齐，关联规则全部使用整型分子分母比值计算并按多键确定性排序，最终经 diff -s 与 sha256sum 校验完全一致。\n\n"
        "问题三：在 Windows 虚拟化安全（HVCI）环境下启动 VirtualBox 虚拟机并运行 Spark on YARN 时，遇到了什么性能或兼容故障？如何排查与解决？\n"
        "回答：最初恢复实验三 VT-x 休眠镜像时，因宿主机开启 HVCI 导致 VirtualBox 回退 NEM 模式并报 VERR_CPUM_INCOMPATIBLE_XSAVE_COMP_MASK；"
        "丢弃旧休眠状态并冷启动后，发现内核态 CPU 占满 77% 且 JVM 极慢，检查 /sys/devices/system/clocksource 发现时钟源退化为高开销 acpi_pm（每次取时触发 VMExit），"
        "且多 vCPU 易发生 NEM 卡顿。将虚拟机调优为 --cpus 1 --paravirt-provider kvm --hpet on 并禁用音频，时钟恢复为 tsc，"
        "再将 Spark 配为 512 MB 堆内存并关闭冗余 4040 UI 后，集群稳定跑通作业。",
        newline_after_label=True,
    )

    if len(doc.paragraphs) > 1:
        tail_p = doc.paragraphs[-1]
        tail_p.text = ""
        tail_p.paragraph_format.space_before = Pt(0)
        tail_p.paragraph_format.space_after = Pt(0)
        tail_p.paragraph_format.line_spacing = Pt(1)
        r_tail = tail_p.add_run("")
        set_run_font(r_tail, "SimSun", 1)

    doc.save(str(OUTPUT_DOCX))
    print("Saved DOCX:", OUTPUT_DOCX)

    word = win32com.client.Dispatch("Word.Application")
    word.Visible = False
    try:
        doc_obj = word.Documents.Open(str(OUTPUT_DOCX))
        doc_obj.SaveAs(str(OUTPUT_PDF), FileFormat=17)
        doc_obj.Close()
        print("Saved PDF:", OUTPUT_PDF)
    finally:
        word.Quit()

    reader = pypdf.PdfReader(str(OUTPUT_PDF))
    num_pages = len(reader.pages)
    print(f"Total PDF pages: {num_pages}")
    if num_pages > 8:
        raise RuntimeError(f"PDF page count {num_pages} exceeds limit of 8 pages!")
    print("Page count check PASSED (<= 8 pages)")


if __name__ == "__main__":
    generate_report()
