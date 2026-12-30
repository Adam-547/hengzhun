# -*- coding: utf-8 -*-
"""生成产品经理实习简历（含证件照，单页）v4：项目经历换成 HS 口径助手"""
from docx import Document
from docx.shared import Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.oxml.ns import qn

EAST = '微软雅黑'; LATIN = 'Calibri'
ACCENT = RGBColor(0x1F, 0x1F, 0x1F); GRAY = RGBColor(0x55, 0x55, 0x55)
PHOTO = '/Users/bigeye/Downloads/HS口径助手/证件照.png'

BODY = 9.6; LINE = Pt(12.0)

doc = Document()
for s in doc.sections:
    s.page_width, s.page_height = Cm(21.0), Cm(29.7)
    s.top_margin, s.bottom_margin = Cm(1.0), Cm(0.85)
    s.left_margin, s.right_margin = Cm(1.25), Cm(1.25)

normal = doc.styles['Normal']
normal.font.name = LATIN; normal.font.size = Pt(BODY)
normal._element.rPr.rFonts.set(qn('w:eastAsia'), EAST)
normal.paragraph_format.space_after = Pt(1)
normal.paragraph_format.line_spacing = LINE


def sf(run, size=BODY, bold=False, color=None):
    run.font.name = LATIN; run.font.size = Pt(size); run.font.bold = bold
    if color is not None: run.font.color.rgb = color
    rPr = run._element.get_or_add_rPr()
    rPr.get_or_add_rFonts().set(qn('w:eastAsia'), EAST)


def title(text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6.5)
    p.paragraph_format.space_after = Pt(2.5)
    p.paragraph_format.line_spacing = Pt(14)
    sf(p.add_run(text), size=11.5, bold=True, color=ACCENT)
    pPr = p._p.get_or_add_pPr()
    bdr = pPr.makeelement(qn('w:pBdr'), {})
    b = bdr.makeelement(qn('w:bottom'), {qn('w:val'): 'single', qn('w:sz'): '6',
                                         qn('w:space'): '1', qn('w:color'): '666666'})
    bdr.append(b); pPr.append(bdr)


def company(left, right=''):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(0.5)
    p.paragraph_format.line_spacing = LINE
    sf(p.add_run(left), size=10, bold=True)
    if right: sf(p.add_run(right), size=BODY, color=GRAY)


def bullet(text):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.6)
    p.paragraph_format.first_line_indent = Cm(-0.3)
    p.paragraph_format.space_after = Pt(0.8)
    p.paragraph_format.line_spacing = LINE
    sf(p.add_run('• ' + text), size=BODY)


def sub(text):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.05)
    p.paragraph_format.space_before = Pt(2.5)
    p.paragraph_format.space_after = Pt(0.5)
    p.paragraph_format.line_spacing = LINE
    sf(p.add_run(text), size=BODY, bold=True)


# ============ 头部 ============
tbl = doc.add_table(rows=1, cols=2)
tbl.autofit = False; tbl.allow_autofit = False
left, right = tbl.cell(0, 0), tbl.cell(0, 1)
left.width = Cm(15.2); right.width = Cm(3.2)
tbl.columns[0].width = Cm(15.2); tbl.columns[1].width = Cm(3.2)
left.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
right.vertical_alignment = WD_ALIGN_VERTICAL.TOP

p = left.paragraphs[0]
p.paragraph_format.space_after = Pt(3); p.paragraph_format.line_spacing = 1.0
sf(p.add_run('吴晟祺'), size=20, bold=True)

for line in ['求职意向：产品经理实习（策略 / AI 方向）｜ 可立即到岗 ｜ 每周 4–5 天，可连续实习 6 个月',
             '手机：16692889968 ｜ 邮箱：xywsq2022@163.com ｜ 北京']:
    pp = left.add_paragraph()
    pp.paragraph_format.space_after = Pt(1.2); pp.paragraph_format.line_spacing = Pt(13.6)
    sf(pp.add_run(line), size=10, color=GRAY)

rp = right.paragraphs[0]
rp.alignment = WD_ALIGN_PARAGRAPH.CENTER
rp.paragraph_format.space_after = Pt(0); rp.paragraph_format.line_spacing = 1.0
rp.add_run().add_picture(PHOTO, width=Cm(2.45))

# ============ 教育 ============
title('教育经历')
company('南开大学（985 / 211）｜国际商务 · 硕士在读', ' ｜ 2026.09 – 2028.06')
bullet('研一课程可协调，不影响实习出勤。')
company('河南大学｜国际经济与贸易 · 本科', ' ｜ 2022.09 – 2026.06')
bullet('GPA 3.51 / 4.0 ｜ 专业排名前 10%')

# ============ 实习 ============
title('实习经历')
company('得物（Poizon）电商平台｜推荐策略产品实习生', ' ｜ 2026.04 – 2026.09')

sub('▍竞品分析')
bullet('按「推荐理由 / 多样性控制 / 长期价值权衡」三个维度对比淘宝、拼多多、抖音商城，每条结论标注规则原文与截图出处，产出 20 页对标报告。')
bullet('用四个可量化指标（品类数、同品类最大连续长度、有依据理由占比、价格带中位数）对三家同口径复算，把差异从「感觉」变成可复核的数，并导出三条我方动作：理由可解释、多样性配额、价带匹配。')

sub('▍数据诊断与用户分群')
bullet('取曝光-点击明细表（近 90 天，按 item × 曝光位 × 日 聚合），以 CTR＝点击÷曝光 定位「高曝光低点击」badcase，再按品类 / 价格带 / 新老客分层，发现点击洼地集中在低单价标品。')
bullet('归因：排序过度依赖历史 CTR，缺「价格敏感度」与「品类复购周期」两类上下文信号。')
bullet('按 RFM 三维度中位数二分 + 首单是否标品，把新客拆为 4 类；用各类次留 / 7 留 / 首单转化差异验证分群有效，对「无行为」人群落地「类目探索 + 爆款兜底」。')

sub('▍需求池与协作')
bullet('维护推荐策略需求池，按收益 / 成本排期与版本管理；需求单写清目标、口径、验收标准与回滚条件。')
bullet('协同算法落地「价格带匹配度」「品类复购周期」两个排序信号：我定义信号含义与评估口径，算法负责特征实现与线上加权；与运营共建新手会场选品池。')

sub('▍产品迭代')
bullet('参与 AB 实验设计：定分流口径与观察周期，按新老客分层看数；核心指标 CTR / CVR，护栏为人均曝光时长与多样性 Gini（0＝完全平均，1＝完全集中）。')
bullet('输出实验归因文档，结论复用到详情页相关推荐位；复盘按「排查 → 假设 → 实验 → 归因」全程留痕。')

# ============ 项目 ============
title('项目经历')
company('衡准 HENGZHUN｜独立产品设计与迭代（0 → 1）', ' ｜ 2026.11 – 至今')

bullet('产品结构：拆成三个工作台——立目（定编码、出清单）、观澜（导入 CSV 出图与结论）、问源（多源查询与对账），分别对应取数前 / 后 / 中。')
bullet('问题定义：从自己写论文的真实取数过程里提炼出 8 个口径坑（码族要手拆、不能跨年、结构性零、整列缺值、单位不可加总、币制汇率、分组层级、覆盖边界），把它做成 8 项自动检查。')
bullet('产品能力：覆盖 8,957 个 8 位税则码 / 1,228 个目；支持品名、口语词、2·4·6·8 位编码三类检索入口（同义词 19 组 + 品类跨目映射）；生成官方查询清单并在超 500 码时自动分批（84 章 1,053 码 → 3 批）。')
bullet('评测与迭代：自建 85 条评测集（含对抗样本与「不可得 / 真 0 / 未覆盖」三态判别），做三轮独立盲测（55% / 70% / 65%），据此定位并修复 12 处口径缺陷；码族召回 81/81。')
bullet('交付与落地：单文件 HTML（离线可用）+ 零依赖 Node 服务（邀请码鉴权、按 IP 限流），并配浏览器端取数助手（人在回路、不碰凭证）；另接 UN Comtrade 做交叉校验，差异 >30% 自动标红。')

# ============ 技能 ============
title('专业技能与个人优势')
bullet('需求闭环：能独立把口头诉求推进到「可开发、可验收、可复盘」，覆盖 PRD / 需求单、流程图、原型与异常态、埋点、验收标准与上线复盘；熟悉需求池管理、版本排期与跨职能协作。')
bullet('数据与口径：SQL 多表查询与取数验证、Excel 透视；习惯先定分子分母、时间窗与聚合粒度再下结论，能识别「真 0 / 统计不可得 / 未覆盖」三种空值。')
bullet('AI 产品落地：能自建评测集与判分口径，用双盲对照和单变量迭代验证 AI 效果（6/13 → 12/13，单题耗时 27.2s → 16.4s）；熟悉 Prompt / RAG / 工作流搭建。')
bullet('工程与交付：Node 零依赖服务、静态前端、鉴权与限流、Docker 部署；能用脚本把重复劳动沉淀成工具（码表导入、单位合并、目录重建）。')
bullet('语言与工具：英语 CET-6，可读写英文平台规则与行业报告；飞书多维表格 / 文档、Word / PPT、Git。')

# ============ 脚注 ============
p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(4); p.paragraph_format.space_after = Pt(0)
sf(p.add_run('注：项目数据均可复算或可公开查验（码表 8,957 条、评测集 85 条、盲测三轮），未使用无法自证的业务指标。'),
   size=8, color=GRAY)

out = '/Users/bigeye/Downloads/HS口径助手/吴晟祺-产品经理实习简历_v4.docx'
doc.save(out)
print('saved:', out)
