import json
import os
import matplotlib.pyplot as plt
import numpy as np
from docx import Document
from docx.shared import Inches, Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from wordcloud import WordCloud
import tempfile
import pdfkit
from matplotlib.patches import Wedge
from datetime import datetime, timedelta
import matplotlib.pyplot as plt
import numpy as np
from datetime import datetime
from docx.shared import Inches
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle
from matplotlib.colors import LinearSegmentedColormap
import re

# Windows中文字体配置
plt.rcParams["font.family"] = ["SimHei", "Microsoft YaHei"]
plt.rcParams["axes.unicode_minus"] = False  # 正确显示负号
plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei"]

DEFAULT_ACTION_MAPPING = {
    8: {"name": "笔记记录", "color": "#1f77b4"},
    12: {"name": "小组讨论", "color": "#ff7f0e"},
    1: {"name": "举手回答", "color": "#2ca02c"},
    2: {"name": "提问互动", "color": "#d62728"},
    3: {"name": "专注听讲", "color": "#9467bd"},
    4: {"name": "翻阅资料", "color": "#8c564b"},
    5: {"name": "操作设备", "color": "#e377c2"},
    6: {"name": "短暂走神", "color": "#7f7f7f"},
    7: {"name": "记录重点", "color": "#bcbd22"},
    9: {"name": "练习解题", "color": "#17becf"}
}

def _format_seconds(sec):
    """将秒数格式化为 HH:MM:SS 字符串（便于横轴显示）"""
    hours = int(sec // 3600)
    minutes = int((sec % 3600) // 60)
    seconds = int(sec % 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

def clean_text(raw_text):
        # 移除Markdown标题符号（#及后面的空格）
        cleaned = re.sub(r'#{1,6}\s+', '', raw_text)
        # 移除分割线（---）
        cleaned = re.sub(r'---+', '', cleaned)
        # 移除加粗符号（**）
        cleaned = re.sub(r'\*\*', '', cleaned)
        # 移除括号内的百分比对比（如(4.92% vs. 12%)）
        cleaned = re.sub(r'\(\d+\.\d+% vs\. \d+%\)', '', cleaned)
        # 移除多余空行
        cleaned = re.sub(r'\n\s*\n', '\n', cleaned).strip()
        return cleaned

def generate_wordcloud(data, title, background_color='white'):
    """辅助函数：生成词云图（解决中文显示问题）"""
    # 处理空数据
    if not data:
        fig, ax = plt.subplots(figsize=(8, 6))
        ax.text(0.5, 0.5, "无数据", ha='center', va='center', fontsize=14)
        ax.axis('off')
        return fig

    # 查找系统中的中文字体（解决中文显示问题）
    def get_chinese_font():
        # 常见中文字体路径列表，根据系统自动适配
        font_candidates = [
            # Windows系统
            'C:/Windows/Fonts/simhei.ttf',  # 黑体
            'C:/Windows/Fonts/msyh.ttc',  # 微软雅黑
            'C:/Windows/Fonts/simsun.ttc',  # 宋体
            # Mac系统
            '/System/Library/Fonts/PingFang.ttc',  # 苹方
            '/Library/Fonts/Songti.ttc',  # 宋体
            # Linux系统
            '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
            '/usr/share/fonts/wqy-zenhei/wqy-zenhei.ttc'
        ]

        # 选择第一个存在的字体
        for font in font_candidates:
            if os.path.exists(font):
                return font
        return None  # 若未找到，使用默认字体（可能显示异常）

    # 生成词云
    wordcloud = WordCloud(
        font_path=get_chinese_font(),  # 关键：指定中文字体路径
        background_color=background_color,
        width=800,
        height=600,
        max_words=50,
        max_font_size=100,
        random_state=42
    ).generate_from_frequencies(data)

    # 创建图表
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.imshow(wordcloud, interpolation='bilinear')
    ax.set_title(title, fontsize=14, fontweight='bold', pad=20)
    ax.axis('off')
    plt.tight_layout(pad=0)

    return fig


class ReportGenerator:
    def __init__(self, title="报告文档", output_dir="output"):
        self.document = Document()
        self.title = title
        self.output_dir = output_dir
        self.temp_images = []
        self.MAX_IMG_WIDTH = Inches(6.5)  # 后续图像约束用

        if not os.path.exists(output_dir):
            os.makedirs(output_dir)

        # 1. 正文样式：11pt + 1.2倍行间距
        normal_style = self.document.styles['Normal']
        normal_font = normal_style.font
        normal_font.name = 'SimHei'
        normal_font.size = Pt(11)  # 原10pt → 11pt
        normal_style.element.rPr.rFonts.set(qn('w:eastAsia'), 'SimHei')
        normal_style.paragraph_format.line_spacing = 1.2  # 行间距
        normal_style.paragraph_format.space_after = Pt(6)  # 段后留白

        # 2. 标题样式层级化
        heading_styles = {
            1: {'size': Pt(16), 'space_after': Pt(10)},  # 章节标题（第X章）
            2: {'size': Pt(14), 'space_after': Pt(8)},  # 小节标题（X.X）
            3: {'size': Pt(12), 'space_after': Pt(6)}  # 子小节标题
        }
        for level, style_info in heading_styles.items():
            heading_style = self.document.styles[f'Heading {level}']
            heading_font = heading_style.font
            heading_font.name = 'SimHei'
            heading_font.size = style_info['size']
            heading_font.bold = True
            heading_style.element.rPr.rFonts.set(qn('w:eastAsia'), 'SimHei')
            heading_style.paragraph_format.space_after = style_info['space_after']

        # 3. 文档大标题单独处理（add_title方法中用）
        self.title_font_size = Pt(20)


    def save_docx(self, filename=None):
        """保存为docx文件"""
        if not filename:
            filename = f"{self.title}.docx"
        if not filename.endswith(".docx"):
            filename += ".docx"

        filepath = os.path.join(self.output_dir, filename)
        self.document.save(filepath)
        print(f"✅ DOCX文档已保存：{filepath}")
        return filepath

    # 将docx转换为pdf
    def convert_to_pdf(self, docx_path=None, pdf_filename=None):
        """将docx转换为pdf"""
        if not docx_path:
            docx_path = self.save_docx()

        if not pdf_filename:
            pdf_filename = os.path.splitext(os.path.basename(docx_path))[0] + ".pdf"

        pdf_path = os.path.join(self.output_dir, pdf_filename)

        # 常见wkhtmltopdf安装路径
        common_paths = [
            r"D:\soft\wktopdf\wkhtmltopdf\bin\wkhtmltopdf.exe"
        ]

        # 自动查找可用路径
        wkhtml_path = None
        for path in common_paths:
            if os.path.exists(path):
                wkhtml_path = path
                break

        if not wkhtml_path:
            print("❌ 未找到wkhtmltopdf！请检查安装路径")
            return None

        try:
            config = pdfkit.configuration(wkhtmltopdf=wkhtml_path)
            options = {
                'page-size': 'A4',
                'encoding': 'UTF-8',
                'no-outline': None,
                'quiet': ''
            }
            pdfkit.from_file(docx_path, pdf_path, configuration=config, options=options)
            print(f"✅ PDF文档已保存：{pdf_path}")
            return pdf_path
        except Exception as e:
            print(f"❌ PDF转换失败：{str(e)}")
            return None

    # 添加文档标题
    def add_title(self):
        # 大标题：20pt + 居中
        title_para = self.document.add_heading(self.title, 0)
        title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        title_run = title_para.runs[0]
        title_run.font.size = self.title_font_size  # 20pt
        title_run.font.bold = True

        # 日期：11pt + 与标题间距12pt
        # date_para = self.document.add_paragraph(datetime.now().strftime("%Y年%m月%d日"))
        # date_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        # date_para.paragraph_format.space_before = Pt(12)
        # self.document.add_page_break()  分页

    # 添加章节标题
    def add_chapter(self, chapter_num, title):
        """添加章节标题"""
        self.document.add_heading(f"第{chapter_num}章 {title}", level=1)

    # 创建临时图片
    def _create_temp_image(self):
        """创建临时图片"""
        temp_file = tempfile.NamedTemporaryFile(suffix='.png', delete=False)
        temp_path = temp_file.name
        temp_file.close()
        self.temp_images.append(temp_path)
        return temp_path

    # 清理临时图片
    def clean_temp_files(self):
        """清理临时图片"""
        for path in self.temp_images:
            try:
                os.remove(path)
            except Exception as e:
                print(f"⚠️  临时文件清理失败：{path}（错误：{str(e)}）")


    # 图表生成函数
    def add_text_content(self, content):
        para = self.document.add_paragraph(content)
        # 段落前添加3pt间距，避免与上一个元素拥挤
        para.paragraph_format.space_before = Pt(3)

    # 柄图1
    def add_discourse_form_pie(self, discourse_data, title="话语形式分布饼图"):
        # 定义目标标签顺序
        target_labels = ["反馈", "管理", "陈述", "提问", "回答"]
        target_values = [0.0] * len(target_labels)
        label_index_map = {label: idx for idx, label in enumerate(target_labels)}

        # 解析输入数据
        for item in discourse_data.get("classifications", []):
            category_name = item.get("primary_category_name", "")
            percent_str = item.get("precent", "0.00%")

            # 处理百分比
            try:
                percent_value = float(percent_str.strip('%'))
            except (ValueError, AttributeError):
                percent_value = 0.0

            if category_name in label_index_map:
                target_values[label_index_map[category_name]] = percent_value

        # 数据验证
        if sum(target_values) == 0:
            self.document.add_paragraph("⚠️ 无有效话语形式分析数据可展示")
            return

        # 配置样式
        colors = ["#FF6B6B", "#4ECDC4", "#45B7D1", "#96CEB4", "#FECA57"]
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS']
        plt.rcParams['axes.unicode_minus'] = False

        # 1. 核心调整：缩小画布尺寸（从15cm→8cm，适配A4小空间）
        cm_to_inch = 0.3937
        pie_size_cm = 8  # 饼图主体尺寸（8cm，原15cm）
        fig_size = pie_size_cm * cm_to_inch  # 转换为英寸
        # 画布高度略大于饼图尺寸，预留标题和图例空间
        fig, ax = plt.subplots(figsize=(fig_size, fig_size + 0.8))

        # 绘制饼图（同步缩小字体，匹配小尺寸）
        explode = (0.05, 0, 0, 0, 0)  # 保持突出"反馈"类别的效果
        wedges, texts, autotexts = ax.pie(
            target_values,
            labels=target_labels,
            colors=colors,
            autopct='%1.1f%%',
            explode=explode,
            startangle=90,
            # 2. 缩小标签字体（原12→9号）
            textprops={'fontsize': 9, 'fontweight': 'bold'},
            wedgeprops={'edgecolor': 'white', 'linewidth': 1.5}  # 边框略窄，适配小饼图
        )

        # 3. 缩小百分比文字（原11→8号）
        for autotext in autotexts:
            autotext.set_color('white')
            autotext.set_fontsize(8)
            autotext.set_fontweight('bold')

        # 4. 缩小图例并优化布局（避免占用过多空间）
        legend_elements = [plt.Rectangle((0, 0), 1, 1, facecolor=color, edgecolor='white', linewidth=1.5)
                           for color in colors]
        plt.legend(
            legend_elements,
            target_labels,
            loc='center',
            bbox_to_anchor=(0.5, -0.15),  # 上移图例，缩短纵向占用
            fontsize=8,  # 图例字体缩小（原11→8号）
            ncol=len(target_labels),  # 横向排列保持不变
            frameon=False,
            columnspacing=1.2,  # 减小列间距，避免图例过宽
            handletextpad=0.5  # 减小图例符号与文字间距
        )

        # 5. 缩小标题并减少边距（原14→12号，pad原15→10）
        ax.set_title(title, fontsize=12, fontweight='bold', pad=10)
        ax.axis('equal')  # 保证饼图为正圆形

        # 保存并添加到文档
        temp_path = self._create_temp_image()
        plt.tight_layout()  # 自动压缩布局间距
        plt.savefig(temp_path, bbox_inches='tight', dpi=150, facecolor='white')
        plt.close()

        # 文档中插入标题和图片（保持居中，按缩小后的尺寸插入）
        title_para = self.document.add_paragraph(title)
        title_para.runs[0].font.bold = True
        title_para.paragraph_format.space_after = Pt(3)

        img_para = self.document.add_paragraph()
        img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        img_run = img_para.add_run()
        img_run.add_picture(temp_path, width=Inches(fig_size))  # 按8cm对应的尺寸插入

    # 话语功能一级指标饼图
    def add_discourse_function_pie(self, discourse_data, title="话语功能一级指标占比饼图"):
        """生成话语功能一级指标饼图（知识理解、表达交流、实践应用、创造迁移）"""
        # 定义一级指标标签及对应颜色
        primary_labels = ["知识理解", "表达交流", "实践应用", "创造迁移"]
        colors = ["#3498db", "#2ecc71", "#f39c12", "#e74c3c"]

        # 提取数据
        values = [0.0] * len(primary_labels)
        label_map = {label: idx for idx, label in enumerate(primary_labels)}

        for item in discourse_data.get("classifications", []):
            name = item.get("primary_category_name", "")
            ratio = item.get("ratio", 0.0)
            if name in label_map:
                try:
                    values[label_map[name]] = float(ratio)
                except (ValueError, TypeError):
                    continue

        # 数据验证
        if sum(values) == 0:
            self.document.add_paragraph("⚠️ 无有效话语功能一级指标数据可展示")
            return

        # 配置样式
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS']
        plt.rcParams['axes.unicode_minus'] = False

        # 创建饼图 - 缩小画布尺寸，从(8,8)改为(5,5)
        fig, ax = plt.subplots(figsize=(5, 5))
        wedges, texts, autotexts = ax.pie(
            values,
            labels=primary_labels,
            colors=colors,
            autopct='%1.1f%%',
            startangle=90,
            explode=(0.05, 0, 0, 0),  # 突出显示第一个指标
            textprops={'fontsize': 10, 'fontweight': 'bold'},  # 适当减小字体
            wedgeprops={'edgecolor': 'white', 'linewidth': 1.5}  # 略微减细边框
        )

        # 优化百分比标签
        for autotext in autotexts:
            autotext.set_color('white')
            autotext.set_fontweight('bold')
            autotext.set_fontsize(9)  # 减小百分比标签字体

        # 减小标题字体和间距
        ax.set_title(title, fontsize=12, fontweight='bold', pad=15)
        ax.axis('equal')

        # 保存并添加到文档
        temp_path = self._create_temp_image()
        plt.savefig(temp_path, bbox_inches='tight', dpi=150, facecolor='white')
        plt.close()

        title_para = self.document.add_paragraph(title)
        title_para.runs[0].font.bold = True
        title_para.paragraph_format.space_after = Pt(3)

        # 优化：缩小插入文档时的图像宽度
        img_para = self.document.add_paragraph()
        img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER  # 居中
        img_run = img_para.add_run()
        # 减小图像宽度，例如设置为原来的60-70%
        reduced_width = self.MAX_IMG_WIDTH * 0.6
        img_run.add_picture(temp_path, width=reduced_width)
    # 话语功能一级指标对比图（柱形图+折线图）
    def add_discourse_function_primary_chart(self, discourse_data, title="话语功能一级指标与优质课对比"):
        """生成一级指标对比图表：柱状图显示当前占比，折线图显示优质课指标"""
        # 定义一级指标标签
        primary_labels = ["知识理解", "表达交流", "实践应用", "创造迁移"]
        current_values = [0.0] * len(primary_labels)
        excellent_values = [0.0] * len(primary_labels)
        label_map = {label: idx for idx, label in enumerate(primary_labels)}

        # 提取数据
        for item in discourse_data.get("classifications", []):
            name = item.get("primary_category_name", "")
            if name in label_map:
                idx = label_map[name]
                # 当前课程占比
                try:
                    current_values[idx] = float(item.get("ratio", 0.0))
                except (ValueError, TypeError):
                    pass
                # 优质课指标
                try:
                    excellent_values[idx] = float(item.get("Quality_lessons", 0.0))
                except (ValueError, TypeError):
                    pass

        # 数据验证
        if sum(current_values) == 0 and sum(excellent_values) == 0:
            self.document.add_paragraph("⚠️ 无有效话语功能一级指标数据可展示")
            return

        # 配置样式
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS']
        x = np.arange(len(primary_labels))
        width = 0.4

        # 创建图表
        fig, ax1 = plt.subplots(figsize=(10, 6))

        # 柱状图（当前课程）
        bars = ax1.bar(
            x - width / 2,
            current_values,
            width,
            label='当前课程占比',
            color='#3498db',
            edgecolor='black'
        )

        # 柱状图标签
        for bar in bars:
            height = bar.get_height()
            ax1.annotate(f'{height:.1f}',
                         xy=(bar.get_x() + bar.get_width() / 2, height),
                         xytext=(0, 3),
                         textcoords="offset points",
                         ha='center', va='bottom',
                         fontsize=10, fontweight='bold')

        # 折线图（优质课指标）
        ax2 = ax1.twinx()
        ax2.plot(
            x,
            excellent_values,
            color='#e74c3c',
            marker='o',
            linestyle='--',
            linewidth=2,
            markersize=8,
            label='优质课指标'
        )

        # 折线图标签
        for i, v in enumerate(excellent_values):
            ax2.annotate(f'{v:.0f}',
                         xy=(i, v),
                         xytext=(0, 5),
                         textcoords="offset points",
                         ha='center', va='bottom',
                         fontsize=10, fontweight='bold',
                         color='#e74c3c')

        # 配置坐标轴
        ax1.set_xlabel('话语功能一级指标', fontsize=12)
        ax1.set_ylabel('当前课程占比', fontsize=12, color='#3498db')
        ax2.set_ylabel('优质课指标', fontsize=12, color='#e74c3c')
        ax1.set_xticks(x)
        ax1.set_xticklabels(primary_labels, fontsize=10)

        # 合并图例
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper left', fontsize=10)

        ax1.set_title(title, fontsize=14, fontweight='bold', pad=20)
        plt.tight_layout()

        # 保存并添加到文档
        temp_path = self._create_temp_image()
        plt.savefig(temp_path, bbox_inches='tight', dpi=150, facecolor='white')
        plt.close()

        title_para = self.document.add_paragraph(title)
        title_para.runs[0].font.bold = True
        title_para.paragraph_format.space_after = Pt(3)
        self.document.add_picture(temp_path, width=Inches(7))

    def add_speech_speed_chart(self, other_discourse_data, title="课堂堂语速分布折线线图"):
        """
        绘制课堂语速折线分布图，纵轴为时间（分钟），纵轴为语速等级（快、中、慢）

        参数说明：
        - other_discourse_data: 其他话语分析结果数据（包含"other_discourse_analysis"键）
        - title: 图表标题
        """
        # 1. 解析语速数据
        try:
            # 若输入为字符串格式，先进行JSON解析
            if isinstance(other_discourse_data, str):
                other_discourse_data = json.loads(other_discourse_data)

            # 提取语速数据列表（单位：字/分钟）
            speed_data = other_discourse_data.get("other_discourse_analysis", {}).get("speak_speed", [])

            # 数据验证
            if not speed_data or not all(isinstance(x, (int, float)) for x in speed_data):
                self.document.add_paragraph("⚠️ 无有效语速数据可展示")
                return
        except (json.JSONDecodeError, TypeError):
            self.document.add_paragraph("⚠️ 语速数据解析失败")
            return

        # 2. 定义语速等级划分标准（可根据实际情况调整）
        def get_speed_level(speed):
            if speed < 120:
                return "慢"
            elif 120 <= speed <= 200:
                return "中"
            else:
                return "快"

        # 3. 处理数据：生成时间轴（分钟）和对应等级
        time_points = list(range(1, len(speed_data) + 1))  # 第1分钟、第2分钟...
        speed_levels = [get_speed_level(s) for s in speed_data]

        # 4. 配置图表样式
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS']
        plt.rcParams['axes.unicode_minus'] = False

        # 创建图表
        fig, ax = plt.subplots(figsize=(10, 6))

        # 5. 绘制折线图（带标记点）
        # 为不同语速等级分配颜色
        color_map = {"慢": "#3498db", "中": "#2ecc71", "快": "#e74c3c"}
        colors = [color_map[level] for level in speed_levels]

        # 绘制折线
        ax.plot(
            time_points,
            speed_data,
            color="#7f8c8d",
            linestyle="-",
            linewidth=2,
            zorder=1  # 折线置于底层
        )

        # 绘制带颜色的标记点（表示不同等级）
        scatter = ax.scatter(
            time_points,
            speed_data,
            c=colors,
            s=80,  # 点大小
            edgecolors="white",
            linewidth=1.5,
            zorder=2  # 标记点置于上层
        )

        # 6. 添加数据标签（显示具体语速值）
        for i, (time, speed) in enumerate(zip(time_points, speed_data)):
            ax.annotate(
                f"{speed}字/分",
                xy=(time, speed),
                xytext=(0, 10),  # 偏移量
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=9,
                fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.3", fc="white", ec=colors[i], alpha=0.8)
            )

        # 7. 配置坐标轴
        ax.set_xlabel("时间（分钟）", fontsize=12)
        ax.set_ylabel("语速（字/分钟）", fontsize=12)
        ax.set_xticks(time_points)
        ax.set_xticklabels([f"{t}" for t in time_points], fontsize=10)

        # 添加网格线
        ax.grid(axis="y", linestyle="--", alpha=0.7)

        # 设置标题
        ax.set_title(title, fontsize=14, fontweight="bold", pad=20)

        # 添加图例（显示快、中、慢对应的颜色）
        legend_elements = [
            plt.Line2D([0], [0], marker='o', color='w', markerfacecolor=color_map["快"],
                       markersize=10, label='快 (>200字/分)'),
            plt.Line2D([0], [0], marker='o', color='w', markerfacecolor=color_map["中"],
                       markersize=10, label='中 (120-200字/分)'),
            plt.Line2D([0], [0], marker='o', color='w', markerfacecolor=color_map["慢"],
                       markersize=10, label='慢 (<120字/分)')
        ]
        ax.legend(handles=legend_elements, loc="upper right", fontsize=10)

        # 8. 保存图表并添加到文档
        plt.tight_layout()
        temp_path = self._create_temp_image()
        plt.savefig(temp_path, bbox_inches="tight", dpi=150, facecolor="white")
        plt.close()

        title_para = self.document.add_paragraph(title)
        title_para.runs[0].font.bold = True
        title_para.paragraph_format.space_after = Pt(3)
        self.document.add_picture(temp_path, width=Inches(7))

    # 添加饼图
    def add_pie_chart(self, labels, sizes, title="饼图"):
        """添加饼图，增大圆形大小，显示标签和数值，颜色提示在下方"""
        # 设置饼图大小为3x3英寸
        fig_size = 4
        fig, ax = plt.subplots(figsize=(fig_size, fig_size))

        # 绘制饼图，增大圆形比例
        wedges, texts, autotexts = ax.pie(
            sizes,
            labels=labels,  # 显示标签
            autopct='%1.1f%%',  # 显示百分比
            startangle=90,
            textprops={'fontsize': 9},
            pctdistance=0.85,  # 百分比标签距离中心的距离
            labeldistance=1.05  # 类别标签距离中心的距离
        )
        ax.axis('equal')
        plt.title(title, fontsize=11, pad=10)

        # 调整子图边距，减少空白区域
        plt.subplots_adjust(left=0.1, right=0.9, top=0.85, bottom=0.25)

        # 颜色图例处理
        legend_elements = []
        for i in range(len(wedges)):
            color = wedges[i].get_facecolor()
            if len(color) == 3:
                color = (*color, 1.0)
            legend_elements.append(
                plt.Rectangle((0, 0), 1, 1, facecolor=color, edgecolor='black')
            )

        # 底部图例
        plt.legend(legend_elements, labels, loc='center', bbox_to_anchor=(0.5, -0.1),
                   fontsize=8, ncol=min(3, len(labels)))

        # 保存图表
        temp_path = self._create_temp_image()
        plt.savefig(temp_path, bbox_inches='tight', dpi=150)
        plt.close()

        # 添加到文档
        title_para = self.document.add_paragraph(title)
        title_para.runs[0].font.bold = True
        title_para.paragraph_format.space_after = Pt(3)

        # 图像居中
        img_para = self.document.add_paragraph()
        img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        img_run = img_para.add_run()
        img_run.add_picture(temp_path, width=Inches(fig_size))

    # 添加柱状图
    def add_bar_chart(self, categories, values1, values2, label1="数据组1", label2="数据组2", title="分组柱状图",
                      color1='#1f77b4', color2='#ff7f0e'):
        """
        添加分组柱状图（一个类别对应两个柱形），优化尺寸和柱形宽度

        参数说明：
        - categories: 横轴类别列表（如 ["A", "B", "C"]）
        - values1: 第一组数据（与categories长度相同）
        - values2: 第二组数据（与categories长度相同）
        - label1: 第一组数据的标签（用于图例）
        - label2: 第二组数据的标签（用于图例）
        - title: 图表标题
        - color1: 第一组柱形的颜色
        - color2: 第二组柱形的颜色
        """
        # 验证输入数据长度匹配
        if len(categories) != len(values1) or len(categories) != len(values2):
            print("❌ 类别与数据长度不匹配")
            return

        # 设置图表尺寸（长度3，高度2）
        fig, ax = plt.subplots(figsize=(6, 4))

        # 优化柱形宽度（根据类别数量动态调整，避免过宽）
        bar_width = 0.25 if len(categories) <= 5 else 0.2
        index = np.arange(len(categories))  # 类别索引

        # 绘制两组柱形
        bars1 = ax.bar(index - bar_width / 2, values1, bar_width,
                       label=label1, color=color1, alpha=0.8, edgecolor='white', linewidth=0.5)
        bars2 = ax.bar(index + bar_width / 2, values2, bar_width,
                       label=label2, color=color2, alpha=0.8, edgecolor='white', linewidth=0.5)

        # 添加标题和标签（调整字体大小适配小尺寸图表）
        ax.set_title(title, fontsize=8, pad=5)
        ax.set_xticks(index)
        ax.set_xticklabels(categories, rotation=0, ha='center', fontsize=6)  # 不旋转标签
        ax.tick_params(axis='y', labelsize=6)  # 纵轴刻度字体

        # 显示图例（缩小尺寸和位置）
        ax.legend(fontsize=5, loc='upper right', bbox_to_anchor=(1.15, 1.1), borderaxespad=0)

        # 添加网格线使数据更易读（弱化网格）
        ax.grid(axis='y', linestyle='--', alpha=0.4, linewidth=0.5)

        # 移除顶部和右侧边框，使图表更简洁
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)

        # 调整布局避免标签被截断
        plt.tight_layout()

        # 保存到临时文件（提高DPI保证清晰度）
        temp_path = self._create_temp_image()
        plt.savefig(temp_path, bbox_inches='tight', dpi=200)
        plt.close()

        # 添加到文档
        title_para = self.document.add_paragraph(title)
        title_para.runs[0].font.bold = True
        title_para.paragraph_format.space_after = Pt(3)

        # 图像居中显示
        img_para = self.document.add_paragraph()
        img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        img_run = img_para.add_run()
        img_run.add_picture(temp_path, width=Inches(3))  # 使用设定的宽度

    # 添加时序图
    def add_student_action_timeline(self, stu_action_list, action_mapping=None, title="学生行为时序图",
                                    ylabel="行为类型"):
        """
        生成学生行为时序图（确保显示纵轴标签，处理零值和空数据）

        参数说明：
        - stu_action_list: 行为数据列表
        - action_mapping: 类型映射字典
        - title: 图表标题
        - ylabel: 纵轴总标签
        """
        # A4纸张适配尺寸（厘米转英寸）
        cm_to_inch = 0.3937
        # 调整为横向8cm，纵向10cm
        fig_width = 15 * cm_to_inch  # 8cm宽度
        fig_height = 10 * cm_to_inch  # 10cm高度

        # 确保action_mapping至少是个空字典
        action_mapping = action_mapping or {}

        # 验证输入数据
        if not isinstance(stu_action_list, list):
            self.document.add_paragraph("⚠️ 学生行为数据格式错误，应为列表类型")
            stu_action_list = []

        # 数据预处理与验证
        processed = []
        all_times = []
        type_total_duration = {}
        valid_data = False

        # 即使没有数据，也保留映射中的所有类型
        all_types_from_mapping = set(action_mapping.keys())
        all_types_from_data = set()

        for idx, action in enumerate(stu_action_list):
            try:
                # 验证必要字段
                if not isinstance(action, dict):
                    raise ValueError(f"数据项不是字典: {action}")

                required_fields = ["startTime", "endTime", "type"]
                if not all(k in action for k in required_fields):
                    missing = [k for k in required_fields if k not in action]
                    raise ValueError(f"缺少必要字段: {missing}")

                # 解析时间和类型
                start = float(action["startTime"]) if action["startTime"] not in [None, ""] else 0
                end = float(action["endTime"]) if action["endTime"] not in [None, ""] else 0
                action_type = int(action["type"]) if action["type"] not in [None, ""] else -1

                all_types_from_data.add(action_type)

                # 处理时间异常
                if end <= start:
                    # 确保至少有1秒的显示长度
                    start = max(0, start)
                    end = start + 1
                    print(f"警告: 修正异常时间数据（索引{idx}）: start={start}, end={end}")

                duration = end - start
                if duration <= 0:
                    duration = 1  # 强制最小1秒的持续时间
                    end = start + duration
                    print(f"警告: 修正零或负持续时间（索引{idx}）为1秒")

                valid_data = True

                # 累计每种行为的总时长
                if action_type in type_total_duration:
                    type_total_duration[action_type] += duration
                else:
                    type_total_duration[action_type] = duration

                # 获取映射的类别信息
                if action_type in action_mapping:
                    type_info = action_mapping[action_type]
                    name = type_info.get("name", f"类型{action_type}")
                    color = type_info.get("color", "#cccccc")
                else:
                    name = f"未映射类型({action_type})"
                    color = "#cccccc"

                processed.append({
                    "start": start,
                    "end": end,
                    "duration": duration,
                    "type": action_type,
                    "name": name,
                    "color": color
                })
                all_times.extend([start, end])

            except Exception as e:
                print(f"处理数据时出错（索引{idx}）: {str(e)}")
                continue

        # 确保包含映射中定义的所有类型，即使没有数据
        all_types = all_types_from_mapping.union(all_types_from_data)
        # 为没有数据的类型初始化时长为0
        for action_type in all_types:
            if action_type not in type_total_duration:
                type_total_duration[action_type] = 0

        # 计算总时长和各类别的占比
        total_duration = sum(type_total_duration.values())
        type_percentage = {}
        for t, d in type_total_duration.items():
            type_percentage[t] = (d / total_duration) * 100 if total_duration > 0 else 0

        # 时间轴范围处理
        if not all_times:
            # 如果没有时间数据，创建一个默认范围
            min_t, max_t = 0, 10  # 显示10秒的默认范围
        else:
            min_t, max_t = min(all_times), max(all_times)

        margin = (max_t - min_t) * 0.1 if max_t > min_t else 1
        x_range = [min_t - margin, max_t + margin]

        # 创建图表
        fig, ax = plt.subplots(figsize=(fig_width, fig_height))

        # 纵轴位置映射（按类别名称排序）
        def get_type_name(t):
            if t in action_mapping and "name" in action_mapping[t]:
                return action_mapping[t]["name"]
            return f"类型{t}"

        unique_types = sorted(all_types, key=lambda x: get_type_name(x))
        type_pos = {t: i + 1 for i, t in enumerate(unique_types)}

        # 绘制行为条
        for action in processed:
            ax.barh(
                y=type_pos[action["type"]],
                width=action["duration"],
                left=action["start"],
                height=0.3,  # 细柱形
                color=action["color"],
                alpha=0.8,
                edgecolor="#333"
            )

        # 纵轴设置（确保显示所有标签，包括没有数据的类型）
        ytick_labels = []
        for t in unique_types:
            # 获取类型名称
            if t in action_mapping and "name" in action_mapping[t]:
                name = action_mapping[t]["name"]
            else:
                name = f"未映射类型({t})"

            # 获取占比
            percentage = type_percentage.get(t, 0)
            ytick_labels.append(f"{name} ({percentage:.1f}%)")

        ax.set_yticks([type_pos[t] for t in unique_types])
        ax.set_yticklabels(ytick_labels, fontsize=12, fontweight="bold")
        ax.set_ylabel(ylabel, fontsize=14, labelpad=10)

        # 横轴设置
        ax.set_xlim(x_range)
        ax.set_xlabel("时间（秒）", fontsize=14)

        # 时间格式化
        def format_seconds(s, _):
            return f"{s:.0f}"

        ax.xaxis.set_major_formatter(plt.FuncFormatter(format_seconds))

        plt.xticks(rotation=45, ha="right", fontsize=12)

        # 标题设置
        ax.set_title(title, fontsize=16, pad=15)

        # 添加底部浅色网状线
        ax.grid(axis="x", linestyle="--", alpha=0.3, color="#999999")

        # 调整布局
        plt.tight_layout()

        # 保存并添加到文档
        try:
            temp_path = self._create_temp_image()
            plt.savefig(temp_path, bbox_inches="tight", dpi=150)
            plt.close()

            title_para = self.document.add_paragraph(title)
            title_para.runs[0].font.bold = True
            title_para.paragraph_format.space_after = Pt(3)

            self.document.add_picture(temp_path, width=Inches(fig_width))
        except Exception as e:
            self.document.add_paragraph(f"⚠️ 图表生成失败: {str(e)}")
            print(f"图表生成错误: {str(e)}")

    # 添加点状分布图
    def add_scatter_plot(self, patrol_list, title="教室人员分布与区域划分图"):
        """
        添加上下分区的教室人员分布图，上半部分为教师区域，下半部分为学生区域
        """
        if not patrol_list:
            self.document.add_paragraph("无巡逻数据可展示")
            return

        # 1. 缩小画布尺寸（从6x4英寸调整为5x3.5英寸，更适配A4）
        # A4横向约8.27英寸，纵向约11.69英寸，5x3.5英寸的画布不会超出边界
        fig, ax = plt.subplots(figsize=(5, 3.5))

        # 优化颜色方案（高对比度）
        student_color = '#3498db'  # 学生点颜色（亮蓝色）
        teacher_color = '#e74c3c'  # 教师点颜色（亮红色）
        student_area_color = '#e6f7ff'  # 学生区域底色（浅蓝色）
        teacher_area_color = '#fff2e8'  # 教师区域底色（浅红色）
        split_line_color = '#999999'  # 分区线颜色

        # 2. 适当缩小点的大小（避免画布缩小时点过于拥挤）
        student_size = 100  # 学生点大小（原120）
        teacher_size = 140  # 教师点大小（原160）
        point_border_width = 1.2  # 点边框宽度（原1.5，略窄更协调）
        marker = 'o'

        # 收集所有点数据
        all_points = []
        for patrol in patrol_list:
            centers = patrol.get('center', [])
            for (x, y) in centers:
                all_points.append((x, y))

        # 计算整体坐标范围
        if all_points:
            x_coords, y_coords = zip(*all_points)
            x_min, x_max = min(x_coords), max(x_coords)
            y_min, y_max = min(y_coords), max(y_coords)

            # 计算边距（保持逻辑不变）
            x_margin = (x_max - x_min) * 0.1 if x_max != x_min else 10
            y_margin = (y_max - y_min) * 0.1 if y_max != y_min else 10

            # 扩展坐标范围
            x_total_min, x_total_max = x_min - x_margin, x_max + x_margin
            y_total_min, y_total_max = y_min - y_margin, y_max + y_margin

            # 计算中间分割线
            mid_y = (y_total_min + y_total_max) / 2
        else:
            # 默认坐标范围
            x_total_min, x_total_max = 0, 1000
            y_total_min, y_total_max = 0, 600
            mid_y = 300  # 默认中间线

        # 绘制上下分区背景（逻辑不变）
        student_area = Rectangle(
            (x_total_min, y_total_min),
            x_total_max - x_total_min,
            mid_y - y_total_min,
            fill=True,
            alpha=0.6,
            color=student_area_color,
            edgecolor='none'
        )
        ax.add_patch(student_area)

        teacher_area = Rectangle(
            (x_total_min, mid_y),
            x_total_max - x_total_min,
            y_total_max - mid_y,
            fill=True,
            alpha=0.6,
            color=teacher_area_color,
            edgecolor='none'
        )
        ax.add_patch(teacher_area)

        # 绘制分区线（逻辑不变）
        ax.axhline(y=mid_y, color=split_line_color, linestyle='--', linewidth=2)

        # 3. 缩小区域文字大小（适配小画布）
        ax.text(
            x_total_min + (x_total_max - x_total_min) * 0.05,
            mid_y + (y_total_max - mid_y) * 0.5,
            "教师区域",
            fontsize=12,  # 原14，缩小2号
            fontweight='bold',
            color='#c0392b',
            bbox=dict(facecolor='white', alpha=0.7, boxstyle='round,pad=0.4')  # 缩小文字框内边距
        )

        ax.text(
            x_total_min + (x_total_max - x_total_min) * 0.05,
            y_total_min + (mid_y - y_total_min) * 0.5,
            "学生区域",
            fontsize=12,  # 原14，缩小2号
            fontweight='bold',
            color='#2980b9',
            bbox=dict(facecolor='white', alpha=0.7, boxstyle='round,pad=0.4')
        )

        # 重新遍历数据绘制轨迹点（逻辑不变，点大小已调整）
        for patrol in patrol_list:
            region_type = patrol.get('teaRegion', -1)
            centers = patrol.get('center', [])

            for (x, y) in centers:
                if region_type == 1:  # 教师点
                    point_color = teacher_color
                    size = teacher_size
                    zorder = 3
                else:  # 学生点
                    point_color = student_color
                    size = student_size
                    zorder = 2

                ax.scatter(
                    x, y,
                    color=point_color,
                    alpha=0.85,
                    s=size,
                    marker=marker,
                    edgecolor='white',
                    linewidth=point_border_width,
                    zorder=zorder
                )

        # 设置坐标轴范围（逻辑不变）
        ax.set_xlim(x_total_min, x_total_max)
        ax.set_ylim(y_total_min, y_total_max)

        # 4. 缩小标题和轴标签字体（适配小画布）
        ax.set_title(title, fontsize=14, pad=15)  # 原16，缩小2号；原pad=20，减少边距
        ax.set_xlabel("X坐标", fontsize=11)  # 原12，缩小1号
        ax.set_ylabel("Y坐标", fontsize=11)  # 原12，缩小1号
        ax.grid(True, linestyle='--', alpha=0.3)
        ax.set_aspect('equal', adjustable='box')

        # 5. 缩小图例字体和点大小（避免图例溢出）
        ax.scatter([], [], color=student_color, s=80, marker=marker,  # 图例点大小缩小为80
                   edgecolor='white', linewidth=point_border_width, label='学生位置')
        ax.scatter([], [], color=teacher_color, s=120, marker=marker,  # 图例点大小缩小为120
                   edgecolor='white', linewidth=point_border_width, label='教师位置')
        ax.legend(loc='upper right', fontsize=9)  # 原10，缩小1号

        # 保存图表（逻辑不变）
        temp_path = self._create_temp_image()
        plt.tight_layout()  # 自动调整元素间距，避免溢出
        plt.savefig(temp_path, bbox_inches='tight', dpi=150)
        plt.close()

        # 6. 缩小插入文档的图片宽度（从7英寸调整为5.5英寸，确保适配A4）
        title_para = self.document.add_paragraph(title)
        title_para.runs[0].font.bold = True
        title_para.paragraph_format.space_after = Pt(3)
        self.document.add_picture(temp_path, width=Inches(5.5))  # 原7英寸，缩小至5.5英寸

    def add_teacher_attention_rect_chart(self, attention_data, title="教师课堂注意力方向分布"):
        """
        绘制教师注意力随时间分布的序列图，适配A4页面
        """
        if not attention_data:
            self.document.add_paragraph("无注意力数据可展示")
            return

        directions = [
            "tea_face_upperLeft_num", "tea_face_up_num", "tea_face_upperRight_num",
            "tea_face_left_num", "tea_face_right_num",
            "tea_face_lowerLeft_num", "tea_face_down_num", "tea_face_lowerRight_num"
        ]
        direction_labels = [
            "左上", "上", "右上",
            "左", "右",
            "左下", "下", "右下"
        ]
        colors = plt.cm.tab10.colors[:len(directions)]

        times = sorted([float(t) for t in attention_data.keys()])

        # 1. 缩小画布尺寸，从10x8调整为8x6，更适合A4页面
        fig, ax = plt.subplots(figsize=(8, 6))

        for idx, dir in enumerate(directions):
            dir_values = [attention_data[str(int(t))].get(dir, 0) for t in times]
            ax.scatter(
                times,
                [idx] * len(times),
                s=[v * 20 for v in dir_values],  # 保持点大小系数
                color=colors[idx],
                alpha=0.7,
                label=direction_labels[idx]
            )

        # 2. 优化时间刻度显示，避免拥挤
        if len(times) > 8:  # 如果时间点过多，只显示部分
            step = max(1, len(times) // 8)
            ax.set_xticks(times[::step])
        else:
            ax.set_xticks(times)

        # 3. 调整字体大小
        ax.set_yticks(range(len(directions)))
        ax.set_yticklabels(direction_labels, fontsize=10)  # 缩小纵轴标签字体
        ax.set_xlabel("时间（分钟）", fontsize=11)  # 缩小x轴标签
        ax.set_ylabel("注意力方向", fontsize=11)  # 缩小y轴标签
        ax.set_title(title, fontsize=13, pad=15)  # 缩小标题并减少边距
        ax.grid(True, linestyle='--', alpha=0.6)
        ax.legend(loc='upper right', fontsize=9)  # 缩小图例

        plt.tight_layout()
        temp_path = self._create_temp_image()
        plt.savefig(temp_path, bbox_inches='tight', dpi=150)
        plt.close()

        # 4. 缩小插入文档的图片宽度，从7英寸调整为6英寸
        title_para = self.document.add_paragraph(title)
        title_para.runs[0].font.bold = True
        title_para.paragraph_format.space_after = Pt(3)
        self.document.add_picture(temp_path, width=Inches(6))


    def add_discourse_function_chart(self, discourse_data, title="话语功能二级指标与优质课对比分析"):
        """
        适配“话语功能分析结果”的二级指标对比图表：
        柱状图显示当前课程占比（ratio），折线图显示优质课指标（Quality_lessons）

        参数说明：
        - discourse_data: 话语功能分析数据（需包含"classifications"键，格式同用户提供）
        - title: 图表标题
        """
        # 1. 定义当前数据中的二级指标标签（从用户数据中提取，确保完全匹配）
        target_labels = [
            "观察记忆", "概括理解", "说明论证",  # 知识理解下的二级指标
            "经历经验", "主观看法", "情感态度",  # 表达交流下的二级指标
            "分析计算", "推测解释", "简单问题解决",  # 实践应用下的二级指标
            "综合问题解决", "猜想探究", "发现创新"  # 创造迁移下的二级指标
        ]
        current_values = [0.0] * len(target_labels)  # 当前课程占比（ratio）
        excellent_values = [0.0] * len(target_labels)  # 优质课指标（Quality_lessons）
        label_index_map = {label: idx for idx, label in enumerate(target_labels)}  # 标签-索引映射

        # 2. 解析数据：提取二级指标的ratio和Quality_lessons
        for primary_item in discourse_data.get("classifications", []):
            # 遍历每个一级分类下的二级分类
            secondary_list = primary_item.get("secondary_classifications", [])
            for secondary_item in secondary_list:
                # 获取当前二级指标的名称、当前占比、优质课指标
                sec_label = secondary_item.get("secondary_category_name", "")
                sec_ratio = secondary_item.get("ratio", 0.0)  # 当前课程占比（无%符号，直接用数值）
                sec_quality = secondary_item.get("Quality_lessons", 0.0)  # 优质课指标

                # 验证数据类型（避免非数值数据导致错误）
                try:
                    sec_ratio = float(sec_ratio)
                    sec_quality = float(sec_quality)
                except (ValueError, TypeError):
                    sec_ratio = 0.0
                    sec_quality = 0.0

                # 若当前二级标签在目标列表中，更新对应位置数据
                if sec_label in label_index_map:
                    idx = label_index_map[sec_label]
                    current_values[idx] = sec_ratio
                    excellent_values[idx] = sec_quality

        # 3. 数据有效性检查
        if sum(current_values) == 0 and sum(excellent_values) == 0:
            self.document.add_paragraph("⚠️ 未读取到有效话语功能二级指标数据")
            return

        # 4. 图表样式配置（解决中文显示、布局优化）
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS']  # 中文支持
        plt.rcParams['axes.unicode_minus'] = False  # 负号显示正常
        x = np.arange(len(target_labels))  # 横轴标签位置
        bar_width = 0.4  # 柱状图宽度（避免拥挤）

        # 5. 创建双轴图表（左轴：柱状图，右轴：折线图）
        fig, ax1 = plt.subplots(figsize=(14, 8))  # 宽屏布局，适配12个二级标签

        # 5.1 左轴：绘制当前课程占比柱状图
        bars = ax1.bar(
            x - bar_width / 2,  # 柱状图位置（左移半宽，与折线图错开）
            current_values,
            bar_width,
            label="当前课程占比",
            color="#2E86AB",  # 蓝色系，区分度高
            edgecolor="#1A5276",  # 深色边框，增强轮廓
            alpha=0.8  # 透明度，避免视觉沉重
        )

        # 为柱状图添加数值标签（仅显示非0值，避免杂乱）
        for bar in bars:
            height = bar.get_height()
            if height > 0.1:  # 过滤极小值标签
                ax1.annotate(
                    f"{height:.1f}",  # 保留1位小数
                    xy=(bar.get_x() + bar.get_width() / 2, height),
                    xytext=(0, 3),  # 向上偏移3个像素
                    textcoords="offset points",
                    ha="center", va="bottom",
                    fontsize=8,
                    fontweight="bold",
                    color="#1A5276"
                )

        # 5.2 右轴：绘制优质课指标折线图
        ax2 = ax1.twinx()  # 创建共享横轴的右轴
        line = ax2.plot(
            x,  # 折线图位置（横轴中心）
            excellent_values,
            color="#E74C3C",  # 红色系，与柱状图对比鲜明
            marker="o",  # 圆形标记点，便于定位
            markersize=6,
            linestyle="--",  # 虚线，区分于柱状图
            linewidth=2,
            label="优质课指标"
        )

        # 为折线图添加数值标签（仅显示非0值）
        for i, value in enumerate(excellent_values):
            if value > 0.1:  # 过滤极小值标签
                ax2.annotate(
                    f"{value:.0f}",  # 优质课指标为整数，保留0位小数
                    xy=(i, value),
                    xytext=(0, 5),  # 向上偏移5个像素
                    textcoords="offset points",
                    ha="center", va="bottom",
                    fontsize=8,
                    fontweight="bold",
                    color="#E74C3C"
                )

        # 6. 坐标轴与图例配置
        # 横轴：标签旋转45度，避免重叠
        ax1.set_xticks(x)
        ax1.set_xticklabels(target_labels, fontsize=9, rotation=45, ha="right")
        ax1.set_xlabel("话语功能二级指标", fontsize=12, fontweight="bold", labelpad=10)

        # 左轴（当前课程占比）
        ax1.set_ylabel("当前课程占比", fontsize=12, fontweight="bold", color="#2E86AB", labelpad=10)
        ax1.tick_params(axis="y", colors="#2E86AB", labelsize=10)
        ax1.grid(axis="y", linestyle="--", alpha=0.3, color="#2E86AB")  # 网格线辅助读数

        # 右轴（优质课指标）
        ax2.set_ylabel("优质课指标", fontsize=12, fontweight="bold", color="#E74C3C", labelpad=10)
        ax2.tick_params(axis="y", colors="#E74C3C", labelsize=10)

        # 合并图例（左轴+右轴）
        handles1, labels1 = ax1.get_legend_handles_labels()
        handles2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(
            handles1 + handles2,
            labels1 + labels2,
            loc="upper right",  # 图例位置（右上，不遮挡数据）
            fontsize=10,
            framealpha=0.9  # 图例背景半透明
        )

        # 7. 标题与布局调整
        ax1.set_title(title, fontsize=14, fontweight="bold", pad=20)
        plt.tight_layout()  # 自动调整布局，防止标签被截断

        # 8. 保存图表并添加到文档
        temp_path = self._create_temp_image()
        plt.savefig(
            temp_path,
            bbox_inches="tight",  # 紧凑布局，去除多余空白
            dpi=150,  # 高分辨率，避免模糊
            facecolor="white"  # 白色背景，适配文档
        )
        plt.close()

        # 将图表插入文档
        title_para = self.document.add_paragraph(title)
        title_para.runs[0].font.bold = True
        title_para.paragraph_format.space_after = Pt(3)
        self.document.add_picture(temp_path, width=Inches(8.5))  # 适配文档宽度

    # 添加折线面积图
    def add_line_area_chart(self, x_data, y_data, title="折线面积图"):
        """添加折线面积图"""
        fig, ax = plt.subplots(figsize=(8, 6))
        ax.fill_between(x_data, y_data, color="skyblue", alpha=0.4)
        ax.plot(x_data, y_data, color="Slateblue", alpha=0.8, linewidth=2)
        plt.title(title, fontsize=12)

        temp_path = self._create_temp_image()
        plt.savefig(temp_path, bbox_inches='tight', dpi=100)
        plt.close()

        title_para = self.document.add_paragraph(title)
        title_para.runs[0].font.bold = True
        title_para.paragraph_format.space_after = Pt(3)
        # 优化2：图像居中 + 强制最大宽度
        img_para = self.document.add_paragraph()
        img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER  # 居中
        img_run = img_para.add_run()
        img_run.add_picture(temp_path, width=self.MAX_IMG_WIDTH)  # 约束宽度

    # 添加词云图
    def add_word_cloud(self, text, title="词云图"):
        """添加词云图"""
        font_path = r"C:\Windows\Fonts\simhei.ttf"
        if not os.path.exists(font_path):
            print(f"⚠️  未找到黑体字体！请确认路径：{font_path}")
            return

        wordcloud = WordCloud(
            font_path=font_path,
            width=800,
            height=400,
            background_color='white',
            max_words=100
        ).generate(text)

        fig, ax = plt.subplots(figsize=(10, 5))
        ax.imshow(wordcloud, interpolation='bilinear')
        ax.axis("off")
        plt.title(title, fontsize=12)

        temp_path = self._create_temp_image()
        plt.savefig(temp_path, bbox_inches='tight', dpi=100)
        plt.close()

        title_para = self.document.add_paragraph(title)
        title_para.runs[0].font.bold = True
        title_para.paragraph_format.space_after = Pt(3)
        # 优化2：图像居中 + 强制最大宽度
        img_para = self.document.add_paragraph()
        img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER  # 居中
        img_run = img_para.add_run()
        img_run.add_picture(temp_path, width=self.MAX_IMG_WIDTH)  # 约束宽度

    # 柱形图+折线图
    def add_discourse_combined_chart(self, target_labels, discourse_data, title="话语形式占比与优质课指标对比"):
        """
        生成组合图表：柱状图显示当前课程话语形式占比，折线图显示优质课指标

        参数说明：
        - discourse_data: 话语形式分析数据，格式同前
        - title: 图表标题
        """
        # 1. 定义目标标签顺序（固定为：反馈、管理、陈述、提问、回答）
        current_values = [0.0] * len(target_labels)  # 当前课程百分比
        excellent_values = [0.0] * len(target_labels)  # 优质课百分比
        label_index_map = {label: idx for idx, label in enumerate(target_labels)}

        # 2. 解析输入数据
        for item in discourse_data.get("classifications", []):
            category_name = item.get("primary_category_name", "")
            current_str = item.get("precent", "0.00%")
            excellent_str = item.get("excellent_course_percent", "0.00%")

            # 处理当前课程百分比
            try:
                current_value = float(current_str.strip('%'))
            except (ValueError, AttributeError):
                current_value = 0.0

            # 处理优质课百分比
            try:
                excellent_value = float(excellent_str.strip('%'))
            except (ValueError, AttributeError):
                excellent_value = 0.0

            # 更新对应位置数据
            if category_name in label_index_map:
                idx = label_index_map[category_name]
                current_values[idx] = current_value
                excellent_values[idx] = excellent_value

        # 3. 数据验证
        if sum(current_values) == 0 and sum(excellent_values) == 0:
            self.document.add_paragraph("⚠️ 无有效话语形式分析数据可展示")
            return

        # 4. 配置图表样式（字体统一放大，默认字体从10->12）
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS']
        plt.rcParams['axes.unicode_minus'] = False
        plt.rcParams['font.size'] = 12  # 全局默认字体放大（原无此配置，新增）
        x = np.arange(len(target_labels))  # 标签位置
        width = 0.4  # 柱状图宽度

        # 5. 创建图表（核心：缩小图表尺寸，从(10,6)→(8,5)，适配A4宽度）
        fig, ax1 = plt.subplots(figsize=(8, 5))  # 关键改动：缩小画布尺寸

        # 绘制柱状图（当前课程占比）
        bars = ax1.bar(
            x - width / 2,
            current_values,
            width,
            label='当前课程占比',
            color='#4ECDC4',
            edgecolor='black'
        )

        # 添加数据标签（字体从9→11，更清晰）
        for bar in bars:
            height = bar.get_height()
            ax1.annotate(
                f'{height:.1f}%',
                xy=(bar.get_x() + bar.get_width() / 2, height),
                xytext=(0, 3),  # 3 points vertical offset
                textcoords="offset points",
                ha='center', va='bottom',
                fontsize=11, fontweight='bold'  # 关键改动：数据标签字体放大
            )

        # 创建第二个y轴，用于绘制折线图（优质课指标）
        ax2 = ax1.twinx()
        ax2.plot(
            x,
            excellent_values,
            color='#FF6B6B',
            marker='o',
            linestyle='--',
            linewidth=2.5,  # 线条加粗，配合字体放大
            markersize=9,  # 标记点放大
            label='优质课指标'
        )

        # 为折线图添加数据标签（字体从9→11）
        for i, v in enumerate(excellent_values):
            ax2.annotate(
                f'{v:.1f}%',
                xy=(i, v),
                xytext=(0, 5),  # 5 points vertical offset
                textcoords="offset points",
                ha='center', va='bottom',
                fontsize=11, fontweight='bold',  # 关键改动：数据标签字体放大
                color='#FF6B6B'
            )

        # 6. 配置坐标轴和图例（字体均放大1-2号）
        ax1.set_xlabel('话语形式', fontsize=14)  # 关键改动：x轴标签从12→14
        ax1.set_ylabel('当前课程占比（%）', fontsize=14, color='#4ECDC4')  # 关键改动：从12→14
        ax2.set_ylabel('优质课指标（%）', fontsize=14, color='#FF6B6B')  # 关键改动：从12→14
        ax1.set_xticks(x)
        ax1.set_xticklabels(target_labels, fontsize=12, rotation=15)  # 关键改动：从10→12
        # 坐标轴刻度字体放大（原默认10，现在继承全局12，无需额外设置）

        # 合并图例（字体从10→12）
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(
            lines1 + lines2,
            labels1 + labels2,
            loc='upper left',
            fontsize=12,  # 关键改动：图例字体从10→12
            frameon=True,  # 新增：添加图例边框，更清晰
            shadow=True  # 新增：图例阴影，增强层次感
        )

        # 设置标题（字体从14→16，更醒目）
        ax1.set_title(
            title,
            fontsize=16,  # 关键改动：标题字体从14→16
            fontweight='bold',
            pad=20
        )

        # 调整y轴范围，留出空间显示标签（保持逻辑不变）
        max_value = max(max(current_values), max(excellent_values)) if (current_values or excellent_values) else 100
        ax1.set_ylim(0, max_value * 1.2)
        ax2.set_ylim(0, max_value * 1.2)

        # 7. 保存图表（保持高清晰度，优化边距）
        plt.tight_layout()  # 自动调整布局，避免元素重叠
        temp_path = self._create_temp_image()
        # 保存时添加bbox_inches='tight'，确保所有元素都在图内
        plt.savefig(
            temp_path,
            bbox_inches='tight',
            dpi=150,  # 保持清晰度不变
            facecolor='white',
            edgecolor='none'  # 去除边框，更干净
        )
        plt.close()

        # 8. 添加到文档（缩小图片宽度，从7英寸→6.5英寸，适配A4）
        title_para = self.document.add_paragraph(title)
        title_para.runs[0].font.bold = True
        title_para.paragraph_format.space_after = Pt(3)
        # 关键改动：图片宽度从7→6.5英寸（A4宽度约8.27英寸，留足边距）
        self.document.add_picture(temp_path, width=Inches(6.5))



    def add_teacher_emotion_chart(self, emotion_data, title="教师情绪水平变化折线图"):
        """
        绘制教师情绪水平折线图，展示积极、中性、消极三种情绪随时间的变化

        参数说明：
        - emotion_data: 教师每分钟情绪数据，格式为列表，元素为"1"(消极)、"2"(中性)、"3"(积极)
        - title: 图表标题
        """
        # 1. 数据验证与转换
        if not isinstance(emotion_data, list) or len(emotion_data) == 0:
            self.document.add_paragraph("⚠️ 无有效教师情绪数据可展示")
            return

        # 转换情绪代码为数值（1=消极，2=中性，3=积极）
        try:
            emotion_values = [int(val) for val in emotion_data]
        except ValueError:
            self.document.add_paragraph("⚠️ 情绪数据格式错误，无法解析")
            return

        # 2. 准备时间轴数据
        time_points = list(range(1, len(emotion_values) + 1))  # 第1分钟到第n分钟

        # 3. 配置情绪类别映射（数值→文字→颜色）
        emotion_mapping = {
            1: {"label": "消极", "color": "#e74c3c"},  # 红色
            2: {"label": "中性", "color": "#f39c12"},  # 橙色
            3: {"label": "积极", "color": "#2ecc71"}  # 绿色
        }

        # 4. 配置图表样式
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS']  # 解决中文显示
        plt.rcParams['axes.unicode_minus'] = False
        fig, ax = plt.subplots(figsize=(10, 6))

        # 5. 绘制折线图（主趋势线）
        ax.plot(
            time_points,
            emotion_values,
            color="#34495e",  # 深灰色主线
            linestyle="-",
            linewidth=2,
            marker="o",  # 标记点
            markersize=6,
            markerfacecolor="#3498db",  # 标记点填充色
            markeredgewidth=1.5
        )

        # 6. 为每个时间点添加颜色标记（根据情绪类别着色）
        for i, (time, val) in enumerate(zip(time_points, emotion_values)):
            emotion_info = emotion_mapping.get(val, emotion_mapping[2])  # 默认为中性
            ax.scatter(
                time,
                val,
                color=emotion_info["color"],
                s=80,  # 点大小
                zorder=3  # 置于主线之上
            )

            # 添加情绪标签（显示文字类别）
            ax.annotate(
                emotion_info["label"],
                xy=(time, val),
                xytext=(0, 10),  # 向上偏移10像素
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=9,
                fontweight="bold",
                bbox=dict(
                    boxstyle="round,pad=0.3",
                    fc=emotion_info["color"],
                    ec="white",
                    alpha=0.7,
                    color=emotion_info["color"]
                ),
                color="white"
            )

        # 7. 配置坐标轴
        ax.set_xlabel("时间（分钟）", fontsize=12, fontweight="bold")
        ax.set_ylabel("情绪水平", fontsize=12, fontweight="bold")

        # 设置Y轴刻度为固定的三个情绪等级
        ax.set_yticks([1, 2, 3])
        ax.set_yticklabels(["消极", "中性", "积极"], fontsize=10)

        # 设置X轴刻度为时间点
        ax.set_xticks(time_points)
        ax.set_xticklabels([f"{t}" for t in time_points], fontsize=10)

        # 添加网格线
        ax.grid(axis="y", linestyle="--", alpha=0.5)

        # 设置标题
        ax.set_title(title, fontsize=14, fontweight="bold", pad=20)

        # 8. 保存图表并添加到文档
        plt.tight_layout()
        temp_path = self._create_temp_image()
        plt.savefig(temp_path, bbox_inches="tight", dpi=150, facecolor="white")
        plt.close()

        title_para = self.document.add_paragraph(title)
        title_para.runs[0].font.bold = True
        title_para.paragraph_format.space_after = Pt(3)
        self.document.add_picture(temp_path, width=Inches(7))

    # 柱形图+折线图2
    def add_secondary_indicators_chart(self, discourse_data, title="二级指标与优质课对比分析"):
        """
        生成二级指标对比图表：柱状图显示当前课程占比，折线图显示优质课指标
        """
        # 1. 定义目标二级指标标签顺序
        target_labels = [
            "面向群体", "面向个体", "群体回答", "个体回答",
            "复述", "深化", "扩展", "评价",
            "发布指令", "学习指引"
        ]
        current_values = [0.0] * len(target_labels)  # 当前课程百分比
        excellent_values = [0.0] * len(target_labels)  # 优质课百分比
        label_index_map = {label: idx for idx, label in enumerate(target_labels)}

        # 2. 解析输入数据中的二级分类
        for primary in discourse_data.get("classifications", []):
            for secondary in primary.get("secondary_classifications", []):
                category_name = secondary.get("secondary_category_name", "")
                current_str = secondary.get("precent", "0.00%")
                excellent_str = secondary.get("excellent_course_percent", "0.00%")

                # 处理当前课程百分比
                try:
                    current_value = float(current_str.strip('%'))
                except (ValueError, AttributeError):
                    current_value = 0.0

                # 处理优质课百分比
                try:
                    excellent_value = float(excellent_str.strip('%'))
                except (ValueError, AttributeError):
                    excellent_value = 0.0

                # 更新对应位置数据
                if category_name in label_index_map:
                    idx = label_index_map[category_name]
                    current_values[idx] = current_value
                    excellent_values[idx] = excellent_value

        # 3. 数据验证
        if sum(current_values) == 0 and sum(excellent_values) == 0:
            self.document.add_paragraph("⚠️ 无有效二级指标分析数据可展示")
            return

        # 4. 配置图表样式
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS']
        plt.rcParams['axes.unicode_minus'] = False
        x = np.arange(len(target_labels))  # 标签位置
        width = 0.4  # 柱状图宽度保持不变（避免过窄影响可读性）

        # 5. 核心调整：缩小画布尺寸（从12x7→9x5.5，适配A4横向）
        fig, ax1 = plt.subplots(figsize=(9, 5.5))

        # 绘制柱状图（当前课程占比）
        bars = ax1.bar(
            x - width / 2,
            current_values,
            width,
            label='当前课程占比',
            color='#45B7D1',
            edgecolor='black'
        )

        # 为柱状图添加数据标签（缩小字体，避免拥挤）
        for bar in bars:
            height = bar.get_height()
            if height > 0:  # 只显示有值的标签
                ax1.annotate(
                    f'{height:.1f}%',
                    xy=(bar.get_x() + bar.get_width() / 2, height),
                    xytext=(0, 2),  # 减小标签与柱顶距离
                    textcoords="offset points",
                    ha='center', va='bottom',
                    fontsize=7,  # 原8→7号
                    fontweight='bold'
                )

        # 创建第二个y轴，用于绘制折线图（优质课指标）
        ax2 = ax1.twinx()
        line, = ax2.plot(
            x,
            excellent_values,
            color='#FF6B6B',
            marker='o',
            linestyle='--',
            linewidth=1.5,  # 原2→1.5号，细线更适配小画布
            markersize=5,  # 原7→5号，缩小标记点
            label='优质课指标'
        )

        # 为折线图添加数据标签（缩小字体）
        for i, v in enumerate(excellent_values):
            if v > 0:  # 只显示有值的标签
                ax2.annotate(
                    f'{v:.1f}%',
                    xy=(i, v),
                    xytext=(0, 4),  # 减小标签与点距离
                    textcoords="offset points",
                    ha='center', va='bottom',
                    fontsize=7,  # 原8→7号
                    fontweight='bold',
                    color='#FF6B6B'
                )

        # 6. 优化坐标轴和图例（关键：解决标签拥挤问题）
        ax1.set_xlabel('二级指标', fontsize=10)  # 原12→10号
        ax1.set_ylabel('当前课程占比（%）', fontsize=10, color='#45B7D1')  # 原12→10号
        ax2.set_ylabel('优质课指标（%）', fontsize=10, color='#FF6B6B')  # 原12→10号
        ax1.set_xticks(x)
        # 纵轴标签旋转60度+缩小字体，避免重叠（原45度→60度，9号→8号）
        ax1.set_xticklabels(target_labels, fontsize=8, rotation=60, ha='right')

        # 合并图例（缩小字体，调整位置）
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(lines1 + lines2, labels1 + labels2, loc='upper right', fontsize=9)  # 原10→9号

        # 设置标题（缩小字体，减少边距）
        ax1.set_title(title, fontsize=12, fontweight='bold', pad=15)  # 原14→12号，pad20→15

        # 调整y轴范围，留出空间显示标签（保持逻辑不变）
        max_value = max(max(current_values), max(excellent_values)) if (
                    max(current_values) or max(excellent_values)) else 10
        ax1.set_ylim(0, max_value * 1.3)
        ax2.set_ylim(0, max_value * 1.3)

        # 弱化网格线，避免视觉杂乱
        ax1.grid(axis='y', linestyle='--', alpha=0.5)  # 原0.7→0.5

        # 7. 保存图表
        plt.tight_layout()  # 自动压缩元素间距，避免溢出
        temp_path = self._create_temp_image()
        plt.savefig(temp_path, bbox_inches='tight', dpi=150, facecolor='white')
        plt.close()

        # 8. 缩小插入文档的宽度（从8→6.5英寸，确保适配A4）
        title_para = self.document.add_paragraph(title)
        title_para.runs[0].font.bold = True
        title_para.paragraph_format.space_after = Pt(3)
        self.document.add_picture(temp_path, width=Inches(6.5))
    # 新增：三角雷达图函数
    def add_triangular_radar_chart(self, labels, data, title="三角雷达图", legend_name=None):
        """
        添加多层浅色三角形底纹、外部数据指向的三角雷达图，适配A4一半宽度

        :param labels: 三个顶点的标签列表（长度必须为3）
        :param data: 数据值列表（长度必须为3）
        :param title: 图表标题
        :param legend_name: 图例名称（可选）
        """
        if len(labels) != 3 or len(data) != 3:
            print("❌ 三角雷达图需要 exactly 3 个标签和 3 个数据值")
            return

        # A4一半宽度（约10厘米）
        a4_half_width = 3
        fig, ax = plt.subplots(figsize=(a4_half_width, a4_half_width), subplot_kw=dict(polar=True))

        # 计算三角形角度（等边分布）
        angles = np.linspace(0, 2 * np.pi, 3, endpoint=False).tolist()
        values = data + [data[0]]
        angles = angles + [angles[0]]
        labels = labels + [labels[0]]

        # 绘制多层浅色三角形底纹
        max_value = max(data) if max(data) > 0 else 1
        layer_count = 5  # 层数可调整
        for i in range(1, layer_count + 1):
            layer_values = [max_value * (i / layer_count) for _ in range(3)] + [max_value * (i / layer_count)]
            ax.plot(angles, layer_values, 'lightgray', linestyle='-', alpha=0.5, linewidth=1)

        # 绘制数据三角形
        ax.fill(angles, values, 'blue', alpha=0.5)
        ax.plot(angles, values, 'blue', linewidth=2)

        # 隐藏极坐标默认元素
        ax.grid(False)
        ax.spines['polar'].set_visible(False)
        ax.set_yticks([])

        # 设置顶点标签
        ax.set_thetagrids(np.degrees(angles[:3]), labels[:3], fontsize=10)

        # 添加数值指向标签
        for i in range(3):
            label_angle = angles[i]
            label_radius = values[i] * 1.1  # 数值标签在三角形外
            ax.text(
                label_angle, label_radius,
                f'{values[i]}',
                ha='center', va='center',
                fontsize=9, fontweight='bold',
                color='black'
            )

        # 添加标题
        plt.title(title, fontsize=12, pad=10)

        # 图例设置
        if legend_name:
            ax.legend([legend_name], loc='upper right', bbox_to_anchor=(1.2, 1.1), fontsize=9)

        # 保存并添加到文档
        temp_path = self._create_temp_image()
        plt.tight_layout()
        plt.savefig(temp_path, bbox_inches='tight', dpi=150)
        plt.close()

        title_para = self.document.add_paragraph(title)
        title_para.runs[0].font.bold = True
        title_para.paragraph_format.space_after = Pt(3)

        img_para = self.document.add_paragraph()
        img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        img_run = img_para.add_run()
        img_run.add_picture(temp_path, width=Inches(a4_half_width))

    def add_student_emotion_chart(self, emotion_data, title="学生情绪分布分析"):
        """
        生成学生情绪分布组合图表：
        - 左侧：情绪分布饼图（积极、中性、消极）
        - 右侧：横向线型图展示各情绪比例（修复颜色参数错误）
        """
        # 1. 数据解析与汇总
        try:
            total_negative = 0
            total_neutral = 0
            total_positive = 0

            for time_key in emotion_data:
                time_data = emotion_data[time_key]
                if isinstance(time_data, list) and len(time_data) > 0:
                    emotions = time_data[0]
                    total_negative += emotions.get("negative", 0)
                    total_neutral += emotions.get("neutral", 0)
                    total_positive += emotions.get("positive", 0)

            total = total_negative + total_neutral + total_positive
            if total == 0:
                self.document.add_paragraph("⚠️ 无有效学生情绪数据可展示")
                return

            neg_ratio = total_negative / total * 100
            neu_ratio = total_neutral / total * 100
            pos_ratio = total_positive / total * 100

        except (TypeError, KeyError) as e:
            self.document.add_paragraph(f"⚠️ 学生情绪数据解析失败: {str(e)}")
            return

        # 2. 配置样式与中文显示
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS']
        plt.rcParams['axes.unicode_minus'] = False

        # 3. 创建组合图表
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 6))
        fig.suptitle(title, fontsize=16, fontweight='bold', y=1.05)

        # 情绪类别配置（修复颜色参数错误的核心）
        labels = ["积极", "中性", "消极"]
        colors = ["#2ecc71", "#f39c12", "#e74c3c"]  # 颜色列表
        values = [total_positive, total_neutral, total_negative]
        ratios = [pos_ratio, neu_ratio, neg_ratio]

        # 4. 左侧：绘制饼图
        wedges, texts, autotexts = ax1.pie(
            values,
            labels=labels,
            colors=colors,  # 饼图支持颜色列表
            autopct=lambda p: f'{p:.1f}%\n({int(p * total / 100)})',
            startangle=90,
            textprops={'fontsize': 11},
            wedgeprops={'edgecolor': 'white', 'linewidth': 2}
        )

        for text in texts:
            text.set_fontweight('bold')
        for autotext in autotexts:
            autotext.set_color('white')
            autotext.set_fontweight('bold')
            autotext.set_fontsize(10)

        ax1.axis('equal')
        ax1.set_title("情绪分布占比", fontsize=12, fontweight='bold', pad=10)

        # 5. 右侧：绘制横向线型图（修复颜色参数传递方式）
        y_pos = np.arange(len(labels))

        # 为每个数据点单独绘制线条和标记（解决颜色列表问题）
        for i in range(len(labels)):
            # 绘制横向线条
            ax2.hlines(
                y=y_pos[i],
                xmin=0,
                xmax=ratios[i],
                color=colors[i],  # 传递单个颜色值而非列表
                linewidth=5,
                alpha=0.7
            )

            # 添加标记点
            ax2.plot(
                ratios[i],
                y_pos[i],
                'o',
                color=colors[i],  # 传递单个颜色值而非列表
                markersize=10,
                markeredgecolor='white',
                markeredgewidth=2
            )

        # 添加数值标签
        for i, ratio in enumerate(ratios):
            ax2.annotate(
                f'{ratio:.1f}%',
                xy=(ratio + 1, i),
                xytext=(0, 0),
                textcoords="offset points",
                ha='left',
                va='center',
                fontsize=11,
                fontweight='bold',
                color=colors[i]
            )

        # 配置右侧图表
        ax2.set_yticks(y_pos)
        ax2.set_yticklabels(labels, fontsize=11, fontweight='bold')
        ax2.set_xlabel('占比 (%)', fontsize=12, fontweight='bold')
        ax2.set_xlim(0, max(ratios) + 10)
        ax2.set_title("情绪比例对比", fontsize=12, fontweight='bold', pad=10)
        ax2.grid(axis='x', linestyle='--', alpha=0.5)

        # 6. 调整布局并保存
        plt.tight_layout()
        temp_path = self._create_temp_image()
        plt.savefig(temp_path, bbox_inches='tight', dpi=150, facecolor='white')
        plt.close()

        # 7. 添加到文档
        title_para = self.document.add_paragraph(title)
        title_para.runs[0].font.bold = True
        title_para.paragraph_format.space_after = Pt(3)
        self.document.add_picture(temp_path, width=Inches(8))

    def add_student_focus_area_chart(self, focus_data, title="学生课堂专注度变化折线面积图"):
        """
        绘制学生课堂专注度折线面积图，展示不同时间点的抬头人数变化

        参数说明：
        - focus_data: 学生专注度数据，格式为字典，键为时间点（"1"到"n"），值为抬头人数
        - title: 图表标题
        """
        # 1. 数据解析与排序
        try:
            # 将时间点转换为整数并排序
            time_points = sorted([int(key) for key in focus_data.keys()])
            # 按排序后的时间点提取对应人数
            focus_values = [focus_data[str(t)] for t in time_points]

            # 数据验证
            if not focus_values or len(focus_values) != len(time_points):
                self.document.add_paragraph("⚠️ 无有效学生专注度数据可展示")
                return

        except (TypeError, ValueError, KeyError) as e:
            self.document.add_paragraph(f"⚠️ 学生专注度数据解析失败: {str(e)}")
            return

        # 2. 配置样式与中文显示
        plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS']
        plt.rcParams['axes.unicode_minus'] = False

        # 3. 创建图表
        fig, ax = plt.subplots(figsize=(10, 6))

        # 4. 绘制折线面积图
        # 绘制填充区域（面积部分）
        ax.fill_between(
            time_points,
            focus_values,
            color="#3498db",
            alpha=0.3,  # 透明度
            label="专注度分布"
        )

        # 绘制折线（边界线）
        ax.plot(
            time_points,
            focus_values,
            color="#3498db",
            linewidth=2.5,
            marker="o",  # 标记点
            markersize=7,
            markerfacecolor="#2980b9",
            markeredgewidth=2,
            markeredgecolor="white"
        )

        # 5. 添加数据标签（显示具体人数）
        for t, val in zip(time_points, focus_values):
            ax.annotate(
                f"{val}人",
                xy=(t, val),
                xytext=(0, 10),  # 向上偏移10像素
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=9,
                fontweight="bold",
                bbox=dict(
                    boxstyle="round,pad=0.3",
                    fc="white",
                    ec="#3498db",
                    alpha=0.8
                )
            )

        # 6. 配置坐标轴
        ax.set_xlabel("时间（分钟）", fontsize=12, fontweight="bold")
        ax.set_ylabel("抬头人数（专注人数）", fontsize=12, fontweight="bold")

        # 设置X轴刻度
        ax.set_xticks(time_points)
        ax.set_xticklabels([f"{t}" for t in time_points], fontsize=10)

        # 设置Y轴范围（从0开始，留10%余量）
        max_val = max(focus_values) if focus_values else 0
        ax.set_ylim(0, max_val * 1.1)

        # 添加网格线
        ax.grid(axis="y", linestyle="--", alpha=0.5)

        # 添加图例
        ax.legend(loc="upper right", fontsize=10)

        # 设置标题
        ax.set_title(title, fontsize=14, fontweight="bold", pad=20)

        # 7. 调整布局并保存
        plt.tight_layout()
        temp_path = self._create_temp_image()
        plt.savefig(temp_path, bbox_inches="tight", dpi=150, facecolor="white")
        plt.close()

        # 8. 添加到文档
        title_para = self.document.add_paragraph(title)
        title_para.runs[0].font.bold = True
        title_para.paragraph_format.space_after = Pt(3)
        self.document.add_picture(temp_path, width=Inches(7))

    # 第一章：课程基础信息
    def add_chapter1_content(self, video_info):
        self.add_chapter(1, "课程基础信息")

        info = video_info.get("video_basic_info", {})

        needed_keys = ["courseName", "school", "educationStage","grade","teachingAge","title","teachingTime","teacherName","region","courseType","className","teacherAge","teacherTitle","courseScore"]
        # 只保留指定键的内容（过滤掉其他键）
        filtered_info = {key: info[key] for key in needed_keys if key in info}

        items = list(filtered_info.items())

        num_rows = (len(items) + 1) // 2

        table = self.document.add_table(rows=num_rows, cols=2)
        # table.style = 'Table Grid'  # 显示网格线
        table.autofit = True  # 自动适配内容
        for col in table.columns:
            col.width = Cm(8)

        for i in range(num_rows):
            if i < len(items):
                key, value = items[i]
                self._set_cell_text(table.cell(i, 0), key, value)
            j = i + num_rows
            if j < len(items):
                key, value = items[j]
                self._set_cell_text(table.cell(i, 1), key, value)

    # 设置表格单元格文本
    def _set_cell_text(self, cell, key, value):
        formatted_key = self._format_key(key)
        para = cell.paragraphs[0]
        para.paragraph_format.space_after = Pt(0)  # 取消段后间距
        para.paragraph_format.word_wrap = True  # 自动换行

        # 键：加粗 + 10pt
        run_key = para.add_run(f"{formatted_key}：")
        run_key.font.bold = True
        run_key.font.size = Pt(10)  # 原9pt → 10pt
        run_key.font.name = 'SimHei'
        run_key.element.rPr.rFonts.set(qn('w:eastAsia'), 'SimHei')

        # 值：10pt + 超长文本自动换行
        run_val = para.add_run(str(value))
        run_val.font.size = Pt(10)
        run_val.font.name = 'SimHei'
        run_val.element.rPr.rFonts.set(qn('w:eastAsia'), 'SimHei')

    def _format_key(self, key):
        """将英文key转换为中文"""
        key_mapping = {
            "courseName": "课程名称",
            "school": "学校",
            "educationStage": "教育阶段",
            "grade": "年级",
            "teachingAge": "教龄（年）",
            "title": "教师职称",
            "teachingTime": "授课时间",
            "teacherName": "教师姓名",
            "region": "地区",
            "courseType": "课程类型",
            "className": "授课班级",
            "teacherAge": "教师年龄",
            "teacherTitle": "教师头衔",
            "courseScore": "课程评分"
        }
        return key_mapping.get(key, key)

    def add_discourse_wordclouds(self, other_discourse_data):
        """生成三个词云图：关键词、违规语、口头语（修复中文显示）"""
        # 解析数据
        try:
            if isinstance(other_discourse_data, str):
                cleaned_data = re.sub(r'\n\s*', '', other_discourse_data)
                other_discourse_data = json.loads(cleaned_data)

            analysis_data = other_discourse_data.get("other_discourse_analysis", {})
            keywords = analysis_data.get("keywords", {})
            forbidden = analysis_data.get("forbidden", [])
            orals = analysis_data.get("orals", {})

            forbidden_dict = {word: 1 for word in forbidden} if forbidden else {}

        except (json.JSONDecodeError, TypeError) as e:
            self.document.add_paragraph(f"⚠️ 话语数据解析失败: {str(e)}")
            return

        # 生成关键词词云
        # self.document.add_paragraph("关键词词云图")
        self.document.add_heading("关键词词云图", level=3)
        keywords_fig = generate_wordcloud(keywords, "课堂关键词分布")
        temp_path = self._create_temp_image()
        keywords_fig.savefig(temp_path, bbox_inches='tight', dpi=150)
        plt.close(keywords_fig)
        # 优化2：图像居中 + 强制最大宽度
        img_para = self.document.add_paragraph()
        img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER  # 居中
        img_run = img_para.add_run()
        img_run.add_picture(temp_path, width=self.MAX_IMG_WIDTH)  # 约束宽度

        # 生成口头语词云
        # self.document.add_paragraph("口头语词云图")
        self.document.add_heading("口头语词云图", level=3)
        orals_fig = generate_wordcloud(orals, "课堂口头语分布")
        temp_path = self._create_temp_image()
        orals_fig.savefig(temp_path, bbox_inches='tight', dpi=150)
        plt.close(orals_fig)
        # 优化2：图像居中 + 强制最大宽度
        img_para = self.document.add_paragraph()
        img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER  # 居中
        img_run = img_para.add_run()
        img_run.add_picture(temp_path, width=self.MAX_IMG_WIDTH)  # 约束宽度

        # 生成违规语词云
        # self.document.add_paragraph("违规语词云图")
        self.document.add_heading("违规语词云图", level=3)
        forbidden_fig = generate_wordcloud(forbidden_dict, "课堂违规语分布")
        temp_path = self._create_temp_image()
        forbidden_fig.savefig(temp_path, bbox_inches='tight', dpi=150)
        plt.close(forbidden_fig)
        # 优化2：图像居中 + 强制最大宽度
        img_para = self.document.add_paragraph()
        img_para.alignment = WD_ALIGN_PARAGRAPH.CENTER  # 居中
        img_run = img_para.add_run()
        img_run.add_picture(temp_path, width=self.MAX_IMG_WIDTH)  # 约束宽度

    # 第2-7章内容
    def add_chapter2_content(self):
        self.add_chapter(2, "教学内容")
        teaching_content_summary = json_load['teaching_content_summary']['response']
        self.add_text_content(teaching_content_summary)


    def add_chapter3_content(self):
        self.add_chapter(3, "教学评分与综合评价")

        # 新增：添加三角雷达图示例（学生参与度分析）
        a = json_load['teaching_rating']["师生情绪得分"]
        b = json_load['teaching_rating']["师生行为得分"]
        c = json_load['teaching_rating']["教学话语得分"]
        d = json_load['teaching_rating']["课堂综合评分"]
        e = json_load["comprehensive_review"]["response"]
        self.add_triangular_radar_chart(
            labels=["师生情绪", "师生行为", "教学话语"],
            data=[a, b, c],
            title="学生综合表现雷达图"
        )
        self.add_text_content(f"师生情绪得分：{a}\n师生行为得分：{b}\n教学话语得分：{c}\n课堂综合评分：{d}")
        self.add_text_content(e)


    def add_chapter4_content(self):
        self.add_chapter(4, "师生行为分析")
        self.document.add_heading("4.1 教师情绪", level=2)

        a = json_load["teach_stu_emo_behavior"]["data"]["teacher_behavior_ratio"]["guide"]  # 指导
        b = json_load["teach_stu_emo_behavior"]["data"]["teacher_behavior_ratio"]["inspect"]  # 巡视
        c = json_load["teach_stu_emo_behavior"]["data"]["teacher_behavior_ratio"]["teach"]  # 讲解

        # 饼图
        a = float(a.strip('%'))
        b = float(b.strip('%'))
        c = float(c.strip('%'))
        report.add_pie_chart(
            labels=[f"个别指导:{a}", f"教师巡视:{b}", f"全班讲解:{c}"],
            sizes=[a,b,c],
            title="该节课教师行为"
        )

        # 柱状图
        categories = ['全班讲解','个别指导','教师巡视']
        self.add_bar_chart(
            categories=categories,
            values1=[c,a,b],
            values2=[49,28,30],   # 优质课
            label1="该节课",
            label2="优质课",
            title="各班科目成绩对比"
        )

        # 时序图
        sample_stu_action_list = json_load['CV_Recognise_content']["result"]['data']["teaActionList"]

        # 2. （可选）自定义行为类型映射（覆盖默认值）
        custom_mapping = {
            1: {"name": "师生互动", "color": "#ff6b6b"},
            2: {"name": "指导学生", "color": "#ff6b6b"},
            3: {"name": "巡视", "color": "#ff6b6b"},
            4: {"name": "板书", "color": "#ff6b6b"},
            5: {"name": "讲授", "color": "#4ecdc4"},
            6: {"name": "静默", "color": "#45b7d1"}
        }

        # 3. 调用函数生成图表（假设 doc_gen 是文档生成器实例）
        self.add_student_action_timeline(
            stu_action_list=sample_stu_action_list,
            action_mapping=custom_mapping,  # 若用默认映射，可省略此参数
            title="教师课堂行为时序分析",
            ylabel="教师行为类别"
        )


        # self.add_text_content("4.2 学生行为")
        self.document.add_heading("4.2 学生行为", level=2)

        a = json_load["teach_stu_emo_behavior"]["data"]["student_behavior_ratio"]["activity"]   # 小组活动
        b = json_load["teach_stu_emo_behavior"]["data"]["student_behavior_ratio"]["display"]  # 汇报显示
        c = json_load["teach_stu_emo_behavior"]["data"]["student_behavior_ratio"]["listen"]   # 学生听讲
        d = json_load["teach_stu_emo_behavior"]["data"]["student_behavior_ratio"]["reply"]   # 学生回答
        e = json_load["teach_stu_emo_behavior"]["data"]["student_behavior_ratio"]["seatwork"]   # 学生做题

        # 饼图
        a = float(a.strip('%'))
        b = float(b.strip('%'))
        c = float(c.strip('%'))
        d = float(d.strip('%'))
        e = float(e.strip('%'))
        report.add_pie_chart(
            labels=[f"小组活动:{a}", f"汇报显示:{b}", f"学生听讲:{c}", f"学生回答:{d}", f"学生做题:{e}"],
            sizes=[a,b,c,d,e],
            title="该节课学生行为"
        )

        # 柱状图
        categories = ['小组活动','汇报显示','学生听讲','学生回答','学生做题']
        self.add_bar_chart(
            categories=categories,
            values1=[a,b,c,d,e],
            values2=[30,36,15,33,14],   # 优质课
            label1="该节课",
            label2="优质课",
            title="各班科目成绩对比"
        )

        # 时序图
        sample_stu_action_list = json_load['CV_Recognise_content']["result"]['data']["stuActionList"]

        # 2. （可选）自定义行为类型映射（覆盖默认值）
        custom_mapping = {
            8: {"name": "学生回答", "color": "#ff6b6b"},
            9: {"name": "小组活动", "color": "#ff6b6b"},
            10: {"name": "汇报显示", "color": "#ff6b6b"},
            11: {"name": "学生做题", "color": "#4ecdc4"},
            12: {"name": "学生听讲", "color": "#45b7d1"},
            7: {"name": "学生朗读", "color": "#ff6b6b"}
        }

        # 3. 调用函数生成图表（假设 doc_gen 是文档生成器实例）
        self.add_student_action_timeline(
            stu_action_list=sample_stu_action_list,
            action_mapping=custom_mapping,  # 若用默认映射，可省略此参数
            title="学生课堂行为时序分析",
            ylabel="学生行为类别"
        )

        # self.add_text_content("4.3 其他教学行为")
        self.document.add_heading("4.3 其他教学行为", level=2)

        # 点状分布图
        patrol_list = json_load["CV_Recognise_content"]["result"]["data"]["patrolList"]
        self.add_scatter_plot(
            patrol_list=patrol_list,
            title="教室人员分布与区域划分图"
        )

        # 注意力分布图add_teacher_attention_chart
        attention_data = json_load["CV_Recognise_content"]["result"]["data"]["tea_attention"]

        # 调用方式
        self.add_teacher_attention_rect_chart(
            attention_data=attention_data,
            title="教师课堂注意力方向分布"
        )

        a = json_load["teach_stu_emo_behavior"]["data"]["behavior_conclusion"]
        self.add_text_content(a)


    def add_chapter5_content(self):
        self.add_chapter(5, "教学话语分析")
        self.document.add_heading("5.1 话语形式分析", level=2)

        # 假设原始数据存储在变量raw_data中
        raw_data = json_load["speaking_analyze"]["result"]

        discourse_form_data = raw_data["话语形式分析结果"]["discourse_form"]
        # 饼图
        self.add_discourse_form_pie(
            discourse_data=discourse_form_data,
            title="课堂话语形式占比分析"
        )
        target_labels = ["反馈", "管理", "陈述", "提问", "回答"]
        discourse_form_data = raw_data["话语形式分析结果"]["discourse_form"]
        # 柱形图+折线图1
        self.add_discourse_combined_chart(
            target_labels = target_labels,
            discourse_data=discourse_form_data,
            title="话语形式占比与优质课指标对比分析"
        )

        discourse_form_data = raw_data["话语形式分析结果"]["discourse_form"]
        # 柱形图+折线图2
        self.add_secondary_indicators_chart(
            discourse_data=discourse_form_data,
            title="二级指标与优质课基准对比分析"
        )
        a = json_load["speaking_analyze"]["result"]["话语形式分析结果"]["discourse_form"]
        cleaned_summary = clean_text(a["summary"])
        self.add_text_content(cleaned_summary)

        self.document.add_heading("5.2 话语功能分析", level=2)
        raw_data = json_load["speaking_analyze"]["result"]

        discourse_function_data = raw_data["话语功能分析结果"]["discourse_form"]
        # 生成饼图
        self.add_discourse_function_pie(
            discourse_data=discourse_function_data,
            title="话语功能一级指标占比分布"
        )

        # 生成一级指标对比图
        self.add_discourse_function_primary_chart(
            discourse_data=discourse_function_data,
            title="话语功能一级指标与优质课基准对比"
        )
        # 2. 调用函数生成图表（假设 doc_gen 是文档生成器实例）
        self.add_discourse_function_chart(
            discourse_data=discourse_function_data,
            title="话语功能二级指标与优质课基准对比"
        )
        a = json_load["speaking_analyze"]["result"]["话语功能分析结果"]["discourse_form"]["summary"]
        self.add_text_content(a)

        self.document.add_heading("5.3 其他话语分析", level=2)
        raw_data = json_load["speaking_analyze"]["result"]

        # 1. 提取语速数据（注意：原始数据中是字符串格式，需要先解析）
        other_discourse_str = raw_data["其他话语分析结果"]
        # 2. 调用函数生成语速分布图
        self.add_speech_speed_chart(
            other_discourse_data=other_discourse_str,
            title="课堂语速变化分布图"
        )
        other_discourse_str = raw_data["其他话语分析结果"]
        # 2. 调用函数生成三个词云图
        self.add_discourse_wordclouds(other_discourse_data=other_discourse_str)
        a = json_load["speaking_analyze"]["result"]["其他话语分析结果"]
        cleaned_data = re.sub(r'\n\s*', '', a)
        other_discourse_data = json.loads(cleaned_data)
        analysis_data = other_discourse_data.get("conclusion", {})
        self.add_text_content(analysis_data)

    def add_chapter6_content(self):
        self.add_chapter(6, "师生情绪分析")
        self.document.add_heading("6.1 教师情绪", level=2)

        teacher_emotion_data = json_load["teach_stu_emo_behavior"]["data"]["teacher_emotion_per_minute"]

        self.add_teacher_emotion_chart(
            emotion_data=teacher_emotion_data,
            title="教师课堂情绪变化趋势"
        )

        self.document.add_heading("6.2 学生情绪", level=2)
        student_emotion_data = json_load["CV_Recognise_content"]["result"]["data"]["student_emotions"]
        self.add_student_emotion_chart(
            emotion_data=student_emotion_data,
            title="学生课堂情绪分布分析"
        )

        self.document.add_heading("6.3 课堂专注度", level=2)
        focus_data = json_load["CV_Recognise_content"]["result"]["data"]["stu_raiseHead_num"]
        # 调用函数生成图表
        self.add_student_focus_area_chart(
            focus_data=focus_data,
            title="学生课堂专注度（抬头人数）变化趋势"
        )
        a = json_load["teach_stu_emo_behavior"]["data"]["emotion_conclusion"]
        self.add_text_content(a)

    def add_chapter7_content(self):
        self.add_chapter(7, "教学分析与教学建议")
        self.document.add_heading("7.1 问题分析", level=2)
        a = json_load["question_analyze"]
        self.add_text_content(a)
        self.document.add_heading("7.2 教学建议", level=2)
        b = json_load["improvement_opinion"]
        self.add_text_content(b)

    # 生成完整报告
    def generate_full_report(self, video_info):
        self.add_title()
        self.add_chapter1_content(video_info)
        self.document.add_page_break()

        self.add_chapter2_content()
        self.document.add_page_break()

        self.add_chapter3_content()
        self.document.add_page_break()

        self.add_chapter4_content()
        self.document.add_page_break()

        self.add_chapter5_content()
        self.document.add_page_break()

        self.add_chapter6_content()
        self.document.add_page_break()

        self.add_chapter7_content()

        docx_path = self.save_docx()
        pdf_path = self.convert_to_pdf(docx_path)

        self.clean_temp_files()

        return docx_path, pdf_path


# 使用示例
if __name__ == "__main__":
    file_path = r"D:\pycharm\project_bsd\pythonProject4\整合结果\20250912214524_result.json"
    with open(file_path,'r',encoding='utf8') as f:
        json_load = json.load(f)  # dict
        print(json_load)
        print(type(json_load))

    course_info = {"video_basic_info":json_load['video_basic_info']}

    report = ReportGenerator(title="AI课堂分析报告")
    docx_path, pdf_path = report.generate_full_report(course_info)

    print("\n🎉 报告生成流程结束！")
    if docx_path:
        print(f"📄 DOCX文件：{docx_path}")
    if pdf_path:
        print(f"📄 PDF文件：{pdf_path}")
