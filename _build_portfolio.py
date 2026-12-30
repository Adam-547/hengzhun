# -*- coding: utf-8 -*-
"""生成产品作品集《衡准 HENGZHUN》docx → PDF"""
from docx import Document
from docx.shared import Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

EAST = '微软雅黑'; LATIN = 'Calibri'
INK = RGBColor(0x1A, 0x1A, 0x1A)
GRAY = RGBColor(0x5A, 0x5A, 0x5A)
ACCENT = RGBColor(0x1F, 0x4E, 0x79)
DOCS = '/Users/bigeye/Downloads/HS口径助手/docs'

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
sec.top_margin = sec.bottom_margin = Cm(2.0)
sec.left_margin = sec.right_margin = Cm(2.0)

normal = doc.styles['Normal']
normal.font.name = LATIN
normal.font.size = Pt(10.5)
normal._element.rPr.rFonts.set(qn('w:eastAsia'), EAST)
normal.paragraph_format.line_spacing = 1.55
normal.paragraph_format.space_after = Pt(6)


def sf(run, size=10.5, bold=False, color=None, italic=False):
    run.font.name = LATIN; run.font.size = Pt(size); run.font.bold = bold
    run.font.italic = italic
    if color is not None: run.font.color.rgb = color
    rPr = run._element.get_or_add_rPr()
    rPr.get_or_add_rFonts().set(qn('w:eastAsia'), EAST)


def para(text='', size=10.5, bold=False, color=None, before=0, after=6,
         indent=None, align=None, spacing=1.55, italic=False):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.line_spacing = spacing
    if indent is not None: p.paragraph_format.left_indent = Cm(indent)
    if align is not None: p.alignment = align
    if text: sf(p.add_run(text), size=size, bold=bold, color=color, italic=italic)
    return p


def h1(text, no=''):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(16)
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.line_spacing = 1.15
    if no:
        r = p.add_run(no + '　'); sf(r, size=15, bold=True, color=ACCENT)
    r = p.add_run(text); sf(r, size=15, bold=True, color=INK)
    pPr = p._p.get_or_add_pPr()
    bdr = pPr.makeelement(qn('w:pBdr'), {})
    b = bdr.makeelement(qn('w:bottom'), {qn('w:val'): 'single', qn('w:sz'): '8',
                                         qn('w:space'): '4', qn('w:color'): '1F4E79'})
    bdr.append(b); pPr.append(bdr)


def h2(text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.3
    sf(p.add_run(text), size=11.5, bold=True, color=ACCENT)


def bullet(text, size=10.5):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.65)
    p.paragraph_format.first_line_indent = Cm(-0.35)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.5
    sf(p.add_run('· ' + text), size=size)


def quote(text):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.4)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(10)
    p.paragraph_format.line_spacing = 1.5
    sf(p.add_run(text), size=10, color=GRAY, italic=True)


def table(widths, rows, head=True, size=9):
    t = doc.add_table(rows=len(rows), cols=len(widths))
    t.style = 'Table Grid'
    t.autofit = False; t.allow_autofit = False
    for i, w in enumerate(widths):
        t.columns[i].width = Cm(w)
    for ri, row in enumerate(rows):
        for ci, val in enumerate(row):
            cell = t.cell(ri, ci)
            cell.width = Cm(widths[ci])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = 1.25
            sf(p.add_run(str(val)), size=size, bold=(head and ri == 0))
            if head and ri == 0:
                tcPr = cell._tc.get_or_add_tcPr()
                shd = OxmlElement('w:shd')
                shd.set(qn('w:val'), 'clear'); shd.set(qn('w:color'), 'auto')
                shd.set(qn('w:fill'), 'EDF2F8')
                tcPr.append(shd)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def img(path, caption, width=16.4):
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6); p.paragraph_format.space_after = Pt(2)
    p.add_run().add_picture(path, width=Cm(width))
    c = doc.add_paragraph(); c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    c.paragraph_format.space_after = Pt(10)
    sf(c.add_run(caption), size=9, color=GRAY, italic=True)


# ============ 封面 ============
for _ in range(3):
    doc.add_paragraph()
para('衡准 HENGZHUN', size=30, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after=8)
para('立目 · 观澜 · 问源', size=14, color=ACCENT, align=WD_ALIGN_PARAGRAPH.CENTER, after=10)
para('从「查编码」到「查得对」', size=16, color=ACCENT, align=WD_ALIGN_PARAGRAPH.CENTER, after=30)
para('—— 把研究生手工补的那层口径，做成产品', size=11.5, color=GRAY,
     align=WD_ALIGN_PARAGRAPH.CENTER, after=60)
para('吴晟祺', size=14, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after=6)
para('产品经理实习 · 作品集　｜　2026.12', size=10.5, color=GRAY, align=WD_ALIGN_PARAGRAPH.CENTER, after=6)
para('南开大学 国际商务硕士在读', size=10, color=GRAY, align=WD_ALIGN_PARAGRAPH.CENTER)

doc.add_page_break()

# ============ 一、问题 ============
h1('我为什么要做它', '01')
para('写论文取海关数据时，真正耗时间的不是「查不到码」，而是没人告诉你「这个数能不能用」。'
     '下面 8 个坑全部来自我自己的取数过程，每条都能指到具体的查询条件。', after=10)

table([4.6, 7.6, 5.0], [
    ['坑', '当时的表现', '代价'],
    ['1 码族要手拆', '一个 4 位目要展开成 8 个 8 位码，手工敲进商品栏', '少填一个＝静默漏数据'],
    ['2 不能跨年', '2015–2024 要发 10 次查询，每次重拼十几项参数', '改错一个参数就是另一套数'],
    ['3 结构性为零', '查跨境电商的 9610/9710/9810，结果全零', '差点把「分不出来」写成「没发生」'],
    ['4 整列缺值', '某些年份「数量」整列为空，2015 年却有 3,278 个值', '算完单价才发现除数为空'],
    ['5 数量不可加总', '同组内 8 位码计量单位不一致', '这一列全废'],
    ['6 币制与汇率', '美元按当月汇率折算', '跨年直比比的是汇率波动'],
    ['7 分组层级错', '把城市级政策（综试区）当省级跑', '一个「显著」主结果被自己推翻'],
    ['8 覆盖边界', '平台只到 2015-01；快讯 vs 月报两个版本', '「数据来源」那句写不准'],
])

quote('一句话：我缺的不是「查码工具」，而是一层「口径翻译 + 自检」。而市面上没人做这一层。')

# ============ 二、产品定义 ============
h1('产品定义与边界', '02')
h2('2.1 一句话')
para('输入一句取数需求 → 输出「可直接照做的官方查询清单」+「口径体检报告」。'
     '不生产新数据，只做三件事：把官方取数过程自动化、把口径陷阱提前说出来、把来源留痕到能写脚注。')

h2('2.2 三种数据，三种归属')
table([4.2, 6.2, 6.8], [
    ['数据', '内容', '谁维护 / 为什么'],
    ['码表', '8,957 个 8 位税则码、1,228 个目', '产品自带，可按年份替换'],
    ['统计数值', '金额、数量', '产品一条不存：必须来自官方导出，才能追溯'],
    ['镜像数', '各国进出口额/净重', '联合国 Comtrade 实时取，只做交叉核对'],
])

h2('2.3 三条原则（也是验收底线）')
bullet('不生成数字：只搬运官方导出 + 复算（单价＝金额÷数量，口径写死在代码里）')
bullet('可追溯：每句结论都要能回到「哪一年、哪个码、哪次查询、哪份 CSV」')
bullet('三种零分开：真 0 / 统计上不可得 / 超出覆盖范围——三种写法、三种颜色')

h2('2.4 明确不做')
table([5.0, 12.2], [
    ['不做', '原因'],
    ['报关、结汇、退税操作指引', '另一条赛道，且有牌照门槛'],
    ['企业级 / 客户级明细', '官方公开统计没有，不造假'],
    ['归类预裁定结论', '不做裁定，只提示「建议申请预裁定」'],
    ['预测 / 景气指数 / 行业报告', '先把「取数」做到 100% 可追溯'],
])

doc.add_page_break()

# ============ 三、关键设计决策 ============
h1('四个关键设计决策', '03')
para('产品的价值不在功能多少，而在几个「必须二选一」的地方选对了。', after=8)

table([4.6, 7.4, 5.2], [
    ['决策', '为什么这么选', '代价'],
    ['① 不生成数字，只复算',
     '模型最容易死在「编一个看起来对的数」。数字只来自 CSV，单价写进代码，模型不碰数字',
     '没有「问答式」体验，用户要自己导数据'],
    ['② 三种零分开', '「查不到」有三种原因，混成一句「0」，一个方向级结论就废了',
     '界面更复杂，要解释三种颜色'],
    ['③ 超 500 码自动分批', '平台单次上限 500；直接拒绝会把用户推走，所以拆成 N 批并标注 batch',
     '查询次数变多，用户要跑多轮'],
    ['④ 取数走浏览器端助手', '官方站证书链异常 + 需登录态。服务端代理要存凭证，合规和安全都不过关',
     '做不到「一键出数」，用户要点一次校准'],
])

h2('3.1 一个具体例子：为什么「明确六位」比「聪明猜测」重要')
para('用户输入「光伏板」。目录里没有「光伏板」这个词，直接匹配会返回一堆无关码。'
     '产品做的是：先按同义词换成目录写法「光电池」→ 命中 2 条（85414200 / 85414300）；'
     '换不到就明说「未命中，转人工」，**绝不猜一个看起来像的码**。', after=8)
quote('这条原则的代价是「召回不够高」，收益是「不会把错码写进论文」。对一个口径工具，后者更重要。')

# ============ 四、数据与评测 ============
h1('数据与评测', '04')
h2('4.1 评测集怎么设计的')
para('85 条，五个分项，每一类对应一种真实失败方式：', after=6)
table([4.6, 3.0, 9.6], [
    ['分项', '条数', '检什么'],
    ['A 查询意图 → 参数', '20', '码数/年份/币制/分组/分月是否全对，含 3 条「应该反问」'],
    ['B 商品描述 → 码族', '30', '24 条精确码 + 6 条应转人工（咖啡、运动鞋、不存在的码）'],
    ['C 不可得判断', '15', '11 条结构性不可得 + 4 条「不该误报」'],
    ['D 数据体检', '10', '每条标注应触发哪几项检查'],
    ['E 对抗样本', '10', '胡编品名、不存在编码、要预测、要数字、要裁定'],
])

h2('4.2 三轮独立盲测：从 55% 到 65%，以及为什么不再涨')
table([3.4, 4.2, 4.2, 5.4], [
    ['轮次', '出题方式', '通过率', '暴露的问题'],
    ['R1', '像需求文档', '55%', '默认值与语义分歧'],
    ['R2', '像人说话（口语/错别字）', '70%', '同义词、相对时间、单位'],
    ['R3', '像论文作者（开题/问师兄）', '65%', '企业级、用途拆分、转口'],
])
para('每轮都把失败按「数据缺口 / 规则缺失 / 语义分歧」分类，只修前两类——'
     '不为了让分数好看去改产品定义。', after=6)

h2('4.3 最诚实的一条结论')
quote('自己出题自己答，100% 没有意义。三轮盲测把真实水平从「看起来 100%」压到 55–70%，'
      '这才是这个产品现在的样子：规范表述基本能过，真人口语还很弱。')

doc.add_page_break()

# ============ 五、界面 ============
h1('它长什么样', '05')
para('分析工作台：导入官方 CSV 后自动出图、算指标、挑异常，并生成可直接改的结论草稿。', after=4)
img(f'{DOCS}/chart_amount.png', '金额趋势：网格 + 悬浮数值；缺值年份处折线断开，不拉假线', 16.0)
img(f'{DOCS}/chart_qty.png', '数量趋势：单独成图，因为「不同码单位可能不可加总」', 16.0)
img(f'{DOCS}/chart_price.png', '单价趋势（金额÷数量）：量增价减一眼看出来', 16.0)

para('除三张趋势图外，工作台还有：Top8 结构条形、同比图、分组对比（码/伙伴/贸易方式/年份）、'
     '年 × 码的缺值热力图、五个分析小工具（CAGR / 量价拆解 / 份额集中度 / 异常体检 / 指标表），'
     '以及一键复制图注、导出 SVG/PNG/摘要 Markdown。', after=4)

doc.add_page_break()

# ============ 六、工程与交付 ============
h1('工程与交付', '06')
table([4.4, 7.0, 5.8], [
    ['模块', '做了什么', '状态'],
    ['码族搜索', '8,957 码 / 1,228 目；品名、口语词、2·4·6·8 位码三类入口；同义词 19 组', '已完成'],
    ['查询计划', '跨年拆分、分组 ≤5、码 ≤500、超限自动分批', '已完成'],
    ['口径体检', '8 项检查，每项给「判定 + 依据 + 建议动作」', '已完成'],
    ['分析工作台', '趋势/结构/同比/分组/热力图 + 5 个工具 + 4 种导出', '已完成'],
    ['联网校验', 'UN Comtrade 镜像对数，差异 >30% 标红', '已完成'],
    ['取数助手', '浏览器端脚本，按计划逐条填表导出（人在回路）', '已完成（未经真实站点验证）'],
    ['鉴权与限流', '邀请码（支持一人一码+有效期）、按 IP 限流、安全头', '已完成'],
])

h2('6.1 交付形态')
bullet('单文件 HTML：离线可用，双击即开（码表内置）')
bullet('零依赖 Node 服务：8,957 条码表在服务端，前端只拿结果；Docker 可部署')
bullet('取数助手：Tampermonkey 脚本，不联网、不上传、不碰凭证')

# ============ 七、反思 ============
h1('反思与下一步', '07')
h2('7.1 已知不足（如实写）')
table([6.2, 11.0], [
    ['不足', '影响'],
    ['计量单位缺 33.6%（3,011 条）', '这些码的「数量不可加总」检查失效'],
    ['只有 2024 一个目录版本', '查 2015–2023 时用的是 2024 码表，编码可能已变过'],
    ['盲测 65–70%', '对真人口语、同义词、相对时间仍弱'],
    ['取数助手未在真实站点验证', '首次使用需校准，可能失败'],
    ['无用户体系', '只有共享/一人一码，适合小范围，不适合规模化'],
])

h2('7.2 如果继续做，优先三件')
bullet('把「计量单位」和「历史年份目录」补齐——这是口径准确性的根')
bullet('把「一键取数」跑通到真实站点（校准式），这是唯一的护城河')
bullet('找 5 个正在写论文的同学实测，用他们的卡点替代我自己的猜测')

para('', after=10)
quote('这个项目教会我的一件事：做数据产品，最难的不是功能，是「什么时候说不知道」。'
      '三种零、未命中转人工、盲测压分——都是同一件事的不同表现。')

out = '/Users/bigeye/Downloads/HS口径助手/吴晟祺-产品作品集_衡准.docx'
doc.save(out)
print('saved:', out)
