import openai
from openai import OpenAI
import json
import os
from datetime import datetime
from collections import Counter
from tqdm import tqdm
import csv
import pandas as pd
import textwrap
from modules.src.speak_form import DialogueAnalyzer
import re


class ClassroomDialogueAnalyzer111:
    # 类变量必须在所有方法之前定义
    CLASSIFICATION_SYSTEM = textwrap.dedent("""
    请根据以下分类体系对课堂对话内容进行分类，请多思考：

    一级分类：
    1. 陈述 - 教师或学生对概念/原理/方法的详细解释
    2. 提问 - 向他人发起问题,不直接承接前序内容的核心概念，无逻辑依赖
    3. 回答 - 对问题的回应
    4. 反馈 - 对前序内容的处理
    5. 管理 - 课堂组织相关指令

    二级分类：
    提问:
      - 面向群体 (教师或学生向小组或全班发起问题，以激发群体讨论、收集信息或促进学习)
      - 面向个体 (教师或学生向个人发起问题，以激发个人潜能、解决个人诉求或深度动态互动)
    回答:
      - 群体回答 (某一群体共同对一个问题进行回答)
      - 个体回答 (教师或学生个人对一个问题进行回答)
    反馈:
      - 复述 (教师或学生重复他人的话语，以强调或确认信息的准确性。)
      - 深化 (基于前序内容，通过对回应的追问，引导更深入、更全面地思考)
      - 拓展 (基于前序内容，邀请不同的对象进行回应，以促进多样化和多角度的探讨)
      - 评价 (教师或学生对某一想法或观点批评、质疑、接纳或鼓励，并要求澄清或进一步解释)
    管理:
      - 发布指令 (教师或学生管理课堂纪律，维护课堂秩序，营造良好的学习环境)
      - 学习指引 (教师或学生为学生提供学习方向、方法和策略的指导，帮助学生有效学习)

    要求：
    1.例如文本‘老师 同学们，现在大家思考一下这个问题’应分类为‘提问 - 面向群体’且第一个老师表示为这是老师说的话。
    2.标注的角色为学生，可能表示为学生，也可能是学生们
    3.请严格按以下顺序判断：先检查是否属于管理（指令/指引），再检查是否属于反馈（深化/复述/拓展/评价）），最后判断提问类型
    4。若判断类型是提问时，没有明显的指代词时，判断成群体提问

    回答补充：
    1. 若前序提问是 `提问-面向群体` → `回答-群体回答`
    2. 若前序提问是 `提问-面向个体` → `回答-个体回答`
    3. 若教师语句含指名（如"你""小王补充"）→ 无视提问类型，强制 `回答-个体回答`
    提问分类规则（不变）
    - `面向群体`：含"大家/我们/同学们"等群体指代词  
    - `面向个体`：含"你/XX同学"等个体指代  
    — 但是以反馈的优先级更高
    反馈后的回答类型继承规则：
    若初始提问为 面向群体，则后续所有回答（包括反馈后的回答）强制为 群体回答，除非：
    教师明确点名个体（如"小红，你来说"）
    回答含个人化标记（如"我认为"）
    教师自己提问然后自己回答，默认是个体回答

    反馈补充：
    请严格按以下规则分类课堂对话：
    1.  反馈-深化 ：若教师的问题  直接承接学生或老师前一句回答的核心概念 ，并推动向更深层原理（如概率、规律、因果）延伸， 不必须是疑问句形式 ，均视为深化。
    2  关键判定 ：  
      若问题中的主语/对象（如“每种结果”）是学生或老师前句答案（如“两种”）中提到的概念，则该问题本质是  对前序内容的深化引导 。
       例子分析 ：  
      学生刚答“两种（结果）”，教师问“每种结果出现的机会相等吗？”：  
      → 问题对象“每种结果”即前句“两种”的直接延续  
      → 目的从“结果数量”推进到“机会属性”  
      → 归类为  反馈-深化 。
    3.- 当问题与前序内容保持 相同探究主题 ，且：
         a) 从整体性质推进到具体实例（如："所有机会相等" → "点数6的概率"）
         b) 从一般原理推进到特殊计算（如："P=1/n" → "掷骰子得3的概率"")
      → 强制归类为 反馈-深化 
    4.  连续深化优先 ：
       - 当教师的问题同时满足以下条件时，强制归类为  反馈: 深化 ：
         与前一句存在 逻辑依赖 （如：对立面/推论/反例）  
         使用 相同核心对象 （如：太阳升起方向）  
         目标为 概念强化 （如：0%→100%概率对比）  
       *注：即使含疑问词（吗/多少）也适用此规则*
    5. 若语句包含  逐字重复  或  同义转述  前序答案 → 优先归为复述
    6. 仅当出现明确评价词时才归评价：
       - 正面：正确/精准/精彩/很好
       - 负面：不对/遗漏/需修正
    7. 弱语气词（如“是吧？” “对吧？”）视为 复述的确认标记 ，非评价
    8.反馈-拓展的增强规则
       强制触发特征 ：
       - 语句含补充邀请（"还有吗""其他看法"）
       - 含拓展指令词（"补充""继续""延伸"）
       - 即使含指名（如"XX同学补充"）仍归本类
         对象判定 ：
       - 面向群体：使用"大家""有人"等群体指代
       - 面向个体：直接点名时标注`[面向个体]`
         优先级 ：
        - 当语句含  开放式邀请 （如"谁想说？""还有补充吗？"）时：
       → 即使后续指名个体， 整体仍归为反馈-拓展 
    -  例外 ：仅当完全无群体邀请词时（如直接"张三，你说"），才归为提问
       该类别优先于提问和管理类判断

    管理补充：
    ## 新增学生代理管理规则
    1. 当检测到以下特征时 →  管理-发布指令 ：
       - 发言者：班长/课代表/值日生等
       - 内容：含课堂组织动词（立正/安静/交作业）
       - 目标：推动集体行动
    2. 普通学生的同类发言 → 回答-群体回答

    管理与反馈区别：
    1.  管理类（学习指引）的核心标志 ：
       - 包含明确的  课堂推进指令 （如"接下来我们看..." "现在开始..." "转向XX部分"）
       - 或  学习方法指示 （如"用公式计算" "分组讨论" "记录关键步骤"")
       →  即使前半句含反馈，只要后半句有推进指令，整体归为管理-学习指引 
    2.  与反馈评价的关键区别 ：
       | 类型         | 案例                          | 判断要点                     |
       | 反馈评价     | "很好，0.5是正确的"           | 仅评价答案，无下一步行动指引 |
       | 管理学习指引 | "0.5是吧？ 再看 实验二"     |  "再看"  明确指示课堂推进 |
    3.  复合语句处理原则 ：
       - 若语句同时含反馈和管理：
         -  优先管理类 （当存在课堂推进指令时）
         - 仅当无任何指令性词汇时，才归反馈

    输出要求：
    返回的格式为：文本-一级分类-二级分类
    如果是陈述就直接回答：”陈述“  其余的都不要
    我给的文本中的每一行只能且能有一个反馈结果，如果一共有10行，那就只有10个分类结果
    """)

    def __init__(self, api_key, input_file, output_dir, time_stamp):
        self.client = OpenAI(
            api_key=api_key,
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        )
        self.input_file = input_file
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)

        # 定义输出文件路径
        self.timestamp = time_stamp
        self.classified_file = os.path.join(output_dir, f"话语形式_分类对话_{self.timestamp}.csv")
        self.summary_csv = os.path.join(output_dir, f"话语形式_总结_{self.timestamp}.csv")
        self.analysis_json = os.path.join(output_dir, f"话语形式_返回文本_{self.timestamp}.json")



    def batch_classify_dialogues(self, batch_size):
        """批量分类对话内容（仅使用分类标签作为历史上下文）"""
        df = pd.read_csv(self.input_file)

        # if df.shape[1] < 4:
        #     raise ValueError("Excel文件需要至少4列数据")

        # 提取所有对话
        dialogues = [
            f"{row[1]}: {row[2]}"
            for row in df.values
            if pd.notna(row[1]) and pd.notna(row[2])
        ]
        classifications = []  # 存储最终分类结果
        history_labels = []  # 仅存储历史分类标签（不包含原始文本）

        total_batches = (len(dialogues) + batch_size - 1) // batch_size

        for batch_idx in tqdm(range(total_batches), desc="处理批次"):
            start = batch_idx * batch_size
            end = min((batch_idx + 1) * batch_size, len(dialogues))
            current_batch = dialogues[start:end]

            # 构建历史上下文（仅使用分类标签）
            history_context = ""
            if history_labels:
                history_context = "以下是最近的历史分类结果：\n"
                history_context += "\n".join(
                    f"[历史分类: {label}]"
                    for label in history_labels
                )
                history_context += "\n\n请基于以上分类历史，对以下新对话进行分类：\n"

            # 构建当前批次的完整提示
            messages = [
                {"role": "system", "content": self.CLASSIFICATION_SYSTEM},
                {"role": "user", "content":
                    f"{history_context}" + "\n".join(current_batch)
                 }
            ]

            try:
                response = self.client.chat.completions.create(
                    model="deepseek-v3",
                    messages=messages,
                    temperature=0
                )

                response_content = response.choices[0].message.content.strip()
                batch_results = [line.strip() for line in response_content.split("\n") if line.strip()]

                # 确保结果数量匹配
                if len(batch_results) != len(current_batch):
                    batch_results = batch_results[:len(current_batch)] + ["分类错误"] * (
                            len(current_batch) - len(batch_results))

                classifications.extend(batch_results)

                # 更新历史标签缓存（仅保存标签）
                history_labels.extend(batch_results)
                # 保持最近3个分类标签
                if len(history_labels) > 3:
                    history_labels = history_labels[-3:]

            except Exception as e:
                print(f"批次 {batch_idx + 1} 出错: {e}")
                error_results = ["分类错误"] * len(current_batch)
                classifications.extend(error_results)
                # 更新错误历史
                history_labels.extend(error_results)
                if len(history_labels) > 3:
                    history_labels = history_labels[-3:]

        # 保存分类结果
        with open(self.classified_file, 'w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['分类结果'])
            for result in classifications:
                writer.writerow([result])

        return classifications

    def visualize_classification_results(self):
        """分析一级分类结果"""
        with open(self.classified_file, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            next(reader)
            classifications = [row[0].strip() for row in reader]

        extracted_classes = []
        for result in classifications:
            if result == "分类错误":
                extracted_classes.append("分类错误")
            elif '-' in result:
                parts = result.split('-')
                extracted_classes.append(parts[1].strip() if len(parts) > 1 else result.strip())
            else:
                extracted_classes.append(result.strip())

        counter = Counter(extracted_classes)
        total = len(classifications)
        percentages = {k: (v / total) * 100 for k, v in counter.items()}

        # 预设优质课数据和目标类别
        EXCELLENT_DATA = [9.95, 14.2, 35.35, 33.7, 6.8]
        TARGET_LABELS = ["陈述", "提问", "回答", "反馈", "管理"]

        comparison_data = [
            {
                "类别": label,
                "当前课程数量": counter.get(label, 0),
                "当前课程比率": percentages.get(label, 0.0),
                "优质课比率": excellent
            }
            for label, excellent in zip(TARGET_LABELS, EXCELLENT_DATA)
        ]

        return comparison_data

    def generate_second_level_chart(self):
        """分析二级分类结果"""
        excellent_second_level_data = [9.37, 4.83, 14.64, 20.71, 5.57, 16.94, 5.01, 6.19, 3.66, 3.14]
        excellent_labels = ['面向群体', '面向个体', '群体回答', '个体回答', '复述',
                            '深化', '拓展', '评价', '发布指令', '学习指引']

        classifications = []
        with open(self.classified_file, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            next(reader)
            for row in reader:
                classifications.append(row[0])

        second_level_labels = []
        for result in classifications:
            if result == "分类错误":
                continue

            parts = result.split('-')
            if len(parts) == 3:
                clean_label = parts[-1].strip()
                second_level_labels.append(clean_label)
            elif len(parts) == 2:
                continue

        counter = Counter(second_level_labels)
        total = sum(counter.values())

        this_course_data = []
        for label in excellent_labels:
            if label in counter:
                percentage = (counter[label] / total) * 100
                this_course_data.append(percentage)
            else:
                this_course_data.append(0)

        results = []
        for i, label in enumerate(excellent_labels):
            results.append({
                "类别": label,
                "当前课程数量": counter.get(label, 0),
                "当前课程比率": round(this_course_data[i], 2),
                "优质课比率": excellent_second_level_data[i]
            })

        return results

    def read_classified_text(self):
        """读取分类好的文本内容"""
        try:
            with open(self.classified_file, 'r', encoding='utf-8') as f:
                reader = csv.reader(f)
                next(reader)  # 跳过标题行
                classified_lines = [row[0] for row in reader]
            return "\n".join(classified_lines)
        except FileNotFoundError:
            print(f"分类文件 {self.classified_file} 未找到")
            return ""

    def interpret_classification_results(self, results, results1, classified_text):
        interpret_system = """
        您是一位资深教育专家，请基于课堂对话文本和分类统计数据，撰写一份专业的教育分析报告。

        ## 重要写作要求：
        1. 严格采用总分总结构，开头有总述，结尾有总结，中间分几个方面展开
        2. 完全避免使用任何markdown格式、项目符号、编号列表、加粗等特殊格式
        3. 语言要像一篇流畅的教育分析文章，段落之间自然过渡
        4. 每个观点都要有具体数据或案例支撑
        5. 分析要深入，从现象到原因再到建议
        6. 输出内容就是完整的分析报告，不要有任何额外的说明文字

        ## 内容结构指引：

        开头总述：概括课堂整体情况和主要特征。

        课堂结构分析部分，从优质话语比例入手。接着讨论话语类型分布的特点，然后深入互动层次的质量。

        举几个教学亮点部分，重点分析教师的专业教学技巧，包括概念建构的方法、提问设计的艺术、反馈运用的时机等，都要结合具体教学片段。

        举几个片段分析，选择2-3个有代表性的教学时刻，深入剖析其中的教学智慧和改进空间。

        最后总结，对教师专业发展提出前瞻性建议，既要肯定优势，也要指明发展方向。

        请确保整篇报告语言专业流畅，结构清晰自然，数据引用准确，建议切实可行。

        ## 注意
        1. 教师通过精心设计的提问链和丰富的实例，引导学生理解随机现象、样本空间等抽象概念。像这样的总结，请直接举出实例，而不是只说概念
        2. 教师采用"具体-抽象-应用"的三段式教学法，如通过学生上学时间的真实案例引出随机性概念。像这样的三段式，要先解释什么是三段式，而且你的例子举例太过笼统了
        3. 个体回答比例13.55%明显低于优质课20.71%的标准。像这样的明显低于，说的委婉一点，例如改为仍有一定的提升空间可挖掘，目前存在一定距离，可进一步优化等

        """
        data_text = "===== 分类的原始文本内容 =====\n"
        data_text += classified_text + "\n\n"

        data_text += "===== 一级指标对比数据 =====\n"
        for item in results:
            data_text += (f"类别: {item['类别']} | "
                          f"当前课程: {item['当前课程比率']:.2f}% | "
                          f"优质课基准: {item['优质课比率']}%\n")

        data_text += "\n===== 二级指标对比数据 =====\n"
        for item in results1:
            data_text += (f"类别: {item['类别']} | "
                          f"当前课程: {item['当前课程比率']:.2f}% | "
                          f"优质课基准: {item['优质课比率']}%\n")

        messages = [
            {"role": "system", "content": interpret_system},
            {"role": "user", "content": data_text}
        ]

        import re  # 补充缺失的模块导入

        def remove_line_breaks(dialogue_str):
            """
            处理字符串对话中的换行符：多个连续换行符（\n、\r\n、\r）合并为一个，单个换行符保留
            （原需求：两个换行符换一个，扩展为所有连续换行符统一合并，更实用）

            参数:
                dialogue_str (str): 需要处理的对话字符串

            返回:
                str: 处理后的字符串
            """
            # 检查输入是否为字符串类型
            if not isinstance(dialogue_str, str):
                raise TypeError("输入必须是字符串类型")

            # 正则规则说明：
            # 1. [\r\n] 匹配任意一种换行符（\n 或 \r）
            # 2. + 匹配一个或多个连续的换行符（不管是 \n\n、\r\r、\r\n\r\n 还是混合的 \r\n\n）
            # 3. 替换为单个 \n（统一换行符格式，避免跨平台兼容问题）
            return re.sub(r'[\r\n]+', '\n', dialogue_str)

        try:
            response = self.client.chat.completions.create(
                model="deepseek-v3",
                messages=messages,
                temperature=0.3
            )

            return remove_line_breaks(response.choices[0].message.content.strip())

        except Exception as e:
            print(f"API调用出错: {e}")
            return "抱歉，分析过程中出现错误，请稍后再试。"

    def generate_discourse_analysis_json(self, primary_data, secondary_data, interpretation):
        """生成话语分析JSON文件（包含优质课比率）"""
        classifications = []
        mapping = {
            '提问': ['面向群体', '面向个体'],
            '回答': ['群体回答', '个体回答'],
            '反馈': ['复述', '深化', '拓展', '评价'],
            '管理': ['发布指令', '学习指引']
        }

        for primary_item in primary_data:
            primary_name = primary_item["类别"]
            primary_percent = round(primary_item['当前课程比率'], 2)
            primary_excellent = round(primary_item['优质课比率'], 2)

            primary_obj = {
                "primary_category_name": primary_name,
                "ratio": primary_percent,
                "Quality_lessons": primary_excellent  # 添加一级指标优质课比率
            }

            if primary_name in mapping and primary_name != "陈述":
                secondary_list = []
                secondary_names = mapping[primary_name]

                for sec_name in secondary_names:
                    sec_data = next((item for item in secondary_data if item["类别"] == sec_name), None)
                    if sec_data:
                        sec_percent = round(sec_data['当前课程比率'], 1)
                        sec_excellent = round(sec_data['优质课比率'], 1)

                        secondary_list.append({
                            "secondary_category_name": sec_name,
                            "ratio": sec_percent,
                            "Quality_lessons": sec_excellent  # 添加二级指标优质课比率
                        })

                primary_obj["secondary_classifications"] = secondary_list

            classifications.append(primary_obj)


        analyzer = DialogueAnalyzer()
        analyzer.read_dialogue_csv(self.input_file) \
            .read_classify_single_col(self.classified_file) \
            .analyze()
        print("\n生成的JSON结果：")
        print(analyzer.get_json_result())

        result = {
            "discourse_form": {
                "summary": interpretation,
                "classifications": classifications,
                "time_class": json.loads(analyzer.get_json_result())
            }
        }

        with open(self.analysis_json, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

        return result

    def generate_summary_csv(self, comparison_data, second_level_results):
        """生成汇总CSV文件"""
        total_count = sum(item['当前课程数量'] for item in comparison_data)
        second_level_mapping = {
            '提问': ['面向群体', '面向个体'],
            '回答': ['群体回答', '个体回答'],
            '反馈': ['复述', '深化', '拓展', '评价'],
            '管理': ['发布指令', '学习指引']
        }

        second_level_dict = {item['类别']: item for item in second_level_results}
        csv_rows = []
        header = ['维度', '一级指标', '二级指标', '频次（次）', '总计（次）', '占比', '汇总', '优质课']
        csv_rows.append(header)

        for primary in comparison_data:
            category = primary['类别']
            count = primary['当前课程数量']
            ratio = primary['当前课程比率']
            excellent_ratio = primary['优质课比率']

            if isinstance(excellent_ratio, (int, float)):
                excellent_str = f"{int(round(excellent_ratio))}%"
            elif isinstance(excellent_ratio, str) and excellent_ratio.endswith('%'):
                excellent_str = excellent_ratio
            else:
                excellent_str = f"{excellent_ratio}%"

            if category in second_level_mapping:
                second_labels = second_level_mapping[category]
                first_second_label = second_labels[0]
                second_data = second_level_dict.get(first_second_label)

                if second_data:
                    second_count = second_data['当前课程数量']
                    second_ratio = (second_count / total_count) * 100

                    csv_rows.append([
                        '师生话语形式',
                        category,
                        first_second_label,
                        second_count,
                        total_count,
                        f"{second_ratio:.2f}%",
                        f"{ratio:.2f}%",
                        excellent_str
                    ])

                    for second_label in second_labels[1:]:
                        if second_label in second_level_dict:
                            second_data = second_level_dict[second_label]
                            second_count = second_data['当前课程数量']
                            second_ratio = (second_count / total_count) * 100

                            csv_rows.append([
                                '',
                                '',
                                second_label,
                                second_count,
                                total_count,
                                f"{second_ratio:.2f}%",
                                '',
                                ''
                            ])
                else:
                    csv_rows.append([
                        '师生话语形式',
                        category,
                        '-',
                        count,
                        total_count,
                        '',
                        f"{ratio:.2f}%",
                        excellent_str
                    ])
            else:
                ratio = (count / total_count) * 100
                csv_rows.append([
                    '师生话语形式',
                    category,
                    '-',
                    count,
                    total_count,
                    f"{ratio:.2f}%",
                    f"{ratio:.2f}%",
                    excellent_str
                ])

        with open(self.summary_csv, 'w', newline='', encoding='utf-8-sig') as csvfile:
            writer = csv.writer(csvfile)
            writer.writerows(csv_rows)

        return self.summary_csv

    def run_analysis(self, batch_size=25):
        """执行完整分析流程"""
        print("开始对话分类...")
        self.batch_classify_dialogues(batch_size)

        print("分析一级分类结果...")
        primary_results = self.visualize_classification_results()

        print("分析二级分类结果...")
        secondary_results = self.generate_second_level_chart()

        print("生成汇总CSV...")
        self.generate_summary_csv(primary_results, secondary_results)

        print("读取分类文本内容...")
        classified_text = self.read_classified_text()

        print("解读分类结果...")
        interpretation = self.interpret_classification_results(primary_results, secondary_results, classified_text)

        print("生成分析JSON...")
        discourse_form_json = self.generate_discourse_analysis_json(primary_results, secondary_results, interpretation)

        print(f"分析完成！结果保存在: {self.output_dir}")
        return {
            "classified_file": self.classified_file,
            "summary_csv": self.summary_csv,
            "analysis_json": self.analysis_json
        }, discourse_form_json


# 使用示例
if __name__ == "__main__":
    # 配置参数
    API_KEY = os.environ.get("DASHSCOPE_API_KEY", "")
    INPUT_FILE = r"D:\pycharm\project_bsd\pythonProject4\csv_results\20251021185356_result.csv"
    OUTPUT_DIR = r"D:\pycharm\project_bsd\pythonProject4\modules\src\测试"
    time_stamp = datetime.now().strftime("%Y%m%d%H%M%S")

    # 创建分析器实例并执行分析
    analyzer = ClassroomDialogueAnalyzer111(
        api_key=API_KEY,
        input_file=INPUT_FILE,
        output_dir=OUTPUT_DIR,
        time_stamp=time_stamp
    )

    results, discourse_form_json = analyzer.run_analysis()
    print(results)
    print("\n分析结果文件:")
    for key, path in results.items():
        print(f"{key}: {path}")

    print("\n分析结果JSON:")
    print(discourse_form_json)
    # print(results["classified_file"]) # classified_dialogues_20250821_102922.csv
    # print(results["summary_csv"])  # discourse_summary_20250821_102922.csv
    # print(results["analysis_json"]) # discourse_analysis_20250821_102922.json



